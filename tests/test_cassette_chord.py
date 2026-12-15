import numpy as np
import pytest

from analysis.cassette_chord import (
    GRID, LANES, STRESSES, audit_screen, circuit_screen, combined_rows, folded, lane_screen, limits, masks,
    matched_circuit, pooled, power_probes, power_screen, projection_limits, screen, split, stress_lanes, voltage,
)
from analysis.cassette_chord_cost import bank, bill, circuit_bank, direct_costs, parity_bank, shared_banks
from analysis.cassette_chord_replay import (
    PER_ROW, cancellation, domain, parity_trials, patterns, replay, sum_trials, switch_limits, switch_reader, switch_response,
)
from analysis.cassette_chord_study import main
from analysis.cassette_exception import SIZE
from analysis.cassette_run_gate import ROWS, WIDTH
from simulations.cassette_chord import (
    SCALE, electrical_history, electrical_modes, guard, integrate, junction_model, meter, parts, port_trace,
    power_guard, power_terms, released, work,
)
from simulations.cassette_delay_compare import HIGH, LOW, motion
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, TONES, WINDOW


def test_mask_uses_real_tone_ids_and_excludes_the_final_id():
    selected = masks()
    assert selected.shape == (ROWS, SIZE) and selected.sum() == 19884
    assert not selected[np.arange(ROWS), np.arange(ROWS) % SIZE].any()
    assert (~selected.any(axis=1)).sum() == 814


def test_any_exception_survives_simultaneous_rivals_and_a_concentrated_error():
    bound = limits()
    assert bound['peak'] < bound['rail']
    assert bound['absent_upper'] < bound['threshold'] < bound['present_lower']
    ids = (np.arange(SIZE)[:, None] + [0, 1, 13, 55]) % SIZE
    signals = voltage(ids, [LOW, HIGH, HIGH, HIGH], [.1, 2., .4, 1.])
    signals[:, 0] += ALLOWANCE * np.sqrt(len(GRID) / 2)
    for mask in masks()[::31]:
        np.testing.assert_array_equal(folded(signals, mask), mask[ids].any(axis=1))


def test_opposed_duplicate_can_hide_a_veto_in_the_same_voltage():
    mask = masks()[0]
    bad = np.flatnonzero(mask)[0]
    good = np.flatnonzero(~mask)[-1]
    quiet = voltage([good])
    hidden = voltage([good, bad, bad], phase=[0., 0., np.pi])
    np.testing.assert_allclose(hidden, quiet, atol=1e-12, rtol=0)
    assert not folded(hidden, mask)


@pytest.mark.parametrize('width', [1, 2, 7, 55])
def test_junction_reads_the_actual_superposition_not_isolated_energies(width):
    selected = np.arange(SIZE) < width
    assert len(parts(selected)) == {1: 3, 2: 4}.get(width, width)
    model = junction_model(selected, 300.)
    legal = np.arange(SIZE) != 64
    audit, wanted, rivals = guard(model, selected, legal)
    for ids in (rivals, np.r_[wanted, rivals[:3]]):
        drives = SCALE * np.array([LOW, HIGH, HIGH, LOW]) * np.exp(1j * np.array([.2, -.5, -.9, 2.]))
        score = meter(model, ids, drives)
        assert score == pytest.approx(integrate(model, ids, drives), abs=1e-10)
        if selected[ids].any():
            assert score - ALLOWANCE >= audit['present_lower']
        else:
            assert score + ALLOWANCE <= audit['absent_upper']
    assert audit['certified'] == (audit['margin'] > 0)


def test_physical_sharing_does_not_change_the_legal_rivals():
    selected = np.zeros((5, SIZE), bool)
    selected[:2, 2] = True
    selected[2, 10:25] = True
    records = list(screen(selected, 300))
    summary = audit_screen(records, selected)
    assert summary['nonempty'] == 3 and summary['pickups'] == 2 and summary['plates'] == 18
    assert summary['certified'] + summary['conflicts'] + summary['unresolved'] == 3
    for row in records:
        rivals = np.fromstring(row['rivals'], sep=' ', dtype=int)
        assert len(np.unique(rivals)) == 4 and row['last'] not in rivals
        assert not selected[row['row'], rivals].any() and selected[row['row'], row['wanted']]


