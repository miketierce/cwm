from itertools import combinations

import numpy as np
import pytest

from analysis.cassette_chord import GRID, voltage
from analysis.cassette_exception import SIZE
from analysis.cassette_spatial import (
    BITS, DESIGNS, LENGTHS, capture, columns, combine, gain_witness, guards, layout, logical,
    reachable, scaled_margin, screen, shifted, split_readers, truth_columns,
)
from analysis.cassette_spatial_cost import FRAMES, SLOTS, bill
from analysis.cassette_spatial_replay import READERS, adaptive, collision, direct_example, face, replay, schedule, stress_words
from analysis.cassette_spatial_study import main
from simulations.cassette_chord import electrical_modes, port_trace, power_guard
from simulations.cassette_delay_compare import HIGH, LOW
from simulations.cassette_fixed_rom import ALLOWANCE, REFERENCE_Q, TONES, drawings
from simulations.cassette_joint_rom import OMEGA, junction
from simulations.cassette_spatial import circuit, hub, patch_model, singletons, spatial_trace


def test_singletons_reproduce_all_frozen_questions_and_skip_the_diagonal():
    table = columns()
    expected = truth_columns()
    assert table.dtype == np.uint32 and table.shape == (SIZE, SIZE)
    assert not table.diagonal().any() and LENGTHS == 31
    np.testing.assert_array_equal(table, expected)
    assert np.count_nonzero(expected[..., None] & BITS) == 19884


def test_one_capture_supplies_the_entire_word_for_unknown_phases_and_gains():
    table = columns()
    expected = truth_columns()
    ids = (np.arange(SIZE)[:, None] + [1, 2, 17, 64]) % SIZE
    waves = voltage(ids, [HIGH, LOW, LOW, HIGH], [.2, 1., .2 + np.pi, -1.])
    waves[:, 0] += ALLOWANCE * np.sqrt(len(GRID) / 2)
    present = capture(waves)
    for last, tones in enumerate(ids):
        assert combine(present[last], table[last]) == np.bitwise_or.reduce(expected[last, tones])
    with pytest.raises(ValueError, match='aperture'):
        capture(waves[:, :-1])


def test_distinct_words_exclude_the_empty_set_and_the_public_final_id():
    table = np.array([3, 5, 16, 9, 3, 1], np.uint32)
    for count, level in enumerate(reachable(table, 2), 1):
        brute = {int(np.bitwise_or.reduce(table[list(ids)])) for ids in combinations([0, 1, 3, 4, 5], count)}
        assert set(level) == brute and 0 not in level
        for word, ids in level.items():
            assert len(set(ids)) == count and 2 not in ids
            assert np.bitwise_or.reduce(table[list(ids)]) == word


def test_duplicate_bits_are_one_decision_not_two_independent_witnesses():
    table = np.array([0, 0, 3, 4, 7], np.uint32)
    summary, diagnostics, witnesses = logical(table, 0)
    assert summary['words'] == 4 and summary['pivotal_bits'] == 1
    assert diagnostics[-1]['distinct'] == diagnostics[-1]['pivotal_groups'] == 2
    assert diagnostics[-1]['min_binary_reads'] == 2 and diagnostics[-1]['active'] == 3
    assert witnesses[0]['length'] == 3


@pytest.mark.parametrize('design', DESIGNS)
def test_wired_outputs_recover_all_frozen_columns(design):
    for table in truth_columns():
        restored = np.zeros(SIZE, np.uint32)
        for patch, output in layout(table, design).items():
            assert len(patch) == len(set(patch))
            restored[list(patch)] |= output
        np.testing.assert_array_equal(restored, table)


def test_one_total_force_matches_unreduced_multiport_equations():
    patches = [(0, 15, 22), (0, 22, 38, 64), (22,)]
    tile = hub(patches)
    leaves = np.concatenate(patches)
    mass, damping, stiffness = junction(drawings()[leaves][None])
    force = np.ones(len(leaves)) / (REFERENCE_Q * len(leaves))
    signals = []
    for rate in 2j * np.pi * TONES / OMEGA:
        dynamic = stiffness[0] + np.diag(mass[0] * rate ** 2 + damping[0] * rate)
        signals.append(rate * np.linalg.solve(dynamic, force))
    for patch, indices in zip(patches, (slice(0, 3), slice(3, 7), slice(7, 8))):
        _, field, free = patch_model(tile, patch)
        np.testing.assert_allclose(field, np.mean(np.asarray(signals)[:, indices], axis=1), atol=1e-11, rtol=0)
        np.testing.assert_allclose(field + free.sum(axis=0), 0., atol=1e-12)
        scaled = patch_model(tile, patch, len(leaves) * len(patch))
        np.testing.assert_allclose(scaled[1], field * len(leaves) * len(patch), atol=1e-12)


