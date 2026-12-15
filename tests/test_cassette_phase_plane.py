import numpy as np
import pytest
from scipy.linalg import expm

from analysis.cassette_early_read import JITTER, TIME, examine, lines, meter, replay_trials
from analysis.cassette_event_bank import owners, ports
from analysis.cassette_exception import SIZE, frozen
from analysis.cassette_phase_plane import collisions, layout_rows, replay_witnesses, snapshot
from analysis.cassette_phase_plane_study import phase_bill
from analysis.cassette_phase_window import ANGLES, margins, support
from analysis.cassette_rom_service import address, direct
from simulations.cassette_crossing import DWELL, RISING, WINDOW
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, REFERENCE_Q, TONES
from simulations.cassette_joint_rom import OMEGA, junction
from simulations.cassette_phase_plane import aperture, direction, full_state, observe, plane


@pytest.mark.parametrize('parts', [(2012, 2121, 2504, 2686), (2012, 2582, 2077, 2005, 2178, 2012)])
def test_displacement_has_zero_initial_condition_and_derivative_is_velocity(parts):
    terms = plane(parts, *ports(parts))
    center = DRIVE - WINDOW / 2
    for _, steady, free in terms:
        initial = steady * np.exp(-2j * np.pi * TONES * center) + free.sum(axis=2)
        np.testing.assert_allclose(initial, 0., atol=1e-11)
    offsets = np.linspace(-4e-6, 4e-6, 7)
    step = 1e-10
    derivative = (observe(terms, offsets + step)[0] - observe(terms, offsets - step)[0]) / (2 * step)
    np.testing.assert_allclose(-derivative / OMEGA, observe(terms, offsets, RISING)[1], atol=1e-8, rtol=1e-7)


def test_snapshot_reports_extrema_on_opposite_sides_of_the_key_mask():
    parts = (2012, 2582, 2077, 2005, 2178, 2012)
    intended = address(owners(parts))
    for record in snapshot(parts, 564):
        assert record['weakest'] in intended and record['rival'] not in intended
        assert (record['missed'] == 0) == (record['min_hit'] > record['threshold'])
        assert (record['false'] == 0) == (record['max_wrong'] <= record['threshold'])


def real_source(parts, key, gain, phase, transfer, duration):
    """Direct real spring system with three sinusoid generators and two integrating meters."""
    mass, damping, stiffness = junction(parts)
    buses, signs = ports(parts)
    active = np.array(buses)
    center = DRIVE - WINDOW / 2
    frequency = 2 * np.pi * TONES[np.array(np.unravel_index(key, (SIZE,) * 3))]
    count = len(parts)
    end = 2 * count
    generator = np.zeros((end + 8, end + 8))
    generator[:count, count:end] = np.eye(count)
    generator[count:end, :count] = -stiffness / mass[:, None]
    generator[count:end, count:end] = -np.diag(damping / mass)
    generator[count + np.arange(count), end + active] = signs * (gain * transfer)[active] / (mass * REFERENCE_Q)
    generator[end:end + 3, end + 3:end + 6] = np.diag(frequency / OMEGA)
    generator[end + 3:end + 6, end:end + 3] = -np.diag(frequency / OMEGA)
    generator[-2, :count] = -1 / count
    generator[-1, count:end] = 1 / count
    angles = phase - frequency * center
    initial = np.r_[np.zeros(end), np.sin(angles), np.cos(angles), 0., 0.]
    start = expm(generator * (OMEGA * (center - duration / 2))) @ initial
    if duration == 0.:
        return generator[-2:] @ start
    start[-2:] = 0.
    return (expm(generator * (OMEGA * duration)) @ start)[-2:] / (OMEGA * duration)


def test_both_answers_can_have_same_measured_pair_and_monitor():
    layout = layout_rows()
    _, rom, _ = frozen()
    examples = list(collisions(layout, np.tile(rom['direct2'], SIZE), direct(rom)[0]))
    assert len(examples) == 8
    for first, second in zip(examples[::2], examples[1::2]):
        assert first['expected'] != second['expected']
        for name in ('monitor', 'measured_d', 'measured_v'):
            assert first[name] == pytest.approx(second[name], abs=1e-14)
        for record in (first, second):
            gain, delay, transfer = (np.array([record[f'{name}_{bus}'] for bus in range(3)])
                                     for name in ('gain', 'delay_us', 'transfer'))
            assert (.9 <= gain).all() and (gain <= 1.1).all() and abs(delay).max() <= .25
            assert (.98 <= transfer).all() and (transfer <= 1.02).all() and .99 <= record['bias'] <= 1.01
            ids = np.array(np.unravel_index(record['query'], (SIZE,) * 3))
            phase = 2 * np.pi * TONES[ids] * delay * 1e-6
            raw = real_source(layout[record['row']][0], record['query'], gain, phase, transfer,
                              DWELL if record['mode'] == 'mean' else 0.)
            error = [record['offset_d'], record['offset_v']]
            assert max(map(abs, error)) < ALLOWANCE
            np.testing.assert_allclose(raw + error, [record['measured_d'], record['measured_v']], atol=1e-9, rtol=0)