@pytest.mark.parametrize('quality', [150, 300, 600])
def test_power_includes_real_tone_beats_and_previous_releases(quality):
    selected = masks()[31]
    model = junction_model(selected, quality)
    terms = power_terms(model)
    bound = power_guard(model, selected, np.arange(SIZE) != 31)
    prior = np.zeros_like(model[0])
    nodes, weights = np.polynomial.legendre.leggauss(16)
    times = DRIVE - WINDOW + (np.arange(128)[:, None] + (nodes + 1) / 2).ravel() * WINDOW / 128
    response = motion(model, times)
    decay = np.exp(model[0][:, None] * times)
    for ids in ([14], [63, 61, 64, 38], [14, 2, 5, 7], [38, 63], [14]):
        gains = np.linspace(LOW, HIGH, len(ids))
        phase = np.arange(len(ids)) * 1.3 - .73
        drives = np.zeros(SIZE, complex)
        drives[ids] = SCALE * gains * np.exp(1j * phase)
        velocity = (drives @ response + prior @ decay).real
        terminal = voltage(ids, gains, phase, times)
        direct = np.mean((terminal * velocity).reshape(-1, len(weights)) @ weights)
        assert work(terms, drives, prior) == pytest.approx(direct, abs=1e-10)
        if selected[ids].any():
            assert direct - ALLOWANCE >= bound['present_lower']
        else:
            assert direct + ALLOWANCE <= bound['absent_upper']
        prior = prior * np.exp(model[0] * SLOT) + released(model) @ drives


def test_spacing_reduces_prior_motion_and_stress_keeps_the_nominal_cutoff():
    selected = masks()[:12]
    records = list(power_screen(selected, screen(selected, 300)))
    nominal = {(row['row'], row['copies']): row for row in records if row['condition'] == 'nominal'}
    for row in records:
        key = row['row'], row['copies']
        assert row['threshold'] == nominal[key]['threshold']
        if row['condition'] != 'nominal':
            assert not (row['certified'] and (row['missed'] or row['false']))
    for index in range(len(selected)):
        assert nominal[index, 2]['plates'] == 2 * nominal[index, 1]['plates']
        assert nominal[index, 2]['max_prior_coefficient'] < nominal[index, 1]['max_prior_coefficient']


@pytest.mark.parametrize('lanes', LANES)
def test_lanes_partition_the_public_mask_not_the_arriving_signal(lanes):
    selected = masks()
    groups, wiring = split(selected, lanes)
    for mask, ports in zip(selected, wiring):
        np.testing.assert_array_equal(groups[ports].sum(axis=0), mask)
        assert len(ports) <= lanes
    for group in groups:
        assert len(np.unique(np.flatnonzero(group) % lanes)) <= 1
    tiny = selected[[1, 1, 31, 64]]
    summary, routes, pickups = lane_screen(tiny, lanes)
    assert routes[0]['ports'] == routes[1]['ports']
    assert summary['built'] <= len(pickups)
    assert all(row['certified'] == (row['margin'] > 0) for row in routes)


@pytest.mark.parametrize('name', STRESSES)
def test_dimensional_counterexamples_use_the_same_legal_chord_across_all_lanes(name):
    selected = masks()[:5]
    groups, wiring = split(selected, 4)
    _, _, pickups = lane_screen(selected, 4)
    gates = {port['port']: port['threshold'] for port in pickups}
    for record in stress_lanes(selected, pickups, name):
        row = record['row']
        rivals = np.fromstring(record['rivals'], sep=' ', dtype=int)
        assert not selected[row, rivals].any() and row not in rivals
        assert selected[row, record['wanted']]
        scores = []
        for port in wiring[row]:
            model = junction_model(groups[port], 300, **STRESSES[name])
            on, off = power_probes(model, record['wanted'], rivals)
            scores.append(on - gates[port])
            if port == record['worst_port']:
                assert off - gates[port] == pytest.approx(record['off_excess'])
        assert max(scores) == pytest.approx(record['on_excess'])
        assert not (record['certified'] and (record['missed'] or record['false']))


