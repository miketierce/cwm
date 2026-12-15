from itertools import product

import numpy as np
import pytest

from analysis.cassette_expiry import (
    AGES, Edits, Paths, by_age, census, edited, edits_summary, endpoint, evaluate, match, neighbors, span,
)
from analysis.cassette_expiry_alarm import BUDGET, RULES, compile_rule, decode, pack, unpack
from analysis.cassette_expiry_columns import FORMATS, compile_columns, decode_columns, encode_guard, read_guard
from analysis.cassette_expiry_complete import LAYOUTS, complete_image, read_image
from analysis.cassette_expiry_host import READERS, SIZES, serve, timed
from analysis.cassette_expiry_lazy import CAP, CODECS, lru, request, switch_request, upper_bits, zip_request
from analysis.cassette_expiry_service import cached, delta_request, encode_delta, read_delta, reading, schedules, store_delta
from analysis.cassette_expiry_transfer import challenge, gaps, streak, transfer


def test_one_edit_is_aligned_and_counts_each_possible_age_once():
    library = np.array([[0, 1, 2], [2, 1, 0], [1, 2, 0], [1, 2, 0]])
    requests = np.array(list(product(range(3), repeat=3)))
    exact, ages = neighbors(library, requests)
    for index, word in enumerate(requests):
        different = library != word
        changed = different[different.sum(axis=1) == 1].any(axis=0)
        found = (different.sum(axis=1) == 0).any()
        assert exact[index] == found
        assert ages[index] == (0 if found else changed @ [4, 2, 1])
    with pytest.raises(ValueError, match='byte'):
        neighbors(library, requests + 256)


def test_census_resets_local_cache_not_global_and_excludes_exact_hits():
    original = np.arange(32)
    altered = original.copy()
    altered[0] = 44
    other = altered.copy()
    other[-1] = 45
    blocks = np.array([[original, altered, altered], [other, altered, original]])
    result = [row for row in census(original[None], blocks) if row['varied']]
    assert [(row['questions'], row['exact'], row['one'], row['other']) for row in result] == [
        (6, 2, 3, 1), (5, 2, 2, 1), (3, 1, 1, 1)]
    assert result[-1]['age_31'] == 1 and not result[-1]['age_0']


def test_all_33_expiry_codes_and_relapse_after_matching():
    changes = np.vstack((np.zeros(32, bool), np.eye(32, dtype=bool)))
    np.testing.assert_array_equal(endpoint(changes), np.arange(33))
    changes[15, [0, 2, 7]] = True
    assert endpoint(changes)[15] == 15
    with pytest.raises(ValueError, match='flags'):
        endpoint(changes[:, :-1])


def test_exact_sliding_substitution_includes_first_and_last_affected_cursor():
    original = np.arange(64) % 11
    windows = np.lib.stride_tricks.sliding_window_view(original, 32)

    def predict(inputs):
        return inputs[:, -1] + inputs[:, 0]

    paths = Paths(np.array([0]), windows[None, :-1], predict(windows[:-1])[None], original[31:32], np.array([[25, 33]]))
    for rank, symbol in enumerate(paths.after[0]):
        changed = original.copy()
        changed[31] = symbol
        truth = np.lib.stride_tricks.sliding_window_view(changed, 32)
        np.testing.assert_array_equal(edited(paths, 32 * rank + AGES), truth[:-1])
        np.testing.assert_array_equal(truth[32], windows[32])
    edits = evaluate(paths, predict)
    summary = edits_summary(edits)
    assert summary['relapse'] == 2 and summary['changed'] == 4
    assert summary['suffix'] == 0 and summary['unanimous'] == 60
    assert list(by_age(edits))[-1]['after_match'] == 2


