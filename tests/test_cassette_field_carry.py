from itertools import product
from types import SimpleNamespace

import numpy as np
import pytest

from analysis.cassette_difference import WEIGHTS, budget, combine, literal
from analysis.cassette_difference_programs import ARMS, cascade, cost, inputs, reference
from analysis.cassette_field_carry import digital_check
from analysis.cassette_quiet_programs import digital_check as digital_compare
from analysis.cassette_quiet_study import Response, history_cost
from analysis.cassette_timed_programs import TimedField
from analysis.cassette_unread import digital_check as digital_nine, interference, margins
from analysis.cassette_unread_programs import execute
from analysis.cassette_window_logic import ENDS, rank
from simulations.cassette_field_carry import BITS, METHOD, by_age, clearance, depth, witness as byte_witness
from simulations.cassette_quiet_carry import HOLD, QuietField, encode
from simulations.cassette_timed_logic import MAJORITY, TRIPLES, intervals, timing, witness


BANK = SimpleNamespace(frequency=126e6 / 1199, window='F2:105000', quiet=0., timing=dict(frame=224, wait=22),
                       commands=[dict(path='plate', cycles=cycles, slot=index)
                                 for index, cycles in enumerate((106, 35, 39))])
LANE = SimpleNamespace(cutoff=1., decay=.17 + .03j, axis=1.)


def sample():
    now = np.ones((4, 3, 2), complex) * np.array([-1, 1]) * (1j ** np.arange(4))[:, None, None]
    return SimpleNamespace(lane=LANE, maps={METHOD: np.stack((now, now * (.1 + .03j)))})


def response(slots=3, decay=.13 + .04j, echo=.08):
    last = np.ones((9, 4, slots, 2), complex) * [-1, 1]
    if slots == 3:
        last[-1] *= np.array([.4, .4, .7])[:, None]
    first = last[0] * echo
    coast = .95 + .02j
    older = first * (coast ** np.arange(17))[:, None, None, None]
    older[::2] *= 1.2
    return Response(last, older, np.ones((17, slots), bool), first, decay, coast)


def test_digital_recurrences_cover_all_byte_and_nine_bit_inputs():
    assert digital_check() == 131072
    assert digital_compare() == 65536
    assert digital_nine() == 524288
    np.testing.assert_array_equal(encode(0x55, 0xaa, 1), [1] + [HOLD] * 8)
    np.testing.assert_array_equal(encode(0x55, 0x55, 0), [0] + [1, 0] * 4)
    for bad in ((-1, 1, 0), (0, 256, 1), (1, 2, 2)):
        with pytest.raises(ValueError, match='bytes'):
            encode(*bad)


def test_complementary_pair_budget_matches_all_short_suffixes():
    item = sample()
    values = by_age(item, 0)[0, :, :2].real
    bound = clearance(BANK, item, (0, 1), 0, 0.)
    for length in range(5):
        brute = min(sum(min(.9 * values[age, slot, bit ^ slot], 1.1 * values[age, slot, bit ^ slot])
                        for age, bit in enumerate(bits) for slot in (0, 1)) for bits in product((0, 1), repeat=length))
        assert bound.ties[0, 1, length] == pytest.approx(brute)
    assert depth(np.array([.2, .1, 0., 1.])) == 1
    assert depth(np.array([-1., 1.])) == -1
    assert depth(bound.slack.min(axis=(0, 1))) == 0
    history = byte_witness(BANK, item, (0, 1), 0, 0., 0, 1, 1)
    assert history[-1]['expected'] and not history[-1]['positive']
    assert history[-1]['first'] != history[-1]['second']


def test_quiet_commands_keep_an_opposite_sign_until_the_overwrite():
    pulse = np.ones((1, 2))
    values = []
    for initial in (0, 1):
        field = QuietField([response(2)], 1)
        field.advance(initial, pulse)
        for _ in range(8):
            field.advance(HOLD, pulse)
        values.append(field.read().item())
        with pytest.raises(ValueError, match='window'):
            field.advance(HOLD, pulse)
        field.advance(1 - initial, pulse)
        assert (field.read().item() > 0) == (not initial)
    assert values == [-2., 2.]


def test_newest_echo_is_replaced_once_and_an_empty_launch_still_takes_time():
    item = response(2)
    field = QuietField([item], 1)
    pulse = np.ones((1, 2))
    field.advance(1, pulse)
    field.advance(HOLD, pulse)
    field.advance(0, pulse)
    field.advance(HOLD, pulse)
    assert field.read().item() == pytest.approx(-2 + item.older[2, 0, :, 1].sum().real)
    field.advance(1, pulse * 0.)
    expected = item.older[1, 0, :, 0].sum() + item.echo[0, :, 1].sum() * item.coast ** 2 * item.decay
    assert field.read().item() == pytest.approx(expected.real)


def test_old_wave_challenge_never_removes_the_fitted_budget():
    item = response(2)
    standard, challenged = history_cost(item)
    assert challenged.shape == (9,) and (challenged >= standard).all()
    assert challenged[0] > standard[0]
    with pytest.raises(ValueError, match='nondecaying'):
        history_cost(response(2, decay=1.))
    triple = response()
    mask = np.array([0, 1, 1])
    assert interference(triple, mask, 1)[8] < interference(triple, mask, 0)[8]
    np.testing.assert_array_equal(interference(triple, mask, 1)[:8], interference(triple, mask, 0)[:8])