def test_five_bit_pooled_energy_survives_coherent_cancellation():
    assert projection_limits(5)['certified'] and not projection_limits(4)['certified']
    mask = masks()[31]
    good = np.flatnonzero(~mask & (np.arange(SIZE) != 31))[0]
    first, second = np.flatnonzero(mask)[:2]
    ordinary = voltage([good])
    opposed = voltage([good, first, second], phase=[0., .2, .2 + np.pi])
    waves = np.stack((ordinary, opposed))
    template = np.exp(-2j * np.pi * np.arange(72, 137)[mask, None] * 1000 * GRID).sum(axis=0)
    np.testing.assert_allclose(waves @ template, 0., rtol=0, atol=1e-10)
    waves[:, 0] += ALLOWANCE * np.sqrt(len(GRID) / 2)
    np.testing.assert_array_equal(pooled(waves, mask), [False, True])


def test_voltage_only_power_replay_preserves_history_across_idle_slots():
    groups, wiring = split(masks(), 4)
    model = junction_model(groups[wiring[31][0]], 300)
    terms = power_terms(model)
    slots = np.array([3, 4, 7, 15, 16])
    rng = np.random.default_rng(162)
    prior = np.zeros_like(model[0])
    signals, scores = [], []
    for index, slot in enumerate(slots):
        if index:
            prior *= np.exp(model[0] * (slot - slots[index - 1] - 1) * SLOT)
        ids = rng.choice(SIZE, size=4, replace=False)
        gains, phases = rng.uniform(LOW, HIGH, 4), rng.uniform(-np.pi, np.pi, 4)
        drives = np.zeros(SIZE, complex)
        drives[ids] = SCALE * gains * np.exp(1j * phases)
        signals.append(voltage(ids, gains, phases))
        scores.append(work(terms, drives, prior))
        prior = prior * np.exp(model[0] * SLOT) + released(model) @ drives
    actual = port_trace(model, GRID, slots, np.array(signals))
    np.testing.assert_allclose(actual, scores, atol=1e-10, rtol=0)
    with pytest.raises(ValueError, match='increasing'):
        port_trace(model, GRID, slots[::-1], np.array(signals))


def test_raw_playback_recovers_the_answer_from_the_terminal():
    selected = masks()[:100]
    for row, mask in enumerate(selected[:5]):
        chords = list(patterns(row, mask))
        assert len(chords) == PER_ROW
        for ids in chords:
            assert len(set(ids)) == len(ids) and row % SIZE not in ids
    _, _, pickups = lane_screen(selected, 4)
    cases = list(replay(selected, pickups))
    assert len(cases) == 40
    assert all(not row['missed'] and not row['false'] for row in cases if not row['offset_hz'])
    assert any(row['missed'] + row['false'] > 0 for row in cases if row['offset_hz'] == 600.)
    singletons = next(domain(selected))
    assert singletons['veto'] == selected.sum() and singletons['sets'] == len(selected) * WIDTH
    ordinary, positive, hidden = cancellation(selected)
    assert ordinary['broadband'] == pytest.approx(positive['broadband'])
    assert hidden['coherent'] < 1e-10 and hidden['pooled'] and not ordinary['pooled']


def test_continuous_switches_recover_both_phases_without_harmonic_aliasing():
    response = switch_response()
    assert switch_limits(response)['certified']
    np.testing.assert_allclose(response[:, 0], np.eye(SIZE), atol=1e-11, rtol=0.)
    np.testing.assert_allclose(response[:, 1], 1j * np.eye(SIZE), atol=1e-11, rtol=0.)
    ids = (np.arange(SIZE)[:, None] + [0, 5, 21, 33]) % SIZE
    waves = voltage(ids, [HIGH, HIGH, LOW, LOW], [.5, -.1, 2., -2.])
    reader = switch_reader(response)
    for mask in masks()[:21]:
        np.testing.assert_array_equal(reader(waves, mask), mask[ids].any(axis=1))


