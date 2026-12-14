"""Ground-truth and provenance checks for the vector workload screen."""

import struct
import io
import tarfile

import numpy as np
import pytest
from scipy.spatial.distance import cdist

from analysis.vector_lookup_baseline import (
    FlatL2Index, build_hnsw, decode_vecs, evaluate_neighbors, exact_search, load_sift_small,
    quantize_vectors, recall_at_k, squared_distances, time_search, workload_protocol,
)


def test_fvecs_and_ivecs_decode_dimensions_and_values():
    floats = struct.pack("<iffiff", 2, 1.5, -2.0, 2, 3.0, 4.5)
    integers = struct.pack("<iiiiii", 2, 1, 5, 2, 3, 9)
    np.testing.assert_array_equal(decode_vecs(floats), [[1.5, -2], [3, 4.5]])
    np.testing.assert_array_equal(decode_vecs(integers, "ivecs"), [[1, 5], [3, 9]])


@pytest.mark.parametrize("content", [b"", b"abc", struct.pack("<i", 0), struct.pack("<iff", 3, 1, 2),
                                      struct.pack("<iffiff", 2, 1, 2, 1, 3, 4), struct.pack("<if", 1, float("nan"))])
def test_malformed_vecs_are_rejected(content):
    with pytest.raises(ValueError):
        decode_vecs(content)


def test_exact_search_agrees_with_independent_scipy_distances():
    random = np.random.default_rng(13)
    base = random.integers(0, 256, size=(200, 16)).astype(np.float32)
    queries = random.integers(0, 256, size=(7, 16)).astype(np.float32)
    distances = cdist(queries, base, metric="sqeuclidean")
    expected = np.argsort(distances, axis=1)[:, :10]
    actual, selected = exact_search(base, queries)
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_allclose(selected, np.take_along_axis(distances, expected, axis=1))


def test_euclidean_search_does_not_silently_normalize_vectors():
    base = np.array([[1, 0], [10, 1]], dtype=np.float32)
    indices, distances = exact_search(base, np.array([[8, 1]]), top_k=1)
    assert indices[0, 0] == 1
    assert distances[0, 0] == 4


def test_recall_is_set_based_and_preserves_query_units():
    result = recall_at_k(np.array([[1, 2], [3, 4]]), np.array([[2, 1], [3, 5]]))
    assert result == {"mean": 0.75, "per_query": [1.0, 0.5], "query_count": 2}


def test_recall_rejects_duplicate_and_invalid_neighbor_ids():
    expected = np.array([[1, 2]])
    for actual in (np.array([[1, 1]]), np.array([[-1, 2]]), np.array([[1.0, 2.0]])):
        with pytest.raises(ValueError):
            recall_at_k(expected, actual)


def test_quantizer_uses_frozen_range_and_reports_clipping():
    values, clipped = quantize_vectors(np.array([[-1, 0, 3, 4]]), 2, 0, 3)
    np.testing.assert_array_equal(values, [[0, 0, 3, 3]])
    assert clipped == 0.5
    exact, clipped = quantize_vectors(np.arange(256).reshape(16, 16), 8, 0, 255)
    np.testing.assert_array_equal(exact, np.arange(256).reshape(16, 16))
    assert clipped == 0


@pytest.mark.parametrize("bad", [np.array([[np.nan]]), np.array([[1j]]), np.array([])])
def test_invalid_vectors_are_rejected(bad):
    with pytest.raises(ValueError):
        squared_distances(bad, np.ones((1, 1)))


def test_archive_reader_rejects_links_instead_of_extracting_them(tmp_path):
    archive_path = tmp_path / "bad.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        member = tarfile.TarInfo("siftsmall/siftsmall_base.fvecs")
        member.type = tarfile.SYMTYPE
        member.linkname = "../../outside"
        archive.addfile(member)
    with pytest.raises(ValueError, match="invalid or missing"):
        load_sift_small(archive_path)


def test_archive_reader_checks_declared_dataset_shapes(tmp_path):
    archive_path = tmp_path / "wrong_shape.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        for name, content in [("base.fvecs", struct.pack("<if", 1, 1)),
                              ("query.fvecs", struct.pack("<if", 1, 1)),
                              ("groundtruth.ivecs", struct.pack("<ii", 1, 0))]:
            member = tarfile.TarInfo(f"siftsmall/siftsmall_{name}")
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content))
    with pytest.raises(ValueError, match="unexpected base shape"):
        load_sift_small(archive_path)


def test_cached_exact_index_preserves_database_and_matches_reference():
    random = np.random.default_rng(19)
    base = random.integers(0, 100, size=(60, 8)).astype(np.float32)
    queries = random.integers(0, 100, size=(5, 8)).astype(np.float32)
    expected, _ = exact_search(base, queries, 4)
    index = FlatL2Index(base)
    base[:] = 0
    actual, _ = index.search(queries, 4)
    np.testing.assert_array_equal(actual, expected)


def test_protocol_has_disjoint_query_splits_and_fixed_candidates():
    protocol = workload_protocol()
    validation = set(protocol["validation_query_ids"])
    test = set(protocol["test_query_ids"])
    assert len(validation) == len(test) == 50
    assert validation.isdisjoint(test)
    assert validation | test == set(range(100))
    assert protocol["search_ef"] == [10, 20, 40, 80, 160]


def test_tied_ids_are_distinguished_from_wrong_distances():
    base = np.array([[1, 0], [-1, 0], [2, 0]], dtype=np.float32)
    result = evaluate_neighbors(base, np.array([[0, 0]]), np.array([[0]]), np.array([[1]]))
    assert result["mean"] == 0
    assert result["distance_tie_aware_recall"] == 1


def test_hnsw_library_returns_real_neighbors_and_records_size():
    base = np.random.default_rng(11).normal(size=(100, 8)).astype(np.float32)
    index, build = build_hnsw(base, workload_protocol(), 47)
    index.set_ef(100)
    actual, _ = index.knn_query(base[:5], k=1, num_threads=1)
    np.testing.assert_array_equal(actual[:, 0], np.arange(5))
    assert build["stored_vectors"] == 100
    assert build["serialized_bytes"] >= base.nbytes


def test_timing_repetitions_are_not_counted_as_new_queries():
    index = FlatL2Index(np.arange(40).reshape(20, 2))
    result = time_search(index.search, np.array([[0, 1], [2, 3]]), 1, repeats=3, seed=1)
    assert result["unique_queries"] == 2
    assert len(result["single_query_us"]["samples"]) == 6
    assert len(result["batch_us_per_query"]["samples"]) == 3


def test_published_neighbor_scoring_rejects_out_of_range_ids():
    base = np.ones((4, 2), dtype=np.float32)
    with pytest.raises(ValueError, match="inside the database"):
        evaluate_neighbors(base, np.zeros((1, 2)), np.array([[0]]), np.array([[4]]))