from itertools import combinations

import numpy as np
import pytest

from analysis.cassette_invalidation import CENTER, CONTEXT, SPAN, infer, reusable
from analysis.cassette_invalidation_anchor import Anchors, compare, resolve, reverse
from analysis.cassette_invalidation_cost import floors, price
from analysis.cassette_invalidation_history import keys, reference, refresh
from analysis.cassette_invalidation_host import READERS, timed
from analysis.cassette_invalidation_reader import (
    FRAMES, channel_group, common_guard, compile_plans, digital, independent_probes, local_shifts, perturb,
    plan, schedule, stimulus,
)
from analysis.cassette_invalidation_splice import damage, edges, fragments, lines, owners, splices, verify_runs
from analysis.cassette_invalidation_wave import (
    FULL, POSITIONS, WIDTHS, count_bits, incompatible, incidence, layout, nearest, straps,
)


def test_nearest_changed_flanks_match_every_complete_window():
    template = bytes(range(SPAN))
    original = bytearray(template)
    original[CENTER] = 64
    flanks = [index for index in range(SPAN) if index != CENTER]
    for count in (0, 1, 2):
        for positions in combinations(flanks, count):
            current = original.copy()
            for position in positions:
                current[position] += 1
            direct = [age for age in range(CONTEXT)
                      if current[age:age + CONTEXT] == original[age:age + CONTEXT]]
            assert list(reusable(template, current, 64)) == direct
            if count == 1:
                assert len(direct) == abs(positions[0] - CENTER)


def test_missing_row_and_two_sided_overlap_never_reuse_by_accident():
    template = bytes(SPAN)
    assert not reusable(template, template, None)
    assert not reusable(template, template, 1)
    current = bytearray(template)
    current[CENTER - 1] = current[CENTER + 1] = 2
    assert not reusable(template, current, 0)
    with pytest.raises(ValueError, match='aligned'):
        reusable(template, template[:-1], 0)


def test_unmodified_windows_do_not_invoke_predictor_and_tail_batch_is_real():
    windows = np.arange(5 * CONTEXT, dtype=np.uint8).reshape(5, CONTEXT)
    calls = []

    def predict(inputs):
        calls.append(len(inputs))
        return inputs[:, -1]

    assert not infer(windows[:0], predict).size
    np.testing.assert_array_equal(infer(windows, predict, 2), windows[:, -1])
    assert calls == [2, 2, 1]


@pytest.mark.parametrize('removed,inserted', [(0, 1), (1, 0), (1, 1), (4, 9), (9, 3)])
def test_single_splices_shift_owners_and_clip_damage_to_complete_windows(removed, inserted):
    old = bytes(range(100))
    for at in range(len(old) - removed + 1):
        new = old[:at] + b'\xff' * inserted + old[at + removed:]
        runs = verify_runs(old, new, edges(old, new))
        changes = list(splices(old, new, runs))
        assert changes == [(at, at + removed, at, at + inserted)]
        mapping = owners(old, new, runs)
        expected = [old.find(new[start:start + CONTEXT]) for start in range(len(mapping))]
        np.testing.assert_array_equal(mapping, expected)
        np.testing.assert_array_equal(damage(len(new), changes), mapping < 0)
        if at == 50:
            assert (mapping < 0).sum() == CONTEXT - 1 + inserted


def test_multiple_joins_merge_only_contiguous_runs_and_never_invent_alignment():
    old = bytes(range(1, 50)) + b'\x00' + bytes(range(20, 40)) + b'\x00' + bytes(range(21, 63))
    assert len(lines(old)[0]) == 3
    assert verify_runs(old, old, [(0, 0, 30), (30, 30, 40)]) == [(0, 0, 70)]
    new = old[:44] + b'\x40' + old[45:73] + b'\x3f' + old[74:]
    runs = verify_runs(old, new, fragments(old, new))
    changes = list(splices(old, new, runs))
    mapping = owners(old, new, runs)
    assert len(changes) == 2 and (mapping < 0).sum() == 61
    np.testing.assert_array_equal(damage(len(new), changes), mapping < 0)
    with pytest.raises(ValueError, match='alignment'):
        verify_runs(old, new, [(0, 0, len(old))])
    assert not len(owners(old, b'', []))
    assert damage(31, [(0, 0, 0, 31)]).size == 0


