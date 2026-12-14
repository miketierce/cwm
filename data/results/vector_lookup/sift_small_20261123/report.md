# Workload-first image-descriptor lookup

**PUBLIC PROXY BENCHMARK. Not orbital validation, physical nonvolatile memory, chip energy or a wave-computing advantage.**

## Workload and source

Read-mostly top-10 Euclidean search over 10,000 SIFT descriptors of 128 dimensions. Inputs are digital-native.
This is a proxy for visual archive retrieval, not satellite imagery or evidence that an orbital data center needs this workload.
The dataset has only 100 independent queries, split deterministically into 50 validation and 50 held-out test queries.
Neither repeated timing nor three index seeds increases the number of independent test queries.

Dataset: ftp://ftp.irisa.fr/local/texmex/corpus/siftsmall.tar.gz
Publisher and CC0 statement: http://corpus-texmex.irisa.fr/ . Attribution: the TexMex ANN datasets; related work is
H. Jegou, M. Douze and C. Schmid, Product Quantization for Nearest Neighbor Search, IEEE TPAMI (2011).
Archive SHA-256: `b8f1e59b20319ac44279d5251706909dd3a5b8ca5ce2a11ddb1e73902252770e`; bytes: 5305734.
The published download is anonymous FTP. The hash identifies the bytes used; it is not an authenticated publisher signature.
Only specified numeric archive members are read; archive paths are never extracted or executed.
Independent exact distances match the published top 10: True.
Queries with a tie at the top-10 boundary: [].
Database coordinate range: 0 to 180; integer-valued: True.
No per-vector normalization changes the metric. The precision screen is digital quantization, not demonstrated physical write precision.

## Protocol

The workload specification was written before index benchmarking. Basic dataset shape/range and published ground truth were
checked during qualification. protocol.json records the fixed split and settings before timing; its timestamp is local, not third-party preregistration.
HNSW uses M=16, ef_construction=100, three fixed seeds, and one thread for both building and searching.
Choose among ef=10,20,40,80,160 using validation only: lowest mean single-query latency with ID-set recall>=0.95 on every seed.
Then test that single ef on held-out queries. Primary recall is the average fraction of the ten true IDs returned, not the
publisher's different 1-neighbor-hit-at-R convention. The latter and tie-aware distance recall are recorded as secondary metrics.
Query-level bootstrap intervals describe this tiny sample only; they do not certify deployment recall or hardware reliability.

Selected ef: 20.
Environment: Python 3.9.6, NumPy 2.0.2, hnswlib 0.8.0, macOS-14.1.1-arm64-arm-64bit (arm64).
BLAS/OpenMP pools were limited to one thread. Timings are on this host with possible scheduler/thermal variability, not a device specification.
A cached NumPy exact index and hnswlib's compiled brute-force index are included. The latter guards against interpreting Python overhead as a physics advantage.

## Validation

Ranges span the three index seeds, all using the same 50 validation queries.

| HNSW ef | ID-set recall@10 (%) | Single-query median (us) | Single-query p95 (us) |
| --- | --- | --- | --- |
| 10 | 91.80-93.60 | 17.75-19.79 | 22.42-30.63 |
| 20 | 98.00-98.20 | 26.17-28.77 | 33.62-39.19 |
| 40 | 99.60-99.60 | 41.85-48.44 | 54.21-63.41 |
| 80 | 100.00-100.00 | 72.35-79.04 | 95.20-107.64 |
| 160 | 100.00-100.00 | 120.58-134.67 | 148.79-209.66 |

## Held-out test

Warm queries are timed individually and in a separate batch. Accuracy uses each query once per index; timing repetitions are not extra accuracy trials.
The preliminary screen is mean recall>=95% and warm single-query p95<=1ms, not an established spacecraft requirement.

