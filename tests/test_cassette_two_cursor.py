import numpy as np
import pytest

from analysis.cassette_two_cursor import (
    METHODS, Watch, checkpoint, fast_stream, floyd_meeting, independent, paid_rounds, verified_batches, writer_stream,
)
from analysis.cassette_two_cursor_study import bill, retention


@pytest.mark.parametrize('entry,period', [(0, 1), (0, 9), (1, 9), (31, 9), (32, 9), (36, 9), (37, 9), (4, 17)])
def test_floyd_meets_only_after_slow_enters_the_cycle(entry, period):
    def state(index):
        return index if index < entry else entry + (index - entry) % period

    first = next(fast for fast in range(1, 256) if any(state(slow) == state(fast) for slow in checkpoint('floyd', fast)))
    assert first == floyd_meeting(entry, period)
    assert first // 2 >= entry and first // 2 % period == 0


def test_checkpoints_do_not_use_an_uncommitted_state_or_the_initial_tie():
    assert [checkpoint('brent', step) for step in range(9)] == [(), (0,), (1,), (1,), (3,), (3,), (3,), (3,), (7,)]
    assert not checkpoint('floyd', 63)
    assert checkpoint('floyd', 64) == (32,)
    assert list(checkpoint('recent', 27)) == list(range(26, 10, -1))
    assert not checkpoint('lag9', 8) and checkpoint('lag9', 9) == (0,)
    with pytest.raises(ValueError):
        floyd_meeting(3, 0)


def test_long_period_beats_fixed_history_but_checkpoint_can_meet():
    symbols = np.arange(96) % 17
    prompt, answers = symbols[:32], symbols[32:]
    assert fast_stream(prompt, answers, 'recent')['copied'] == 0
    assert fast_stream(prompt, answers, 'floyd')['meeting'] == 34
    assert fast_stream(prompt, answers, 'brent')['meeting'] == 48
    assert fast_stream(prompt, answers, 'tag3')['meeting'] == 17
    assert fast_stream(prompt, answers[:34], 'floyd')['copied'] == 0


def test_latest_short_match_may_hide_an_older_exact_return():
    pattern = np.array([1, 2, 3, 7, 1, 2, 3, 9])
    committed = np.tile(pattern, 5)
    assert Watch('tag1').check(committed[:-1]) == 0
    assert Watch('tag3').check(committed) == 8
    assert Watch('tag3').check(np.roll(committed, 1)) == 0
    assert Watch('memo').check(np.roll(committed, 1)) == 8
    guard = Watch('tag3')
    assert guard.check(committed[:32]) == 0
    with pytest.raises(ValueError):
        guard.check(committed[:32])


def test_intermediate_meeting_never_refunds_a_paid_batch():
    symbols = np.arange(96) % 9
    result = fast_stream(symbols[:32], symbols[32:], 'recent', [1, 9, 54], True)
    assert result['meeting'] == 9 and result['delay'] == 9
    assert result['paid_ids'] == 10 and result['rounds'] == 2 and result['copied'] == 54


def test_last_round_uses_true_advance_not_guessed_width():
    symbols = np.arange(96) % 5
    outcome = fast_stream(symbols[:32], symbols[32:], 'last_round', [1, 2, 5, 56])
    assert outcome['meeting'] == 8 and outcome['delay'] == 5 and outcome['rounds'] == 3
    assert fast_stream(symbols[:32], symbols[32:], 'last_round')['copied'] == 0


@pytest.mark.parametrize('method', METHODS)
def test_writer_can_diverge_immediately_after_an_exact_return(method):
    symbols = np.zeros(56, int)
    symbols[48:] = 7
    contexts = np.lib.stride_tricks.sliding_window_view(symbols, 32)
    result, example = writer_stream(contexts, contexts[:, -1], method)
    assert result['hits'] + result['rounds'] == len(contexts)
    if method in ('tag1', 'tag3', 'memo'):
        assert result['writes'] == len(contexts) - 1
    if method != 'none':
        assert example['current'] == 16 and example['old_next'] == 0 and example['actual_next'] == 7


def test_independent_floyd_charges_the_slow_pointer_and_stops_at_a_multiple():
    prompts = np.array([np.arange(32) % 9])
    invoked = []

    def predict(states):
        invoked.append(len(states))
        return (states[:, -1] + 1) % 9

    emitted, extra, meets = independent(prompts, 30, predict)
    np.testing.assert_array_equal(emitted[0], np.arange(32, 62) % 9)
    assert meets[0] == 18 and extra[0] == 9 and sum(invoked) == 27
    assert fast_stream(prompts[0], emitted[0], 'floyd')['meeting'] == meets[0]


def test_verified_batches_use_only_committed_ids_and_real_word_misses():
    prompts = np.zeros((1, 32), int)
    bank = np.zeros((1, 8), int)
    bank[0, 3:] = 1
    evaluations = []

    def predict(states):
        evaluations.append(len(states))
        return np.zeros(len(states), int)

    emitted, (calls,) = verified_batches(prompts, 15, predict, bank)
    np.testing.assert_array_equal(emitted, 0)
    assert sum(evaluations) == sum(1 + lanes for _, lanes, _ in calls)
    assert calls[1] == (4, 8, 0) and calls[2] == (4, 8, -1)
    stop = fast_stream(prompts[0], emitted[0], 'brent', [item[0] for item in calls])
    assert stop['copied'] == 14 and paid_rounds(calls, stop, np.array([2]))['loads'] == 0
    partial = dict(rounds=3, paid_ids=9)
    assert paid_rounds(calls, partial, np.array([2])) == dict(submitted=16, attempts=2, loads=1, indexed=2, discarded=10)


def test_independent_slow_work_and_history_are_not_free():
    row = dict(method='floyd', depth=0, inside=False, blocks=1, tokens=64, rounds=64, comparisons=31,
               queries=31, copied=0, slow=0)
    shared = bill(row, 'local')
    independent_bill = bill(dict(row, method='independent', slow=31), 'local')
    assert independent_bill['target_ms'] - shared['target_ms'] == 31
    assert independent_bill['stored_bytes'] - shared['stored_bytes'] == 32
    assert retention('last_round', 64, 8, False) == 10
    assert retention('recent', 64, 0, False) == 17
    assert retention('brent', 64, 0, False) == 33


def test_first_word_request_only_checks_the_empty_flag():
    row = dict(method='none', depth=8, inside=False, blocks=2, tokens=128, rounds=64,
               comparisons=0, queries=0, copied=0, submitted=64, loads=4, attempts=10, first_loads=2)
    assert bill(row, 'dense')['compared_bits'] == 8 * 19
    assert bill(dict(row, first_loads=1), 'dense')['compared_bits'] == 9 * 19