def test_snapshot_refresh_uses_only_changed_inputs_and_keeps_moved_keys_exact():
    old = bytes(range(1, 60)) + b'\x00' + bytes(range(4, 64))
    new = old[60:] + b'\x00' + old[:60]
    calls = []

    def predict(inputs):
        calls.extend(map(bytes, inputs.astype(np.uint8)))
        return inputs.sum(axis=1) % 65

    history = {}
    prior, _ = reference(keys(old), history, predict)
    truth, misses = reference(keys(new), history, predict)
    calls.clear()
    stats, _ = refresh(old, new, prior, truth, misses, predict)
    assert stats['errors'] == 0 and len(calls) == stats['splice']
    assert stats['previous_shared'] == len(set(keys(new)) - set(keys(old))) == misses
    assert stats['previous'] <= stats['splice'] and stats['shifted']
    restored, misses = reference(keys(old), history, predict)
    assert not misses
    np.testing.assert_array_equal(restored, prior)


def test_repeated_new_inputs_do_not_require_repeated_work():
    before = bytes([1]) * 100
    current = bytes([2]) * 101
    predict = lambda inputs: inputs[:, -1]
    history = {}
    prior, _ = reference(keys(before), history, predict)
    truth, misses = reference(keys(current), history, predict)
    result, _ = refresh(before, current, prior, truth, misses, predict)
    assert result['full'] == result['splice'] == result['stale'] + 1 == 70
    assert result['previous_distinct'] == result['splice_shared'] == result['history'] == 1


def test_anchor_covers_every_alignment_but_never_authorizes_a_partial_match():
    old = bytes(range(101)) + bytes([0]) * 35
    for step in range(1, 33):
        tree = Anchors(old, step)
        assert len(tree.offsets) == 4 * len(range(0, len(old) - 32 + step, step))
        for word in keys(old):
            start = tree.find(word)
            assert start >= 0 and old[start:start + CONTEXT] == word
        assert tree.find(old[:31] + b'\xff') == -1
        assert tree.find(b'\xff' + old[-31:]) == -1
    assert Anchors(b'\x01', 32).find(bytes(32)) == -1


def test_repeated_anchors_are_all_checked_and_pending_copies_are_shared():
    old = b'\x01' * 256
    tree = Anchors(old, 16)
    assert tree.find(b'\x01' * 31 + b'\x02') == -1
    assert tree.comparisons > 100
    new = bytes(100)
    mapping = np.full(69, -1, int)
    mapping[-1] = 10
    assert resolve(new, mapping, lambda word: pytest.fail('already known')) == (0, [])
    assert (mapping == 10).all()
    result = list(compare(old, new, (0, 1, 16, 32)))
    assert all(row['queries'] == row['paid'] == 1 for row in result)


def test_notifications_count_both_ends_and_saturate_across_the_center():
    table = incidence()
    assert table[0] == 1 and table[62] == 1 << 31 and table[CENTER] == 0
    assert nearest(np.array([[30, 32]]))[0] == FULL
    np.testing.assert_array_equal(count_bits([0, 1, 1 << 31, FULL]), [0, 1, 1, 32])
    with pytest.raises(ValueError, match='duplicate'):
        nearest(np.array([[3, 3]]))
    with pytest.raises(ValueError, match='flank'):
        nearest(np.array([[CENTER]]))
    template = bytes(SPAN)
    for ids in combinations(POSITIONS, 2):
        current = bytearray(template)
        for site in ids:
            current[site] = 1
        clean = sum(1 << age for age in reusable(template, current, 0))
        assert clean ^ FULL == int(table[list(ids)[0]] | table[list(ids)[1]])


def test_or_straps_cover_all_causes_and_width_one_meets_the_witness_bound():
    truth = incidence()
    np.testing.assert_array_equal(straps(0), truth)
    np.testing.assert_array_equal(straps(1), truth)
    assert len(list(incompatible())) == len(layout(1)) == 32
    for width in WIDTHS:
        assert not (truth & ~straps(width)).any()
    assert (straps(32)[POSITIONS] == FULL).all()


def test_waveform_decoder_never_receives_the_positions_and_all_masks_have_witnesses():
    ids, sizes, truth = schedule()
    assert len(np.unique(truth[FRAMES:])) == 528
    for size in range(1, 5):
        selection = ids[:FRAMES][sizes[:FRAMES] == size, :size]
        _, counts = np.unique(selection, return_counts=True)
        assert (counts == size * 16).all()
    for stressed in (False, True):
        np.testing.assert_array_equal(digital(stimulus(ids, sizes, stressed), stressed), truth)


def test_unusable_one_sided_gate_means_always_dirty_not_always_clean():
    def unusable(ids):
        return dict(certified=False, gate=.01, present=-.005, gain=1.)

    settings, readers = plan('capped', 2, True, unusable)
    assert not readers and settings['constant'] == FULL and not settings['exact']
    with pytest.raises(ValueError, match='unsafe detector'):
        plan('capped', 0, False, unusable)


