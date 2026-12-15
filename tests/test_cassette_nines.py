import numpy as np
import pytest

from analysis.cassette_nines import (
    CAPACITY, CONTEXT, SIZE, Runs, audit, cost_bound, delays, filters, orbit, replay, residues, rotation,
)


def test_decimal_nines_are_not_base_65_digit_sums():
    assert all(9 * digit == 10 * (digit - 1) + (10 - digit) for digit in range(1, 11))
    assert SIZE % 9 == 2 and SIZE % 64 == 1
    digits = np.random.default_rng(147).integers(0, SIZE, 104)
    for modulus in (9, 64):
        expected = [sum(int(value) * SIZE ** shift for shift, value in enumerate(window[::-1])) % modulus
                    for window in np.lib.stride_tricks.sliding_window_view(digits, CONTEXT)]
        np.testing.assert_array_equal(residues(digits, CONTEXT, SIZE, modulus), expected)
    shortcuts = filters(digits)
    assert (shortcuts['sum9'] != shortcuts['key9']).any()
    np.testing.assert_array_equal(shortcuts['key64'], residues(digits, CONTEXT, 1, 64))


def test_every_short_filter_can_pass_an_unequal_state():
    left = np.zeros(CONTEXT, int)
    right = left.copy()
    left[0] = right[6] = 1
    assert not np.array_equal(left, right)
    for name, value in filters(left).items():
        np.testing.assert_array_equal(value, filters(right)[name])


@pytest.mark.parametrize('period', [1, 3, 8, 9, 10, 16])
def test_run_test_agrees_with_all_overlapping_windows_after_a_broken_cycle(period):
    tokens = np.arange(3 * CONTEXT + 2 * CAPACITY) % period
    tokens[60] = 63
    detector = Runs(range(1, CAPACITY + 1))
    for end, token in enumerate(tokens, 1):
        detector.push(token)
        expected = tuple(lag for lag in detector.lags if end >= CONTEXT + lag
                         and np.array_equal(tokens[end - CONTEXT:end], tokens[end - CONTEXT - lag:end - lag]))
        assert detector.matches() == expected
        if 61 <= end < 61 + CONTEXT:
            assert period not in detector.matches()
    assert detector.updates == sum(len(tokens) - lag for lag in detector.lags)
    assert period in detector.matches()


def test_period_and_step_determine_phase_count_only_if_fully_accepted():
    assert orbit(9, 9) == (0,)
    assert orbit(9, 3) == (0, 3, 6)
    assert len(orbit(9, 5)) == len(orbit(9, 2)) == 9
    assert len(orbit(10, 9)) == 10
    with pytest.raises(ValueError):
        Runs([0])


def test_streaming_rule_stops_only_generation_and_does_not_read_future_answers():
    symbols = np.arange(CONTEXT + 64) % 9
    answers = symbols[CONTEXT:]
    for lags in ((9,), tuple(range(1, CAPACITY + 1))):
        positions, updates = replay(symbols, answers, lags, 'serial')
        np.testing.assert_array_equal(positions, np.arange(10))
        assert updates == sum(CONTEXT + 9 - lag for lag in lags)
        counts = audit(symbols, answers, positions, lags)
        assert counts['hits'] == counts['true_pairs'] == 1
        visited, _ = replay(symbols[:-1], answers, lags, 'text')
        assert len(visited) == 64
        assert audit(symbols[:-1], answers, visited, lags)['hits'] == 55


def test_sparse_decisions_still_pay_for_each_committed_input():
    symbols = np.arange(CONTEXT + 64) % 9
    draft = np.zeros(SIZE ** 3, int)
    ids = np.lib.stride_tricks.sliding_window_view(symbols, 4)
    draft[ids[:, :3] @ np.array([SIZE ** 2, SIZE, 1])] = ids[:, -1]
    positions, updates = replay(symbols, symbols[CONTEXT:], (9,), 'phrase', draft)
    np.testing.assert_array_equal(positions, [0, 1, 10])
    assert updates == CONTEXT + 10 - 9


def test_rotating_an_orbit_is_not_the_same_as_reordering_it():
    assert rotation([3, 5, 1]) == rotation([5, 1, 3]) == (1, 3, 5)
    assert rotation([1, 3, 5]) != rotation([1, 5, 3])


def test_nine_apart_does_not_imply_period_nine():
    tokens = np.array([np.arange(64) % period for period in (1, 3, 9)])
    inputs = np.lib.stride_tricks.sliding_window_view(tokens, CONTEXT, axis=1)
    ninth = list(delays(inputs))[8]
    assert ninth == dict(lag=9, equal=72, shortest=24, also_one=24)


def test_a_counter_is_not_free_even_when_it_cuts_comparisons():
    sample = dict(mode='serial', lags=16, updates=100, full_symbols=1000, outputs=10)
    reference = dict(total_ms=100, per_id_1_5_nj=700.)
    result = cost_bound(sample, reference)
    assert result['counter_bits'] == 96
    assert result['at_6pj'] < 700 < result['at_1nj']
    assert result['unit_break_even_pj'] == pytest.approx((900 * 7 - 9.6) / 100)