def test_prices_preserve_empty_bypass_parallel_readout_and_preselected_fallback():
    selected = np.zeros((3, SIZE), bool)
    selected[0, [1, 2, 3, 4]] = True
    selected[1, 3] = True
    _, records, ports = lane_screen(selected, 4)
    assert all(record['certified'] for record in records)
    records[1]['certified'] = False
    physical = bank(selected, 'lane4', records, {record['port']: record for record in ports})
    summary, per_row = bill(selected, 'lane4', 1., 1., physical)
    assert summary['frames'] == 36 and summary['resonant'] == 12 and summary['fallback'] == 12
    assert summary['conversions'] == 12 * 140 and summary['port_reads'] == 12 * 4
    assert summary['ports'] == 4 and summary['plates'] == 12
    assert summary['worst_ms'] == pytest.approx(4.001) and summary['late'] == 0
    free, passive = bill(selected, 'lane4', 1., 0., physical)
    np.testing.assert_allclose(per_row - passive, [16., 0., 0.], atol=1e-10)
    assert summary['total_nj'] - free['total_nj'] == pytest.approx(12 * 16.)
    assert summary['total_nj'] == pytest.approx(1000 + sum(summary[key] for key in (
        'common_nj', 'routing_nj', 'sensing_nj', 'idle_nj')))


def test_direct_price_choices_use_only_the_public_row():
    selected = masks()
    prices = direct_costs(selected, 1000.)
    np.testing.assert_allclose(prices['direct'], np.minimum(prices['switch'], prices['digital']))
    assert all(not prices[name][~selected.any(axis=1)].any() for name in prices)
    for route in ('word', 'switch'):
        assert bill(selected, route, 1.)[0]['total_nj'] == bill(selected, route, 1000.)[0]['total_nj']


def test_electrical_modes_equal_series_impedances_and_bound_separate_histories():
    branches = np.array([0, 8, 40, 64])
    resonance = TONES[branches]
    ratio = TONES[:, None] / resonance
    admittance = 1 / (1 + 300j * (ratio - 1 / ratio))
    model = electrical_modes(resonance)
    np.testing.assert_allclose(model[1], admittance.sum(axis=1), atol=1e-11, rtol=0)
    selected = np.isin(np.arange(SIZE), branches)
    history = electrical_history(resonance).sum(axis=0)
    bound = power_guard(model, selected, np.ones(SIZE, bool), branch_history=history)
    prior = np.zeros_like(model[0])
    for tick in range(16):
        drives = np.zeros(SIZE, complex)
        drives[(np.arange(4) + tick) % SIZE] = SCALE * HIGH * np.exp(1j * tick)
        active = np.repeat((np.arange(4) + tick) % 3 != 0, 2)
        prior = prior * np.exp(model[0] * SLOT) + active * (released(model) @ drives)
    for ids in ([64], [1, 2, 3, 4]):
        drives = np.zeros(SIZE, complex)
        drives[ids] = SCALE * (LOW if selected[ids].any() else HIGH)
        value = work(power_terms(model), drives, prior)
        if selected[ids].any():
            assert value - ALLOWANCE >= bound['present_lower']
        else:
            assert value + ALLOWANCE <= bound['absent_upper']
    rows = list(circuit_screen(masks()[:4], 4))
    assert all(row['active'] <= 4 for row in rows)


def test_switched_circuit_keeps_one_branch_per_id_including_fallback_rows():
    selected = masks()[:4]
    records = list(circuit_screen(selected, 4))
    records[0]['certified'] = False
    circuit = circuit_bank(selected, 4, records)
    result, _ = bill(selected, 'rlc4', installation=circuit)
    assert result['storage_bytes'] == 4 * 17 + 908
    assert result['ports'] == 4 and result['branches'] == 65 and result['plates'] == 0
    assert result['fallback'] == PER_ROW and result['conversions'] == PER_ROW * len(GRID)
    assert result['driven_taps'] == PER_ROW * selected[1:].sum()


