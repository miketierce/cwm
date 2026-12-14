from itertools import product
from types import SimpleNamespace

import numpy as np
import pytest

from analysis.cassette_clock_bounds import worst
from analysis.cassette_commutation import check, intervals, pulse_errors
from analysis.cassette_continuous_study import Sample, clocks_for, reconstruct, startup
from analysis.cassette_four_slots import commands
from analysis.cassette_running_programs import RunningField, execute, tables
from analysis.cassette_running_recovery import attempt, costs, replay as recover
from simulations.cassette_adder import Lane
from simulations.cassette_carry_witness import INCOMING, OUTGOING, idle_frame, legal_history, replay, search
from simulations.cassette_clock import fundamental
from simulations.cassette_continuous import bounds, carrier
from simulations.cassette_four_level import adder
from simulations.cassette_gate import HISTORY


FREQUENCY = 126e6 / 1709
METHOD = 'center_periodic'
TIMING = dict(wait=15, frame=187, probe=23)
BANK = SimpleNamespace(frequency=FREQUENCY, timing=TIMING, quiet=0.)


def schedule():
    positive = np.array([[128, 34, 242], [1410, 1316, 1524], [983, 889, 1097], [556, 461, 670]])
    return [dict(period=1709, turn=turn, slot=slot, bit=bit, path='plate', cycles=(91, 43, 23)[slot],
                 high=(172, 173, 151)[slot], delay=(positive[(turn + 2 * (1 - bit)) % 4, slot] - 128) % 1709)
            for turn, slot, bit in np.ndindex(4, 3, 2)]


def sample(echo=0., decay=.2):
    terms = np.empty((2, 4, 3, 2), complex)
    terms[0] = (1j ** np.arange(4))[:, None, None] * np.array([-1., 1.])
    terms[1] = terms[0] * echo
    lane = Lane(np.ones((2, 3)), decay, 1., 1., True)
    return Sample('up', 0, 1., 3, lane, {METHOD: terms})


def test_centering_preserves_phasors_and_rejects_incomplete_programs():
    rows = schedule()
    clocks = clocks_for(rows)
    assert (clocks[METHOD].shift, clocks[METHOD].guard) == (128, 34)
    assert clocks['periodic'].guard == 0
    for arm in ('periodic', 'polarity'):
        np.testing.assert_allclose(clocks[arm].phasor, clocks['center_' + arm].phasor, atol=1e-12)
    signed = clocks['center_polarity'].phasor
    np.testing.assert_allclose(signed[..., 0], -signed[..., 1])
    with pytest.raises(ValueError, match='incomplete'):
        carrier(rows[:-1] + rows[:1], False, True)
    with pytest.raises(ValueError, match='one clock'):
        carrier(rows[1:], False, True)


def test_low_windows_preserve_high_ticks_only_with_shared_interlock():
    clock = clocks_for(schedule())[METHOD]
    np.testing.assert_array_equal(intervals(clock)[2], [47, -93, 47])
    assert not check(clock, 15, False, 32, .25)['shared_ok']
    result = check(clock, 15, True, 32, .25)
    assert result['shared_ok'] and not result['independent_ok']
    assert result['spare_ticks'] == 1 and result['max_even_dead'] == 32
    assert result['worst_lost_ticks'] == result['worst_added_ticks'] == 0
    assert not check(clock, 15, True, 34, .25)['shared_ok']
    assert check(clock, 15, True, 32, .5)['worst_lost_ticks'] == 30
    assert check(clock, 15, True, 32, .25, gate_us=.08)['independent_ok']


def test_envelope_accounting_matches_literal_previous_and_next_pulses():
    clock = clocks_for(schedule())[METHOD]
    ticks = clock.period
    time = np.arange(-ticks, 4 * ticks)
    for index in np.ndindex(clock.delay.shape):
        delay, high = clock.delay[index], clock.width[index]
        wave = (time - delay) % ticks < high
        required = wave & (time >= 0) & (time < 3 * ticks)
        for start, stop in product((-128, -35, 0, 129), repeat=2):
            actual = wave & (time >= start) & (time < 3 * ticks + stop)
            assert pulse_errors(ticks, delay, high, start, stop) == (sum(required & ~actual), sum(actual & ~required))
    assert pulse_errors(ticks, 128, 172, 129, 0) == (1, 0)
    assert pulse_errors(ticks, 1524, 151, -35, 0) == (0, 1)


def test_filter_restart_uses_its_own_first_cycle():
    widths = np.array([91, 43, 23])
    weights = np.array([.8, .6j, -.7])
    pulses, rows = commands(FREQUENCY, widths, weights)
    clock = carrier([dict(row, path='filter') for row in rows], False, False)
    steady, delta = startup(clock, widths, weights, pulses)
    for index in np.ndindex(clock.delay.shape):
        cycles = widths[index[1]]
        direct = fundamental(clock.period, clock.width[index], clock.delay[index], cycles)
        assert steady[index] + delta[index] / cycles == pytest.approx(direct)


def test_rise_and_truncated_release_reconstruct_the_same_single_pole():
    frame = 19
    rate = -.08 + .01j
    falling = np.exp(rate * np.arange(2 * frame + 1))
    parameters = np.array([19, 11, 4]), np.array([13, 6, 0]), frame, falling[frame], rate, 1.
    up = reconstruct(1 - falling, True, *parameters)
    falling[frame + 1:] = np.nan
    down = reconstruct(falling, False, *parameters)
    assert (up[3], down[3]) == (3, 0)
    for observed, extrapolated in zip(up[:3], down[:3]):
        np.testing.assert_allclose(observed, extrapolated, atol=1e-12)


