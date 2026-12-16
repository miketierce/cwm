from collections import defaultdict

import numpy as np
import pytest
import torch

from analysis.cassette_factor import REPLACED, grid, packed
from analysis.cassette_factor_host import build, digest
from analysis.cassette_factor_retry import LIMITS
from analysis.cassette_factor_service import Job
from analysis.cassette_factor_tie import SHAPES, natural_inputs
from analysis.cassette_logit import frozen_model
from analysis.cassette_restore import (
    attention_checks, attention_rows, fast_tail, flagged, fresh_parts, full_tail, hidden_rows, projection_checks,
    shape_checks,
)
from analysis.cassette_restore_host import PLANS, Engine, execute
from analysis.cassette_restore_order import Ordered, bias_checks, different
from analysis.cassette_restore_residue import (
    BANKS, CODECS, address_reuse, decode, encode, images, original, recover, residual, restored_parts, retry,
    verified_retry,
)
from analysis.cassette_restore_service import READERS, assess, prepare, prices, training_jobs
from analysis.cassette_restore_sideband import BLOCK, PRIMARY, Loader, compile_image, levels, pack, unpack
from analysis.cassette_restore_study import main, probe_jobs, reconcile


def disputed_word():
    return torch.from_numpy(natural_inputs()['compilation'][60933].copy())


@torch.inference_mode()
def test_canonical_first_layer_and_full_tail_recover_the_r242_near_tie():
    word = disputed_word()
    assert digest(word).startswith('5ecadd6a')
    records = list(shape_checks(frozen_model(), [(digest(word), word, 43)]))
    assert len(records) == len(SHAPES) * len(LIMITS)
    assert all(row['hidden_bytes'] == row['batch'] * 8192 for row in records)
    assert all(row['selected_bytes'] == row['flagged'] * 8192 for row in records)
    assert all(row['original_errors'] == row['restart_errors'] == 0 for row in records)
    direct = [row for row in records if row['reader'] == 'last32']
    assert any(row['raw_errors'] for row in direct)
    assert all(row['tail_errors'] == 0 and row['hidden_peak'] == 0 for row in direct)


@pytest.mark.parametrize('name', ['packed32', 'fused', 'live16', 'live20'])
@torch.inference_mode()
def test_tail_retry_never_reads_replaced_weights(name):
    model = frozen_model()
    reader = build(model, name)
    tokens = disputed_word()[None]
    expected = reader.predict(tokens)
    tail = full_tail(model, hidden_rows(reader, tokens))
    for key, value in model.named_parameters():
        if key.startswith(REPLACED):
            value.fill_(torch.nan)
    hidden = hidden_rows(reader, tokens)
    assert torch.equal(fast_tail(model, hidden), expected)
    assert flagged(expected, name).tolist() == [0]
    assert torch.equal(full_tail(model, hidden), tail)


@torch.inference_mode()
def test_replay_uses_only_stored_projections_and_causal_mask():
    model = frozen_model()
    reader = build(model, 'packed32')
    word = disputed_word()
    tokens = word.repeat(2, 1)
    tokens[1, -1] = (tokens[1, -1] + 1) % 65
    original = hidden_rows(build(model, 'last32'), tokens)
    parts = fresh_parts(model, tokens)
    records = list(projection_checks(model, [reader]))
    assert records[0]['pairs'] == 2080 and records[0]['residual'] == 0
    for key, value in model.named_parameters():
        if key.startswith(REPLACED):
            value.fill_(torch.nan)
    for native in (True, False):
        actual = attention_rows(model, reader.gather(tokens), native)
        torch.testing.assert_close(actual, original, atol=1e-5, rtol=0.)
        assert torch.equal(actual[0, :-1], actual[1, :-1])
        assert torch.isfinite(attention_rows(model, parts, native)).all()


@torch.inference_mode()
def test_native_and_portable_replay_are_scored_separately():
    model = frozen_model()
    word = disputed_word()
    records = list(attention_checks(model, [build(model, 'fused')], [(digest(word), word, 43)]))
    assert len(records) == len(SHAPES) * 4
    assert {row['softmax'] for row in records} == {'native', 'filled'}
    assert all(row['hidden_peak'] < 1e-5 for row in records)


