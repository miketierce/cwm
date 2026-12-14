import numpy as np
import pytest

from analysis.cassette_tracking_echo import combination, conditional
from analysis.cassette_tracking_lookup import (
    BLOCKS, METHODS, SEEDS, SIZES, WEIGHT, order_candidates, prefix_scores, rerank, select_budgets,
)
from analysis.cassette_tracking_phase import predict_center
from analysis.cassette_tracking_progressive import build, search, select_prefix
from analysis.cassette_tracking_signed import assess, balanced, ternary
from analysis.cassette_tracking_zoom import flank_estimate, forecasts
from simulations.cassette_history import WARMUP, sign_table
from simulations.cassette_similarity import BLOCK, WORD, frames
from simulations.cassette_tracking import (
    REFRESH, SEED, bridge, channels, decisions, evaluate, levels, refresh_traffic, voltage,
)


def test_reference_cancels_common_but_not_differential_gain():
    inputs = frames(73727., 0., SEED, blocks=64)
    fresh = refresh_traffic(inputs, 73727., 0., SEED)
    model = np.array([WORD / 8])
    fields = channels(inputs, fresh, model, model, model, SEED)
    baseline = levels(inputs, fresh, fields, 'stable')
    change = levels(inputs, fresh, fields, 'down')
    faulty = levels(inputs, fresh, fields, 'reference_only')
    for name in ('matched', 'other', 'live_rx'):
        np.testing.assert_allclose(change[name], baseline[name], atol=1e-12)
        np.testing.assert_allclose(faulty[name], baseline[name] / 1.08 ** 2, atol=1e-12)
    np.testing.assert_allclose(change['held'], baseline['held'] * .92 ** 2, atol=1e-12)
    np.testing.assert_allclose(faulty['held'], baseline['held'])


def test_extra_pilots_consume_time_and_see_same_change():
    original = frames(73727., .01, SEED, blocks=64)
    fast = refresh_traffic(original, 73727., .01, SEED)
    assert len(fast.pilots) == 4 * len(original.pilots)
    assert len(fast.inputs) - len(original.inputs) == 3 * len(original.pilots)
    np.testing.assert_array_equal(original.inputs[WARMUP + original.unknown], fast.inputs[WARMUP + fast.unknown])
    np.testing.assert_array_equal(original.noise[0, original.unknown], fast.noise[0, fast.unknown])
    np.testing.assert_allclose(voltage(fast, 'down', REFRESH)[0][fast.pilots[:5]], [1., .92, .92, .92, 1.])
    np.testing.assert_allclose(voltage(fast, 'ramp', REFRESH)[0][fast.unknown], voltage(original, 'ramp')[0][original.unknown])


def test_pilot_ratio_does_not_see_a_future_pilot():
    inputs = frames(73727., 0., SEED, blocks=64)
    power = np.ones(len(inputs.other_noise))
    reference = power.copy()
    reference[inputs.pilots[1]] = 3
    result = bridge(power, reference, inputs)
    np.testing.assert_allclose(result[:BLOCK], 1.)
    np.testing.assert_allclose(result[BLOCK:2 * BLOCK], 3.)
    np.testing.assert_allclose(result[2 * BLOCK:], 1.)


@pytest.mark.parametrize('policy', ['survivors', 'middle'])
def test_verifier_cannot_recover_dropped_target(policy):
    level = np.array([.33, .34, .6, .92])
    output, verified = decisions(level, np.array([1., 1., .5, .3]), policy)
    assert output[0] == 2 and not verified[0]
    np.testing.assert_array_equal(output[1:3], [0, 1])
    assert bool(verified[-1]) == (policy == 'survivors')
    assert output[-1] == (2 if policy == 'survivors' else 0)


def test_survival_is_stricter_than_rounded_final_accuracy():
    labels = np.arange(5).repeat(BLOCK)
    rejected = np.zeros(len(labels), bool)
    rejected[0] = True
    output = np.where(rejected, 2, np.minimum(labels, 2))
    result = evaluate(labels, output, np.zeros_like(rejected), rejected)
    assert result['joint'] and result['lost_exact'] == 1
    assert not result['cascade_ok']