def test_unread_triple_is_not_replaced_by_an_ideal_carry():
    item = response(echo=0.)
    item.last[-1, :, :, :] = 0.
    item.last[-1, :, 2] = [-1, 1]
    digits = TRIPLES[:, 0], 510 + TRIPLES[:, 1], TRIPLES[:, 2]
    result = execute(BANK, [item], digits, 135)
    np.testing.assert_array_equal(result[:, 0, 0, 0, 0, 0] > 0, TRIPLES[:, 2])
    assert not result[:, :, :, 1].any()
    np.testing.assert_array_equal(np.flatnonzero((result[:, 0, 0, 0, 0, 0] > 0) != MAJORITY), [1, 6])
    assert all(row['tie_mv'] < 0 < row['write_mv'] for row in margins(BANK, sample(), item, .25))


@pytest.mark.parametrize('idle', [0, 1])
def test_timing_intervals_replay_the_same_launch_history(idle):
    clock = timing(response(), idle)
    params = clock, BANK.frequency, .25, .001, 1.
    signed, absolute = intervals(*params, 2)
    assert (signed >= absolute - 1e-12).all()
    for mode, delay in ((0, 0), (1, 8)):
        for code in range(8):
            target = int(TRIPLES[code, 2] if mode else MAJORITY[code])
            bits, drives, raw, shift = witness(*params, delay, 1, code, target)
            assert literal(clock, 1, bits, drives)[mode] == pytest.approx(raw)
            assert (raw + shift) * (2 * target - 1) == pytest.approx(signed[mode, delay, 1, code])
            assert np.max(abs(np.angle(drives))) <= 2 * np.pi * BANK.frequency * .25e-6 + 1e-12


def test_nomination_requires_a_plateau_not_an_isolated_optimum():
    scores = np.ones(len(ENDS))
    scores[2] = 100.
    scores[5:9] = 3.
    center, candidates = rank(scores)
    assert center == ENDS[6] and candidates.max() == 3.
    scores[7] = np.nan
    with pytest.raises(ValueError, match='incomplete'):
        rank(scores)


def test_both_reads_use_the_same_disturbed_drive_and_history():
    clock = timing(response(), 0)
    field = TimedField(BANK, [clock], 1, 12, 189, turn=3)
    stream = np.vstack((TRIPLES, TRIPLES[:4]))
    for index, bits in enumerate(stream):
        actual = field.launch(bits)
        if index:
            for jitter in range(2):
                direct = literal(clock, 3, stream[:index + 1], field.drive[:index + 1, :, jitter])
                np.testing.assert_allclose(actual[:, jitter, 0, 0], direct, atol=1e-11)


def test_weight_combines_phasors_before_bounding_and_charges_both_noises():
    clock = timing(response(echo=0.), 1)
    simple = budget(BANK, sample(), clock, 0., 0.)[0]
    assert simple['wrong']
    for weight in (.95 / 3, 1 / 3, 1.05 / 3):
        corrected = combine(clock, weight)
        np.testing.assert_allclose(corrected.current[1], clock.current[-1] - weight * clock.current[0])
        nominal = budget(BANK, sample(), clock, .25, weight)[0]
        noisy = budget(SimpleNamespace(frequency=BANK.frequency, quiet=.01), sample(), clock, .25, weight)[0]
        assert nominal['margin_mv'] > 0
        assert nominal['early_mv'] - noisy['early_mv'] == pytest.approx(.03)
        assert nominal['late_mv'] - noisy['late_mv'] == pytest.approx(.03 * (1 + weight))


def test_actual_read_drives_next_carry_and_controls_fail():
    clock = timing(response(echo=0.), 1)
    first = np.array([[0, 0, 1, 1, 0, 1, 0, 0], [1, 1, 0, 0, 1, 0, 1, 1]])
    enabled = np.array([[0, 0, 1, 0, 1, 0, 1, 0]] * 2, bool)
    workload = first, first, enabled, np.array([1, 0])
    target = reference(*workload)
    stages = cascade(BANK, [clock], workload, 183)
    for name in ('mean', 'low', 'high'):
        np.testing.assert_array_equal(stages[:, :, 0, ARMS.index(name), 0], target)
    for name in ('plain', 'opposite', 'early', 'late', 'dead', 'carry_off'):
        assert (stages[:, :, 0, ARMS.index(name), 0] != target).any()
    assert WEIGHTS['mean'] == 1 / 3


def test_both_signs_in_every_truth_row_and_charge_held_projection():
    stream, _, _, enable, _ = inputs(20268014)
    np.testing.assert_array_equal(np.bincount(stream @ [4, 2, 1]), np.full(8, 64))
    row = cost(BANK, 1, 20268014)
    assert row['counter_ticks'] == 480 * 1199
    assert row['projections'] == enable.size + (~enable).sum()
    assert row['subtractions'] == (~enable).sum() and row['pulse_selections'] == 3 * enable.size
    assert row['hold_us'] == pytest.approx(32 * 1199 / 126)