@torch.inference_mode()
def test_original_order_table_replays_the_known_tie_without_original_projection_weights():
    model = frozen_model()
    reader = Ordered(model)
    assert reader.inventory()['first_bytes'] == 2129920
    checks = {row['comparison']: row for row in bias_checks(model, reader)}
    assert checks['new_vs_separate']['changed'] == 0
    tokens = disputed_word().repeat(3, 1)
    expected = model(tokens)[:, -1]
    for name, value in model.named_parameters():
        if name.startswith(REPLACED):
            value.fill_(torch.nan)
    scores = full_tail(model, attention_rows(model, reader.gather(tokens)))
    assert different(scores, expected) == 0
    assert different(torch.tensor([0.]), torch.tensor([-0.])) == 1


@torch.inference_mode()
def test_selective_replay_keeps_failures_and_charges_activation_bytes():
    model = frozen_model()
    readers = {name: prepare(model, name) for name in READERS}
    files = defaultdict(list)
    job = Job('shapes', '5ecadd6a', 32, disputed_word().repeat(32, 1), np.full(32, 43))
    assess(model, job, readers, files)
    records = {row['reader']: row for row in files['service']}
    assert records['fused']['tail_broken'] == 32
    fused = [row for row in files['witnesses'] if row['reader'] == 'fused']
    assert len(fused) == 1 and fused[0]['copies'] == 32 and fused[0]['offset'] == 0
    reconcile(files)
    fused[0]['copies'] -= 1
    with pytest.raises(ValueError, match='witness'):
        reconcile(files)
    assert records['ordered']['native_errors'] == records['last32']['tail_errors'] == 0
    assert records['ordered']['retained'] == 32 * 8192 and records['ordered']['regather'] == 32 * 32768
    assert prices(readers['ordered'])['removable'] == 75264
    assert prices(readers['direct'])['replay'] == prices(readers['last32'])['restart'] == 310020
    assert not files['jobs'][0]['logits']
    empty = job._replace(tokens=job.tokens[:0], truth=job.truth[:0])
    files = defaultdict(list)
    assess(model, empty, readers, files)
    assert all(not row['cases'] and not row['native_errors'] for row in files['service'])


@torch.inference_mode()
def test_training_selection_excludes_known_words_and_repeats():
    model = frozen_model()
    first = next(training_jobs(model, [], 7))
    later = next(training_jobs(model, [first], 10))
    keys = {digest(word) for word in torch.cat((first.tokens, later.tokens))}
    assert len(keys) == 17


def test_ordered_integer_residual_preserves_sign_changes_and_wraparound():
    words = np.array([0, 1, 0xffffffff, 0x80000000, 0x7fffffff, 0x7f800000], dtype='<u4')
    for shift in range(len(words)):
        estimate = np.roll(words, shift)
        np.testing.assert_array_equal(recover(estimate, residual(words, estimate)), words)
    assert residual(words[:1], words[3:4]).item() == 2


@pytest.mark.parametrize('name', BANKS)
@torch.inference_mode()
def test_operator_residue_is_lossless_without_any_original_first_stage(name):
    model = frozen_model()
    reader = prepare(model, name)
    expected = [value.clone() for value in original(model)]
    reference = packed(Ordered(model).gather(grid()))
    encoded = {codec: encode(reader, codec) for codec in CODECS}
    tokens = disputed_word()[None]
    scores = model(tokens)[:, -1]
    for key, value in model.named_parameters():
        if key.startswith(REPLACED):
            value.fill_(torch.nan)
    for data in encoded.values():
        restored = decode(reader, data)
        assert all(different(left, right) == 0 for left, right in zip(restored, expected))
        assert different(packed(restored_parts(reader, restored, grid())), reference) == 0
        assert different(retry(reader, data, tokens), scores) == 0
        for corrupt in (data[:1], data[:-1], data + b'!', data[:8] + bytes(32) + data[40:]):
            with pytest.raises(ValueError):
                decode(reader, corrupt)


