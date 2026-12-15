import numpy as np
from scipy.linalg import expm

from simulations.cassette_delay_compare import (
    ALLOWANCE, DRIVE, HIGH, LEVEL, LOW, TONES, WINDOW, bounds, integrals, measured, motion, screen, sequence, solution,
    tails, witnesses,
)
from simulations.cassette_fixed_rom import REFERENCE_Q, SLOT, drawings
from simulations.cassette_joint_rom import OMEGA, junction


def test_mean_and_residual_power_match_explicit_real_waveforms():
    model = solution()
    signed, radius = measured(model)
    np.testing.assert_array_equal(radius.diagonal(), 0.)
    nodes, weights = np.polynomial.legendre.leggauss(16)
    offsets = np.arange(128)[:, None] + (nodes + 1) / 2
    times = DRIVE - WINDOW + offsets.ravel() * (WINDOW / len(offsets))
    real = motion(model, times).real
    mass = np.tile(weights, len(offsets)) / (2 * len(offsets))
    for first, second in ((0, 1), (10, 42), (64, 63), (2, 2)):
        signal = real[first] - real[second]
        np.testing.assert_allclose(signed[first, second], abs(signal @ mass), atol=1e-11)
        np.testing.assert_allclose(radius[first, second], np.sqrt(2 * (signal ** 2 @ mass)), atol=1e-11)
    np.testing.assert_allclose(real[1] + real[4] - real[4] - real[1], 0., atol=1e-15)


def test_direct_tones_are_a_strong_control_before_any_mechanical_filter():
    equal, unequal = bounds(np.ones(len(TONES)), np.zeros(len(TONES)), 0.)
    assert equal.max() < LEVEL < unequal[~np.eye(len(TONES), dtype=bool)].min()


def test_guard_contains_legitimate_adverse_inputs_even_with_transients():
    model = solution()
    transient, prior = tails(model)
    equal, unequal = bounds(65 * model[1], 65 * transient, 65 * prior)
    times = DRIVE - WINDOW + (np.arange(16384) + .5) * WINDOW / 16384
    waves = 65 * motion(model, times)
    phases = np.exp(2j * np.pi * TONES * .25e-6)
    for left, right in ((0, 0), (64, 64), (2, 5), (29, 30)):
        actual = (HIGH * phases[left] * waves[left] - LOW * phases[right].conjugate() * waves[right]).real
        score = np.sqrt(2 * np.mean(actual ** 2))
        if left == right:
            assert score < equal[left]
        else:
            assert score > unequal[left, right]


def test_native_can_hide_a_change_and_amplified_can_miss_an_equality():
    model = solution()
    same, changed, adverse, dead = witnesses(model)
    assert same['left'] == same['right'] and changed['left'] != changed['right']
    assert same['measured'] == changed['measured'] < changed['threshold']
    assert max(abs(row['offset']) for row in (same, changed)) <= ALLOWANCE + 1e-14
    assert adverse['left'] == adverse['right'] and adverse['measured'] > LEVEL
    assert dead['measured'] == 0 and dead['left'] != dead['right']
    native, amplified = screen('junction', model)
    assert native['signed_missed'] == amplified['safe_changes'] == 65 * 64
    assert amplified['different_lower'] > LEVEL
    assert not amplified['missed'] and not amplified['false']


def test_low_q_separates_both_classes_and_retains_earlier_motion():
    model = solution(quality=150.)
    _, guarded = screen('q150', model)
    assert guarded['equal_upper'] < LEVEL < guarded['different_lower']
    first = LOW * np.exp(2j * np.pi * TONES * .25e-6)
    second = HIGH * np.exp(-2j * np.pi * TONES * .25e-6)
    ids = np.array([7, 12, 12])
    result = sequence(model, integrals(model[0]), ids, 1, 2, first, second)
    count = len(TONES)
    mass, damping, stiffness = junction(drawings(), quality=150.)
    size = 2 * count
    generator = np.zeros((size + 4, size + 4))
    generator[:count, count:size] = np.eye(count)
    generator[count:size, :count] = -stiffness / mass[:, None]
    generator[count:size, count:size] = -np.diag(damping / mass)
    coast = expm(generator[:size, :size] * OMEGA * (SLOT - DRIVE + .001))
    state = np.zeros(size)
    steps = 2048
    for index, (current, prior) in enumerate(zip(ids[1:], ids)):
        frequency = np.diag(2 * np.pi * TONES[[current, prior]] / OMEGA)
        generator[count:size, size:size + 2] = np.array([1., -1.]) / (mass[:, None] * REFERENCE_Q)
        generator[size:size + 2, -2:] = -frequency
        generator[-2:, size:size + 2] = frequency
        force = np.array([first[current], second[prior]])
        initial = np.r_[state, force.real, force.imag]
        delta = WINDOW / steps
        sample = expm(generator * OMEGA * (DRIVE - WINDOW + delta / 2)) @ initial
        advance = expm(generator * OMEGA * delta)
        total = 0.
        for _ in range(steps):
            total += sample[count:size].mean() ** 2
            sample = advance @ sample
        np.testing.assert_allclose(result[index], np.sqrt(2 * total / steps), atol=1e-7, rtol=0)
        state = coast @ (expm(generator * OMEGA * DRIVE) @ initial)[:size]