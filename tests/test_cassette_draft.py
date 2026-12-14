import numpy as np
import pytest

from analysis.cassette_draft import CONTEXT, Trace, compile_rows, compile_tables, generated, key, route
from analysis.cassette_draft_decode import generate
from analysis.cassette_draft_study import (
    certify, decode, dictionary, exposure, followups, overrides, pack, packets, payloads, proposals, relative,
    score, select, shuffled, sparse_lookup,
)
from simulations.cassette_join import QUIET


def test_target_is_causal_and_predicts_its_own_continuation():
    torch = pytest.importorskip('torch')
    from analysis.cassette_draft_target import Target, greedy, text_trace

    with torch.random.fork_rng(), torch.inference_mode():
        torch.manual_seed(111)
        target = Target(7).eval()
        inputs = torch.randint(7, (3, CONTEXT))
        changed = inputs.clone()
        changed[:, 15:] = (changed[:, 15:] + 1) % 7
        torch.testing.assert_close(target(inputs)[:, :15], target(changed)[:, :15])
        first, pair = greedy(target, inputs)
        torch.testing.assert_close(pair[:, 0], first.argmax(-1))
        advanced = torch.cat((inputs, pair[:, :1]), dim=1)[:, 1:]
        torch.testing.assert_close(pair[:, 1], target(advanced)[:, -1].argmax(-1))
        answers, perplexity = text_trace(target, inputs.flatten().numpy())
        assert len(answers) == inputs.numel() - CONTEXT + 1 and np.isfinite(perplexity)
        np.testing.assert_array_equal(answers[::CONTEXT], pair.numpy())


def test_compiler_matches_exhaustive_best_single_question():
    counts = np.random.default_rng(111).integers(0, 5, (12, 4, 4))
    counts[0] = 0
    for matrix, row in zip(counts, compile_rows(counts)):
        trigger, normal, exception, blind, gain = row
        total = matrix.sum(axis=0)
        optimum = max(total[base] - matrix[choice, base] + matrix[choice, alt]
                      for choice, base, alt in np.ndindex(matrix.shape + (4,)))
        assert total[blind] == total.max()
        assert gain == optimum - total.max()
        assert total[normal] - matrix[trigger, normal] + matrix[trigger, exception] == optimum
        if not gain:
            assert normal == exception == blind


def test_rollout_exposes_only_earlier_pairs_and_table_backs_off_to_last_token():
    prompts = np.zeros((2, CONTEXT), int)
    prompts[1, -1] = 1
    pairs = np.array([[[0, 1], [1, 2]], [[2, 0], [1, 1]]])
    trace = generated(prompts, pairs)
    np.testing.assert_array_equal(trace.visible[:, -2:], [[0, 0], [0, 1], [0, 1], [2, 0]])
    np.testing.assert_array_equal(trace.arriving, [0, 1, 2, 1])
    train = Trace(np.array([[0, 0, 1]] * 4), np.array([0, 0, 1, 2]), np.array([2, 2, 1, 2]))
    tables = compile_tables(train, 3)
    for prefix in range(3):
        indices = key(np.array([[prefix, 1]] * 4), 3)
        np.testing.assert_array_equal(route(tables['rows'][indices], train.arriving), train.target)
        np.testing.assert_array_equal(tables['direct3'][indices, train.arriving], train.target)
        assert tables['seen'][indices[0]] == (prefix == 0)


def test_compact_mask_uses_training_gain_and_falls_back_when_absent():
    rows = np.array([[1, 0, mask, 1, 1] for mask in range(1, 10)] + [[1, 1, 8, 0, 5]])
    masks = dictionary(rows)
    np.testing.assert_array_equal(masks, [0, 9, 1, 2, 3, 4, 5, 6])
    packed = pack(rows, masks)
    for arriving in (np.ones(len(rows), int), np.zeros(len(rows), int)):
        result = select(packed, masks, arriving)
        np.testing.assert_array_equal(result, np.where(packed[:, 2], route(rows, arriving), rows[:, 3]))


