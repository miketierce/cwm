import numpy as np
import pytest

from analysis.cassette_clock_envelope import STEPS, clock_test, cover_intervals, envelope, quantize
from analysis.cassette_crossing import events
from analysis.cassette_event_bank import SHORT, curve_map, owners, ports, query_motion, row_events
from analysis.cassette_event_service import event_bill, resources
from analysis.cassette_magnitude import FOUR, SHARED
from simulations.cassette_crossing import (
    REVISED, RISING, TURNED, WINDOW, candidates, certified, components, history_bound, maxima, motion, retained, rival, sample,
)
from simulations.cassette_magnitude import APERTURE, SHARED_BUSES, SHARED_SIGNS, SPACING, timed_reads


def test_continuous_motion_recovers_both_frozen_apertures():
    nodes, weights = np.polynomial.legendre.leggauss(16)
    taps, _ = timed_reads(SHARED)
    for index, sign in enumerate((-1, 1)):
        offsets = (SPACING * sign + APERTURE * nodes) / 2
        waveform = motion(SHARED, SHARED_BUSES, SHARED_SIGNS, offsets)
        np.testing.assert_allclose(waveform @ (weights / 2), taps[:, :, index], atol=1e-10, rtol=0)
    with pytest.raises(ValueError):
        motion(SHARED, SHARED_BUSES, SHARED_SIGNS, [WINDOW])


def test_endpoint_and_interpolation_bounds_hold_between_samples():
    terms = components(SHARED, SHARED_BUSES, SHARED_SIGNS, WINDOW)
    field, _, error = sample(terms, TURNED, 32)
    denser, _, _ = sample(terms, TURNED, 2048)
    probes = np.array([[0, 43, 56], [0, 49, 43], [0, 50, 43], [1, 43, 56], [64, 64, 64]])
    original = maxima(field.real)
    coarse = maxima(field.real, probes)
    np.testing.assert_allclose(original[np.ravel_multi_index(probes.T, (65,) * 3)], coarse)
    fine = maxima(denser.real, probes)
    assert np.all((fine >= coarse - 1e-12) & (fine <= coarse + error))
    assert (fine > coarse + 1e-6).any()
    ramp = np.zeros((3, 2, 4))
    ramp[0, 0, 0], ramp[0, 1, -1] = 1., 2.
    np.testing.assert_array_equal(maxima(ramp), [1.] * 4 + [2.] * 4)


def test_different_hit_times_do_not_require_a_digital_prefix_gate():
    terms = components(SHARED, SHARED_BUSES, SHARED_SIGNS, WINDOW)
    first, = events(terms, TURNED, FOUR[0], REVISED)
    second, = events(terms, TURNED, FOUR[1], REVISED)
    assert second['end_us'] < 0 < first['start_us']
    for ids in (*FOUR[2:], [0, 50, 43], [1, 43, 56]):
        assert not list(events(terms, TURNED, ids, REVISED))


def test_rival_excludes_both_owners_including_shared_coordinates_and_ties():
    rng = np.random.default_rng(128)
    scores = rng.integers(-10, 10, size=(3, 5, 17)).astype(float)
    triples = np.indices((5,) * 3).reshape(3, -1).T
    full = scores[np.arange(3), triples].sum(axis=1)
    for members in (triples[[0]], triples[[0, 1]], triples[full.max(axis=1).argsort()[-2:]]):
        maximum, ids, tick = rival(scores, members)
        mask = np.ones(len(triples), bool)
        mask[np.ravel_multi_index(members.T, (5,) * 3)] = False
        assert full[mask].max() == maximum == scores[np.arange(3), ids, tick].sum()
        assert not any(np.array_equal(ids, member) for member in members)


def test_candidate_pruning_is_label_free_and_history_bound_covers_a_real_prior():
    terms = components(SHARED, SHARED_BUSES, SHARED_SIGNS, WINDOW)
    field, offsets, pad = sample(terms, TURNED, 256)
    peaks = maxima(field.real)
    hits, uncertain = candidates(field, pad, REVISED)
    np.testing.assert_array_equal(hits, np.flatnonzero(peaks > REVISED))
    assert not len(uncertain)
    memory = history_bound(terms, TURNED)
    for key in FOUR:
        previous, _ = retained(SHARED, SHARED_BUSES, SHARED_SIGNS, TURNED, key, offsets)
        assert abs(previous).max() < memory
    check = certified(field, FOUR[:2], REVISED, pad, memory, None)
    assert check['passing'] == 2 and check['hit'] >= check['dwell'] > 0
    assert check['reject'] > 0 and check['tick'] in range(257)