def test_installed_channels_preserve_all_required_edges_and_no_false_cleans():
    plans, channels = compile_plans()
    for settings in plans:
        items = channel_group(settings, channels)
        assert len(items) == settings['meters']
        assert len({row['ids'] for row in items}) == len(items)
        for row in items:
            assert row['threshold'] < row['present']
            if settings['exact']:
                assert row['threshold'] > row['absent']
    for row in perturb(plans, channels):
        if row['condition'] == 'nominal':
            assert not row['unsafe']


def test_mask_prices_bill_taps_refuse_stale_outputs_and_pay_extra_windows():
    trace = dict(cases=FRAMES, dirty=FRAMES * 10, extra=0, missing=0)
    reader = dict(design='glass', policy='windows', width=1, meters=32, taps=992, constant=0, exact=True)
    costs = price(reader, trace)
    assert costs['sensor_nj'] == 33 and costs['storage'] == 198
    assert costs['local_nj'] == pytest.approx((992 + 32 + 85 * 32) / 1000)
    assert costs['mask_nj'] - price(reader, trace, drive=0.)['mask_nj'] == pytest.approx(4.)
    assert [bound['meters'] for bound in floors()] == [10, 32]
    strict = dict(reader, exact=False, policy='safe')
    conservative = price(strict, dict(trace, extra=FRAMES))
    assert conservative['with_model_nj'] - costs['with_model_nj'] == pytest.approx(1000.)
    with pytest.raises(ValueError, match='incorrect'):
        price(reader, dict(trace, extra=1))
    with pytest.raises(ValueError, match='incorrect'):
        price(strict, dict(trace, missing=1))


def test_common_guard_is_strict_at_grid_ties_or_forces_dirty():
    channel = dict(design='glass', policy='windows', ids='4 6', output=3, threshold=.125)
    bounds = [dict(present=.25, absent=.1), dict(present=.125, absent=.1249)]
    result = common_guard(channel, bounds)
    assert not result['old_positive'] and not result['exact'] and not result['force']
    assert result['threshold'] == .125 - 1 / 2048
    bounds.append(dict(present=0., absent=.14))
    assert common_guard(channel, bounds)['force']


def test_inverse_lookup_requires_propagation_for_an_inserted_duplicate():
    old = bytes(range(80))
    current = old + old[:32]
    runs = verify_runs(old, current, edges(old, current))
    changes = list(splices(old, current, runs))
    initial = owners(old, current, runs)
    for mode in ('inverse', 'scan', 'lost_only'):
        mapping = initial.copy()
        counts, pending = reverse(old, current, mapping, changes, mode)
        assert counts['paid'] == len(pending) == (32 if mode == 'lost_only' else 31)
        assert (mapping[-1] == 0) == (mode != 'lost_only')
        if mode == 'inverse':
            assert counts['probes'] == 0 and counts['clean_hits'] == 1


def test_reverse_lookup_finds_seam_keys_without_any_persistent_dictionary():
    old = bytes(range(120))
    current = old[:60] + b'\x05' + old[60:] + old[45:77]
    runs = verify_runs(old, current, [(0, 0, 60), (60, 61, 60)])
    changes = list(splices(old, current, runs))
    mapping = owners(old, current, runs)
    counts, pending = reverse(old, current, mapping, changes, 'inverse')
    assert counts['eligible'] == 31 and counts['old_hits'] == 1
    assert mapping[-1] == 45
    assert len(pending) == len(set(keys(current)) - set(keys(old)))


def test_local_shifts_are_distinct_and_new_voltages_keep_the_same_legal_supports():
    cases = list(local_shifts())
    assert len({(tuple(offsets), mass) for _, offsets, mass in cases}) == len(cases) == 22
    assert all(len(offsets) == 62 and np.abs(offsets).max() <= 1. for _, offsets, _ in cases)
    _, waves, words = independent_probes()
    np.testing.assert_array_equal(digital(waves, True), words)


@pytest.mark.parametrize('reader', READERS)
def test_host_pays_only_missing_groups_including_reverts_and_zero_id(reader):
    calls = []

    def predict(windows):
        calls.append(len(windows))
        return windows[:, -1]

    first, second = bytes(90), bytes([2]) * 95
    prior = np.zeros(len(keys(first)), np.uint8)
    cache = {}
    answers, record = timed(first, second, prior, reader, cache, predict)
    assert record['paid'] == 1 and calls == [1] and (answers == 2).all()
    again, record = timed(second, second, answers, reader, cache, predict)
    assert record['paid'] == 0 and calls == [1]
    returned, record = timed(second, first, again, reader, cache, predict)
    np.testing.assert_array_equal(returned, prior)
    assert record['paid'] == int(reader != 'history')