def test_native_margin_scales_motion_without_scaling_the_final_read_error():
    patches = [(0, 1, 2), (19, 64)]
    tile = hub(patches)
    mask = np.isin(np.arange(SIZE), patches[0])
    legal = np.arange(SIZE) != 5
    full = power_guard(patch_model(tile, patches[0], 15), mask, legal)
    for gain in (1, 15, 65):
        direct = power_guard(patch_model(tile, patches[0], gain), mask, legal)
        assert scaled_margin(full, gain / 15) == pytest.approx(direct['margin'], abs=1e-12)


def test_active_patch_ages_and_stress_use_the_same_installed_thresholds():
    table = columns()[32]
    records = list(guards(table, 'quarter', 32))
    stress = list(shifted(columns(), records, 'smaller'))
    assert len(stress) == len(records)
    for fresh, original in zip(stress, records):
        assert fresh['gate'] == original['gate'] and fresh['nominal'] == original['restored']
    pair = logical(table, 32)[2][0]
    readings = list(gain_witness(table, pair))
    assert len(readings) == len(records) and pair['clear_word'] != pair['veto_word']
    for row in readings:
        assert abs(row['common'] - row['clear']) == pytest.approx(row['error'])
        assert abs(row['common'] - row['veto']) == pytest.approx(row['error'])


def test_partial_split_changes_electrodes_but_never_duplicates_the_drive():
    tables = columns()[:5]
    records = list(split_readers(tables))
    for last, table in enumerate(tables):
        for design in ('split', 'strict', 'circuit'):
            used = np.zeros(SIZE, int)
            outputs = np.zeros(SIZE, np.uint32)
            group = [row for row in records if row['last'] == last and row['design'] == design]
            for row in group:
                members = np.fromstring(row['ids'], sep=' ', dtype=int)
                used[members] += 1
                outputs[members] = row['output']
                assert row['leaves'] == np.count_nonzero(table)
                if row['split']:
                    assert row['size'] == 1 and row['parent'] > 1
            np.testing.assert_array_equal(used, table != 0)
            np.testing.assert_array_equal(outputs, table)


def test_spatial_readings_match_independent_integrals_over_a_shared_state():
    patches = [(0, 1, 64), (0, 5), (1, 5, 62)]
    tile = hub(patches)
    slots = np.arange(260)
    slots[255:] += 2
    rng = np.random.default_rng(20261217)
    ids = (np.arange(len(slots))[:, None] + [0, 1, 19, 62]) % SIZE
    waves = voltage(ids, rng.uniform(LOW, HIGH, ids.shape), rng.uniform(-np.pi, np.pi, ids.shape))
    readings = spatial_trace(tile, GRID, slots, waves)
    for patch in patches:
        reference = port_trace(patch_model(tile, patch), GRID, slots, waves)
        measured = readings[:, np.searchsorted(tile[0], patch)].mean(axis=1)
        np.testing.assert_allclose(measured, reference, rtol=0, atol=1e-11)
    with pytest.raises(ValueError, match='increasing'):
        spatial_trace(tile, GRID, slots[::-1], waves)


def test_open_electrical_branch_coasts_across_changes_of_public_mask():
    slots = np.arange(8)
    active = np.ones((len(slots), SIZE), bool)
    active[[2, 3, 6], 0] = False
    waves = voltage(np.zeros((len(slots), 1), int))
    result = spatial_trace(circuit(), GRID, slots, waves, active)
    used = active[:, 0]
    reference = port_trace(electrical_modes(TONES[0]), GRID, slots[used], waves[used])
    np.testing.assert_allclose(result[used, 0], reference, rtol=0, atol=1e-11)
    assert not result[~used, 0].any()


def test_whole_word_replay_distinguishes_shared_sites_and_public_tiles():
    oracle = truth_columns()[:3]
    tables = columns()[:3]
    queries = schedule(oracle)
    assert (queries.stage == 'balanced').sum() == 3 * 256
    pivots = queries.truth[queries.stage == 'pivot'].reshape(-1, 2)
    assert np.isin(pivots[:, 0] ^ pivots[:, 1], BITS).all()
    records = list(screen(tables)) + list(split_readers(tables))
    trials = list(replay(queries, tables, records))
    assert len(trials) == 3 * (2 * len(READERS) + 1)
    assert all(row['word_errors'] == 0 for row in trials if not row['offset_hz'])
    assert any(row['bit_errors'] > 0 for row in trials if row['offset_hz'])