def test_frozen_orientations_recover_their_roles_without_using_hit_labels():
    for parts in ((2112, 2140, 2686), (2112, 2392, 2140, 2686), (2615, 2069, 2140, 2178, 2077, 2052)):
        terms = components(parts, *ports(parts), WINDOW)
        hits, field, pad = row_events(terms, RISING, .77 * 3 / len(parts), WINDOW)
        dense = maxima(field.real)
        assert np.all(dense[hits] + pad > .77 * 3 / len(parts))
        assert np.all(np.isin(np.flatnonzero(dense > .77 * 3 / len(parts)), hits))
        assert len(owners(parts)) == (1 if len(parts) == 3 else 2)


def test_whole_bank_adverse_signal_uses_one_fixed_launch_for_the_entire_gate():
    parts = (2615, 2069, 2140, 2178, 2077, 2052)
    query = np.array([5, 51, 43])
    drive = RISING * [.9, 1.1, .9] * np.exp(1j * np.array([.05, -.07, .03]))
    for width in (SHORT, WINDOW):
        terms = components(parts, *ports(parts), width)
        reduced = terms[0], terms[1][np.arange(3), query], terms[2][np.arange(3), query]
        trace, pad = query_motion(reduced, query, drive, width, 128)
        field, _, _ = sample(terms, drive, 1024, width)
        dense = field.real[np.arange(3), query].sum(axis=0)
        np.testing.assert_allclose(trace, dense[::8], atol=1e-11)
        assert trace.max() <= dense.max() + 1e-12 and trace.max() + pad >= dense.max()


def test_no_spliced_rivals_in_a_dwell_impossibility_certificate():
    traces = np.array([[2., 2., 2., -1., -1.], [-1., -1., 2., 2., 2.]])
    assert np.all(traces.max(axis=0) > 0)
    margins, _ = cover_intervals(traces, 1., 1.5)
    assert len(margins) == 3 and margins.min() < 0
    margins, rivals = cover_intervals(np.vstack((traces, np.ones(5))), 1., 1.5)
    assert margins.min() > 0 and 2 in rivals


def test_clock_bounds_contain_every_cold_input_without_using_query_as_reference():
    parts = (2615, 2069, 2140, 2178, 2077, 2052)
    field, _, _ = sample(components(parts, *ports(parts), WINDOW), RISING, 8)
    allowed = owners(parts)
    needed, available, rivals, _ = envelope(field, allowed, .02)
    for tick, scores in enumerate(field.real.transpose(2, 0, 1)):
        total = scores[0, :, None, None] + scores[1, :, None] + scores[2]
        assert np.all(total[tuple(allowed.T)] >= available[:, tick])
        total[tuple(allowed.T)] = -np.inf
        assert np.isfinite(total[tuple(rivals[tick])])
        assert total.max() <= needed[tick]


def test_quantized_guard_only_increases_and_omitted_keys_fall_back():
    levels = np.array([0., .2, .5, .9999])
    assert np.all((quantize(levels) > levels) & (quantize(levels) <= levels + 1 / STEPS))
    with pytest.raises(ValueError):
        quantize(np.array([2.]))
    layout = [((2112, 2140, 2686), 57), ((2392, 2140, 2686), 57)]
    details, clocks = clock_test(layout)
    assert all(row['rounded_min'] <= row['shared_min'] for row in details)
    level = {3: np.array([row['code'] for row in clocks]) / STEPS}
    fallback = np.full(65 ** 3, 58)
    retained = [row['row'] for row in details if row['rounded_min'] > 0]
    output = curve_map(layout, level, retained, fallback)
    assert (output != fallback).sum() == len(retained)
    np.testing.assert_array_equal(curve_map(layout, level, [], fallback), fallback)


def test_pulse_detector_and_reference_are_charged_on_misses_and_qualification():
    parts = resources('clock', [((2112, 2140, 2686), 57), ((2615, 2069, 2140, 2178, 2077, 2052), 52)])
    row = dict(method='clock', singles=2, attempts=5, discarded=2, windows=12, tokens=10, wrong=0)
    result = event_bill(row, parts, 'gate')
    assert parts['keys'] == 3 and parts['pickups'] == 2
    assert result['updates'] == 5 * 129 * 2 * 2
    assert result['acquisition_nj'] == pytest.approx(.09)
    assert result['flag_nj'] == pytest.approx(.03)
    assert event_bill(row, parts, 'gate', True)['slots'] == 70
    free = event_bill(row, parts, 'free_clock')
    assert result['helper_bytes'] - free['helper_bytes'] == 4 * 129
    assert result['operations'] - free['operations'] == 5 * (129 * 4 - 2)
    assert result['per_id_2_nj'] - result['per_id_1_5_nj'] == pytest.approx(250.)