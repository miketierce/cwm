import numpy as np
import pytest

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception_cost import events, ledger
from analysis.cassette_exception_holdout import (
    BLOCK, LENGTH, Policy, encode, identities, interval, partition, resample, search_reads, verification, weights,
)


def test_block_split_never_crosses_and_removes_old_contexts():
    tokens = np.repeat([0, 1, 2], BLOCK)
    prior = identities(np.ones((1, CONTEXT), int))
    visible, groups, counts = partition(np.r_[tokens, 0, 1], prior)
    assert not (groups == 1).any()
    assert (visible == groups[:, None]).all()
    assert counts['excluded'] == BLOCK - CONTEXT + 1 and counts['trimmed'] == 2
    alphabet = np.frombuffer(b' ab', np.uint8)
    assert alphabet[encode(b'a01b  a.', alphabet)].tobytes() == b'a b  a '


def test_distinct_contexts_and_keys_each_have_one_vote_and_blocks_move_together():
    visible = np.repeat(np.array([0, 0, 0, 1, 2])[:, None], CONTEXT, axis=1)
    triples = np.array([[0, 1, 2]] * 4 + [[3, 2, 1]])
    units = dict(weights(visible, triples))
    np.testing.assert_allclose(units['context'], [1/3, 1/3, 1/3, 1, 1])
    np.testing.assert_allclose(units['triple'], [.25, .25, .25, .25, 1])
    index, draws = resample(np.array([5, 5, 5, 8, 8]))
    np.testing.assert_array_equal(index, [0, 0, 0, 1, 1])
    assert (draws.sum(axis=1) == 2).all()
    np.testing.assert_allclose(interval(np.array([0, 2]), np.array([3, 2]), draws), [0., 1.])


def test_decoder_does_not_see_an_exception_address_or_correction_table():
    rom = {'direct2': np.zeros(65 ** 2, int)}
    program = dict(row=5, correction=9)
    path = Policy('archived', 1, np.arange(65) == 3)
    inputs = np.array([[3, 0, 5], [4, 0, 5], [3, 0, 6]])
    predicted, fired = path.predict(rom, program, inputs)
    np.testing.assert_array_equal(predicted, [9, 0, 0])
    np.testing.assert_array_equal(fired, [True, False, False])


def test_verification_rejects_bad_drafts_and_counts_unused_queries_and_search():
    prompts = np.zeros((3, CONTEXT), int)
    rom = dict(direct1=np.zeros(65, int), direct2=np.ones(65 ** 2, int), sparse=np.array([[0, 0]]))
    program = dict(row=1, correction=0)
    paths = [Policy('nominal', 0, np.ones(65, bool)), Policy('sparse')]

    def target(inputs):
        return np.zeros(len(inputs), int)

    serial, measured, sparse = verification(prompts, target, rom, [program, program], paths)
    assert serial['tokens'] == serial['rounds'] == len(prompts) * LENGTH
    assert measured['enabled'] == 0 and measured['discarded'] == measured['attempts'] > 0
    assert sparse['probes'] == sparse['attempts'] == sparse['accepted'] > 0
    assert measured['wrong'] == sparse['wrong'] == 0
    assert search_reads(np.array([[2, 1], [3, 2], [7, 0]]), np.arange(10)) == 20


def test_full_cost_keeps_settling_acquisition_idle_and_rejected_windows_separate():
    record = dict(path='enrolled', stage=0, tokens=10, singles=2, attempts=5, discarded=2,
                  windows=12, wrong=0, probes=0, enabled=1)
    warm, cold, copy = ledger([record])
    assert warm['samples'] == 5 * 8064 * 8 and warm['unused'] == 4
    assert warm['settle_ms'] == 250 and warm['candidate_aperture_ms'] == pytest.approx(132.57536)
    assert not warm['aperture_fits'] and copy['aperture_fits']
    assert cold['calibration'] == 4840 and cold['standing_nj'] > warm['standing_nj']
    assert copy['samples'] == 0 and copy['helper_bytes'] == 4225 + 3 + 9
    assert copy['per_token_pair_2_nj'] == pytest.approx((12000 + copy['other_nj']) / 10)
    sparse = events(dict(record, path='sparse', stage=-1, probes=49))
    assert sparse['helper_bytes'] == 7793 and sparse['operations'] == 2 * 10 + 5 + 2 + 5 * 5 + 98
    with pytest.raises(ValueError):
        events(dict(record, wrong=1))