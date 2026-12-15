import numpy as np
import pytest

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from analysis.cassette_native import Frames, receive
from analysis.cassette_native_service import answer_plan, bill
from analysis.cassette_run_gate import LAYOUTS, ROWS, WIDTH, WORDS, address, compress, expand, run_codes
from analysis.cassette_run_service import (
    Selection, check_penalty, compare, comparisons, dispatch, price, receiver_penalty, select,
)
from analysis.cassette_run_study import main, opportunities
from simulations.cassette_delay_compare import solution
from simulations.cassette_lifetimes import SLOW


def test_two_runs_must_cover_the_entire_window_and_only_its_internal_edges():
    ids = np.array([[1] * 35, [3] + [4] * 31 + [3] * 3, [2] * 30 + [4, 2, 3, 3, 3]])
    flags = np.zeros_like(ids, bool)
    flags[:, 1:] = ids[:, 1:] == ids[:, :-1]
    codes = run_codes(flags)
    np.testing.assert_array_equal(codes, [[32, 32, 32, 32], [31, 1, 2, 3], [0, 0, 0, 0]])
    flags[:, 0] = True
    with pytest.raises(ValueError, match='cold'):
        run_codes(flags)


def test_change_history_matches_brute_force_on_sliding_windows():
    rng = np.random.default_rng(20261215)
    flags = rng.random((24, 160)) < .94
    flags[:, 0] = False
    decisions = run_codes(flags)
    for block, stream in enumerate(flags):
        for cursor, code in enumerate(decisions[block]):
            changes = np.flatnonzero(~stream[cursor + 1:cursor + CONTEXT]) + 1
            expected = CONTEXT if not len(changes) else CONTEXT - changes[0] if len(changes) == 1 else 0
            assert code == expected


def test_all_legal_words_round_trip_with_real_boundary_flags():
    assert WORDS == 129025
    keys = np.arange(WORDS)
    words = expand(keys)
    flags = np.zeros_like(words, bool)
    flags[:, 1:] = words[:, 1:] == words[:, :-1]
    codes = run_codes(flags)[:, 0]
    np.testing.assert_array_equal(address(words[:, 0], words[:, -1], codes), keys)
    assert address(0, 0, 0) == -1
    with pytest.raises(ValueError, match='inconsistent'):
        address(0, 0, 1)
    with pytest.raises(ValueError):
        expand([-1])


def test_veto_is_not_an_answer_and_rank_includes_the_high_bit():
    answers = np.zeros(WORDS, np.uint8)
    answers[:SIZE] = np.arange(SIZE)
    rows = answers[SIZE:].reshape(ROWS, WIDTH)
    rows[0, [0, 63]] = [7, 3]
    rows[1, ::2] = 64
    rows[-1, -1] = 8
    image = compress(answers)
    keys = np.arange(WORDS)
    assert image.default[1] == 0
    assert int(image.mask[0]) == 1 + 2 ** 63
    assert image.sizes() == dict(constant=65, invariant=2080, veto=18200, patched=26295, dense=129025)
    np.testing.assert_array_equal(image.read(keys, 'patched'), answers)
    assert (image.read(keys, 'constant') >= 0).sum() == SIZE
    assert (image.read(keys, 'invariant') < 0).sum() == 3 * WIDTH
    small = image._replace(default=None, mask=None, offset=None, replacements=None)
    np.testing.assert_array_equal(small.read([1, SIZE, SIZE + 2 * WIDTH], 'invariant'), [1, -1, 0])
    veto_only = image._replace(offset=None, replacements=None)
    np.testing.assert_array_equal(veto_only.read([SIZE, SIZE + 1], 'veto'), [-1, 0])
    refused = image.read(keys, 'veto') < 0
    np.testing.assert_array_equal(refused[SIZE:], answers[SIZE:] != 0)
    np.testing.assert_array_equal(image.read([-1, 64, SIZE + 63], 'veto'), [-1, 64, -1])
    assert image.read([-1], 'patched')[0] == -1


@pytest.mark.parametrize('layout', ('memo',) + LAYOUTS)
def test_no_paid_target_or_cache_dependency_on_a_rom_hit(layout):
    ids = np.array([[1] * 32 + [2] * 32 + [3, 2] * 20, [2, 3] * 52])
    dense = np.zeros(WORDS, np.uint8)
    dense[address(1, 2, 1)] = 5
    image = compress(dense)
    proposed = select(ids, comparisons(ids), layout, image, dense)
    windows, owners = answer_plan(ids, 'memo')
    first = owners == np.arange(owners.shape[1])
    measured = []

    def predict(contexts):
        measured.append(len(contexts))
        return 5 * ((contexts[:, :-1] == 1).all(axis=1) & (contexts[:, -1] == 2))

    answers, paid = dispatch(ids, proposed, predict)
    expected = np.zeros_like(answers)
    expected[0, 1] = 5
    np.testing.assert_array_equal(answers, expected)
    np.testing.assert_array_equal(paid, first & ~proposed.hit)
    assert sum(measured) == paid.sum() and paid[1, 0] and not paid[1, 2]
    assert paid[0, 0] == (layout == 'memo')
    assert paid[0, 1] == (layout not in ('dense', 'patched'))
    assert proposed.repaired.sum() == (layout == 'patched')
    assert windows.shape[:2] == paid.shape