def test_electrical_fallback_can_skip_conversions_but_not_the_workspace():
    selected = np.zeros((2, SIZE), bool)
    selected[0, 1:5] = True
    selected[1, 3] = True
    circuit = circuit_bank(selected, 1, [dict(row=0, certified=True, active=1)])
    regular, _ = bill(selected, 'rlc1', adc_pj=1000., installation=circuit)
    alternate, _ = bill(selected, 'rlc1_choice', adc_pj=1000., installation=dict(**circuit, fallback='direct'))
    assert regular['fallback'] == alternate['fallback'] == PER_ROW
    assert regular['conversions'] == PER_ROW * len(GRID) and alternate['conversions'] == 0
    assert alternate['storage_bytes'] == regular['storage_bytes'] + 190
    assert alternate['total_nj'] < regular['total_nj']


def test_combining_uses_its_own_bound_not_the_best_individual_margin():
    selected = masks()[:33]
    _, _, pickups = lane_screen(selected, 4)
    circuits = list(circuit_screen(selected, 1)) + list(circuit_screen(selected, 4))
    merged = list(combined_rows(selected, pickups, circuits))
    for row in merged:
        for kind in ('glass', 'circuit'):
            assert row[kind] == (row['live'] > 1 and row[kind + '_margin'] > 0)
    assert any(row['live'] > 1 and not row['glass'] for row in merged)
    trials = list(sum_trials(selected, pickups, circuits, merged))
    assert len(trials) == 40 and all(row['worst_margin'] > 0 for row in trials)


def test_combining_charges_the_load_even_with_one_active_meter():
    selected = np.zeros((2, SIZE), bool)
    selected[0, 1:5] = True
    records = [dict(certified=True, row=0, active=4)]
    circuit = circuit_bank(selected, 4, records)
    designs = shared_banks(dict(rlc4=circuit, lane4=circuit), [dict(row=0, glass=True, circuit=True)])
    separate, joined, node = [bill(selected, key, installation=designs[key])[0]
                              for key in ('circuit_common', 'circuit_sum', 'circuit_node')]
    assert separate['loads'] == joined['loads'] == 4 * PER_ROW
    assert joined['port_reads'] == node['port_reads'] == node['loads'] == PER_ROW
    assert separate['sensing_nj'] == pytest.approx(PER_ROW * (16 + 5 + .001 * (12 + 16 + 20)))
    assert separate['routing_nj'] == pytest.approx(PER_ROW * (4 + 2 * .072))
    assert separate['total_nj'] - joined['total_nj'] == pytest.approx(PER_ROW * (3 * 1.005 - .004))
    assert joined['total_nj'] - node['total_nj'] == pytest.approx(PER_ROW * 15.)


def test_matched_alternation_charges_the_second_copy_and_routes_real_inputs(monkeypatch):
    selected = masks()[:8]
    circuit = list(matched_circuit(selected, 2))
    plans = parity_bank(selected, 2, circuit)
    costs, _ = bill(selected, 'paired_rlc', installation=plans)
    assert costs['branches'] == 130 and costs['ports'] == 2
    assert costs['resonant'] == costs['port_reads']
    assert costs['resonant'] + costs['fallback'] == len(selected) * PER_ROW
    assert costs['storage_bytes'] == len(selected) * 11 + 1 + (908 if costs['fallback'] else 0)
    plates = [item for item in power_screen(selected, screen(selected, 300))
              if item['copies'] == 2 and item['condition'] == 'nominal']
    reads = []

    def observe(waves, mask):
        reads.append(len(waves))
        return pooled(waves, mask)

    monkeypatch.setattr('analysis.cassette_chord_replay.pooled', observe)
    results = list(parity_trials(selected, plates, circuit))
    assert len(results) == 16 and not any(row['missed'] or row['false'] for row in results)
    assert sum(reads) == 2 * PER_ROW * sum(not row['certified'] for row in plates + circuit)


def test_chord_runner_will_not_overwrite_an_earlier_study(tmp_path):
    with pytest.raises(SystemExit) as error:
        main(['--output', str(tmp_path)])
    assert error.value.code == 2 and not list(tmp_path.iterdir())