def test_direction_uses_both_signs_and_ignores_an_uncertain_zero():
    np.testing.assert_array_equal(direction(np.array([[.3, .3, -.3, -.3, 0., .01], [.3, -.3, .3, -.3, .3, .4]])),
                                  [1, -1, -1, 1, 0, 0])
    peaks, examples = replay_witnesses(layout_rows())
    assert len(peaks) == 8 and len(examples) == 250
    assert all(np.ndim(row['opposed']) == 0 for row in examples)
    assert direction(np.array([.3, -.01]), [.02, 0.]) == -1
    assert all(row['off_v'] > row['on_v'] for row in examples)
    assert 0 < sum(row['reliable'] for row in examples) < 250


def test_finite_aperture_honors_gate_origin_and_bounds_clock_displacement():
    parts = (2012, 2582, 2077, 2005, 2178, 2012)
    terms = plane(parts, *ports(parts))
    values, _, pad = meter(parts)
    nodes, weights = np.polynomial.legendre.leggauss(12)
    quadrature = observe(terms, TIME + nodes * DWELL / 2) @ (weights / 2)
    np.testing.assert_allclose(values[:, :, 1], quadrature[1], atol=1e-11)
    between = observe(aperture(terms), TIME + np.array([-.5, .5]) * JITTER)[1]
    error = abs(between - (values[:, :, 1:] + values[:, :, :-1]) / 2)
    assert error.max(axis=1).sum(axis=0).max() <= pad


def test_signed_aperture_resolves_all_four_keys_and_the_old_competitors():
    layout = layout_rows()
    chosen = [layout[index] for index in (252, 564)]
    _, rom, _ = frozen()
    base = np.tile(rom['direct2'], SIZE)
    expected, _ = direct(rom)
    summary, details, selected, output = examine(chosen, base, expected)
    assert selected == [0, 1] and not summary['missed'] and not summary['false']
    assert len(details) == 3 and min(row['guarded_margin'] for row in details) > 0
    for parts, strap in chosen:
        field = observe(aperture(plane(parts, *ports(parts))), [TIME])[:, :, :, 0].real
        velocity = full_state(field)[1]
        hits = np.logical_or.reduce([sign * velocity > level for sign, level in lines(len(parts))])
        np.testing.assert_array_equal(np.flatnonzero(hits), np.sort(address(owners(parts))))
        assert (output[hits] == strap).all()
    trials = list(replay_trials(layout, list(collisions(layout, base, expected))))
    assert len(trials) == 258 and all(row['margin'] > 0 for row in trials)


def test_angle_bounds_guard_the_entire_radius_and_keep_the_branch_time_common():
    parts = (2012, 2582, 2077, 2005, 2178, 2012)
    field = observe(aperture(plane(parts, *ports(parts))), [0., TIME])
    members = owners(parts)
    high, low = support(field, members, np.full(2, ALLOWANCE))
    for tick in range(2):
        radius = np.hypot(*full_state(field[:, :, :, tick].real))
        assert (radius[address(members)] >= low[:, tick].max(axis=1)).all()
        radius[address(members)] = 0.
        assert radius.max() <= high[tick].max() / np.cos(np.pi / ANGLES)
    for name, tick, gap, angles in margins(high, low, True):
        assert tick == gap.argmax() and gap[0] < 0
        if name == 'velocity':
            assert tick == 1 and gap[tick] > 0
            np.testing.assert_array_equal(angles, [ANGLES * 3 // 4, ANGLES // 4])


def test_energy_counts_all_comparisons_and_both_channels_including_empty_slots():
    row = dict(method='early', tokens=10, singles=2, attempts=5, windows=12, discarded=2, wrong=0)
    parts = dict(pickups=3, references=4, straps=21, plates=13, contacts=8, opposed=1)
    early = phase_bill(row, parts, 'aperture', False)
    assert early['helper_bytes'] == SIZE ** 2 + 3 + 8
    assert early['acquisition_nj'] == pytest.approx(.00375)
    assert early['logic_nj'] == pytest.approx(.025)
    assert early['drive_nj'] == pytest.approx(60.)
    double = phase_bill(dict(row, method='radius_equal_work'), dict(parts, references=3), 'awake', True)
    assert double['slots'] == 70 and double['meters'] == 6
    assert double['acquisition_nj'] == pytest.approx(420.)
    assert double['logic_nj'] == pytest.approx(1.05)
    assert double['per_id_2_nj'] - double['per_id_1_5_nj'] == pytest.approx(250.)