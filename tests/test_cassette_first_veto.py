from collections import Counter
from itertools import combinations

import numpy as np
import pytest

from analysis.cassette_chord import GRID, voltage
from analysis.cassette_first_veto import (
    CLEAR, boundary_collision, compile_readers, dense_reference, domain, first_veto, groups, last_veto,
    lost_example, permission_counts, priorities, resolve, writer_decisions,
)
from analysis.cassette_first_veto_cost import account, bill
from analysis.cassette_first_veto_service import DIRECT, EARLY_US, LATE_US, direct, guaranteed, replay, resonant, tolerance
from analysis.cassette_spatial import capture, truth_columns
from analysis.cassette_spatial_replay import schedule
from simulations.cassette_chord import SCALE, port_trace, power_guard, power_terms, released, work
from simulations.cassette_delay_compare import motion
from simulations.cassette_first_veto import (
    ANGULAR, EARLY, LATE, aperture, certificate, singleton_work, star_response, trajectory,
)
from simulations.cassette_fixed_rom import SLOT, WINDOW
from simulations.cassette_spatial import circuit, hub, patch_model, spatial_trace


def test_earliest_position_is_not_numeric_mask_order_or_empty_first():
    table = first_veto([0, 1 << 30, 10, 9, 6])
    np.testing.assert_array_equal(table, [CLEAR, 31, 2, 1, 2])
    inputs = np.array([[1, 0, 0, 0, 0], [1, 1, 0, 0, 0], [1, 1, 1, 0, 1], [0, 0, 0, 1, 0]], bool)
    np.testing.assert_array_equal(resolve(inputs, table), [0, 31, 2, 1])


def test_priority_is_verified_against_every_dense_answer_and_chord_union():
    tables = priorities()
    np.testing.assert_array_equal(tables, dense_reference())
    for last, words in enumerate(truth_columns()):
        valid = np.delete(np.arange(65), last)
        signals = valid[(np.arange(64)[:, None] + [0, 1, 7, 31]) % 64]
        expected = first_veto(np.bitwise_or.reduce(words[signals], axis=1))
        np.testing.assert_array_equal(expected, tables[last, signals].min(axis=1))


def test_counting_assigns_a_tie_to_one_result_only():
    tables = np.array([[CLEAR, 4, 4, 2, 31, CLEAR, CLEAR]])
    expected = Counter()
    for size in range(1, 5):
        for group in combinations(tables[0, 1:], size):
            expected[min(group) % CLEAR, size] += 1
    for row in domain(tables):
        assert row['sets'] == expected[row['result'], row['size']]


@pytest.mark.parametrize('start', [EARLY, LATE])
def test_shifted_power_matches_direct_integration_with_an_earlier_burst(start):
    patch = np.array([1, 11, 43])
    model = patch_model(hub([patch, [2, 61]]), patch, 15)
    shifted = aperture(model, start)
    previous = np.zeros(65, complex)
    previous[[1, 3, 12, 31]] = SCALE * np.exp(1j * np.arange(4))
    current = np.zeros_like(previous)
    current[[2, 11, 43, 48]] = SCALE * np.exp(-.8j * np.arange(4))
    nodes, weights = np.polynomial.legendre.leggauss(16)
    time = start + WINDOW * (np.arange(128)[:, None] + (nodes + 1) / 2).ravel() / 128
    terminal = (current @ np.exp(ANGULAR[:, None] * time)).real
    prior = released(model) @ previous
    speed = (current @ motion(model, time) + prior @ np.exp(model[0][:, None] * time)).real
    direct = np.mean((terminal * speed).reshape(-1, len(weights)) @ weights)
    rotation = np.exp(-ANGULAR * (LATE - start))
    result = work(power_terms(shifted), current * rotation, released(shifted) @ (previous * rotation))
    assert result == pytest.approx(direct, abs=1e-11)
    assert start + WINDOW <= SLOT
    with pytest.raises(ValueError):
        aperture(model, LATE + 1e-6)


def test_final_aperture_reproduces_prior_guard_with_one_sided_stop_above_clear():
    mask = priorities()[12] == 1
    ids = np.flatnonzero(mask)
    model = patch_model(hub([ids, [13, 19]]), ids, (len(ids) + 2) * len(ids))
    legal = np.arange(65) != 12
    bound = certificate(model, mask, legal, LATE)
    old = power_guard(model, mask, legal)
    assert bound['gate'] == old['threshold']
    assert bound['margin'] == pytest.approx(old['margin'])
    assert bound['stop'] > bound['absent']


def test_last_class_is_implicit_even_when_every_input_has_a_veto():
    tables = priorities()
    for last, table in enumerate(tables):
        implicit, patches = groups(table, last)
        assert implicit == max(np.delete(table, last))
        assert implicit not in patches and 1 in patches
        compiled = np.full_like(table, implicit)
        for priority, ids in patches.items():
            compiled[ids] = priority
        np.testing.assert_array_equal(np.delete(compiled, last), np.delete(table, last))
    assert any(groups(table, last)[0] != CLEAR for last, table in enumerate(tables))


