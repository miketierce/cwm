from itertools import product

import numpy as np
import pytest
from scipy.integrate import solve_ivp, trapezoid

from analysis.cassette_joint_rom import (
    MODES, bank, drawing, group_rows, incompatible, ownership, pooling_limit, read_drawing, reference_check,
    referenced_witness, split_failed,
)
from analysis.cassette_joint_service import JointReader, junction_bill
from simulations.cassette_fixed_rom import DRIVE, REFERENCE_Q, SLOT, TONES, drawings
from simulations.cassette_joint_rom import (
    APERTURE, OMEGA, SPRING, extreme, firing, junction, relative_scores, response, selected, separation, strongest_other,
)


def test_force_balanced_junction_dissipates_without_creating_motion():
    plates = drawings()[[46, 43, 1]]
    mass, damping, stiffness = junction(plates)
    independent = junction(plates, spring=0.)[2]
    delta = stiffness - independent
    displacement = np.array([-.2, .1, .7])
    np.testing.assert_allclose(delta @ displacement, SPRING / REFERENCE_Q * (displacement - displacement.mean()))
    np.testing.assert_allclose(delta.sum(axis=0), 0., atol=1e-15)
    assert np.linalg.eigvalsh(stiffness).min() > 0
    velocity = np.array([.4, .3, -.8])
    acceleration = -(stiffness @ displacement + damping * velocity) / mass
    power = (mass * acceleration + stiffness @ displacement) @ velocity
    assert power == pytest.approx(-damping @ velocity ** 2) and power < 0
    with pytest.raises(ValueError):
        junction(plates, spring=-1.)


def test_wrong_triple_search_matches_exhaustive_including_multiple_substitutions():
    rng = np.random.default_rng(121)
    scores = rng.normal(size=(20, 3, 5))
    keys = rng.integers(5, size=(len(scores), 3))
    rival, choices = strongest_other(scores, keys)
    assert np.any((keys != choices).all(axis=1))
    for matrix, key, value in zip(scores, keys, rival):
        assert value == pytest.approx(max(matrix[0, first] + matrix[1, second] + matrix[2, third]
                                          for first, second, third in np.ndindex(5, 5, 5)
                                          if (first, second, third) != tuple(key)))


def test_one_physical_aperture_matches_real_forces_and_retained_motion():
    keys = np.array([[46, 43, 1]])
    sides = drawings()[keys[0]]
    field, residual = response(sides, spring=1.)
    mass, damping, stiffness = junction(sides, spring=1.)
    center = DRIVE - APERTURE / 2

    def integrate(initial, ids, duration):
        def rhs(time, state):
            force = 0. if ids is None else np.cos(2 * np.pi * TONES[ids] * (time - center)) / REFERENCE_Q
            acceleration = (force - stiffness @ state[:3] - damping * state[3:]) / mass
            return OMEGA * np.concatenate((state[3:], acceleration))

        return solve_ivp(rhs, (0., duration), initial, method='DOP853', rtol=1e-10, atol=1e-12, dense_output=True).sol

    start = np.zeros(6)
    first = integrate(start, keys[0], DRIVE)
    times = np.linspace(DRIVE - APERTURE, DRIVE, 2049)
    actual = trapezoid(first(times)[3:].mean(axis=0), times) / APERTURE
    assert actual == pytest.approx(selected(field.real, keys)[0], abs=1e-7)
    warm = integrate(first(DRIVE), None, SLOT - DRIVE)(SLOT - DRIVE)
    changed = np.array([[45, 43, 1]])
    second = integrate(warm, changed[0], DRIVE)
    observed = trapezoid(second(times)[3:].mean(axis=0), times) / APERTURE
    assert abs(observed - selected(field.real, changed)[0]) <= residual[0] + 1e-7


