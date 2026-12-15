import numpy as np
import pytest
from scipy.integrate import solve_ivp, trapezoid

from analysis.cassette_magnitude import FOUR, SHARED, adverse, costs, probe_reader
from analysis.cassette_opposed import (
    Detector, adverse_cases, candidates, compile_bank, drawing, pairing, resources, restore, screen,
)
from simulations.cassette_fixed_rom import DRIVE, REFERENCE_Q, SLOT, TONES, drawings
from simulations.cassette_joint_rom import APERTURE, OMEGA, junction, response
from simulations.cassette_magnitude import (
    DRIVES, PREFIX_DRIVE, SHARED_BUSES, SHARED_SIGNS, SPACING, SQUARE_WINDOW, aperture, ideal, mean_read,
    opposed, quadratic, timed_reads, waveforms,
)


def test_opposite_signs_resolve_crossings_but_leave_the_shared_prefix_unchecked():
    queries = np.array([[0, 43, 56], [0, 49, 43], [0, 43, 43], [0, 49, 56]])
    scores = ideal(*queries[:2])
    values = aperture(scores, queries)
    np.testing.assert_array_equal(values, [2, -2, 0, 0])
    np.testing.assert_array_equal(abs(values) > 1.5, [True, True, False, False])
    queries[:, 0] = 1
    np.testing.assert_array_equal(aperture(scores, queries), values)


def test_opposite_triples_differing_everywhere_are_the_only_full_magnitude_hits():
    positive, negative = (0, 43, 56), (2, 49, 43)
    scores = ideal(positive, negative)
    triples = np.indices((65,) * 3).reshape(3, -1).T
    values = aperture(scores, triples)
    np.testing.assert_array_equal(triples[abs(values) > 2.5], [positive, negative])


def test_oriented_response_matches_previous_pickup_and_reverses_as_one_signal():
    parts = drawings()[[[46, 43, 1], [20, 43, 1]]]
    old, prior = response(parts)
    current, carry = mean_read(parts, [0, 1, 2], [1, 1, 1])
    np.testing.assert_allclose(current, old, atol=1e-11)
    np.testing.assert_allclose(carry, prior, atol=1e-11)
    reversed_field, _ = mean_read(parts, [0, 1, 2], [-1, -1, -1])
    np.testing.assert_allclose(reversed_field, -current, atol=1e-11)
    with pytest.raises(ValueError):
        mean_read(parts, [0, 1, 2], [1, -1, 0])


def test_equal_prefix_opposite_orientation_cancels_before_any_electrical_decision():
    pairs = np.array([[[0, 43, 56], [0, 49, 43]]])
    field, _ = opposed(pairs)
    np.testing.assert_allclose(field[0, 0], 0., atol=1e-10)
    np.testing.assert_allclose(opposed(pairs[:, ::-1])[0], -field, atol=1e-10)


def test_quadrature_uses_one_real_signal_and_squares_before_averaging():
    parts = drawings()[[0, 43, 56, 49, 43]]
    buses, signs = [0, 1, 2, 1, 2], [1, 1, 1, -1, -1]
    waves, weights = waveforms(parts, buses, signs, APERTURE)
    np.testing.assert_allclose(waves @ weights, mean_read(parts, buses, signs)[0][0], atol=1e-10)
    drives = np.array([1j * PREFIX_DRIVE, 1., 1.])
    rms, absolute_mean = quadratic(waves, weights, drives)
    for key in (0, 2851, 3228, 3241, 65 ** 3 - 1):
        ids = np.array(np.unravel_index(key, (65,) * 3))
        signal = (waves[np.arange(3), ids] * drives[:, None]).real.sum(axis=0)
        assert rms[key] == pytest.approx(np.sqrt(weights @ signal ** 2), abs=1e-10)
        assert absolute_mean[key] == pytest.approx(abs(weights @ signal), abs=1e-10)


def test_timed_reads_match_numerical_integration_of_the_same_unbroken_drive():
    from numpy.polynomial.legendre import leggauss, legvander

    parts = drawings()[[0, 43, 56, 49, 43]]
    duration = APERTURE + SPACING
    waves, _ = waveforms(parts, SHARED_BUSES, SHARED_SIGNS, duration)
    samples, _ = timed_reads(parts)
    nodes, _ = leggauss(waves.shape[2])
    basis = legvander(nodes, len(nodes) - 1)
    subnodes, weights = leggauss(16)
    for index, side in enumerate((-1, 1)):
        times = (side * SPACING + subnodes * APERTURE) / duration
        integrals = weights @ legvander(times, len(nodes) - 1) / 2
        average = waves @ np.linalg.solve(basis.T, integrals)
        np.testing.assert_allclose(samples[:, :, index], average, atol=1e-10)


