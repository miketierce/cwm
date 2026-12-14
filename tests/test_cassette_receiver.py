from itertools import product
from types import SimpleNamespace

import numpy as np
import pytest

from analysis.cassette_aperture import SHIFTS, pair, step_windows
from analysis.cassette_difference import budget as original
from analysis.cassette_linked import JOINT, LINKED, transitions
from analysis.cassette_receiver_programs import ARMS, digital, execute, receivers
from analysis.cassette_receiver_study import hold_ms
from analysis.cassette_selector import SEEDS, costs, select
from simulations.cassette_receiver import Receiver, arc, budget, corners, projections, transform
from simulations.cassette_timed_logic import MAJORITY, TRIPLES, Timing, intervals


BANK = SimpleNamespace(frequency=126e6 / 1199, quiet=0., timing=dict(frame=224, wait=22), window='F2:105000',
                       commands=[dict(path='plate', slot=slot, cycles=width) for slot, width in enumerate((106, 35, 39))])
SAMPLE = SimpleNamespace(lane=SimpleNamespace(cutoff=1.))
RATE = 781250.
DURATION = hold_ms(BANK.frequency, RATE, 0, 0)


def synthetic(echo=.07):
    current = np.ones((9, 4, 3, 2), complex) * [-1, 1]
    current[-1] *= np.array([.4, .4, .9])[:, None]
    fitted = current * echo * (1 + .3j)
    return Timing(current, fitted * 1.2, fitted, .15 + .02j)


def displaced(clock):
    def shifts(values):
        return np.stack([values[[0, -1]] * scale for scale in (.95, 1., 1.05)])

    return Timing(shifts(clock.current), shifts(clock.first), shifts(clock.fitted), clock.ratio)


def test_center_recovers_r62_and_charges_noise_before_retention():
    clock = synthetic()
    args = clock, BANK.frequency, BANK.quiet, SAMPLE.lane.cutoff, DURATION
    for spec, weights in ((Receiver(tolerance=0), [1 / 3]), (Receiver(), [.95 / 3, 1.05 / 3])):
        row = budget(*args, spec)[0]
        controls = [original(BANK, SAMPLE, clock, .25, weight)[0] for weight in weights]
        for key in ('early_mv', 'late_mv'):
            assert row[key] == pytest.approx(min(item[key] for item in controls))
    spec = Receiver(tolerance=0., tau_ms=10., error_mv=.01)
    row = budget(clock, BANK.frequency, .02, 1., DURATION, spec)[0]
    scores = []
    for retained in (np.exp(-DURATION / spec.tau_ms), 1.):
        old = original(BANK, SAMPLE, clock, .25, retained / 3)[0]
        scores.append(old['late_mv'] - .06 * (1 + retained / 3) - spec.error_mv / 3)
    assert row['late_mv'] == pytest.approx(min(scores))


def test_continuous_phase_enclosure_includes_interior_and_excludes_fictitious_replay():
    clock = synthetic()
    clock.current[-1] *= 1 + .9j
    row = budget(clock, BANK.frequency, .01, 1., DURATION, JOINT)[0]
    common, slip = np.meshgrid(*([np.exp(1j * np.deg2rad(np.linspace(-1, 1, 7)))] * 2))
    count = common.size
    combined = transform(clock, common.ravel(), slip.ravel(), np.full(count, .33))
    values, _ = intervals(combined, BANK.frequency, .25, .01, 1., 2)
    assert values[0, :count].min() >= row['early_mv'] - 1e-10
    assert values[1, count:].min() - .33 * (1. + .03) >= row['late_mv'] - 1e-10
    assert row['lower_mv'] <= row['replay_mv'] + 1e-10
    first, second, _, _, valid = corners(JOINT, DURATION)
    assert not valid.all()
    np.testing.assert_allclose(abs(first[valid]), 1.)
    np.testing.assert_allclose(abs(second[valid]), 1.)
    with pytest.raises(ValueError):
        arc(90)
    with pytest.raises(ValueError):
        corners(Receiver(tau_ms=0.), DURATION)