def test_two_probe_common_gain_and_translation():
    frequencies = np.linspace(90, 110, 41)
    shifts = np.r_[np.zeros(5), 1., -1., 0.]
    profiles = np.exp(-((frequencies - 100 - shifts[:, None]) / 6) ** 2)
    profiles *= np.linspace(1, 2, len(shifts))[:, None]
    actual, low, high, _ = flank_estimate(frequencies, profiles, 100, 6)
    assert (low, high) == (97, 103)
    np.testing.assert_allclose(actual, 100 + shifts, atol=1e-10)


def test_next_prediction_cannot_see_current_sweep():
    full = np.arange(100., 111.)
    previous = forecasts(full, full, np.tile(full, (3, 1)))
    changed = full.copy()
    changed[7:] += 8
    later = forecasts(changed, changed, np.tile(changed, (3, 1)))
    for name in previous:
        np.testing.assert_array_equal(previous[name][:3], later[name][:3])
    frequencies = np.arange(95., 106.)
    phases = np.outer(np.arange(1, 12), np.ones(11)) * (1 + 2j)
    estimates = predict_center(frequencies, phases, 100, [98, 102], np.zeros(6))
    np.testing.assert_allclose(estimates['bridge'], estimates['previous_bin'])


def test_late_gate_calibrated_on_pilot_and_uses_only_ambiguous_observations():
    taps = np.stack([WORD * (2 + 3j), WORD * (1 - 1j)])
    weights = combination(taps)
    assert weights.sum() == pytest.approx(1.)
    first = np.array([0., .39, .99])
    result, request = conditional(first, np.array([np.nan, .65, np.nan]), weights)
    np.testing.assert_array_equal(request, [False, True, False])
    np.testing.assert_array_equal(result, [2, 1, 0])


def test_balanced_phase_readout_preserves_orientation_and_distance():
    words = sign_table(8)
    projection = words @ WORD / 8
    reference = 7 - 2j
    levels = balanced(projection * reference, reference)
    np.testing.assert_allclose(levels, projection, atol=1e-12)
    np.testing.assert_allclose(levels, -balanced(-projection * reference, reference), atol=1e-12)
    truth = np.rint(4 * (1 - projection)).astype(int)
    stats, full, coarse = assess(truth, levels)
    assert stats['tie_error'] == 0 and stats['macro_nine'] == 1
    assert full.trace() == 256 and coarse[4, 1] == 70
    np.testing.assert_array_equal(ternary(levels), np.where(truth == 4, 1, 2 * (truth > 4)))
    np.testing.assert_allclose(balanced(projection * reference, reference, 90), 0., atol=1e-12)


def test_validation_cutoff_requires_every_seed():
    values = {(bits, method, count, seed): .96 if count >= (500 if seed == SEEDS[-1] else 100) else .93
              for bits in BLOCKS for method in METHODS for count in SIZES for seed in SEEDS}
    assert set(select_budgets(values).values()) == {500}


def test_shortlist_ignores_distance_outside_selected_set_and_handles_ties():
    scores = np.array([3, 2, 1, 2, 2])
    np.testing.assert_array_equal(select_prefix(scores, 3), [1, 2, 3])
    base = np.array([[20.], [2.], [4.], [0.], [8.]])
    winners = rerank(base, np.array([[0.]]), np.array([[1, 2, 0, 4, 3]]), 2, top=1)
    assert winners[0, 0] == 1


def test_noiseless_hamming_proxy_and_progressive_prefix():
    random = np.random.default_rng(SEED)
    base = random.normal(size=(1100, 6))
    queries = base[[10, 55]]
    noiseless = np.eye(3)[[0, 1, 2, 2, 2]]
    scores = {(count, name): values.copy() for count, name, values in prefix_scores(base, queries, SEED, noiseless)}
    for count in BLOCKS:
        np.testing.assert_array_equal(scores[count, 'ternary'], scores[count, 'confusion'])
    ordered = order_candidates(scores[8, 'hamming'], SEED)
    expected = rerank(base, queries, ordered, 1000)
    index = build(base, SEED)
    for row, query in enumerate(queries):
        np.testing.assert_array_equal(search(base, query, index, WEIGHT, 1000), expected[row])