"""Workload-first vector-search screen, not a physical-compute demonstration.

The intended proxy is read-mostly image-descriptor retrieval. Euclidean
distance, digital-native inputs and a small top-k output are explicit. This
module does not infer orbital demand, memory retention or device energy.
"""

from __future__ import annotations

from pathlib import Path
import argparse
import hashlib
import importlib.metadata
import json
import platform
import tarfile
import tempfile
import time
import urllib.request

import hnswlib
import numpy as np
from threadpoolctl import threadpool_info, threadpool_limits


SIFT_SMALL_URL = "ftp://ftp.irisa.fr/local/texmex/corpus/siftsmall.tar.gz"


def acquire_sift_small(destination: Path) -> dict:
    """Fetch public numeric data only; never extract archive paths or execute it.

    The publisher's HTTP catalogue links anonymous FTP; its HTTPS hostname
    certificate did not validate. The recorded hash identifies downloaded bytes;
it is not an authenticated publisher signature. Existing archives are retained.
"""
    destination = Path(destination)
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(SIFT_SMALL_URL, timeout=60) as response:
            content = response.read(20 * 1024 * 1024 + 1)
        if len(content) > 20 * 1024 * 1024:
            raise ValueError("SIFT-small archive exceeds the declared 20 MiB limit")
        with destination.open("xb") as handle:
            handle.write(content)
    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    return {"source_url": SIFT_SMALL_URL, "sha256": digest, "bytes": destination.stat().st_size,
            "license": "CC0 per http://corpus-texmex.irisa.fr/", "transport": "publisher anonymous FTP; data hash recorded"}


def load_sift_small(path: Path) -> dict:
    """Read only the three specified numeric members, with size/shape guards."""
    names = {"base": ("siftsmall_base.fvecs", "fvecs"),
             "queries": ("siftsmall_query.fvecs", "fvecs"),
             "groundtruth": ("siftsmall_groundtruth.ivecs", "ivecs")}
    result = {}
    with tarfile.open(path, "r:gz") as archive:
        for label, (filename, kind) in names.items():
            matches = [member for member in archive.getmembers() if member.name == f"siftsmall/{filename}"]
            if len(matches) != 1 or not matches[0].isfile() or matches[0].size > 20 * 1024 * 1024:
                raise ValueError(f"invalid or missing archive member: {filename}")
            handle = archive.extractfile(matches[0])
            if handle is None:
                raise ValueError(f"could not read archive member: {filename}")
            with handle:
                result[label] = decode_vecs(handle.read(), kind)
    expected = {"base": (10000, 128), "queries": (100, 128), "groundtruth": (100, 100)}
    for name, shape in expected.items():
        if result[name].shape != shape:
            raise ValueError(f"unexpected {name} shape: {result[name].shape}")
    if np.any(result["groundtruth"] < 0) or np.any(result["groundtruth"] >= len(result["base"])):
        raise ValueError("ground-truth IDs are outside the database")
    return result


def decode_vecs(content: bytes, kind: str = "fvecs") -> np.ndarray:
    """Decode TexMex fvecs/ivecs records, checking every dimension prefix."""
    if kind not in ("fvecs", "ivecs"):
        raise ValueError("kind must be fvecs or ivecs")
    if not content or len(content) % 4:
        raise ValueError("vector data must contain complete four-byte words")
    words = np.frombuffer(content, dtype="<i4")
    width = int(words[0])
    if width < 1 or len(words) % (width + 1):
        raise ValueError("invalid dimension or truncated vector records")
    records = words.reshape(-1, width + 1)
    if not np.all(records[:, 0] == width):
        raise ValueError("inconsistent vector dimensions")
    values = records.view("<f4")[:, 1:] if kind == "fvecs" else records[:, 1:]
    if not np.isfinite(values).all():
        raise ValueError("vectors must be finite")
    return np.ascontiguousarray(values)


def _vectors(values: np.ndarray, name: str) -> np.ndarray:
    array = np.asarray(values)
    if array.ndim != 2 or min(array.shape) < 1 or np.iscomplexobj(array):
        raise ValueError(f"{name} must be a nonempty real matrix")
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must contain finite values")
    return np.ascontiguousarray(array, dtype=np.float32)


