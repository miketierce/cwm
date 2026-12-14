import numpy as np
import pytest

from simulations.cassette_clock import TICKS_PER_US
from simulations.cassette_parity_energy import EFFICIENCY, VOLTAGE, activity, costs, crossover, terminal, totals


def test_charge_does_not_assume_full_swing_or_a_reset_between_pulses():
    tau = TICKS_PER_US
    rise = [0, 2 * tau]
    fall = [tau, 3 * tau]
    result = terminal(rise, fall, 4 * tau, capacitance_nf=1., resistance=1000., voltage=2.)
    first = 2 * (1 - np.exp(-1.))
    residual = first * np.exp(-1.)
    second = (2 - residual) * (1 - np.exp(-1.))
    assert result['supply_nj'] == pytest.approx(2 * (first + second))
    assert result['end_v'] == pytest.approx((second + residual) * np.exp(-1.))
    assert result['stored_nj'] > 0
    assert result['heat_nj'] + result['stored_nj'] == pytest.approx(result['supply_nj'])
    settled = terminal([0], [100 * tau], 200 * tau, 1., 1000., 2.)
    assert settled['supply_nj'] == pytest.approx(4.)
    assert settled['heat_nj'] == pytest.approx(4.)


def test_invalid_intervals_do_not_receive_energy_credit():
    with pytest.raises(ValueError):
        terminal([2, 4], [5, 6], 8)
    with pytest.raises(ValueError):
        terminal([1], [4], 3)
    with pytest.raises(ValueError):
        terminal([1], [2], 3, capacitance_nf=0.)


def test_preset_and_output_load_count_real_charge_transitions():
    counts = activity(np.array([[1, 1], [0, 1]]), [0, 1], np.array([[1, 0], [1, 0]]))
    assert counts == dict(requests=4, presets=2, flips=3, input_rises=1, output_rises=2)


def test_whole_module_charges_drive_once_and_cancels_only_common_loads():
    counts = dict(requests=8, presets=1, flips=0, input_rises=0, output_rises=0)
    branch = dict(slot_ticks=1000 * TICKS_PER_US, highs=78, supply_nj=300.)
    items = list(costs(counts, branch, 30))
    bills = {row['path']: row for row in totals(items)}
    for row in items:
        assert row['input_nj'] == pytest.approx(row['rail_nj'] + row['conversion_nj'] + row['idle_input_nj'])
    assert bills['integrated']['exclusive_nj'] == pytest.approx(VOLTAGE * .1 / EFFICIENCY)
    assert bills['order']['terminal_nj'] == pytest.approx(300. / EFFICIENCY)
    assert bills['address']['total_nj'] - bills['xor']['total_nj'] == pytest.approx(
        sum(row['input_nj'] for row in items if row['path'] == 'packet'))
    assert bills['xor']['terminal_nj'] == 0
    sweep = list(crossover(branch, bills['order']))
    assert sweep[0]['drive_only_threshold_ua'] == pytest.approx(300. / VOLTAGE)
    assert sweep[0]['full_savings_nj'] < 0 < sweep[-1]['full_savings_nj']
    assert sweep[-1]['available_for_support_nj'] - bills['order']['support_nj'] == pytest.approx(sweep[-1]['full_savings_nj'])