def test_direct_real_trajectory_reproduces_rms_neighbor_and_warm_adverse_query():
    mass, damping, stiffness = junction(SHARED)
    ports = np.array(SHARED_BUSES)

    def advance(initial, duration, center, ids=None, drives=DRIVES):
        def rhs(time, state):
            force = 0.
            if ids is not None:
                drive = drives * np.exp(2j * np.pi * TONES[ids] * (time - center))
                force = drive.real[ports] * SHARED_SIGNS / REFERENCE_Q
            return OMEGA * np.r_[state[5:], (force - stiffness @ state[:5] - damping * state[5:]) / mass]

        return solve_ivp(rhs, (0., duration), initial, method='DOP853', dense_output=True,
                         rtol=1e-10, atol=1e-12).sol

    waves, weights = waveforms(SHARED, SHARED_BUSES, SHARED_SIGNS, SQUARE_WINDOW)
    rms, _ = quadratic(waves, weights, DRIVES)
    times = np.linspace(DRIVE - SQUARE_WINDOW, DRIVE, 8193)
    for key in (2851, 3293):
        ids = np.array(np.unravel_index(key, (65,) * 3))
        solution = advance(np.zeros(10), DRIVE, DRIVE - SQUARE_WINDOW / 2, ids)
        measured = np.sqrt(trapezoid(solution(times)[5:].mean(axis=0) ** 2, times) / SQUARE_WINDOW)
        assert measured == pytest.approx(rms[key], abs=1e-7)
    case, = [row for row in adverse() if row['query'] == 2851 and row['prior'] == 3228
             and row['stage'] == 'receiver' and row['monitored']]
    center = DRIVE - (APERTURE + SPACING) / 2
    previous = advance(np.zeros(10), DRIVE, center, FOUR[1])(DRIVE)
    start = advance(previous, SLOT - DRIVE, center)(SLOT - DRIVE)
    gains = np.array([case[f'gain_{port}'] for port in range(3)])
    phase = np.array([case[f'us_{port}'] for port in range(3)])
    drive = DRIVES * gains * np.exp(2j * np.pi * TONES[FOUR[0]] * phase * 1e-6)
    trace = advance(start, DRIVE, center, FOUR[0], drive)
    for tap, name in enumerate(('early', 'late')):
        times = np.linspace(DRIVE - APERTURE, DRIVE, 2049) - (1 - tap) * SPACING
        measured = trapezoid(trace(times)[5:].mean(axis=0), times) / APERTURE
        assert measured + case[f'offset_{tap}'] == pytest.approx(case[name], abs=1e-7)


def test_only_fully_disjoint_keys_with_a_shared_output_can_pair():
    entries = np.array([[0, 7], [1, 7], [65 ** 2 + 65 + 1, 7], [65 ** 3 - 1, 9]])
    symbols, edges = candidates(entries)
    np.testing.assert_array_equal(edges, [[0, 2]])
    assert screen(symbols[edges])['cold'][0] > 0


def test_pairing_maximizes_count_before_margin_and_excludes_failed_edges():
    pytest.importorskip('networkx')
    entries = np.array([[0, 1], [1, 1], [2, 1], [3, 1]])
    edges = np.array([[0, 1], [1, 2], [2, 3], [0, 3]])
    scores = np.array([.02, .8, .03, -.01])
    allowed = np.ones(4, bool)
    np.testing.assert_array_equal(pairing(entries, edges, scores, allowed), [[0, 1], [2, 3]])
    allowed[0] = False
    np.testing.assert_array_equal(pairing(entries, edges, scores, allowed), [[1, 2]])


def test_physical_reader_uses_dimensions_only_and_negative_tail_is_required():
    pytest.importorskip('networkx')
    entries = np.array([[0, 7], [65 ** 2 + 65 + 1, 7], [65 ** 3 - 1, 9]])
    symbols, edges = candidates(entries)
    plan = compile_bank(entries, edges, screen(symbols[edges])['cold'])
    layout = restore(drawing(plan))
    assert len(layout) == 2 and plan == layout
    base = np.zeros(65 ** 3, int)
    output, hits = Detector(layout).truth(base)
    np.testing.assert_array_equal(np.flatnonzero(hits), entries[:, 0])
    np.testing.assert_array_equal(output[entries[:, 0]], entries[:, 1])
    np.testing.assert_array_equal(Detector(layout).read(symbols, base[:65 ** 2]), entries[:, 1])
    signed, _ = Detector(layout, 'signed').truth(base)
    assert signed[entries[1, 0]] == 0 and signed[0] == 7
    assert resources(layout, entries)['comparisons'] == 3
    traces = list(adverse_cases(layout, Detector(layout), base, output, (.05, .01)))
    assert len(traces) == 4 and {case['tail'] for case in traces} == {-1, 1}
    for case in traces:
        assert case['wrong'] == (case['result'] != output[case['query']])


def test_two_reads_and_opposed_thresholds_are_not_free():
    base = np.zeros(65 ** 2, int)
    for timed in (True, False):
        np.testing.assert_array_equal(probe_reader(base, timed)(FOUR), [43, 43, 0, 0])
    records = [dict(method=name, tokens=10, singles=2, attempts=5, wrong=0, discarded=2, windows=12)
               for name in ('prefix', 'taps', 'hybrid')]
    resources = [dict(bank='hybrid', keys=2, pickups=1, plates=6, references=1, opposed=1, straps=7, contacts=2)]
    _, estimates = costs(records, resources)
    warm = {item['method']: item for item in estimates if not item['qualify'] and item['path'] == 'aperture'}
    assert warm['hybrid']['extra_nj'] == pytest.approx(5 * .005)
    assert warm['taps']['extra_nj'] > 5 * 9
    assert warm['prefix']['extra_nj'] > 5
    assert warm['taps']['per_id_2_nj'] - warm['taps']['per_id_1_5_nj'] == pytest.approx(250.)