def squared_distances(base: np.ndarray, queries: np.ndarray) -> np.ndarray:
    """Vectorized squared Euclidean distance, preserving vector magnitudes."""
    base = _vectors(base, "base")
    queries = _vectors(queries, "queries")
    if base.shape[1] != queries.shape[1]:
        raise ValueError("base and query dimensions must match")
    distances = np.sum(queries ** 2, axis=1)[:, None] + np.sum(base ** 2, axis=1)[None, :] - 2 * queries @ base.T
    return np.maximum(distances, 0)


def exact_search(base: np.ndarray, queries: np.ndarray, top_k: int = 10) -> tuple[np.ndarray, np.ndarray]:
    """Exact flat search with partial selection, not a full sort of every row."""
    return _nearest(squared_distances(base, queries), top_k)


def _nearest(distances: np.ndarray, top_k: int) -> tuple[np.ndarray, np.ndarray]:
    if not isinstance(top_k, int) or not 1 <= top_k <= distances.shape[1]:
        raise ValueError("top_k must be within the database size")
    indices = np.argpartition(distances, top_k - 1, axis=1)[:, :top_k]
    selected = np.take_along_axis(distances, indices, axis=1)
    order = np.lexsort((indices, selected), axis=1)
    return np.take_along_axis(indices, order, axis=1), np.take_along_axis(selected, order, axis=1)


class FlatL2Index:
    """Exact NumPy baseline with database validation and norms cached at build."""

    def __init__(self, base: np.ndarray):
        self.base = _vectors(base, "base").copy()
        self.base.setflags(write=False)
        self.norms = np.sum(self.base ** 2, axis=1)

    def search(self, queries: np.ndarray, top_k: int = 10) -> tuple[np.ndarray, np.ndarray]:
        queries = _vectors(queries, "queries")
        if queries.shape[1] != self.base.shape[1]:
            raise ValueError("query dimensions must match the database")
        distances = np.sum(queries ** 2, axis=1)[:, None] + self.norms[None, :] - 2 * queries @ self.base.T
        return _nearest(np.maximum(distances, 0), top_k)


def recall_at_k(expected: np.ndarray, actual: np.ndarray) -> dict:
    """ID-set recall with per-query values; exact-distance ties need disclosure."""
    expected = np.asarray(expected)
    actual = np.asarray(actual)
    if expected.ndim != 2 or actual.shape != expected.shape or min(expected.shape) < 1:
        raise ValueError("neighbor arrays must be nonempty and have identical shape")
    for values in (expected, actual):
        if not np.issubdtype(values.dtype, np.integer) or np.any(values < 0):
            raise ValueError("neighbor IDs must be nonnegative integers")
        if any(len(np.unique(row)) != len(row) for row in values):
            raise ValueError("each result must contain distinct neighbor IDs")
    per_query = np.array([len(set(reference) & set(prediction)) / len(reference)
                          for reference, prediction in zip(expected, actual)])
    return {"mean": float(per_query.mean()), "per_query": per_query.tolist(), "query_count": len(per_query)}


def quantize_vectors(values: np.ndarray, bits: int, lower: float, upper: float) -> tuple[np.ndarray, float]:
    """Global uniform quantization; range must come from base/training data only."""
    values = _vectors(values, "values")
    if not isinstance(bits, int) or not 1 <= bits <= 16:
        raise ValueError("bits must be an integer in [1, 16]")
    if not np.isfinite(lower) or not np.isfinite(upper) or lower >= upper:
        raise ValueError("quantizer range must be finite and increasing")
    clipped_fraction = float(np.mean((values < lower) | (values > upper)))
    step = (upper - lower) / (2 ** bits - 1)
    quantized = np.rint((np.clip(values, lower, upper) - lower) / step) * step + lower
    return quantized.astype(np.float32), clipped_fraction


def workload_protocol() -> dict:
    order = np.random.default_rng(20261123).permutation(100)
    return {
        "status": "PUBLIC_PROXY_WORKLOAD_NOT_ORBITAL_OR_DEVICE_VALIDATION",
        "dataset": "ANN_SIFT10K", "database_vectors": 10000, "dimensions": 128, "top_k": 10,
        "metric": "squared_euclidean", "input_domain": "digital_native",
        "validation_query_ids": order[:50].tolist(), "test_query_ids": order[50:].tolist(),
        "index_seeds": [20261123, 20261124, 20261125], "hnsw_M": 16, "hnsw_ef_construction": 100,
        "search_ef": [10, 20, 40, 80, 160], "recall_target": 0.95, "single_query_p95_target_ms": 1.0,
        "selection": "Lowest mean validation latency meeting ID-set recall>=0.95 on every index seed; test never retunes ef.",
        "timing_repeats": 5, "threads": 1, "quantization_bits": [2, 4, 6, 8],
        "query_rate_scenario_hz": 1000, "searches_per_rebuild_scenario": 1000000,
        "unmeasured": ["CPU and spacecraft energy", "production query distribution", "orbital demand and radiation environment",
                       "large-database scaling", "persistent physical programming and retention", "physical readout/selection",
                       "process cold start and load from persistent storage", "online updates and deletions"],
    }


