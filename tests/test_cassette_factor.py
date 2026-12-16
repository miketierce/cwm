from collections import defaultdict

import numpy as np
import pytest
import torch

from analysis.cassette_factor import BASELINES, REPLACED, RULES, Factors, Service, grid, packed
from analysis.cassette_factor_host import PLANS, build, execute
from analysis.cassette_factor_live import MODES, Exceptions, Live, signed20, validate
from analysis.cassette_factor_precision import BITS, PRIMARY, images, pack_signed, quantize, unpack_signed
from analysis.cassette_factor_retry import LIMITS, decide, resident, retry_counts
from analysis.cassette_factor_service import calculate, edits, measure_scores, runs
from analysis.cassette_factor_study import main, replay
from analysis.cassette_factor_tie import comparisons, signed_gap
from analysis.cassette_factor_wave import detector, experiment, rectangle
from analysis.cassette_logit import CONTEXT, SIZE, frozen_model
from analysis.cassette_logit_update import Reader


@torch.inference_mode()
def test_sum_needs_joint_normalization_and_matches_every_frozen_projection():
    model = frozen_model().double()
    tokens = grid()
    reference = packed(Reader(model).gather(tokens))
    assert reference.shape == (SIZE, CONTEXT, 256)
    for rule in ('joint', 'scalar', 'separate'):
        factors = Factors(model, rule)
        output = packed(factors.gather(tokens, model.layers[0].self_attn))
        assert torch.equal(output[..., :64], reference[..., :64])
        if rule == 'separate':
            assert (output - reference).abs().max() > 1e-5
        else:
            torch.testing.assert_close(output, reference, atol=1e-10, rtol=0.)


def test_the_pair_correction_is_not_hidden_in_the_component_budget():
    model = frozen_model()
    factors = Factors(model)
    assert not factors.extra
    assert factors.nbytes() == ((SIZE + CONTEXT) * 256 + 192 + 1) * 4
    assert Factors(model, 'scalar').nbytes() == factors.nbytes() + 4 * SIZE * CONTEXT
    with pytest.raises(ValueError, match='complete'):
        factors.combine(grid()[:, :-1])


@torch.inference_mode()
def test_compiled_readers_do_not_depend_on_replaced_parameters():
    model = frozen_model()
    job = next(edits())
    tokens = job.tokens[:33]
    expected = model(tokens)[:, -1]
    readers = [Service(model, name) for name in (*BASELINES[1:], *RULES, 'fused')]
    original = [reader.predict(tokens) for reader in readers]
    for name, param in model.named_parameters():
        if name.startswith(REPLACED):
            param.fill_(torch.nan)
    for reader, reference in zip(readers, original):
        actual = reader.predict(tokens)
        assert torch.equal(actual, reference)
        assert reader.inventory()['common_bytes'] == (77505 - 18816) * 4
        if reader.name != 'separate':
            torch.testing.assert_close(actual, expected, rtol=0., atol=1e-4)


@torch.inference_mode()
def test_full_output_contract_includes_empty_and_partial_batches():
    model = frozen_model()
    reader = Service(model, 'packed32')
    for job in (next(edits()), next(runs())):
        actual = calculate(reader.predict, job.tokens)
        assert (actual.argmax(-1).numpy() == job.truth).all()
        assert not measure_scores(job, actual, actual, 'packed32')['errors']
        empty = calculate(reader.predict, job.tokens[:0])
        assert not measure_scores(job, empty, empty, 'packed32')['cases']


@pytest.mark.parametrize('bits', BITS)
def test_packed_codes_are_signed_contiguous_and_do_not_lose_a_partial_byte(bits):
    sign = 1 << (bits - 1)
    values = [-sign, -sign + 1, -1, 0, 1, 7, sign - 1]
    data = pack_signed(values, bits)
    assert int.from_bytes(data, 'little') == sum((value % (2 * sign)) << (bits * index)
                                                 for index, value in enumerate(values))
    np.testing.assert_array_equal(unpack_signed(data, bits, len(values)), values)
    with pytest.raises(ValueError, match='signed'):
        pack_signed([sign], bits)
    with pytest.raises(ValueError, match='length'):
        unpack_signed(data[:-1], bits, len(values))


@torch.inference_mode()
def test_packed_factors_pay_for_the_scale_and_preserve_raw_skip_inputs():
    model = frozen_model()
    raw = Factors(model).combine(grid())[0]
    for reader, record, data in images(model):
        assert len(data) == record['stored']
        assert record['expanded'] == 334856
        if reader.name == f'int{PRIMARY}':
            assert record['deployed'] == 310016
        assert torch.equal(raw, reader.gather(grid()).inputs)
    scale, codes = quantize(np.array([[0., .25], [0., -.25]], np.float32), 8)
    assert scale[0] == 1 and np.array_equal(codes, [[0, 127], [0, -127]])


