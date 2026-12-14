import numpy as np
from scipy.integrate import solve_ivp, trapezoid

from analysis.cassette_fixed_rom import cutting_list, read_layout, resources, score_bank
from analysis.cassette_rom_service import Cartridge, bill, direct
from simulations.cassette_fixed_rom import (
    DRIVE, SLOT, THICKNESS, TONES, WINDOW, drawings, evaluate_bank, fundamental, levels, mode_response,
)


def test_rounded_drawings_are_distinct_and_backsolve_within_half_a_grid_cell():
    sides = drawings()
    assert len(sides) == 65 and (np.diff(sides) < 0).all()
    assert (fundamental((sides - .5) * 1e-6) >= TONES).all()
    assert (fundamental((sides + .5) * 1e-6) <= TONES).all()
    np.testing.assert_allclose(fundamental(sides * 1e-6, 2 * THICKNESS), 2 * fundamental(sides * 1e-6))


def test_complex_read_matches_real_second_order_trajectory_with_prior_motion():
    omega = 2 * np.pi * 72120.
    quality = 600.
    phasor, older = mode_response(np.array([[omega]]), quality)

    def step(initial, index, duration):
        def derivative(time, state):
            force = 0. if index is None else np.cos(2 * np.pi * TONES[index] * time)
            return state[1], force - omega ** 2 * state[0] - omega / quality * state[1]

        return solve_ivp(derivative, (0., duration), initial, method='DOP853', dense_output=True,
                         rtol=1e-10, atol=1e-18).sol

    times = np.linspace(DRIVE - WINDOW, DRIVE, 8193)
    prior = step([0., 0.], 0, DRIVE)(DRIVE)
    warm = step(prior, None, SLOT - DRIVE)(SLOT - DRIVE)
    for index in (0, 2):
        reference = np.exp(-2j * np.pi * TONES[index] * times)
        for initial in ([0., 0.], warm):
            velocity = step(initial, index, DRIVE)(times)[1]
            value = 2 * trapezoid(velocity * reference, times) / WINDOW
            bound = older[0, index] if np.any(initial) else 0.
            assert abs(value - phasor[0, index]) <= bound + 2e-10


def test_replacing_only_plate_one_changes_the_key_not_the_answer():
    fallback = np.full(len(TONES) ** 3, 58)
    for first in (46, 20):
        sides = drawings()[[first, 43, 1]][None, :]
        output, counts, guaranteed, fixed, _ = evaluate_bank(sides, np.array([57]), fallback, levels)
        index = (first * 65 + 43) * 65 + 1
        np.testing.assert_array_equal(np.flatnonzero(counts), [index])
        assert output[index] == 57 and fixed.all()
        np.testing.assert_array_equal(guaranteed, output)


def test_conflicts_veto_corrections_and_uncertain_competitors_break_guarantee():
    fallback = np.full(65 ** 3, 12)
    sides = np.array([[2, 2, 2], [2, 2, 3]])

    def almost(parts):
        mask = (parts[:, None] == np.arange(65)).astype(float)
        upper = mask.copy()
        upper[parts == 3, 2] = .6
        return mask, mask, upper

    straps = np.array([1, 6])
    output, counts, _, fixed, possible = evaluate_bank(sides, straps, fallback, almost)
    index = (2 * 65 + 2) * 65 + 2
    assert output[index] == 1 and counts[index] == 1 and possible[index] == 2 and not fixed[index]
    sides[1] = sides[0]
    output, counts, guaranteed, fixed, _ = evaluate_bank(sides, straps, fallback, almost)
    assert counts[index] == 2 and fixed[index]
    np.testing.assert_array_equal(output, fallback)
    np.testing.assert_array_equal(guaranteed, fallback)


def test_drawing_needs_no_id_lookup_and_only_the_first_dimension_changes():
    intended = np.array([[197146, 57], [87296, 57]])
    records = list(cutting_list(intended))
    assert set(records[0]) == {'first_um', 'second_um', 'third_um', 'output_bits'}
    layout = read_layout(records)
    counts = resources('pair', *layout)
    assert counts['dedicated'] == 6 and counts['shared'] == 4
    assert counts['first'] == 2 and counts['third'] == counts['second'] == 1
    fallback = np.full(65 ** 3, 58)
    score, nominal = score_bank(layout, intended, fallback, 'nominal', {})
    assert score['hit'] == 2 and not score['uncertified']
    np.testing.assert_array_equal(np.flatnonzero(nominal != fallback), np.sort(intended[:, 0]))
    flat, _ = score_bank(layout, intended, fallback, 'flat', {})
    assert flat['missed'] == 2 and flat['conflicts'] == 65 ** 3 and not flat['false_correction']


def test_uniform_extra_mass_changes_both_frequency_and_force_scale():
    sides = drawings()[[0, 20, 46, 64]]
    mass = .005
    loaded = levels(sides, added_mass=mass)[0]
    equivalent = levels(sides * (1 + mass) ** .25)[0]
    np.testing.assert_allclose(loaded, equivalent / np.sqrt(1 + mass), rtol=1e-10)


def test_compact_directory_matches_drawing_and_empty_rows_need_no_search():
    entries = np.array([[0, 3], [65 ** 2, 7], [65 ** 3 - 1, 1]])
    base = np.full(65 ** 2, 2)
    dense, indexed = direct(dict(sparse=entries, direct1=np.zeros(65), direct2=base))
    triples = np.array([[0, 0, 0], [1, 0, 0], [64, 0, 0], [1, 2, 3], [64, 64, 64]])
    expected, probes = indexed.query(triples)
    np.testing.assert_array_equal(expected, [3, 7, 2, 2, 1])
    assert probes[3] == 0 and probes.max() == 2
    reader = Cartridge(read_layout(list(cutting_list(entries))), base)
    np.testing.assert_array_equal(reader.query(triples), expected)
    np.testing.assert_array_equal(dense[entries[:, 0]], entries[:, 1])


def test_shared_bank_pays_for_every_output_and_wiring_survives_bypass():
    layout = read_layout(list(cutting_list(np.array([[197146, 57], [87296, 57]]))))
    hardware = resources('pair', *layout)
    row = dict(method='pair', tokens=10, singles=2, attempts=5, wrong=0, discarded=2, windows=12)
    shared, dedicated, wired = [bill(row, name, hardware) for name in ('shared', 'dedicated', 'wired')]
    assert shared['channels'] == 4 and dedicated['channels'] == 6
    assert shared['junction_nj'] == wired['junction_nj'] == dedicated['junction_nj'] > 0
    assert wired['drive_readout_nj'] == 0 < shared['drive_readout_nj'] < dedicated['drive_readout_nj']
    assert bill(row, 'shared', hardware, qualify=True)['analog_slots'] == 70
    np.testing.assert_allclose(shared['per_id_2_nj'] - shared['per_id_1_5_nj'], 250.)