def test_fanout_charges_one_acquisition_and_all_simultaneous_meters():
    common = dict(length=31, active=FRAMES, present=2 * FRAMES, distinct=4 * FRAMES, min_reads=3 * FRAMES)
    bank = dict(installed=5 * SIZE, elements=10 * SIZE, peak=5, reads=5 * FRAMES, taps=10 * FRAMES)
    activity = common, np.full(SIZE, 7), {'quarter': bank}
    paid = bill(activity, 'quarter')
    free = bill(activity, 'quarter', drive_uw=0.)
    assert paid['drives'] == FRAMES and paid['samples'] == 0
    assert paid['per_word_nj'] - free['per_word_nj'] == pytest.approx(4.)
    assert paid['sensor_nj'] == pytest.approx(FRAMES * (4 + 1 + 5))
    assert paid['worst_ms'] == pytest.approx(4.001)
    direct = bill(activity, 'fft')
    assert direct['samples'] == len(GRID) * SIZE * SLOTS
    assert direct['route_nj'] == 2 * FRAMES and direct['worst_ms'] == pytest.approx(1.001)
    assert direct['storage_bytes'] == SIZE * (2 + 9 + 4 * 64) + 908
    assert direct['sensor_nj'] == pytest.approx(FRAMES * 1.14)
    assert direct['floor_nj'] == paid['floor_nj']


def test_from_rest_singletons_include_the_hub_force_division():
    tile = hub([(0, 5, 40), (5, 6)])
    signals = singletons(tile)
    for tone in (0, 4, 5, 64):
        measured = spatial_trace(tile, GRID, np.array([0]), voltage([tone], gain=2.)[None])
        np.testing.assert_allclose(measured[0], signals[tone], atol=1e-11, rtol=0)
    tables = columns()
    records = list(guards(tables[32], 'quarter', 32))
    pair = collision(tables, records, logical(tables[32], 32)[2])
    assert max(row['fixed_error'] for row in pair) < ALLOWANCE
    assert pair[0]['clear_word'] ^ pair[0]['veto_word'] == 1


def test_shifted_word_checks_exclude_the_illegal_final_tone():
    tables = truth_columns()[:2]
    readings = [row for last, table in enumerate(tables) for row in guards(table, 'quarter', last)]
    for record in stress_words(tables, readings):
        assert record['words'] == 64 and record['without_offset'] <= record['wrong']
        if record['condition'] == 'nominal':
            assert not record['wrong']
        if record['wrong']:
            assert record['tone'] != record['last'] and record['expected'] != record['obtained']


def test_all_marginal_values_need_not_give_an_independent_face():
    assert face([0, 3, 5, 6], 3) == ((), 0)
    assert face([0, 3, 5, 6], 3, fixed=False) == ((0, 1), 0)
    assert face([4, 5, 6, 7], 3) == ((0, 1), 4)
    table = columns()[12]
    ports = list(guards(table, 'question', 12))
    trials = list(direct_example(truth_columns()[12], ports))
    assert len(trials) == (11 + 8) * 5 * 2 and min(row['margin'] for row in trials) > 0
    assert len({row['pattern'] for row in trials if row['on_face']}) == 2 ** len(trials[0]['fixed_axes'].split())
    anchored = [row for row in trials if row['case'] == 'anchored']
    assert len({row['pattern'] for row in anchored}) == 8
    assert all(row['on_face'] and row['ids'].split()[0] == '13' for row in anchored)
    assert all(row['wanted'] for row in anchored if row['pickup'] in (2, 3))


def test_direct_receiver_never_samples_twice_when_selecting_a_public_algorithm(monkeypatch):
    from analysis.cassette_spatial import selected_capture

    table = columns()
    last = np.repeat([12, 32], 3)
    ids = np.array([[1, 13], [19, 29], [0, 64]] * 2)
    traces = []

    def observe_fft(samples):
        traces.append(('fft', len(samples)))
        return capture(samples)

    def observe_selected(samples, enabled):
        traces.append(('selected', len(samples)))
        return selected_capture(samples, enabled)

    monkeypatch.setattr('analysis.cassette_spatial_replay.capture', observe_fft)
    monkeypatch.setattr('analysis.cassette_spatial_replay.selected_capture', observe_selected)
    result = adaptive(voltage(ids), last, table, True)
    np.testing.assert_array_equal(result, np.bitwise_or.reduce(table[last[:, None], ids], axis=1))
    assert sum(count for _, count in traces) == len(ids)
    assert [item for item in traces if item[1]] == [('selected', 3), ('fft', 3)]


def test_spatial_runner_refuses_an_existing_output_folder(tmp_path):
    with pytest.raises(SystemExit) as error:
        main(['--output', str(tmp_path)])
    assert error.value.code == 2 and not list(tmp_path.iterdir())