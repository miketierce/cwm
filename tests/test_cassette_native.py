import numpy as np
import pytest

from analysis.cassette_native import (
    BINS, COUNTER_RATE, PATHS, PHASES, RATE, SAMPLES, Frames, challenges, count_edges, decode, error_limits,
    previous_bin, receive, samples, sign_witness, spectrum,
)
from analysis.cassette_native_service import POLICIES, bill, comparison, infer, readiness
from analysis.cassette_native_study import observations
from simulations.cassette_delay_compare import HIGH, LEVEL, LOW, solution
from simulations.cassette_fixed_rom import ALLOWANCE, SLOT, TONES
from simulations.cassette_lifetimes import SLOW, TAP, reference_motion
from simulations.cassette_native import EARLY, GRID, LATE, Alternating, guard, norm, score


def test_real_folded_bins_recover_every_tone_without_the_source_id():
    np.testing.assert_array_equal(BINS, np.arange(68, 3, -1))
    phases = np.linspace(.011, 2 * np.pi + .011, 29, endpoint=False)[:, None]
    for gain in (LOW, HIGH):
        waves = samples(TONES, gain, phases)
        expected = np.broadcast_to(np.arange(len(TONES)), waves.shape[:-1])
        np.testing.assert_array_equal(spectrum(waves).argmax(axis=-1), expected)
        np.testing.assert_allclose(spectrum(waves).max(axis=-1), gain, atol=1e-11, rtol=0)
        np.testing.assert_array_equal(count_edges(waves), expected)
    with pytest.raises(ValueError):
        spectrum(np.zeros(SAMPLES - 1))


def test_unfiltered_baseband_can_impersonate_the_entire_grid():
    np.testing.assert_allclose(samples(TONES, phase=.4), samples(RATE - TONES, phase=-.4), atol=1e-12, rtol=0)


def test_folded_sample_error_can_break_edge_count_but_not_the_fft():
    clean, altered = sign_witness()
    assert np.sqrt(2 * np.mean((altered - clean) ** 2)) <= ALLOWANCE
    assert clean[-1] < 0 < clean[0] and clean[1] < 0
    assert count_edges(clean) == 0 and count_edges(altered) == 1
    assert decode(altered, 'fft') == 0
    assert decode(np.zeros(SAMPLES), 'fft') == -1
    assert decode(np.zeros(SAMPLES), 'counter') == -1


def test_guarded_one_bit_path_and_spectral_path_cover_all_tones():
    folded, wide = error_limits()
    assert folded['certified_tones'] < 65 and wide['certified_tones'] == 65
    assert folded['clipping_free'] and folded['bin_error'] < .5 < folded['true_lower']
    phase = PHASES[:, None]
    time = np.arange(wide['samples']) / COUNTER_RATE
    for gain in (LOW, HIGH):
        waves = gain * np.cos(2 * np.pi * TONES[:, None] * time + phase[..., None])
        target = np.broadcast_to(np.arange(len(TONES)), waves.shape[:-1])
        worst = abs(waves).argmin(axis=-1)
        rows = np.indices(target.shape)
        selected = (*rows, worst)
        waves[selected] -= np.copysign(wide['point_error'], waves[selected])
        np.testing.assert_array_equal(decode(waves, 'counter'), target)
        np.testing.assert_array_equal(decode(samples(TONES, gain, phase), 'fft'), target)


@pytest.mark.parametrize('start', [EARLY, LATE])
def test_raw_plant_reproduces_free_waveform_across_switches(start):
    model = solution(quality=SLOW)
    store = Alternating(model, start, 1)
    assert not store.read().any()
    for tick, symbol in enumerate((0, 12, 63, 21)):
        voltage = LOW * np.cos(2 * np.pi * TONES[symbol] * GRID + .37)
        store.write(voltage[None, :])
        expected = reference_motion(model, SLOT, start + GRID)[symbol]
        if tick >= 2:
            earlier = (0, 12)[tick - 2]
            expected += reference_motion(model, 3 * SLOT, start + GRID)[earlier]
        np.testing.assert_allclose(store.read()[0], (LOW * np.exp(.37j) * expected).real * len(TONES), atol=1e-10)


@pytest.mark.parametrize('start', [EARLY, LATE])
def test_fixed_frame_gate_never_accepts_a_nominal_rival(start):
    model = solution(quality=SLOW)
    settings, safe = guard(model, start)
    assert settings['wrong_upper'] <= LEVEL
    store = Alternating(model, start, len(TONES))
    store.write(LOW * np.cos(2 * np.pi * TONES[:, None] * GRID + .91))
    old = store.read()
    taps = HIGH * np.cos(2 * np.pi * TONES[:, None] * (start + np.r_[-TAP, GRID]) - .73)
    similarity = score(old[:, None], taps[None])
    accepted = (norm(old)[:, None] > settings['gate']) & (similarity > LEVEL)
    assert not accepted[~np.eye(len(TONES), dtype=bool)].any()
    assert accepted.diagonal()[safe].all()


def test_electrical_repeat_filter_has_no_access_to_current_id():
    signals = samples(TONES, LOW, .31)
    result = previous_bin(signals[:, None], np.arange(len(TONES)))
    np.testing.assert_array_equal(result, np.eye(len(TONES), dtype=bool))
    assert not previous_bin(np.zeros_like(signals), np.arange(len(TONES))).any()
    with pytest.raises(ValueError):
        previous_bin(signals[0], np.array(-1))