def test_split_readers_never_double_count_an_id_or_omit_an_explicit_priority():
    tables = priorities()[:3]
    settings, readers = compile_readers(tables)
    for plan in settings:
        items = [row for row in readers if all(row[key] == plan[key] for key in ('last', 'design', 'policy'))]
        assert len(items) == plan['early'] + plan['late']
        implicit, patches = groups(tables[plan['last']], plan['last'])
        if plan['policy'] == 'hybrid':
            assert len(items) == 1 and items[0]['stop'] > items[0]['absent']
            patches = {1: patches[1]}
        elif plan['enabled']:
            assert all(row['margin'] > 0 for row in items)
        for priority, ids in patches.items():
            wired = [np.fromstring(item['ids'], sep=' ', dtype=int) for item in items if item['priority'] == priority]
            np.testing.assert_array_equal(np.sort(np.concatenate(wired)), ids)
        assert all(row['priority'] < implicit for row in items)


@pytest.mark.parametrize('electric', [False, True])
def test_conditional_read_preserves_the_state_of_skipped_frames(electric):
    slots = np.array([0, 1, 2, 5, 9, 10])
    ids = np.array([[0, 3], [1, 4], [3, 20], [1, 2], [4, 64], [0, 1]])
    waves = voltage(ids, phase=[.7, -.4])
    tile = circuit() if electric else hub([[0, 3], [1, 4]])
    enabled = None
    if electric:
        enabled = np.ones((len(slots), 65), bool)
        enabled[[1, 2], 0] = False
    measure = trajectory(tile, GRID, slots, waves, enabled)
    expected = spatial_trace(tile, GRID, slots, waves, enabled)
    weights = np.eye(len(tile[0]))[:2]
    late = np.array([0, 3, 4, 5])
    np.testing.assert_allclose(measure(LATE, late, weights), expected[late, :2], atol=1e-11, rtol=0)
    if not electric:
        early_model = aperture(patch_model(tile, [0]), EARLY)
        shifted = GRID + LATE - EARLY
        np.testing.assert_allclose(measure(EARLY, late, weights)[:, 0],
                                   port_trace(early_model, shifted, slots, waves)[late], atol=1e-11, rtol=0)


def test_direct_controls_reuse_one_buffer_and_do_not_read_lower_masks_after_a_hit():
    table = priorities()[12]
    ids = np.array([[29, 13], [19, 13], [1, 2], [0, 19]])
    waves = voltage(ids, phase=[.8, -1.1])
    occupied = np.zeros((len(ids), 65), bool)
    occupied[np.arange(len(ids))[:, None], ids] = True
    for path in DIRECT:
        result = direct(waves, 12, table, path, True, occupied)
        np.testing.assert_array_equal(result['answer'], [1, 4, 0, 4])
        assert result['capture'].sum() == (0 if path == 'word' else 4)
        if path == 'first':
            np.testing.assert_array_equal(result['secondary'], [False, True, True, True])
        if path == 'select':
            np.testing.assert_array_equal(result['visited'], [1, 2, 4, 2])
    with pytest.raises(ValueError, match='digital'):
        direct(waves, 12, table, 'word')


def test_weak_gate_rechecks_first_position_and_skips_true_early_work(monkeypatch):
    table = priorities()[12]
    waves = voltage(np.array([[29], [29], [19], [1]]))
    tile = hub([[29, 19, 13, 0]])
    early = [dict(ids='29', gain=4, stop=.1, design='glass')]
    late = [dict(ids='29 19', gain=8, gate=.1, design='glass', priority=1)]
    trace = []

    def measure(start, active, matrix):
        trace.append((start, active.tolist()))
        if start == EARLY:
            return np.array([[.15], [.05], [.02], [.01]])
        return np.array([[.15], [.01], [.01]])

    seen = []

    def acquire(values):
        seen.append(len(values))
        return capture(values)

    monkeypatch.setattr('analysis.cassette_first_veto_service.capture', acquire)
    result = resonant(waves, 12, table, tile, measure, np.arange(4), 'hybrid', early, [], True)
    assert seen == [3] and len(trace) == 1
    np.testing.assert_array_equal(result['answer'], [1, 1, 4, 0])
    np.testing.assert_array_equal(result['finish_us'], [EARLY_US, LATE_US, LATE_US + 1, LATE_US + 1])
    result = resonant(waves, 12, table, tile, measure, np.arange(4), 'defer', early, late, False)
    assert trace[-1] == (LATE, [1, 2, 3]) and result['answer'][1] == 1
    assert result['late'].sum() == 3 and seen == [3]