def test_streak_never_looks_past_paid_answers_or_stops_before_confirmation():
    changed = np.zeros((1, 3, 32), bool)
    changed[0, 0, [0, 10]] = True
    changed[0, 1, 31] = True
    np.testing.assert_array_equal(gaps(changed)[0], [[9, 31, 0]])
    skip = streak(changed, 4)
    np.testing.assert_array_equal(skip.sum(axis=-1), [[27, 28, 28]])
    changed[skip] = True
    np.testing.assert_array_equal(skip, streak(changed, 4))
    with pytest.raises(ValueError, match='length'):
        streak(changed, 0)


def test_group_expiry_needs_seen_pairs_and_uses_the_latest_disagreement():
    changed = np.zeros((2, 2, 32), bool)
    changed[0, 0, 3] = True
    changed[1, 0, 6] = True
    paths = Paths(np.arange(2), np.zeros((2, 32, 32), int), np.zeros((2, 32), int),
                  np.array([2, 2]), np.array([[1, 3], [1, 3]]))
    train = Edits(paths, changed.astype(int), changed, endpoint(changed))
    target = paths._replace(before=np.array([2, 4]))
    rules = {name: (skip, unseen) for name, skip, unseen in transfer(train, target)}
    assert rules['pair'][1] == 2
    np.testing.assert_array_equal(rules['pair'][0].sum(axis=-1), [[25, 32], [0, 0]])
    np.testing.assert_array_equal(rules['pair_age'][0].sum(axis=-1), [[30, 32], [0, 0]])
    assert all(row['exact'] for row in list(challenge(train, train))[:5])


@pytest.mark.parametrize('chance', [0., .01, .5, 1.])
def test_skip_images_cover_all_differences_and_fit_their_declared_bytes(chance):
    changed = np.random.default_rng(20261219).random((64, 32)) < chance
    for name in RULES:
        data = compile_rule(changed, name)
        assert len(data) == {'public_end': 1, 'public': 4, 'mask': 256}.get(name, BUDGET)
        actual = decode(data, name)
        assert actual.dtype == bool and actual.shape == changed.shape
        assert not (changed & ~actual).any()
        if name == 'mask':
            np.testing.assert_array_equal(actual, changed)
    assert decode(compile_rule(changed, 'alarm'), 'alarm').sum() <= decode(compile_rule(changed, 'pruned'), 'pruned').sum()
    with pytest.raises(ValueError, match='range'):
        pack([0, 32], 5)


def test_paid_wake_handles_a_late_exception_without_rechecking_every_gap():
    changed = np.zeros((64, 32), bool)
    changed[:, 0] = True
    changed[0, 1:9] = True
    changed[:32, 31] = True
    alarm = compile_rule(changed, 'alarm')
    assert unpack(alarm[4:8], 1, 32)[31]
    paid = decode(alarm, 'alarm')
    assert paid[:, 31].all() and not paid[1:, 1:31].any()
    assert paid.sum() == 64 + 8 + 64


@pytest.mark.parametrize('kind', FORMATS)
def test_guard_roundtrip_preserves_next_field_at_every_size(kind):
    rng = np.random.default_rng(20261219)
    for count in range(64):
        members = sorted(rng.choice(64, count, replace=False).tolist())
        length, data = encode_guard(members, kind)
        assert data < (1 << length)
        assert read_guard(data | (137 << length), kind) == (members, 137)


def test_column_compiler_pays_directory_and_can_return_a_different_answer():
    defaults = np.zeros(32, np.uint8)
    labels = np.zeros((64, 32), np.uint8)
    labels[:1, :7] = 1
    labels[:, 7] = 64
    for name in FORMATS:
        image, bits, score = compile_columns(labels, defaults, name)
        assert 64 <= bits <= 384 and len(image) == 48
        result = decode_columns(image, defaults, name)
        assert (result >= 0).sum() == score
        np.testing.assert_array_equal(np.where(result < 0, labels, result), labels)
        if name == 'bitmap':
            assert score == 24 * 64 + 5 * 63
        elif name == 'ranked_copy':
            assert score == 24 * 64 + 7 * 63
        else:
            assert (result[:, 7] == 64).all()