def test_grid_challenge_distinguishes_silence_from_out_of_band_images():
    cases = list(challenges())
    assert all(row['correct'] == row['cases'] for row in cases if row['test'] == 'dropout')
    for row in cases:
        if row['test'] == 'image' and row['method'] == 'fft':
            assert row['wrong'] == row['cases']
        if row['test'] == 'grid' and (row['method'] == 'fft' or row['rate'] == COUNTER_RATE):
            assert row['correct'] == row['cases']


@pytest.mark.parametrize('path', PATHS)
@pytest.mark.parametrize('stressed', [False, True])
def test_cold_receivers_recover_real_frames_and_only_pay_for_actual_fallbacks(path, stressed):
    symbols = np.array([[1, 1, 1, 0, 62, 64, 64, 1], [0, 64, 0, 64, 1, 1, 0, 0]])
    source = Frames(symbols, stressed)
    model = solution(quality=SLOW)
    ids, flags, acquired, weak = receive(source, path, model)
    np.testing.assert_array_equal(ids, symbols)
    assert not flags[:, 0].any() and not (weak & flags).any()
    assert not (flags[:, 1:] & (symbols[:, 1:] != symbols[:, :-1])).any()
    if path.startswith('early_') or path == 'bin_fft':
        np.testing.assert_array_equal(flags[:, 1:], symbols[:, 1:] == symbols[:, :-1])
    if path.startswith('early_'):
        np.testing.assert_array_equal(acquired, ~flags)
    else:
        assert acquired.all()


@pytest.mark.parametrize('path', PATHS)
def test_silent_input_after_valid_frame_cannot_reuse_the_previous_symbol(path):
    source = Frames(np.array([[1, 1]]), False)
    source.gain[:, 1] = 0.
    with pytest.raises(ValueError, match='invalid frame'):
        receive(source, path, solution(quality=SLOW))


def test_first_answer_has_no_prior_suggestion_even_on_a_symbol_repeat():
    symbols = np.minimum(np.arange(35), 30)[None]
    truth = symbols[:, :4]
    reused = symbols == 30
    reused[:, 30] = False
    recovered = symbols, reused, ~reused, np.zeros_like(reused)
    safe = np.ones(len(TONES), bool)
    audit = observations(symbols, truth, recovered, safe)
    assert audit['equal'][0] == 4
    assert audit['equal_with_prior_answer'][0] == audit['wrong_if_symbol_only'][0] == 3
    reused[:, 32] = False
    with pytest.raises(ValueError, match='missed guaranteed'):
        observations(symbols, truth, recovered, safe)


@pytest.mark.parametrize('policy', POLICIES)
def test_received_contexts_authorize_answers_not_one_repeated_symbol(policy):
    ids = np.zeros((2, 70), int)
    ids[1, 32] = 4
    evaluated = []

    def predict(context):
        evaluated.append(len(context))
        return (context.sum(axis=1) + context[:, 0]) % 65

    actual, paid = infer(ids, policy, predict)
    states = np.lib.stride_tricks.sliding_window_view(ids, 32, axis=1)
    np.testing.assert_array_equal(actual, (states.sum(axis=2) + states[:, :, 0]) % 65)
    assert paid[:, 0].all() and sum(evaluated) == paid.sum()
    assert paid[1, 2] and not (policy == 'memo' and paid[1, 33])


def test_paid_miss_must_finish_within_arrival_slot_not_just_begin():
    flags = np.zeros((1, 35), bool)
    flags[:, 32] = True
    calls = np.array([[True, True, False, True]])
    assert readiness('early_fft', flags)[0, 32] == pytest.approx(1.501)
    early, _ = bill('early_fft', 'adjacent', flags, ~flags, calls)
    late, _ = bill('late_fft', 'adjacent', flags, np.ones_like(flags), calls)
    assert early['late'] == 0 and early['worst_ms'] == pytest.approx(3.501)
    assert late['late'] == 3 and late['relaxed_late'] == 0
    assert late['captures'] == 35 and early['captures'] == 34
    assert late['per_on_time_nj'] == late['total_nj']
    assert early['actuation_nj'] == pytest.approx(140.)


def test_decode_precheck_cannot_claim_a_saved_conversion_using_a_buffer():
    flags = np.ones((1, 64), bool)
    flags[:, 0] = False
    paid = np.ones((1, 33), bool)
    adc, _ = bill('bin_fft', 'fresh', flags, np.ones_like(flags), paid)
    mechanical, _ = bill('early_fft', 'fresh', flags, ~flags, paid)
    assert adc['conversion_nj'] == pytest.approx(.14 * 64)
    assert mechanical['conversion_nj'] == pytest.approx(.14)
    with pytest.raises(ValueError):
        bill('early_fft', 'fresh', flags, flags, paid)
    for path in ('bin_fft', 'late_fft'):
        with pytest.raises(ValueError, match='buffered'):
            bill(path, 'fresh', flags, ~flags, paid)


def test_break_even_varies_only_the_price_of_actual_conversions():
    kept = np.ones((3, 64), bool)
    kept[:, ::3] = False
    calls = np.ones((3, 33), bool)
    result = comparison('fft', kept, ~kept, calls)
    for price, load in (('break_even_adc_pj', 1.), ('free_drive_break_even_adc_pj', 0.)):
        direct, _ = bill('fft', 'memo', np.zeros_like(kept), np.ones_like(kept), calls, result[price])
        gate, _ = bill('early_fft', 'memo', kept, ~kept, calls, result[price], load)
        assert direct['total_nj'] == pytest.approx(gate['total_nj'], abs=1e-8)
    counter = comparison('counter', kept, ~kept, calls)
    assert counter['break_even_adc_pj'] is None
    assert counter['free_drive_all_repeats_nj'] > 0
    assert counter['cost_per_frame_nj'] - counter['free_drive_cost_nj'] == pytest.approx(4.)