def test_grouping_preserves_every_connection_including_odd_sizes():
    for size in range(1, 20):
        sides = np.column_stack((np.arange(size), np.ones((size, 2), int)))
        for mode in MODES:
            groups = list(group_rows(sides, np.full(size, 57), mode))
            assert sorted(first for parts, _ in groups for first in parts[:-2]) == list(range(size))
            assert all(tuple(ports[-2:]) == (1, 1) and output == 57 for ports, output in groups)
            if mode == 'spaced':
                assert all(abs(ports[1] - ports[0]) >= size // 2 for ports, _ in groups if len(ports) == 4)


def test_exchange_certificate_applies_only_if_both_crossed_keys_are_forbidden():
    left, right = (0, 1, 2), (1, 0, 2)
    crossed = incompatible(left, right, {left, right})
    assert crossed == ((1, 1, 2), (0, 0, 2))
    assert incompatible(left, right, {left, right, crossed[0]}) is None
    entries = np.array([[67, 1], [4227, 1], [0, 2]])
    assert sum(row['minimum_rows'] for row in pooling_limit(entries)) == 3


def test_pooling_reads_one_mean_and_preserves_the_last_two_buses():
    plates = drawings()[[46, 20, 43, 1]]
    groups = [(tuple(plates), 57)]
    allowed = ownership(groups)
    np.testing.assert_array_equal(np.flatnonzero(allowed[0, 0]), [20, 46])
    shared, _, widths = bank(groups, spring=0.)
    singles, _ = response(np.repeat(plates[:, None], 3, axis=1), spring=0.)
    np.testing.assert_allclose(shared[0, 0], .75 * (singles[0, 0] + singles[1, 0]), atol=1e-11)
    np.testing.assert_allclose(shared[0, 1:], .75 * singles[2:, 0], atol=1e-11)
    normal, _ = response(plates)
    switched, _ = response(plates[[1, 0, 2, 3]])
    np.testing.assert_allclose(normal, switched, atol=1e-10)
    assert widths[0] == 4


def test_one_threshold_matches_all_explicit_scores_and_reachable_phase_endpoints():
    groups = [(tuple(drawings()[[46, 20, 43, 1]]), 57)]
    field, _, _ = bank(groups)
    allowed = ownership(groups)
    values = field[0].real
    explicit = values[0, :, None, None] + values[1, :, None] + values[2]
    for threshold in (.2, .6, .8):
        np.testing.assert_array_equal(firing(values, threshold), np.flatnonzero(explicit > threshold))
    lower, upper, desired, rival = separation(field, np.zeros(1), allowed, .25)
    for maximizing, triple, endpoint in ((False, desired[0], lower[0]), (True, rival[0], upper[0])):
        gains, angles, offset = extreme(field[0], triple, .25, maximizing)
        assert np.all(abs(angles) <= 2 * np.pi * TONES[triple] * .25e-6)
        value = field[0, np.arange(3), triple]
        assert (value * gains * np.exp(1j * angles)).real.sum() + offset == pytest.approx(endpoint)


def test_level_reference_uses_same_gains_as_the_query_not_an_independent_corner():
    field = np.array([.31, .23, -.03], complex)[None, :, None] * np.ones(65)
    threshold = np.array([.77])
    corners = []
    for gains in product((.9, 1.1), repeat=3):
        for transfer in product((.95, 1.05), repeat=3):
            for bias in (.99, 1.01):
                signal = (field[0, :, 0].real * gains * transfer).sum()
                corners.append(signal - np.mean(gains) * threshold[0] * bias)
    for maximize, expected in ((False, min(corners)), (True, max(corners))):
        result = relative_scores(field, threshold, 0., .05, .01, maximize)
        np.testing.assert_allclose(result.sum(axis=1), expected, atol=1e-12)


def test_split_preserves_key_values_and_shared_reference_corners_are_attainable():
    initial = [(tuple(drawings()[[46, 20, 43, 1]]), 57), (tuple(drawings()[[59, 1, 57]]), 46)]
    groups = list(split_failed(initial, [False, True]))
    assert len(groups) == 3 and list(read_drawing(list(drawing(groups)))) == groups
    assert groups[0][0][1:] == groups[1][0][1:] and groups[0][1] == groups[1][1] == 57
    solution = bank(groups)
    report, valid = reference_check(groups, solution, .02, .01)
    assert valid.all()
    base = np.zeros(65 ** 3, int)
    expected = base.copy()
    expected[[197146, 87296, 249397]] = [57, 57, 46]
    for maximize in (False, True):
        row = referenced_witness(solution, np.array([57, 57, 46]), base, expected, report, maximize)
        assert row['margin'] > 0 and not row['wrong']


def test_joint_service_uses_the_signed_sum_before_threshold_and_bills_every_pickup():
    field = np.zeros((2, 3, 65), complex)
    field[0, :, 0] = [.4, .4, -.1]
    field[1, :, 1] = [.4, .4, .1]
    reader = JointReader((field,), np.array([.77, .77]), np.array([7, 9]), np.ones(65 ** 2, int))
    np.testing.assert_array_equal(reader.query(np.array([[0, 0, 0], [1, 1, 1], [0, 1, 0]])), [1, 9, 1])
    hardware = dict(pickups=2, keys=3, plates=7, references=2, straps=14, contacts=4)
    row = dict(method='test', tokens=10, singles=2, attempts=5, wrong=0, discarded=2, windows=12)
    warm = junction_bill(row, hardware, 'aperture', True)
    cold = junction_bill(row, hardware, 'awake', True, True)
    assert warm['reference_updates'] == 10 and cold['reference_updates'] == 140
    assert warm['acquisition_nj'] == pytest.approx(.01) and cold['acquisition_nj'] == 140.
    assert warm['per_id_2_nj'] - warm['per_id_1_5_nj'] == pytest.approx(250.)
    assert junction_bill(row, hardware, 'wired', False)['drive_nj'] == 0