def query_bootstrap_interval(values: list[float], seed: int = 20261123) -> list[float]:
    values = np.asarray(values, dtype=float)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
        raise ValueError("bootstrap requires a finite nonempty vector")
    draws = np.random.default_rng(seed).choice(values, size=(2000, len(values)), replace=True).mean(axis=1)
    return np.percentile(draws, [2.5, 97.5]).tolist()


def evaluate_neighbors(base: np.ndarray, queries: np.ndarray, expected: np.ndarray, predicted: np.ndarray) -> dict:
    result = recall_at_k(expected, predicted)
    if np.any(predicted >= len(base)) or np.any(expected >= len(base)):
        raise ValueError("neighbor IDs must lie inside the database")
    reference_distance = np.sum((queries[:, None, :] - base[expected]) ** 2, axis=2)
    candidate_distance = np.sum((queries[:, None, :] - base[predicted]) ** 2, axis=2)
    result["query_bootstrap_95"] = query_bootstrap_interval(result["per_query"])
    result["nearest_neighbor_hit_at_k"] = float(np.mean(np.any(predicted == expected[:, :1], axis=1)))
    result["distance_tie_aware_recall"] = float(np.mean(candidate_distance <= reference_distance[:, -1:] + 0.01))
    result["neighbor_ids"] = predicted.astype(int).tolist()
    return result


def time_search(search, queries: np.ndarray, top_k: int, repeats: int, seed: int) -> dict:
    """Warm single-query and batch timings; repetitions are not new queries."""
    if not isinstance(repeats, int) or repeats < 1:
        raise ValueError("repeats must be a positive integer")
    search(queries, top_k)
    for query in queries[:5]:
        search(query[None, :], top_k)
    random = np.random.default_rng(seed)
    single = []
    batch = []
    for _ in range(repeats):
        for index in random.permutation(len(queries)):
            started = time.perf_counter_ns()
            search(queries[index:index + 1], top_k)
            single.append((time.perf_counter_ns() - started) / 1000)
        started = time.perf_counter_ns()
        search(queries, top_k)
        batch.append((time.perf_counter_ns() - started) / 1000 / len(queries))
    return {
        "single_query_us": {"median": float(np.median(single)), "mean": float(np.mean(single)),
                            "p95": float(np.percentile(single, 95)), "samples": single},
        "batch_us_per_query": {"median": float(np.median(batch)), "samples": batch},
        "timing_repeats": repeats, "unique_queries": len(queries),
    }


def build_hnsw(base: np.ndarray, protocol: dict, seed: int):
    index = hnswlib.Index(space="l2", dim=base.shape[1])
    started = time.perf_counter()
    index.init_index(max_elements=len(base), ef_construction=protocol["hnsw_ef_construction"],
                     M=protocol["hnsw_M"], random_seed=seed)
    index.add_items(base, np.arange(len(base)), num_threads=1)
    index.set_num_threads(1)
    elapsed = time.perf_counter() - started
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "index.bin"
        index.save_index(str(path))
        serialized_bytes = path.stat().st_size
    return index, {"seed": seed, "build_seconds": elapsed, "serialized_bytes": serialized_bytes,
                   "stored_vectors": index.get_current_count()}