def test_physical_decision_does_not_reconstruct_missing_equalities_from_the_ids():
    ids = np.ones((1, CONTEXT), int)
    image = compress(np.zeros(WORDS, np.uint8))
    actual = comparisons(ids)
    assert select(ids, actual, 'veto', image).hit.all()
    actual[0, 2:4] = False
    assert not select(ids, actual, 'veto', image).hit.any()


@pytest.mark.parametrize('path', ['counter', 'early_counter'])
def test_memo_only_service_preserves_the_full_r158_bill(path):
    ids = np.tile(np.arange(512) // 48, (3, 1))
    flags = comparisons(ids) if path == 'early_counter' else np.zeros_like(ids, bool)
    proposal = select(ids, flags, 'memo')
    _, paid = dispatch(ids, proposal, lambda states: states[:, -1])
    old, reference = bill(path, 'memo', flags, ~flags, paid)
    new, actual = price(path, 'memo', flags, ~flags, proposal, paid, 0)
    np.testing.assert_allclose(actual, reference, rtol=0, atol=1e-9)
    assert new['per_answer_nj'] == pytest.approx(old['per_on_time_nj'])
    assert new['mean_ms'] == old['mean_ms'] and new['worst_ms'] == old['worst_ms']


def test_repairs_and_refusals_preserve_timing_and_actual_read_charges():
    reuse = np.zeros((1, 35), bool)
    pairs = np.array([[True, True, False, False]])
    replacements = np.array([[False, True, False, False]])
    proposed = Selection(np.array([[0, 1, 0, -1]]), pairs, replacements)
    costs, block = price('counter', 'patched', reuse, ~reuse, proposed, ~proposed.hit, 46144)
    assert costs['memo_probes'] == 1 and costs['calls'] == 1
    assert costs['repairs'] == 1 and costs['attempts'] == 3
    assert costs['lookup_ops'] == 3 + 3 + 2 + 2 + 2
    assert costs['lookup_bits'] == 8 * (3 + 16 + 5 + 2) + 14 * 2 + 64
    assert costs['worst_ms'] == pytest.approx(2.002)
    fused, cheaper = price('counter', 'patched', reuse, ~reuse, proposed, ~proposed.hit, 46144, fused=True)
    assert costs['total_nj'] - fused['total_nj'] == pytest.approx(68.)
    assert compare(cheaper, block, 4, 1)['passes'] == 15
    assert compare(block, cheaper, 4, 1)['passes'] is None
    with pytest.raises(ValueError, match='inconsistent'):
        price('counter', 'patched', reuse, ~reuse, proposed, proposed.hit, 46144)


@pytest.mark.parametrize('drive_uw', [1., 0.])
def test_receiver_gap_includes_even_the_most_favorable_repetition(drive_uw):
    bound = check_penalty(drive_uw)
    assert bound['counts'] == 512 and bound['repeats_at_minimum'] == 511
    assert bound['min_nj_frame'] > 1.29 + 4 * drive_uw
    with pytest.raises(ValueError, match='cold'):
        receiver_penalty(512, drive_uw)


def test_identical_and_alternating_voltage_streams_reach_both_endpoints():
    symbols = np.vstack((np.full(512, 64), np.arange(512) % 2 * 64))
    source = Frames(symbols, True)
    direct, _, _, _ = receive(source, 'counter')
    early, repeat, captured, _ = receive(source, 'early_counter', solution(quality=SLOW))
    np.testing.assert_array_equal(early, symbols)
    np.testing.assert_array_equal(direct, early)
    np.testing.assert_array_equal(comparisons(direct), repeat)
    np.testing.assert_array_equal(captured.sum(axis=1), [1, 512])


def test_cold_hits_are_not_all_globally_distinct():
    ids = np.ones((2, 34), int)
    first = np.array([[True, False, False]] * 2)
    dense = np.zeros(WORDS, np.uint8)
    records = list(opportunities(ids, comparisons(ids), first, dense, compress(dense)))
    assert len(records) == 6 and all(row['constant'] for row in records)
    assert sum(row['new_block'] for row in records) == 2
    assert sum(row['new_global'] for row in records) == 1


def test_runner_never_overwrites_existing_results(tmp_path):
    with pytest.raises(SystemExit) as error:
        main(['--output', str(tmp_path)])
    assert error.value.code == 2 and not list(tmp_path.iterdir())