| Method | Seed | Recall@10 (%) | Query bootstrap 95% (%) | Nearest hit@10 (%) | Single median / p95 (us) | Batch us/query |
| --- | --- | --- | --- | --- | --- | --- |
| numpy_cached_exact | - | 100.00 | 100.00-100.00 | 100.00 | 142.25 / 187.03 | 86.50 |
| hnswlib_compiled_exact | - | 100.00 | 100.00-100.00 | 100.00 | 670.10 / 1147.33 | 796.54 |
| hnsw | 20261123 | 97.20 | 95.60-98.60 | 100.00 | 26.56 / 35.11 | 26.01 |
| hnsw | 20261124 | 97.20 | 95.40-98.80 | 96.00 | 26.62 / 38.06 | 24.97 |
| hnsw | 20261125 | 97.20 | 95.40-98.80 | 98.00 | 26.90 / 39.66 | 24.88 |

![Recall and latency](recall_latency.png)

## Storage and construction

Raw float32 database payload: 5,120,000 bytes. This does not include an index or process memory.
Serialized HNSW size includes its stored vectors and graph, but is not peak resident memory. Index construction is timed separately.
The benchmark uses a warm in-memory index. Cold loading, process startup, persistent-storage energy and online updates were not measured.

| Seed | Build time (s) | Serialized bytes | Build time amortized over 1M searches (us/search) |
| --- | --- | --- | --- |
| 20261123 | 1.3301 | 6,604,568 | 1.3301 |
| 20261124 | 0.9956 | 6,604,840 | 0.9956 |
| 20261125 | 0.9743 | 6,606,132 | 0.9743 |

At the illustrative 1,000 queries/s, 1M searches corresponds to about 16.7 minutes between rebuilds. This is a scenario,
not an observed update rate. Actual incremental updates may be cheaper and should be benchmarked for a real workload.

## Precision screen

Both base and query components are uniformly quantized with one global range fitted to the database only. Search remains exact
in that quantized space; recall is scored against the original unquantized published neighbors. All bit depths are retained,
with no selection on held-out results. The original descriptors are integer-valued, so this is not a general floating-point embedding result.

| Component bits | Validation recall@10 (%) | Test recall@10 (%) | Test clipped components (%) | Packed base bytes, no metadata |
| --- | --- | --- | --- | --- |
| 2 | 56.20 | 52.20 | 0.00000 | 320,000 |
| 4 | 89.40 | 90.00 | 0.00000 | 640,000 |
| 6 | 96.40 | 95.60 | 0.00000 | 960,000 |
| 8 | 99.00 | 97.80 | 0.00000 | 1,280,000 |

## Decision and physical target

The frozen HNSW setting meets the provisional mean-recall and p95-latency screen on all three held-out index seeds.
This small proxy does not establish a functional need for a new physical lookup device. It sets a digital target, not a research no-go theorem.

Any physical proposal must compare the same metric, recall, input domain and top-10 output with the fastest applicable digital baseline.
Count persistent key capacity, programming, encoder, source, all internal readout, selection, updates, calibration and idle costs.
Do not compare a propagation time or one resonator to a full indexed CPU query. No watts or joules were measured here.
A larger or genuinely orbital workload must be supplied before scale extrapolation or material selection. The present database may fit
comfortably in a conventional cache hierarchy, and 50 test queries are insufficient for rare-error or deployment claims.

## Reproduce

```bash
python -m pip install hnswlib==0.8.0 'threadpoolctl>=3.1'
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m pytest tests/test_vector_lookup_baseline.py -q -p no:cacheprovider
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python -m analysis.vector_lookup_baseline --output data/results/vector_lookup/sift_small_rerun
```

The dataset stays in git-ignored data/raw/vector_lookup/. The result bundle includes model_snapshot.py, protocol.json, source hashes,
per-query neighbor IDs, recall values and timing samples. Run the snapshot directly to use the frozen implementation.
Accuracy is reproducible for the recorded library/seed/thread settings; wall-clock timing is expected to vary across runs and hosts.
Model SHA-256: `948d691371b0f2c7f462984ad4025104be2cecd148d02f6189d922926ccc843a`.

Unmeasured: CPU and spacecraft energy; production query distribution; orbital demand and radiation environment; large-database scaling; persistent physical programming and retention; physical readout/selection; process cold start and load from persistent storage; online updates and deletions.