def test_edit_traffic_and_cache_cold_start_partial_hits_and_lru():
    for name, length in (('single', 1), ('eight', 8), ('uniform', 64), ('sweep', 64)):
        schedule = schedules(2)[name]
        assert len(np.unique(schedule)) == length
    labels = np.zeros((64, 32), np.uint8)
    labels[:, -1] = np.arange(64)
    requests = np.array([0, 1, 1, 0, 2, 1])
    np.testing.assert_array_equal(cached(requests, labels, labels[0], 'literal'), [32, 32, 0, 12, 32, 32])
    np.testing.assert_array_equal(cached(requests, labels, labels[0], 'delta'), [32, 32, 0, 0, 32, 0])


def test_service_keeps_fallback_distinct_from_byte_predictions():
    defaults = np.arange(32, dtype=np.uint8)
    changed = np.zeros((64, 32), bool)
    changed[0, 1] = True
    for rule in RULES:
        answers = reading(compile_rule(changed, rule), defaults, rule)
        assert answers[0, 1] == -1 and answers[0, -1] == 31
        assert ((answers == -1) | (answers == defaults)).all()


def test_delta_records_no_difference_rows_and_bypasses_oversize_answers():
    defaults = np.zeros(32, int)
    records = [(rank, []) for rank in range(31)]
    assert read_delta(encode_delta(records)) == records
    assert store_delta(records, 63, defaults + 1, defaults) == records
    changed = defaults.copy()
    changed[[0, 31]] = [1, 64]
    retained = store_delta(records, 63, changed, defaults)
    assert retained[1:] == records[:28]
    image = encode_delta(retained)
    actual, _, cost = delta_request(image, 63, defaults, lambda start: pytest.fail('unexpected evaluation'))
    np.testing.assert_array_equal(actual, changed)
    assert cost == 0
    with pytest.raises(ValueError, match='overflow'):
        encode_delta(retained + [(50, [])])


@pytest.mark.parametrize('layout', LAYOUTS)
def test_complete_reader_handles_empty_rows_odd_patches_and_64_distinct_outputs(layout):
    defaults = np.zeros(32, np.uint8)
    labels = np.zeros((64, 32), np.uint8)
    quiet = complete_image(labels, defaults, layout)
    np.testing.assert_array_equal(read_image(quiet, defaults, layout, 63), defaults)
    labels[:, 0] = np.arange(1, 65)
    labels[10:40, 1] = 30
    labels[1, :] = 64
    labels[63, 31] = 5
    data = complete_image(labels, defaults, layout)
    for rank in range(64):
        np.testing.assert_array_equal(read_image(data, defaults, layout, rank), labels[rank])
    with pytest.raises(ValueError, match='replacement'):
        read_image(data, defaults, layout, 64)


def test_lazy_cache_unknown_means_miss_and_all_insertion_orders_have_bounded_size():
    defaults = np.zeros(32, np.uint8)
    labels = np.tile(defaults, (64, 1))
    labels[:22, 2] = 31
    labels[0:44:2, 31] = 64
    labels[1:44:2, 31] = 1
    labels[20:48, 5] = 7
    assert upper_bits(labels, defaults) < CAP * 8
    for order in (np.arange(64), np.arange(63, -1, -1), np.random.default_rng(42).permutation(64)):
        state = bytes(CAP)
        for rank in order:
            result, state, action = request(state, rank, defaults, lambda: labels[rank])
            assert action == 'insert' and len(state) == CAP
            np.testing.assert_array_equal(result, labels[rank])
        for rank in order:
            actual, _, action = request(state, rank, defaults, lambda: pytest.fail('paid twice'))
            assert action == 'hit'
            np.testing.assert_array_equal(actual, labels[rank])