@torch.inference_mode()
def test_load_once_per_selected_batch_and_count_only_earlier_suite_hits():
    model = frozen_model()
    reader = prepare(model, 'fused')
    job = Job('first', 'near', 0, disputed_word().repeat(257, 1), np.full(257, 43))
    data, price = next(entry for entry in images(reader) if entry[1]['codec'] == 'delta')
    assert price['transient'] == 50432
    assert price['deployed'] == price['stored'] + 343176
    result = verified_retry(job, reader, data)
    assert result['restores'] == 2 and result['selected'] == 257
    assert result['logits'] == 0 and result['errors'] == 0
    for name in ('fused', 'ordered'):
        first, second = address_reuse(prepare(model, name), [job, job._replace(suite='second')])
        assert first['distinct'] == 1 and first['new'] == 32 and not first['covered']
        assert not second['new'] and second['covered'] == 257


def test_mixed_width_residues_and_padding():
    widths = np.array([1, 5, 31, 32])
    words = np.array([1, 17, 130001, 0xffffffff])
    data = pack(words, widths)
    assert int.from_bytes(data, 'little') == 1 + (17 << 1) + (130001 << 6) + (0xffffffff << 37)
    np.testing.assert_array_equal(unpack(data, widths), words)
    with pytest.raises(ValueError, match='padding'):
        unpack(data[:-1] + b'\xff', widths)


@torch.inference_mode()
def test_receiver_needs_only_raw_embeddings_side_bytes_and_imperfect_response():
    model = frozen_model()
    reader = prepare(model, 'fused')
    image, signals, radius, widths = compile_image(reader, PRIMARY, BLOCK)
    raw = torch.cat((model.token.weight, model.position.weight)).clone()
    expected = original(model).weight.clone()
    control = levels(encode(reader, 'direct'), PRIMARY)
    assert control['offloaded'] == 97 * 192 * PRIMARY // 8
    assert widths.size == expected.numel() // BLOCK and radius.shape == tuple(expected.shape)
    for parameter in model.parameters():
        parameter.fill_(torch.nan)
    reader.factors.token.fill_(torch.nan)
    reader.factors.position.fill_(torch.nan)
    loader = Loader(raw, image)
    for sign in (-1, 1):
        received = signals + sign * np.sign(loader.operator[9, :-1, None]) * 2. ** -PRIMARY
        assert different(loader.recover(received).weight, expected) == 0
    with pytest.raises(ValueError, match='length'):
        Loader(raw, image[:-1])
    with pytest.raises(ValueError, match='checksum'):
        Loader(raw, image[:8] + bytes(32) + image[40:]).recover(signals)


@torch.inference_mode()
def test_measured_readers_include_actual_fallback_and_avoid_unpriced_weights():
    model = frozen_model()
    tokens = disputed_word().repeat(257, 1)
    plans = [Engine(model, plan) for plan in PLANS]
    for engine in plans:
        result, record = execute(engine, [tokens[:0], tokens[:1], tokens])
        assert len(result) == 258 and (result == 43).all()
        expected = 0 if engine.plan in ('original', 'ordered_all') else 3
        assert record['batches'] == expected
        assert len(record['request_ns'].split()) == 3
    for name, value in model.named_parameters():
        if name.startswith(REPLACED):
            value.fill_(torch.nan)
    for engine in plans:
        if engine.path in ('native', 'all', 'shared', 'deflate', 'delta'):
            assert engine.request(tokens[:1])[0].item() == 43


def test_archive_separates_diagnostic_shapes_and_rejects_missing_loads(tmp_path):
    word = disputed_word()
    probes = list(probe_jobs([(digest(word), word, 43)]))
    assert all(job.suite == 'shapes' and job.block == len(job.tokens) for job in probes)
    assert sum(len(job.truth) for job in probes) == sum(SHAPES)
    entry = dict(suite='training', source='training', block=0, reader='fused', cases=10, raw=1)
    with pytest.raises(ValueError, match='unpaid'):
        reconcile(dict(service=[dict(**entry, flagged=1)], reloads=[dict(**entry, selected=1, restores=0)]))
    with pytest.raises(SystemExit, match='2'):
        main(['--output', str(tmp_path)])
    assert not list(tmp_path.iterdir())