def run_workload(data: dict, source: dict, protocol: dict) -> dict:
    base = data["base"]
    queries = data["queries"]
    expected = data["groundtruth"][:, :protocol["top_k"]]
    validation_ids = np.array(protocol["validation_query_ids"])
    test_ids = np.array(protocol["test_query_ids"])
    top_k = protocol["top_k"]
    records = []
    with threadpool_limits(limits=protocol["threads"]):
        started = time.perf_counter()
        flat = FlatL2Index(base)
        flat_build = time.perf_counter() - started
        independent_ids, distances = flat.search(queries, top_k + 1)
        published_distances = np.sum((queries[:, None, :] - base[expected]) ** 2, axis=2)
        if not np.allclose(published_distances, distances[:, :top_k], rtol=0, atol=0.01):
            raise ValueError("published ground truth does not match independently computed distances")
        boundary_ties = np.flatnonzero(distances[:, top_k - 1] == distances[:, top_k]).tolist()
        brute = hnswlib.BFIndex(space="l2", dim=base.shape[1])
        started = time.perf_counter()
        brute.init_index(max_elements=len(base))
        brute.add_items(base, np.arange(len(base)))
        brute_build = time.perf_counter() - started
        brute_search = lambda values, count: brute.knn_query(values, k=count, num_threads=1)
        for name, search, build in (("numpy_cached_exact", flat.search, flat_build),
                                     ("hnswlib_compiled_exact", brute_search, brute_build)):
            for split, ids in (("validation", validation_ids), ("test", test_ids)):
                predicted, _ = search(queries[ids], top_k)
                records.append({"method": name, "split": split, "build_seconds": build,
                                "accuracy": evaluate_neighbors(base, queries[ids], expected[ids], predicted),
                                "timing": time_search(search, queries[ids], top_k, protocol["timing_repeats"], 20261123)})
            print(f"Exact baseline complete: {name}", flush=True)
        indices = []
        builds = []
        for seed in protocol["index_seeds"]:
            index, build = build_hnsw(base, protocol, seed)
            indices.append(index)
            builds.append(build)
            for ef in protocol["search_ef"]:
                index.set_ef(ef)
                search = lambda values, count: index.knn_query(values, k=count, num_threads=1)
                predicted, _ = search(queries[validation_ids], top_k)
                records.append({"method": "hnsw", "split": "validation", "index_seed": seed, "ef": ef,
                                "accuracy": evaluate_neighbors(base, queries[validation_ids], expected[validation_ids], predicted),
                                "timing": time_search(search, queries[validation_ids], top_k, protocol["timing_repeats"], seed)})
            print(f"HNSW validation complete: seed={seed}", flush=True)
        candidates = []
        for ef in protocol["search_ef"]:
            rows = [row for row in records if row["method"] == "hnsw" and row["ef"] == ef]
            if all(row["accuracy"]["mean"] >= protocol["recall_target"] for row in rows):
                candidates.append((np.mean([row["timing"]["single_query_us"]["mean"] for row in rows]), ef))
        selected_ef = min(candidates)[1] if candidates else None
        if selected_ef is not None:
            for index, seed in zip(indices, protocol["index_seeds"]):
                index.set_ef(selected_ef)
                search = lambda values, count: index.knn_query(values, k=count, num_threads=1)
                predicted, _ = search(queries[test_ids], top_k)
                record = {"method": "hnsw", "split": "test", "index_seed": seed, "ef": selected_ef,
                          "accuracy": evaluate_neighbors(base, queries[test_ids], expected[test_ids], predicted),
                          "timing": time_search(search, queries[test_ids], top_k, protocol["timing_repeats"], seed)}
                record["screen_pass"] = bool(record["accuracy"]["mean"] >= protocol["recall_target"]
                                              and record["timing"]["single_query_us"]["p95"] <= 1000 * protocol["single_query_p95_target_ms"])
                records.append(record)
            print(f"HNSW held-out test complete: frozen ef={selected_ef}", flush=True)
        precision = []
        lower, upper = float(base.min()), float(base.max())
        for bits in protocol["quantization_bits"]:
            quantized_base, _ = quantize_vectors(base, bits, lower, upper)
            quantized_index = FlatL2Index(quantized_base)
            for split, ids in (("validation", validation_ids), ("test", test_ids)):
                quantized_queries, clipped = quantize_vectors(queries[ids], bits, lower, upper)
                predicted, _ = quantized_index.search(quantized_queries, top_k)
                precision.append({"bits": bits, "split": split, "lower": lower, "upper": upper,
                                  "query_clipped_component_fraction": clipped,
                                  "packed_base_bytes_excluding_metadata": int(np.ceil(base.size * bits / 8)),
                                  "accuracy": evaluate_neighbors(base, queries[ids], expected[ids], predicted)})
        pools = [{key: pool.get(key) for key in ("internal_api", "num_threads", "version", "architecture")}
                 for pool in threadpool_info()]
    return {
        "status": protocol["status"], "schema_version": 1, "protocol": protocol, "dataset": source,
        "qualification": {"published_top10_distances_match": True, "top10_boundary_tie_query_ids": boundary_ties,
                          "float32_base_bytes": base.nbytes, "base_min": lower, "base_max": upper,
                          "base_integer_valued": bool(np.all(base == np.rint(base))),
                          "query_min": float(queries.min()), "query_max": float(queries.max())},
        "environment": {"python": platform.python_version(), "platform": platform.platform(), "machine": platform.machine(),
                        "numpy": np.__version__, "hnswlib": importlib.metadata.version("hnswlib"),
                        "threadpoolctl": importlib.metadata.version("threadpoolctl"), "threadpools_during_run": pools},
        "model_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "selected_ef": selected_ef, "hnsw_builds": builds, "search_results": records, "precision_screen": precision,
    }