@torch.inference_mode()
def test_live_factor_bytes_match_the_expanded_terms_including_sign_extension():
    model = frozen_model()
    values = np.array([-524288, 524287, -3, -2, 0, 1])
    payload = torch.tensor(list(pack_signed(values, 20)), dtype=torch.uint8)
    np.testing.assert_array_equal(signed20(payload).numpy(), values)
    for expanded, info, data in images(model):
        if info['reader'] in ('int16', 'int20'):
            for name in MODES:
                if not name.endswith(info['reader'][-2:]):
                    continue
                live = Live(model, name, data)
                assert live.nbytes() == len(data)
                actual = packed(live.gather(grid()))
                expected = packed(expanded.gather(grid()))
                if name.startswith('live'):
                    assert torch.equal(actual, expected)
                else:
                    torch.testing.assert_close(actual, expected, atol=2e-6, rtol=0.)


def test_exception_lookup_requires_the_whole_key_and_valid_tokens():
    data = bytes([2, 0, 0, 0]) + bytes(32) + bytes([2]) + bytes([64]) * 32 + bytes([1])
    dictionary = Exceptions(data)
    words = torch.tensor([[0] * 32, [0] * 31 + [1], [64] * 32])
    validate(words)
    result, hits = dictionary.correct(words, np.zeros(3, int))
    assert hits == 2 and result.tolist() == [2, 0, 1]
    with pytest.raises(ValueError, match='alphabet'):
        validate(words - 1)
    with pytest.raises(ValueError, match='complete'):
        validate(words[:, :-1])
    with pytest.raises(ValueError, match='alphabet'):
        dictionary.correct(words + 1, result)


def test_gap_is_signed_against_the_registered_winner_not_the_new_winner():
    scores = torch.tensor([1., 2., 2., 3.])
    assert signed_gap(scores, 0) == -2 and signed_gap(scores, 3) == 1
    assert signed_gap(scores[:3], 1) == 0
    assert scores.tolist() == [1., 2., 2., 3.]


def test_four_corners_bound_any_additive_approximation():
    values = np.array([[1., 0.], [0., 1.]])[..., None]
    result = rectangle(values, 'example')
    assert result['mixed'] == 2 and result['lower'] == result['peak'] == .5
    assert result['high_left'] - result['high_right'] - result['low_left'] + result['low_right'] == 2


@torch.inference_mode()
def test_coherent_sum_returns_joint_variance_but_linear_readout_is_insufficient():
    token = np.arange(64)[None] - 31.5
    for delay in (0, 100):
        energy, sampled = detector(token, -token, delay)
        np.testing.assert_allclose(energy, sampled, rtol=0., atol=1e-10)
        assert (energy.item() == 0) == (delay == 0)
    model = frozen_model()
    grids, records, readers = experiment(model, frozen_model().double())
    assert max(row['mixed'] for row in grids[:2]) < 1e-10
    assert grids[2]['peak'] >= grids[2]['lower'] > 1e-5
    assert records[0]['peak'] < 1e-10 and records[-1]['peak'] > 1e-5
    assert readers[0].inventory()['first_bytes'] == 97 * 256 * 4
    assert torch.equal(readers[0].gather(grid()).inputs, Reader(model).gather(grid()).inputs)


@torch.inference_mode()
def test_retry_at_threshold_charges_canonical_work_and_resident_weights():
    model = frozen_model()
    job = next(runs())
    limit = LIMITS['fused']
    scores = torch.zeros((3, SIZE))
    scores[:, 1] = torch.tensor([0., limit, 2 * limit])
    answers, retries = decide(model, job.tokens[:3], scores, limit)
    assert retries == 2 and answers.tolist() == [*job.truth[:2], 1]
    assert resident(Service(model, 'last32'))['retained'] == 310020
    assert resident(Service(model, 'packed32'))['retained'] == 310020 + 2129920
    assert resident(Service(model, 'fused'))['shared_floor'] == 310020 + 108420 - 24832
    empty = job._replace(tokens=job.tokens[:0], truth=job.truth[:0])
    assert retry_counts(model, empty, scores[:0], 'last32')['retries'] == 0


@torch.inference_mode()
def test_host_requests_include_empty_single_and_split_batches():
    model = frozen_model()
    job = next(edits())
    for plan in PLANS:
        reader = build(model, plan)
        result, elapsed, times, retries = execute(reader, [job.tokens[:0], job.tokens[:1], job.tokens[1:259]],
                                                  plan.startswith('retry_'))
        np.testing.assert_array_equal(result, job.truth[:259])
        assert len(times) == 3 and sum(times) <= elapsed and 0 <= retries <= 259


@torch.inference_mode()
def test_archive_preserves_a_reference_disagreement_and_refuses_overwrite(tmp_path):
    model = frozen_model()
    readers = [Service(model, 'original'), *comparisons(model), Service(model, 'fused')]
    job = next(runs())
    job = job._replace(tokens=job.tokens[:1], truth=(job.truth[:1] + 1) % SIZE)
    files, disputed = defaultdict(list), {}
    replay(files, job, readers, [reader.name for reader in readers], Exceptions(bytes(4)), disputed)
    assert len(disputed) == 1 and len(files['failures']) == len(readers)
    assert files['scores'][0]['archive_errors'] == 1 and not files['scores'][0]['errors']
    assert files['jobs'][0]['original'] != files['jobs'][0]['answers']
    with pytest.raises(SystemExit, match='2'):
        main(['--output', str(tmp_path)])
    assert not list(tmp_path.iterdir())