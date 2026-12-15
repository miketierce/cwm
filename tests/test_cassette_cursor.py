import numpy as np
import pytest

from analysis.cassette_cursor import Pending, Policy, issue, policies, serve
from analysis.cassette_cursor_cost import bill, envelope
from analysis.cassette_cursor_host import HOST_PLANS, timed
from analysis.cassette_cursor_study import audit, novelty, witnesses


def test_rejected_guess_can_be_the_writers_next_real_input():
    current = np.array([[1, 2, 3, 4]])
    guesses = np.array([[8, 9]])
    evaluations = []

    def predict(windows):
        evaluations.append(windows)
        return windows[:, -1] + 1

    answers, accepted, (path,) = issue(current, guesses, predict, True)
    np.testing.assert_array_equal(answers, [[5, 9, 10]])
    np.testing.assert_array_equal(accepted, [0])
    assert path.consume(np.array([2, 3, 4, 8])) == (9, True)
    assert path.consume(np.array([3, 4, 8, 9])) == (10, True)
    assert path.consume(np.array([4, 8, 9, 10])) is None
    assert len(evaluations) == 1 and evaluations[0].shape == (3, 4)
    _, _, (pruned,) = issue(current, guesses, predict, False)
    assert pruned.consume(np.array([2, 3, 4, 8])) is None


def test_accepted_guess_does_not_authorize_a_different_input_or_later_splice():
    path = Pending(np.array([1, 2, 3, 4]), np.array([5, 6]), np.array([5, 6, 7]), 2, True)
    assert path.consume(np.array([0, 3, 4, 5])) is None
    assert path.consume(np.array([3, 4, 5, 6])) is None
    with pytest.raises(ValueError):
        Pending(np.arange(4), np.arange(2), np.arange(1), 0, False)


def test_rejected_branch_serves_only_the_cursor_that_follows_it():
    contexts = np.lib.stride_tricks.sliding_window_view(np.array([[1, 2, 3, 4, 8, 9], [1, 2, 3, 4, 5, 6]]), 4, axis=1)
    calls = []

    def predict(batch):
        calls.append(batch.copy())
        return batch[:, -1] + 1

    trace = serve(contexts, Policy('word', 2), predict, lambda key, plan: (np.array([8, 9]), True))
    np.testing.assert_array_equal(trace['answer'], [[5, 9, 10], [5, 6, 7]])
    np.testing.assert_array_equal(trace['rejected'], [[0, 1, 1], [0, 0, 0]])
    np.testing.assert_array_equal(trace['loaded'], [[1, 0, 0], [1, 1, 0]])
    assert sum(map(len, calls)) == 9
    plan = Policy('word', 2)
    audit(trace, contexts[:, :, -1] + 1, contexts, plan)
    assert trace['waste'].sum() == 3 and trace['on_override'].sum() == 2
    samples = list(witnesses(plan, trace, contexts, trace['answer'], {'novel': np.ones_like(trace['used'], bool)}))
    assert [item['returned'] for item in samples] == [9, 10]


@pytest.mark.parametrize('plan', list(policies()), ids=lambda plan: plan.name)
def test_every_policy_is_causal_cold_and_charges_shifted_evaluations(plan):
    tokens = np.tile(np.arange(5), (2, 14))
    tokens[1, 45:] = 7
    contexts = np.lib.stride_tricks.sliding_window_view(tokens, 32, axis=1)
    calls, loads = [], []

    def predict(batch):
        calls.append(len(batch))
        return (batch[:, 0] + batch[:, -1]) % 65

    def load(key, policy):
        loads.append(key)
        return np.arange(policy.depth), key % 2 == 0

    trace = serve(contexts, plan, predict, load)
    np.testing.assert_array_equal(trace['answer'], (contexts[:, :, 0] + contexts[:, :, -1]) % 65)
    hits = trace['used'] + trace['memo_hit']
    assert not hits[:, 0].any() and hits.max() <= 1
    assert not trace['submitted'][:, -1].any()
    assert len(loads) == trace['loaded'].sum()
    assert sum(calls) == hits.size - hits.sum() + trace['submitted'].sum()
    for field in ('submitted', 'first', 'answer', 'used', 'rejected', 'memo_hit'):
        np.testing.assert_array_equal(trace[field][0, :14], trace[field][1, :14])


def test_novel_masks_do_not_move_cursors_or_join_block_boundaries():
    ordinary = np.arange(32)
    loop = ordinary % 9
    contexts = np.array([[ordinary, ordinary, loop], [ordinary, ordinary + 1, loop]])
    masks = novelty(contexts)
    np.testing.assert_array_equal(masks['block_first'], [[1, 0, 1], [1, 1, 1]])
    np.testing.assert_array_equal(masks['global_first'], [[1, 0, 1], [0, 1, 0]])
    np.testing.assert_array_equal(masks['novel'], [[1, 0, 0], [0, 1, 0]])


def test_gate_pays_for_negative_answers_and_timing_includes_cold_slots():
    plan = Policy('gate', 1)
    current = np.zeros((1, 4, 32), int)
    trace = serve(current, plan, lambda batch: batch[:, 0], lambda key, policy: (np.array([0]), False))
    audit(trace, np.zeros((1, 4)), current, plan)
    parts = dict(plates=3, pickups=1, keys=1, code_bits=1, vocabulary=2, code_contacts=1,
                 straps=1, joined=0, opposed=0, comparisons=1)
    warm, times = bill(plan, trace, 'aperture_code', parts, np.array([1]))
    cold, _ = bill(plan, trace, 'aperture_code', parts, np.array([1]), True)
    assert warm['slots'] == 3 and warm['rounds'] == 4 and warm['submitted'] == 0
    assert warm['total_ms'] == pytest.approx(4 + 3 * 4.568 + warm['operations'] * 1e-6)
    assert cold['slots'] == 68 and cold['total_ms'] - times.sum() == pytest.approx(cold['setup_ms'])
    assert cold['drive_nj'] == pytest.approx(68 * 12.)


def test_shared_stall_selects_by_call_count_and_never_breaks_a_matched_tie():
    bills = [dict(policy=name, device='test', total_ms=total, rounds=count, cold=False)
             for name, total, count in [('single', 12., 12), ('few', 20., 8), ('slow', 23., 8), ('never', 19., 11)]]
    best = envelope(bills)
    assert [item['policy'] for item in best] == ['single', 'few']
    assert best[0]['end_ms'] == best[1]['start_ms'] == 2.
    assert best[1]['end_ms'] is None


@pytest.mark.parametrize('plan', HOST_PLANS, ids=lambda plan: plan.name)
def test_single_request_host_matches_logical_schedule_including_zero_answers(plan):
    stream = np.tile(np.arange(6), 12)
    stream[53] = 8
    contexts = np.lib.stride_tricks.sliding_window_view(stream, 32)

    def predict(batch):
        return (batch[:, -1] + 2) % 6

    def load(key, policy):
        return np.array([0]), False

    trace = serve(contexts[None], plan, predict, load)
    answers, rounds, submitted, elapsed, times = timed(contexts, plan, predict, load)
    np.testing.assert_array_equal(answers, trace['answer'][0])
    assert rounds == len(answers) - trace['memo_hit'].sum() - trace['used'].sum()
    assert submitted == trace['submitted'].sum() and elapsed >= times.sum()