def test_lazy_cache_bypasses_oversize_without_losing_prior_state():
    defaults = np.zeros(32, np.uint8)
    state = bytes(CAP)
    for rank in range(64):
        result, updated, action = request(state, rank, defaults, lambda: defaults + rank + 1)
        if action == 'bypass':
            assert updated == state
            assert (result == rank + 1).all()
            break
        state = updated
    else:
        pytest.fail('unbounded retention')
    np.testing.assert_array_equal(lru([0, 1, 0, 2, 1, 0], [2, 1, 4], 3), [32, 32, 0, 32, 0, 0])


@pytest.mark.parametrize('codec', CODECS)
def test_codec_keeps_seen_but_unchanged_separate_and_bypasses_incompressible_rows(codec):
    defaults = np.arange(32, dtype=np.uint8)
    labels = np.random.default_rng(42).integers(0, 65, size=(64, 32), dtype=np.uint8)
    labels[63] = defaults
    state = bytes(CAP)
    for rank in range(63, -1, -1):
        actual, updated, action = zip_request(state, rank, defaults, lambda: labels[rank], codec)
        np.testing.assert_array_equal(actual, labels[rank])
        if action == 'bypass':
            assert updated == state
            break
        state = updated
    else:
        pytest.fail('did not enforce slot limit')
    for seen in range(rank + 1, 64):
        actual, _, action = zip_request(state, seen, defaults, lambda: pytest.fail('unexpected miss'), codec)
        np.testing.assert_array_equal(actual, labels[seen])
        assert action == 'hit'


def test_registered_span_accepts_only_the_center_and_uses_rank_space():
    window = np.lib.stride_tricks.sliding_window_view(np.arange(63), 32)
    original = span(window)
    assert match(original, original) == -1
    for position in range(63):
        changed = bytearray(original)
        changed[position] = 64
        assert match(original, bytes(changed)) == (63 if position == 31 else None)
    assert match(original, original[:31] + bytes([12]) + original[32:]) == 12
    with pytest.raises(ValueError, match='center'):
        match(original, original[:31] + bytes([99]) + original[32:])


def test_switch_preserves_the_row_that_caused_overflow_without_recomputing(monkeypatch):
    defaults = np.arange(32, dtype=np.uint8)
    actual, state, action = switch_request(bytes(CAP), 22, defaults, lambda: defaults)
    assert action == 'insert' and not state[0]
    monkeypatch.setattr('analysis.cassette_expiry_lazy.zip_image', lambda *args: bytes(CAP))
    calls = []

    def evaluate():
        calls.append(1)
        return defaults + 1

    actual, state, action = switch_request(state, 4, defaults, evaluate)
    assert state[0] == 1 and action == 'insert' and len(state) == CAP
    for rank, expected in ((22, defaults), (4, defaults + 1)):
        actual, _, action = switch_request(state, rank, defaults, evaluate)
        np.testing.assert_array_equal(actual, expected)
        assert action == 'hit'
    assert calls == [1]


@pytest.mark.parametrize('reader', READERS)
def test_live_reader_checks_template_and_only_uses_current_request(reader):
    template = bytes(range(63))
    inserted = template[:31] + bytes([64]) + template[32:]
    stale = inserted[:-1] + bytes([0])
    defaults = np.arange(31, 63, dtype=np.uint8)
    calls = []

    def predict(windows):
        calls.append(windows.shape)
        return windows[:, -1]

    inputs = [inserted, inserted, stale, inserted, template]
    answers, _, _, actions, _ = timed(template, defaults, inputs, reader, predict)
    np.testing.assert_array_equal(answers, [list(item[31:]) for item in inputs])
    assert calls == [(32, 32)] * (5 if reader == 'fresh' else 2)
    if reader != 'fresh':
        assert actions.tolist() == ['insert', 'hit', 'fresh', 'hit', 'hit']
    _, state, _ = serve(template, inserted, defaults, bytearray(SIZES[reader]), reader, predict)
    assert len(state) == SIZES[reader]