def test_single_post_edge_point_is_not_a_whole_cycle_or_a_zero():
    times = np.arange(240) / 1000
    signal = (np.arange(len(times)) == 100).astype(float)
    offsets = np.array(SHIFTS) / 1000
    points = step_windows(signal, times, 100., .1, True, np.array([0]), offsets)[:, 0]
    np.testing.assert_array_equal(points[:2], 0.)
    assert 0 < abs(points[2]) < .1
    with pytest.raises(ValueError, match='support'):
        step_windows(signal, times, 100., .1, True, np.array([20]), offsets)


def test_independent_windows_age_both_the_launch_and_history_once():
    clock = synthetic()
    shifted = displaced(clock)
    bits = TRIPLES[[0, 7, 2, 3]]
    drive = np.ones(bits.shape, complex)
    baseline = projections(clock, 2, bits, drive)
    for early, late in product(SHIFTS, repeat=2):
        actual = projections(pair(shifted, early, late), 2, bits, drive)
        np.testing.assert_allclose(actual, baseline * (1 + .05 * np.array([early, late])))
        assert hold_ms(BANK.frequency, RATE, early, late) == pytest.approx(DURATION + .00128 * (late - early))


def test_linked_carry_accepts_either_legal_instruction_not_an_arbitrary_preset():
    legal = np.zeros_like(LINKED)
    for before, after, update in product(range(8), range(8), (False, True)):
        left, right, carry = TRIPLES[before]
        output = (left + right + carry) >> 1 if update else carry
        legal[before, after] |= output == TRIPLES[after, 2]
    np.testing.assert_array_equal(LINKED, legal)
    assert LINKED.sum() == 40 and not LINKED[0, 3] and LINKED[1, 3]
    clock = synthetic()
    start, absolute, signed = transitions(clock, BANK.frequency, .01, 1., DURATION)
    assert start.shape == (2, 8) and absolute.shape == (2, 8, 8)
    assert np.all(absolute <= signed + 1e-10)
    row = budget(clock, BANK.frequency, .01, 1., DURATION, JOINT)[0]
    np.testing.assert_allclose(signed.min(axis=(1, 2)), [row['early_mv'], row['late_mv']])


def test_selector_never_needs_the_carry_or_changes_the_requested_truth():
    left, right, carry = TRIPLES.T
    for policy, start, enabled in product(('original', 'boundary', 'mixed'), (False, True), (False, True)):
        mask = select(policy, left, right, np.full(8, enabled), start)
        np.testing.assert_array_equal(mask[::2], mask[1::2])
        np.testing.assert_array_equal(np.where(mask, MAJORITY, carry), MAJORITY if enabled else carry)
    np.testing.assert_array_equal(np.flatnonzero(MAJORITY != carry), [1, 6])


def test_bad_keep_drives_the_next_stage_instead_of_the_reference_carry():
    fixed = synthetic(echo=0.)
    fixed.current[-1] = 0.
    first = np.zeros((1, 8), int)
    enabled = np.array([[False] + [True] * 7])
    program = first, first + 1, enabled, np.ones(1, int)
    assert digital(program).all()
    for policy in ('original', 'boundary', 'mixed'):
        mask = select(policy, first, first + 1, enabled, np.arange(8) == 0)
        data = first, first + 1, mask, program[-1]
        actual = execute(BANK, [displaced(fixed)], [fixed], RATE, SEEDS[0], data)
        chosen = actual[np.arange(8), (~mask).ravel().astype(int), ARMS.index('nominal')]
        np.testing.assert_array_equal(chosen, policy != 'original')


def test_matched_receiver_draws_and_electronic_costs():
    position, phase, retained, error = receivers(32, BANK.frequency, RATE, SEEDS[0])
    assert (position[:, :, 0] == 1).all() and (phase[:, :, 0] == 1).all()
    assert (retained[:, 0] == 1).all() and (error[:, 0] == 0).all()
    for arm in ('joint', 'low', 'high', 'high_full'):
        np.testing.assert_array_equal(position[:, :, ARMS.index(arm)], position[:, :, ARMS.index('aperture')])
    ledger = {row['policy']: row for row in costs(BANK, SEEDS[0])}
    for policy, row in ledger.items():
        assert row['projections'] == row['stages'] + row['holds']
        assert row['holds'] + row['rerouted'] == ledger['original']['holds']
        assert row['counter_ticks'] == 480 * 1199
        if policy == 'mixed':
            assert row['operand_xors'] == row['stages'] and 0 < row['holds'] < ledger['boundary']['holds']