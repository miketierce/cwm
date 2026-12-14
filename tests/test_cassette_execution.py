from types import SimpleNamespace

import numpy as np
import pytest

from analysis.cassette_clock_bounds import cycle_phasors, worst
from analysis.cassette_columns import compact, sever_columns
from analysis.cassette_execution_study import carry_reference, operands, truth
from analysis.cassette_four_programs import compile_four, pinned
from analysis.cassette_four_slots import ages, align, commands, nominate
from analysis.cassette_parallel import pair_order
from simulations.cassette_adder import Lane, Workload, add, decode as decode_byte
from simulations.cassette_clock import budgets, fundamental, high_ticks, period, pulse_program
from simulations.cassette_execution import Condition, execute, stimulus
from simulations.cassette_four_level import FourLevel, Mode, adder, decode, simulate
from simulations.cassette_gate import HISTORY
from simulations.cassette_program import compile_task
from simulations.cassette_quadrature import packed, quadrature_program


FREQUENCY = 126e6 / 1709
TIMING = dict(frame=187, probe=47, wait=15)


@pytest.mark.parametrize('ticks', [1199, 1709])
def test_finite_pio_fundamental_matches_sampled_instructions(ticks):
    rotations = np.exp(-2j * np.pi * np.arange(7 * ticks) / ticks)
    reference = rotations[:high_ticks(ticks, 100)].sum()
    for duty in (10, 80, 100):
        width = high_ticks(ticks, duty)
        for delay in (0, 1, ticks // 4, ticks // 2, ticks - 1):
            for count in (1, 2, 7):
                waveform = np.zeros(count * ticks)
                waveform[:width + delay - 1] = 1.
                for start in range(ticks + delay - 1, len(waveform), ticks):
                    waveform[start:start + width] = 1.
                direct = waveform @ rotations[:len(waveform)] / (count * reference)
                assert fundamental(ticks, width, delay, count) == pytest.approx(direct, abs=1e-11)


def test_clock_is_a_deadline_not_just_a_carrier():
    assert period(FREQUENCY) == 1709
    with pytest.raises(ValueError):
        period(73737.)
    requirements = list(budgets(FREQUENCY, TIMING))
    assert [row['delay_us'] for row in requirements if row['legal']] == [0, 200, 1000, 1500]
    plan = compile_task('add')
    assert plan.deadline(2500., 1800.) == 1800.
    with pytest.raises(ValueError, match='deadline'):
        execute(plan, [SimpleNamespace(operands=[])], [], [], [], FREQUENCY, TIMING, delay_us=2000.)
    with pytest.raises(ValueError, match='slot three'):
        gate = FourLevel(1)
        result, _ = gate.gate(0, 1, 0)
        gate.gate(result, 0, 0)


def ideal(plan, digits, slots):
    registers = np.zeros((plan.start + slots * len(plan.gates), len(digits)), dtype=int)
    registers[1] = 1
    for values, sources in zip(digits.T, plan.inputs):
        for shift, source in enumerate(sources):
            registers[source] = values >> shift & 1
    for index, sources in enumerate(plan.gates):
        total = registers[list(sources)].sum(axis=0)
        destination = plan.start + slots * index
        if slots == 3:
            registers[destination:destination + 3] = [total == 1, total == 2, total > 0]
        else:
            registers[destination:destination + 2] = decode(2 * total - 3)
    return np.column_stack([sum(registers[source] << shift for shift, source in enumerate(word))
                            for word in plan.outputs])


@pytest.mark.parametrize('task,expected', [('multiply', (88, 44, 28)), ('matrix', (400, 58, 24))])
def test_exhaustive_packing_preserves_both_results_and_uses_carries(task, expected):
    digits = operands(task, 91)
    plans = compile_task(task), compact(task), compile_four(task)
    assert tuple(len(plan.gates) for plan in plans) == expected
    for plan, slots in zip(plans, (3, 3, 2)):
        np.testing.assert_array_equal(ideal(plan, digits, slots), truth(task, digits))
    broken = ideal(sever_columns(plans[1]), digits, 3)
    assert np.any(broken != truth(task, digits))


def test_no_borrow_and_computed_conditional_with_distinguishable_branches():
    digits = np.indices((256, 256)).reshape(2, -1).T
    for plan, slots in ((compile_task('subtract'), 3), (compile_four('subtract'), 2)):
        difference = ideal(plan, digits, slots)[:, 0]
        np.testing.assert_array_equal(difference % 256, (digits[:, 0] - digits[:, 1]) % 256)
        np.testing.assert_array_equal(difference >> 8, digits[:, 0] >= digits[:, 1])
    choices = operands('branch', 234)
    plan = compile_four('branch')
    assert not np.isin(choices[:, 3], (0, 128)).any()
    correct = truth('branch', choices)
    np.testing.assert_array_equal(ideal(plan, choices, 2), correct)
    for value in (0, 1):
        assert np.mean(ideal(pinned(plan, value), choices, 2) == correct) == .5


def test_rolling_executor_matches_committed_adder_and_invalidates_missing_pulse():
    plan = compile_task('add')
    digits = operands('carry', 19)[:48]
    stream = stimulus(digits, 24, FREQUENCY, .03, 38)
    taps = np.ones((HISTORY + 1, 2), complex)
    taps[1:] = np.array([.8j, .35j]) * .2 ** np.arange(HISTORY)[:, None]
    lane = Lane(taps, .2, 1., 1., True)
    table, _ = pulse_program(FREQUENCY, TIMING, np.ones(2))
    conditions = [Condition('ideal', 'ideal'), Condition('lost')]
    result = execute(plan, [stream], [lane], [table], conditions, FREQUENCY, TIMING)
    previous = add(Workload(*digits.T, stream.drive, stream.noise), [lane])[0]
    np.testing.assert_array_equal(result.words[:, 0, 0, 0, 0], decode_byte(previous))
    np.testing.assert_array_equal(result.carries[:, :, 0, 0, 0], previous >> 1)
    assert np.any(decode_byte(previous) != digits.sum(axis=1))
    np.testing.assert_array_equal(np.flatnonzero(~result.valid[:, 0, 1, 0]), [0, 16, 32])


def test_partner_selection_and_zero_mixing_reproduce_both_standalone_words():
    labels = [dict(path='plate', tail=1., capture=index) for index in range(20)]
    order = pair_order(SimpleNamespace(labels=labels))
    np.testing.assert_array_equal(order, np.roll(np.arange(20), -1))
    plan = compile_task('add')
    streams = [stimulus(operands('add', seed)[:16], 24, FREQUENCY, .05, seed) for seed in (6, 7)]
    lanes = [Lane(np.array([[scale, 1.], [.5j, .2j]]), .18, 1., 1., True) for scale in (.15, 1.)]
    table, _ = pulse_program(FREQUENCY, TIMING, np.ones(2))
    params = lanes, [table, table], [Condition('test')], FREQUENCY, TIMING
    pair = execute(plan, streams, *params, partners=np.array([1, 0]))
    for index, stream in enumerate(streams):
        standalone = execute(plan, [stream], *params)
        reference = standalone.words[:, :, 0]
        np.testing.assert_array_equal(pair.words[:, :, index], reference[..., ::-1] if index else reference)


def test_quadrature_needs_both_projections():
    inputs = np.stack([operands('add', seed)[:32] for seed in (90, 91)], axis=1)
    wave = quadrature_program(FREQUENCY, TIMING, np.ones(2))
    expected = np.array([-1 - 1j, -1 + 1j, 1 - 1j, 1 + 1j]) / np.sqrt(2)
    assert np.max(abs(wave - expected)) < .1
    lane = Lane(np.array([[1., 1.], [0., 0.]]), 0., 1., 1., True)
    params = compile_task('add'), inputs, [lane], [wave], FREQUENCY, 0., 10, ((0., 0),)
    np.testing.assert_array_equal(packed(*params)[:, 0, :, 0, 0], inputs.sum(axis=-1))
    missing = packed(*params, drop_q=True)[:, 0, 1, 0, 0]
    assert np.any(missing != inputs[:, 1].sum(axis=-1))


def test_three_slot_nomination_preserves_gaps_and_matches_early_phasors():
    training = np.exp((-.01 + .001j) * np.arange(188))
    widths, values, choices = nominate(training, FREQUENCY, 187, 15)
    assert choices == 4005 and widths.sum() == 157 and widths.min() >= 23
    starts, ends = ages(widths, 15)
    assert starts[0] == 187 and ends[-1] == 0
    np.testing.assert_array_equal(ends[:-1] - starts[1:], 15)
    np.testing.assert_allclose(values, training[ends] - training[starts])
    weights, axis, threshold = align(values)
    np.testing.assert_allclose(values * weights * axis, threshold)
    table, log = commands(FREQUENCY, widths, weights)
    steady, delta, average = cycle_phasors([dict(row, path='plate') for row in log])
    np.testing.assert_allclose(average, steady + delta / widths[None, :, None])
    np.testing.assert_allclose(average, table * weights[None, :, None] * (1j ** np.arange(4))[:, None, None])


def test_four_levels_cover_zero_through_three_and_all_byte_carries():
    low, high = decode(np.array([-3., -1., 1., 3.]))
    np.testing.assert_array_equal(low + 2 * high, np.arange(4))
    words = np.arange(2 ** 17)
    digits = np.column_stack((words & 255, words >> 8 & 255, words >> 16))
    np.testing.assert_array_equal(ideal(adder(), digits, 2)[:, 0], digits.sum(axis=1))
    carry = operands('carry', 4)
    depth, _, _ = carry_reference(*carry.T)
    np.testing.assert_array_equal(depth, 8 * carry[:, 2])


def test_four_level_latch_and_forbidden_levels():
    table = np.broadcast_to(np.array([-1., 1.]), (4, 3, 2))
    lane = Lane(np.array([[1., 1., 1.], [0., 0., 0.]]), 0., 1., 1., True)
    bank = SimpleNamespace(frequency=FREQUENCY, timing=TIMING, lanes=[lane], drives=[table], quiet=0.)
    digits = np.tile([255, 0, 1], (32, 1))
    modes = [Mode(name, jitter=0.) for name in ('live', 'no_carry', 'lost')]
    result = simulate(adder(), digits, bank, modes, 83)
    np.testing.assert_array_equal(result.words[:, 0, 0, 0], np.full(32, 256))
    assert np.all(result.words[:, 0, 1, 0] != 256)
    np.testing.assert_array_equal(np.flatnonzero(result.invalid[:, 2, 0]), [0, 16])
    np.testing.assert_array_equal(result.invalid[:, 2], result.flagged[:, 2])


def test_adversarial_margin_accounts_for_phase_and_all_history():
    lane = Lane(np.ones((2, 3)), .1, 1., 1., True)
    terms = np.zeros((2, 4, 3, 2), complex)
    terms[0] = (1j ** np.arange(4))[:, None, None] * np.array([-1., 1.])
    separated = worst(lane, terms, FREQUENCY, 0., 0., True)
    assert separated['slack_mv'] == pytest.approx(.7)
    terms[1] = .5j * terms[0]
    assert not worst(lane, terms, FREQUENCY, 0., 0., True)['separated']