def test_labels_cannot_change_any_proposal_and_shuffle_stays_in_suffix():
    rng = np.random.default_rng(112)
    trace = Trace(rng.integers(4, size=(128, 3)), rng.integers(4, size=128), rng.integers(4, size=128))
    tables = compile_tables(trace, 4)
    masks = {'learned': dictionary(tables['rows'])}
    packed = {'learned': pack(tables['rows'], masks['learned'])}
    answers = proposals(trace, tables, masks, packed)
    shifted = proposals(trace._replace(target=(trace.target + 1) % 4), tables, masks, packed)
    for method in answers:
        np.testing.assert_array_equal(answers[method], shifted[method])
    indices = key(trace.visible, 4)
    mixed = shuffled(indices, trace.arriving)
    for index in np.unique(indices):
        np.testing.assert_array_equal(np.sort(mixed[indices == index]), np.sort(trace.arriving[indices == index]))
    for row in score('sample', trace, tables, answers):
        assert row['accepted'] + row['rejected'] == 128 and not row['wrong_after_check']


def test_quiet_is_a_paid_history_and_not_a_reset():
    rows = np.array([[0, 1, 1], [0, 1, 0], [0, 0, 0], [0, 0, 1]])
    matrix = np.ones((1, 2, 6, 4))
    matrix[:, 1, 3, 1] = matrix[:, 1, 0, 2] = -1
    address = np.array([0, 1, 0, 0])
    plain = packets(rows, False)
    requested, either = exposure(matrix, plain, address)
    np.testing.assert_array_equal(requested, [False, True, False, False])
    np.testing.assert_array_equal(either, [False, True, False, True])
    muted = packets(rows, True)
    assert not exposure(matrix, muted, address)[1].any()
    assert not certify(matrix, False)['passed'] and certify(matrix, True)['passed']
    matrix[:, 1, QUIET, 1] = -1
    assert exposure(matrix, muted, address)[0][1] and not certify(matrix, True)['passed']


def test_every_candidate_pair_decodes_on_both_branches():
    pairs = np.array(list(np.ndindex(65, 65)))
    rows = np.column_stack((np.zeros(len(pairs), int), pairs))
    for mute in (False, True):
        commands = packets(rows, mute)
        for branch in (0, 1):
            recovered = decode(commands, rows[:, 1], np.full(len(pairs), branch))
            np.testing.assert_array_equal(recovered, pairs[:, branch])


def test_relative_masks_and_sorted_overrides_obey_the_payload_limit():
    rng = np.random.default_rng(114)
    training = Trace(rng.integers(5, size=(512, 3)), rng.integers(5, size=512), rng.integers(5, size=512))
    tables = compile_tables(training, 5)
    relative_rows, masks = relative(tables['rows'], 5)
    entries = overrides(training, tables)
    answers = followups(training, tables, relative_rows, masks, entries)
    np.testing.assert_array_equal(answers['relative'], route(tables['rows'][key(training.visible, 5)], training.arriving))
    assert (np.diff(entries[:, 0]) > 0).all()
    keys = np.array([0, 12, 13, 20, 60])
    fallback = np.full_like(keys, 2)
    np.testing.assert_array_equal(sparse_lookup(keys, fallback, np.array([[12, 4], [20, 3]])), [2, 4, 2, 3, 2])
    bits = payloads(65)
    assert bits['sparse'] <= bits['relative'] < bits['sparse'] + 26
    assert bits['relative'] == 4225 * 17 + 65 * 49


def test_rejection_discards_only_the_false_branch_and_charges_both_checks():
    prompts = np.array([[0, 1, 2], [1, 4, 2], [3, 4, 6]])

    def target(context):
        return (context[:, -1] + 1) % 7

    def wrong(context):
        return (context[:, -1] + 2) % 7

    def mixed(context):
        return np.where(context[:, -1] % 2, wrong(context), target(context))

    for length in (1, 2, 3, 4, 15, 16):
        serial, _ = generate(prompts, length, target, None)
        expected = (prompts[:, -1:] + np.arange(1, length + 1)) % 7
        np.testing.assert_array_equal(serial, expected)
        for draft in (wrong, target, mixed):
            output, counts = generate(prompts, length, target, draft, np.ones((7, 7), int))
            np.testing.assert_array_equal(output, expected)
            np.testing.assert_array_equal(counts['prefetched'], counts['active'])
            np.testing.assert_array_equal(counts['used'], counts['attempts'])
            if draft is wrong:
                assert not counts['accepted'].any()
                assert (counts['attempts'] == max(0, length - 2)).all()
            if draft is target:
                np.testing.assert_array_equal(counts['attempts'], counts['accepted'])