def render_workload_report(study: dict) -> str:
    protocol = study["protocol"]
    qualification = study["qualification"]
    lines = [
        "# Workload-first image-descriptor lookup", "",
        "**PUBLIC PROXY BENCHMARK. Not orbital validation, physical nonvolatile memory, chip energy or a wave-computing advantage.**", "",
        "## Workload and source", "",
        "Read-mostly top-10 Euclidean search over 10,000 SIFT descriptors of 128 dimensions. Inputs are digital-native.",
        "This is a proxy for visual archive retrieval, not satellite imagery or evidence that an orbital data center needs this workload.",
        "The dataset has only 100 independent queries, split deterministically into 50 validation and 50 held-out test queries.",
        "Neither repeated timing nor three index seeds increases the number of independent test queries.", "",
        f"Dataset: {study['dataset']['source_url']}",
        "Publisher and CC0 statement: http://corpus-texmex.irisa.fr/ . Attribution: the TexMex ANN datasets; related work is",
        "H. Jegou, M. Douze and C. Schmid, Product Quantization for Nearest Neighbor Search, IEEE TPAMI (2011).",
        f"Archive SHA-256: `{study['dataset']['sha256']}`; bytes: {study['dataset']['bytes']}.",
        "The published download is anonymous FTP. The hash identifies the bytes used; it is not an authenticated publisher signature.",
        "Only specified numeric archive members are read; archive paths are never extracted or executed.",
        f"Independent exact distances match the published top 10: {qualification['published_top10_distances_match']}.",
        f"Queries with a tie at the top-10 boundary: {qualification['top10_boundary_tie_query_ids']}.",
        f"Database coordinate range: {qualification['base_min']:g} to {qualification['base_max']:g}; integer-valued: {qualification['base_integer_valued']}.",
        "No per-vector normalization changes the metric. The precision screen is digital quantization, not demonstrated physical write precision.", "",
        "## Protocol", "",
        "The workload specification was written before index benchmarking. Basic dataset shape/range and published ground truth were",
        "checked during qualification. protocol.json records the fixed split and settings before timing; its timestamp is local, not third-party preregistration.",
        "HNSW uses M=16, ef_construction=100, three fixed seeds, and one thread for both building and searching.",
        "Choose among ef=10,20,40,80,160 using validation only: lowest mean single-query latency with ID-set recall>=0.95 on every seed.",
        "Then test that single ef on held-out queries. Primary recall is the average fraction of the ten true IDs returned, not the",
        "publisher's different 1-neighbor-hit-at-R convention. The latter and tie-aware distance recall are recorded as secondary metrics.",
        "Query-level bootstrap intervals describe this tiny sample only; they do not certify deployment recall or hardware reliability.", "",
        f"Selected ef: {study['selected_ef'] if study['selected_ef'] is not None else 'none passed validation'}.",
        f"Environment: Python {study['environment']['python']}, NumPy {study['environment']['numpy']}, hnswlib {study['environment']['hnswlib']}, {study['environment']['platform']} ({study['environment']['machine']}).",
        "BLAS/OpenMP pools were limited to one thread. Timings are on this host with possible scheduler/thermal variability, not a device specification.",
        "A cached NumPy exact index and hnswlib's compiled brute-force index are included. The latter guards against interpreting Python overhead as a physics advantage.", "",
        "## Validation", "",
        "Ranges span the three index seeds, all using the same 50 validation queries.", "",
        "| HNSW ef | ID-set recall@10 (%) | Single-query median (us) | Single-query p95 (us) |",
        "| --- | --- | --- | --- |",
    ]
    for ef in protocol["search_ef"]:
        rows = [row for row in study["search_results"] if row["method"] == "hnsw" and row["split"] == "validation" and row["ef"] == ef]
        values = [[100 * row["accuracy"]["mean"] for row in rows],
                  [row["timing"]["single_query_us"]["median"] for row in rows],
                  [row["timing"]["single_query_us"]["p95"] for row in rows]]
        lines.append(f"| {ef} | " + " | ".join(f"{min(items):.2f}-{max(items):.2f}" for items in values) + " |")
    lines += ["", "## Held-out test", "",
              "Warm queries are timed individually and in a separate batch. Accuracy uses each query once per index; timing repetitions are not extra accuracy trials.",
              "The preliminary screen is mean recall>=95% and warm single-query p95<=1ms, not an established spacecraft requirement.", "",
              "| Method | Seed | Recall@10 (%) | Query bootstrap 95% (%) | Nearest hit@10 (%) | Single median / p95 (us) | Batch us/query |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in study["search_results"]:
        if row["split"] != "test":
            continue
        accuracy = row["accuracy"]
        timing = row["timing"]
        interval = accuracy["query_bootstrap_95"]
        lines.append(f"| {row['method']} | {row.get('index_seed', '-')} | {100 * accuracy['mean']:.2f} | "
                     f"{100 * interval[0]:.2f}-{100 * interval[1]:.2f} | {100 * accuracy['nearest_neighbor_hit_at_k']:.2f} | "
                     f"{timing['single_query_us']['median']:.2f} / {timing['single_query_us']['p95']:.2f} | "
                     f"{timing['batch_us_per_query']['median']:.2f} |")
    lines += ["", "![Recall and latency](recall_latency.png)", "", "## Storage and construction", "",
              f"Raw float32 database payload: {qualification['float32_base_bytes']:,} bytes. This does not include an index or process memory.",
              "Serialized HNSW size includes its stored vectors and graph, but is not peak resident memory. Index construction is timed separately.",
              "The benchmark uses a warm in-memory index. Cold loading, process startup, persistent-storage energy and online updates were not measured.", "",
              "| Seed | Build time (s) | Serialized bytes | Build time amortized over 1M searches (us/search) |",
              "| --- | --- | --- | --- |"]
    for row in study["hnsw_builds"]:
        amortized_us = row["build_seconds"] * 1e6 / protocol["searches_per_rebuild_scenario"]
        lines.append(f"| {row['seed']} | {row['build_seconds']:.4f} | {row['serialized_bytes']:,} | {amortized_us:.4f} |")
    lines += ["", "At the illustrative 1,000 queries/s, 1M searches corresponds to about 16.7 minutes between rebuilds. This is a scenario,",
              "not an observed update rate. Actual incremental updates may be cheaper and should be benchmarked for a real workload.",
              "", "## Precision screen", "",
              "Both base and query components are uniformly quantized with one global range fitted to the database only. Search remains exact",
              "in that quantized space; recall is scored against the original unquantized published neighbors. All bit depths are retained,",
              "with no selection on held-out results. The original descriptors are integer-valued, so this is not a general floating-point embedding result.", "",
              "| Component bits | Validation recall@10 (%) | Test recall@10 (%) | Test clipped components (%) | Packed base bytes, no metadata |",
              "| --- | --- | --- | --- | --- |"]
    for bits in protocol["quantization_bits"]:
        validation = next(row for row in study["precision_screen"] if row["bits"] == bits and row["split"] == "validation")
        test = next(row for row in study["precision_screen"] if row["bits"] == bits and row["split"] == "test")
        lines.append(f"| {bits} | {100 * validation['accuracy']['mean']:.2f} | {100 * test['accuracy']['mean']:.2f} | "
                     f"{100 * test['query_clipped_component_fraction']:.5f} | {test['packed_base_bytes_excluding_metadata']:,} |")
    lines += ["", "## Decision and physical target", ""]
    test_rows = [row for row in study["search_results"] if row["method"] == "hnsw" and row["split"] == "test"]
    if test_rows and all(row["screen_pass"] for row in test_rows):
        lines.append("The frozen HNSW setting meets the provisional mean-recall and p95-latency screen on all three held-out index seeds.")
        lines.append("This small proxy does not establish a functional need for a new physical lookup device. It sets a digital target, not a research no-go theorem.")
    else:
        lines.append("The approximate index did not meet every provisional held-out criterion. Do not retune on test data or interpret this as evidence for a physical device.")
    lines += [
        "",
        "Any physical proposal must compare the same metric, recall, input domain and top-10 output with the fastest applicable digital baseline.",
        "Count persistent key capacity, programming, encoder, source, all internal readout, selection, updates, calibration and idle costs.",
        "Do not compare a propagation time or one resonator to a full indexed CPU query. No watts or joules were measured here.",
        "A larger or genuinely orbital workload must be supplied before scale extrapolation or material selection. The present database may fit",
        "comfortably in a conventional cache hierarchy, and 50 test queries are insufficient for rare-error or deployment claims.",
        "", "## Reproduce", "",
        "```bash",
        "python -m pip install hnswlib==0.8.0 'threadpoolctl>=3.1'",
        "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m pytest tests/test_vector_lookup_baseline.py -q -p no:cacheprovider",
        "PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m analysis.vector_lookup_baseline --output data/results/vector_lookup/sift_small_rerun",
        "```", "",
        "The dataset stays in git-ignored data/raw/vector_lookup/. The result bundle includes model_snapshot.py, protocol.json, source hashes,",
        "per-query neighbor IDs, recall values and timing samples. Run the snapshot directly to use the frozen implementation.",
        "Accuracy is reproducible for the recorded library/seed/thread settings; wall-clock timing is expected to vary across runs and hosts.",
        f"Model SHA-256: `{study['model_sha256']}`.", "",
        "Unmeasured: " + "; ".join(protocol["unmeasured"]) + ".", "",
    ]
    return "\n".join(lines)


def plot_workload(study: dict, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(8, 4.8), constrained_layout=True)
    for seed, color in zip(study["protocol"]["index_seeds"], ("#167d9a", "#ba3854", "#397b44")):
        rows = [row for row in study["search_results"] if row["method"] == "hnsw" and row["split"] == "validation" and row["index_seed"] == seed]
        axis.plot([row["timing"]["single_query_us"]["median"] for row in rows],
                  [100 * row["accuracy"]["mean"] for row in rows], "o-", color=color, label=f"HNSW seed {seed}")
        for row in rows:
            axis.annotate(f"ef={row['ef']}", (row["timing"]["single_query_us"]["median"], 100 * row["accuracy"]["mean"]),
                          xytext=(3, 4), textcoords="offset points", fontsize=7, color=color)
    for row in study["search_results"]:
        if row["method"] != "hnsw" and row["split"] == "validation":
            axis.scatter(row["timing"]["single_query_us"]["median"], 100 * row["accuracy"]["mean"], marker="s", label=row["method"])
    axis.axhline(95, linestyle=":", color="#333333", label="provisional 95% recall")
    axis.set_xscale("log")
    axis.set_xlabel("Warm single-query median latency (us), one thread")
    axis.set_ylabel("Validation ID-set recall@10 (%)")
    axis.set_ylim(0, 103)
    axis.grid(alpha=0.2)
    axis.legend(fontsize=8)
    axis.set_title("SIFT-small digital workload screen: not chip-energy measurements")
    figure.savefig(output / "recall_latency.png", dpi=160)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=Path("data/raw/vector_lookup/siftsmall.tar.gz"))
    parser.add_argument("--output", type=Path, default=Path("data/results/vector_lookup/sift_small_20261123"))
    arguments = parser.parse_args()
    output = arguments.output
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Preserving {output}; choose a new output directory")
    protocol = workload_protocol()
    source = acquire_sift_small(arguments.archive)
    data = load_sift_small(arguments.archive)
    output.mkdir(parents=True, exist_ok=True)
    (output / "model_snapshot.py").write_bytes(Path(__file__).read_bytes())
    (output / "protocol.json").write_text(json.dumps(protocol, indent=2) + "\n", encoding="utf-8")
    study = run_workload(data, source, protocol)
    (output / "summary.json").write_text(json.dumps(study, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    plot_workload(study, output)
    (output / "report.md").write_text(render_workload_report(study), encoding="utf-8")
    print(f"Saved {len(study['search_results'])} search evaluations and {len(study['precision_screen'])} precision cases to {output}")


if __name__ == "__main__":
    main()