@pytest.mark.parametrize('rotate', [False, True])
def test_all_history_margin_agrees_with_previous_bound_and_charges_offset(rotate):
    observation = sample(.17j, .15 - .18j)
    terms = observation.maps[METHOD]
    parameters = observation.lane, terms, FREQUENCY, .012, .25, rotate
    slack = bounds(*parameters)[2]
    assert slack.min() == pytest.approx(worst(*parameters)['slack_mv'])
    np.testing.assert_allclose(bounds(*parameters, offset=.02)[2], slack - .02)
    assert np.all(bounds(*parameters, inversion=True)[2] <= slack + 1e-12)


def test_idle_schedule_matches_literal_decay_without_advancing_active_phase():
    observation = sample(.4j, .13 + .31j)
    silent = idle_frame(observation)
    field = RunningField(BANK, [silent], tables([silent], [METHOD]), 9, 142, jitter=(0.,))
    field.state.fill(0.)
    field.drive.fill(1.)
    residual = 0j
    for index, bits in enumerate(np.random.default_rng(123).integers(2, size=(9, 3))):
        now, prior = observation.maps[METHOD][:, index % 4, np.arange(3), bits].sum(axis=1)
        assert field.read(bits).item() == pytest.approx(((now + residual) * (-1j) ** index).real)
        residual = residual * observation.lane.decay + prior
        residual *= observation.lane.decay
        assert field.state.item() == pytest.approx(residual)
    assert field.tick == HISTORY + 9 and abs(residual) > 0


def test_only_emitted_carry_can_propagate():
    arms = [METHOD, 'carry_off', 'early_off', 'broken']
    observations = [sample()]
    field = RunningField(BANK, observations, tables(observations, arms), 16, 65, jitter=(0.,))
    digits = np.array([[255, 0, 1], [255, 255, 1]])
    words, carries = execute(adder(), digits, field, arms)
    np.testing.assert_array_equal(words[:, 0, 0, 0, 0], digits.sum(axis=1))
    assert carries[:, :, 0, 0, 0].all() and not carries[:, :, 0, 1, 0].any()
    assert np.any(words[:, 0, 0, 1:, 0] != digits.sum(axis=1)[:, None], axis=0).all()


def test_legal_path_matches_exhaustion_and_allows_only_byte_reinitialization():
    scores = np.random.default_rng(151).normal(size=(4, 8))
    path, peak = legal_history(scores)
    brute = max(scores[np.arange(4), trial].sum() for trial in product(range(8), repeat=4)
                if all(OUTGOING[first] == INCOMING[second] for first, second in zip(trial, trial[1:])))
    assert peak == pytest.approx(brute)
    assert scores[np.arange(4), path].sum() == pytest.approx(brute)
    scores = np.zeros((9, 8))
    scores[7, 7], scores[8, 0] = 1., 1.
    assert legal_history(scores)[1] == 2.
    assert legal_history(scores[1:])[1] == 1.


def test_adverse_sequence_replays_without_reference_carry_injection():
    observation = sample(.55j)
    trial = search(observation, METHOD, FREQUENCY, .01, .25, .02)
    assert trial[0] < 0
    rows = replay(observation, METHOD, .01, .02, trial)
    assert any(row['wrong'] for row in rows)
    for previous, current in zip(rows, rows[1:]):
        if current['frame'] % 8:
            assert current['input_carry'] == previous['actual'] >> 1
    assert np.all(abs(np.angle(trial[3])) <= 2 * np.pi * FREQUENCY * .25e-6 + 1e-12)
    assert np.allclose(abs(abs(trial[3]) - 1), .1)


def test_deadline_drops_only_computed_carries():
    drops = []

    def observe(bits, missing, reference):
        drops.append(missing)
        return np.array([2 * sum(bits) - 3]).reshape(1)

    for event in range(8):
        drops.clear()
        attempt(SimpleNamespace(shape=(1,), read=observe), (0, 0, 1), 'deadline', event)
        assert drops.count(2) == 1 and drops.index(2) == 1 + event % 7


def test_retry_requires_a_tag_and_keeps_first_attempt_draws_paired():
    observations = [sample()]
    model = tables(observations, [METHOD])
    digits = np.tile([255, 255, 1], (64, 1))
    params = BANK, observations, model, digits, 'reference'
    original, blind, invalid, _, frames = recover(*params, 'blind', 145)
    first, delivered, _, retries, charged = recover(*params, 'retry', 145)
    np.testing.assert_array_equal(first, original)
    np.testing.assert_array_equal(retries, invalid)
    assert frames == 512 and charged == 544
    assert np.all(delivered == 511) and np.any(blind != 511)
    _, missed, _, retries, charged = recover(*params, 'miss_one_in_four', 145)
    assert charged == 536 and not retries[0] and np.all(missed[0] == blind[0])
    assert recover(*params, 'idle_retry', 145)[-1] == 548


def test_idle_cost_charges_only_live_sources():
    rows = schedule()
    bank = SimpleNamespace(window='low', frequency=FREQUENCY, timing=TIMING, commands=rows)
    ledger = {(row['method'], row['policy']): row for row in costs(bank, {'plate': clocks_for(rows)})}
    assert ledger[METHOD, 'clean']['source_trains'] == 12
    for method, factor in [('restart', 1), (METHOD, 2)]:
        clean, gap = ledger[method, 'clean'], ledger[method, 'gap']
        assert gap['drive_high_us'] == clean['drive_high_us']
        assert gap['all_source_high_us'] == factor * clean['all_source_high_us']
        assert gap['latency_ms'] == 2 * clean['latency_ms']
        assert ledger[method, 'retry']['buffer_bits'] == 17