def test_causal_schedule_prioritizes_correctly_even_with_one_sided_abstentions():
    tables = priorities()[:3]
    queries = schedule(truth_columns()[:3])
    settings, channels = compile_readers(tables)
    bounds = {(item['design'], item['last']): item for item in guaranteed(tables, queries, channels)}
    trials, activity = replay(tables, queries, settings, channels)
    assert len(trials) == 28 * 2 * 3 and all(row['errors'] == 0 for row in trials)
    for row in activity:
        if row['policy'] in ('hybrid', 'defer'):
            bound = bounds[row['design'], row['last']]
            assert bound['guaranteed'] <= row['stop'] <= bound['first'] - bound['impossible']
        if row['policy'] == 'hybrid':
            assert row['capture'] + row['stop'] == row['cases']
        if row['policy'] == 'defer':
            assert row['late_windows'] + row['stop'] == row['cases']


def test_ledger_charges_only_future_sensing_and_every_already_launched_tap():
    resources = [dict(last=0, early=1, late=0, extra=2, leaves=60)]
    trace = dict(last=0, cases=10, stop=7, capture=3, early=10, late=0, visited=0, secondary=2, late_windows=0)
    trial = dict(design='glass', policy='hybrid', side='low', stressed=True, errors=0,
                 cases=10, mean_us=3300, worst_us=LATE_US + 1)
    counts = account(resources, [trace], 'hybrid')
    paid = bill(trial, resources, counts)
    assert paid['drive_nj'] == 40 and paid['readout_nj'] == 20 and paid['masks'] == 7
    assert paid['conversions'] == 420 and paid['acquisition_nj'] == 3
    assert paid['total_nj'] - bill(trial, resources, counts, drive_uw=0.)['total_nj'] == pytest.approx(40.)
    assert bill(trial, resources, counts, adc_pj=101.)['total_nj'] - paid['total_nj'] == pytest.approx(42.)
    with pytest.raises(ValueError, match='fallback'):
        account(resources, [dict(trace, capture=2)], 'hybrid')
    with pytest.raises(ValueError, match='late'):
        bill(dict(trial, worst_us=4569), resources, counts)


@pytest.mark.parametrize('last', [0, 8, 12, 32, 60])
def test_circuit_star_matches_all_leaf_transfer_functions(last):
    _, patches = groups(priorities()[last], last)
    tile = hub(list(patches.values()))
    transfer = (tile[3] @ tile[4]).T / tile[1]
    np.testing.assert_allclose(star_response(tile[0]), transfer, atol=1e-10, rtol=0.)


def test_first_only_loses_information_but_successor_visits_only_when_needed():
    tables = truth_columns()
    witness = lost_example(tables)
    assert 1 <= witness['first'] < witness['differs'] < CLEAR
    words = np.zeros((65, 65), np.uint32)
    words[1, 0] = 0b1010
    ids = np.array([[0] * 31 + [1] * 5, [2] * 2 + [0] * 29 + [1] * 5])
    records = writer_decisions(ids, first_veto(words), words, np.zeros((31, 65), int))
    active = [row for row in records if row['block'] == 0]
    assert [row['run'] for row in active if row['refresh']] == [1, 3, 5]
    assert [row['run'] for row in active if row['strict']] == [1]
    assert [row['run'] for row in active if row['next_safe']] == [1, 3, 5]
    late = [row for row in records if row['block'] == 1]
    assert [row['run'] for row in late if row['refresh']] == [3, 5]
    assert not any(row['strict'] or row['prefix'] for row in late)


def test_two_boundaries_do_not_cover_interior_holes_or_count_clear_twice():
    words = np.array([[0, 0, 0, 5, 7, 2, 8]], np.uint32)
    np.testing.assert_array_equal(last_veto(words[0]), [0, 0, 0, 3, 3, 2, 4])
    for row in permission_counts(words):
        size, length = row['size'], row['length']
        cases = [int(np.bitwise_or.reduce(group)) for group in combinations(words[0, 1:], size)]
        safe = [word for word in cases if not word & (1 << (length - 1))]
        assert row['safe'] == len(safe)
        assert row['outside'] == sum(word < 2 ** (length - 1) or word % (2 ** length) == 0 for word in safe)
        assert row['outside'] + row['interior'] == row['safe']
    collision = boundary_collision(truth_columns())
    assert collision['first'] < collision['differs'] < collision['final']


def test_early_singletons_keep_the_steady_term_and_hybrid_only_fails_on_false_stops():
    tables = priorities()
    tile = hub(list(groups(tables[12], 12)[1].values()))
    ids = tile[0]
    slots = np.arange(len(ids)) * 100
    measure = trajectory(tile, GRID, slots, voltage(ids[:, None]))
    for start in (EARLY, LATE):
        values = measure(start, np.arange(len(ids)), np.eye(len(ids)))
        np.testing.assert_allclose(singleton_work(tile, start)[ids] * SCALE ** 2, values, atol=1e-11, rtol=0.)
    for row in tolerance(tables[:3], compile_readers(tables[:3])[1]):
        if row['condition'] == 'nominal':
            assert not row['wrong']
        if row['policy'] == 'hybrid':
            assert row['wrong'] == row['false_stop']