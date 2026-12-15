import numpy as np
import pytest
import torch

from analysis.cassette_logit import CENTER, CONTEXT, SIZE, frozen_model, logits, margins, sites
from analysis.cassette_logit_cost import CACHED, FINISH, FULL_PAIRS, TABLE_MAC, TAIL, UPDATE, cost
from analysis.cassette_logit_host import Live, PLANS, revision_request
from analysis.cassette_logit_literal import lookup, verify_image
from analysis.cassette_logit_meter import BoxStream, Stream, box_ledger, ledger, price, screens
from analysis.cassette_logit_omission import Budgeted, Guarded, audit, mean_bound, movement
from analysis.cassette_logit_radius import (
    RESERVE, Protection, direct, finish, invert_feed, radius_audit,
)
from analysis.cassette_logit_revisions import neighbors, revision_inputs
from analysis.cassette_logit_update import Reader, storage
from simulations.cassette_logit_meter import COMPONENTS, DESIGNS, MINIMUM, Meter, encode, guard, model_for


def test_rivals_common_mode_and_exact_ties():
    old = np.array([[8., 6., 1.], [5., 4., 0.], [0., 3., 2.]])
    new = np.array([[28., 26., 21.], [5., 4., 6.], [1., 3., 3.]])
    values = margins(old, new)
    np.testing.assert_array_equal(values['winner'], [0, 0, 1])
    np.testing.assert_array_equal(values['runner'], [1, 1, 2])
    np.testing.assert_array_equal(values['answer'], [0, 2, 1])
    np.testing.assert_array_equal(values['remaining'], [2, -1, 0])
    assert values['absolute'][0] == 40 and values['spread'][0] == values['adverse'][0] == 0
    assert (values['absolute'] >= values['spread']).all()
    assert (values['spread'] >= values['adverse']).all()


def test_only_one_changed_position_and_no_free_center_hit():
    site = next(sites())
    previous = site.baseline[site.cursor]
    delta = previous != site.current
    assert delta.shape == (992, CONTEXT) and (delta.sum(axis=1) == 1).all()
    np.testing.assert_array_equal(delta.argmax(axis=1), site.position)
    assert ((site.position + site.cursor) != CENTER).all()
    np.testing.assert_array_equal((previous[delta] + 1) % SIZE, site.current[delta])
    np.testing.assert_array_equal(np.bincount(site.position), np.full(CONTEXT, 31))


@torch.inference_mode()
def test_last_query_and_centered_ball_match_frozen_model():
    site = next(sites())
    original = frozen_model()
    reference = logits(original, site.current)
    model = frozen_model().double()
    old = direct(model, torch.from_numpy(site.baseline))
    protection = Protection(model)
    radius = protection.radius(old)
    new = direct(model, torch.from_numpy(site.current))
    np.testing.assert_allclose(new.logits.numpy(), reference, atol=RESERVE, rtol=0.)
    counts = radius_audit(old, new, radius, site.cursor, torch.from_numpy(reference.argmax(axis=1)))
    assert counts['attended'] <= counts['residual'] <= counts['normalized']
    direction = torch.randn(old.attended.shape, generator=torch.Generator().manual_seed(20261224), dtype=torch.double)
    direction = torch.nn.functional.normalize(direction, dim=-1)
    point = old.attended + .99 * radius.attended[:, None] * direction + 4.
    assert torch.equal(finish(model, point).logits.argmax(-1), radius.winner)


def test_inverted_feed_bound_is_tight_and_ties_must_defer():
    limit = torch.tensor([0., 1e-8, .2, 10.], dtype=torch.double)
    radii = invert_feed(limit, 4., 7., 8.)
    torch.testing.assert_close(radii + 7 * radii / (4 - radii / 8), limit)
    model = frozen_model().double()
    old = direct(model, torch.zeros((1, 32), dtype=torch.long))
    tied = old._replace(logits=torch.zeros_like(old.logits))
    assert Protection(model).radius(tied).attended.item() == 0


@torch.inference_mode()
def test_incremental_attention_is_exact_including_new_query_and_old_prefix():
    model = frozen_model().double()
    reader = Reader(model)
    site = next(sites())
    tokens = torch.from_numpy(site.baseline)
    state, old = reader.prepare(tokens)
    torch.testing.assert_close(old.logits, direct(model, tokens).logits, atol=1e-10, rtol=0.)
    cursor = torch.from_numpy(site.cursor)
    updated = torch.from_numpy(site.current)
    expected = direct(model, updated)
    result, patch = reader.update(state, cursor, updated)
    assert len(patch.row) == sum(CONTEXT - site.position)
    assert not patch.unstable.any() and storage(state) > 0
    torch.testing.assert_close(reader.table_answer(updated).logits, expected.logits, atol=1e-10, rtol=0.)
    torch.testing.assert_close(result.logits, expected.logits, atol=1e-9, rtol=0.)
    with pytest.raises(ValueError, match='one legal'):
        reader.update(state, cursor, tokens[cursor])
    multiple = tokens[cursor].clone()
    multiple[:, :2] = (multiple[:, :2] + 1) % SIZE
    with pytest.raises(ValueError, match='one legal'):
        reader.update(state, cursor, multiple)


def test_norm_motion_and_softmax_renormalization_are_conservative():
    assert movement(torch.tensor(1.), torch.tensor(.01), 8.) == 16.
    scores = torch.tensor([[1., 2., -4.]])
    values = torch.tensor([[0., 1., 8.]])
    probability = scores.softmax(-1)
    mean = (probability * values).sum(-1)
    delta = torch.tensor([[.1, -.2, 0.]])
    value = torch.tensor([[0., .3, 0.]])
    shifted = ((scores + delta).softmax(-1) * (values + value)).sum(-1)
    assert abs(shifted - mean) <= mean_bound(probability, abs(values - mean), abs(delta), abs(value))


@torch.inference_mode()
def test_omission_only_uses_old_state_and_restores_skipped_rows_on_refusal():
    site = next(sites())
    model = frozen_model().double()
    reader = Guarded(model)
    cache = reader.cache(torch.from_numpy(site.baseline))
    cursor = torch.from_numpy(site.cursor)
    tokens = torch.from_numpy(site.current)
    exact = direct(model, tokens)
    old_keys = cache.state.keys.clone()
    for limit in (0., .25, 1.):
        result = reader.decide(cache, cursor, tokens, limit)
        counts = audit(result, exact.attended, exact.logits.argmax(-1), cache.radius.winner[cursor])
        assert counts['skipped'] <= counts['proposed']
        if not limit:
            assert not counts['proposed'] and not counts['retry']
    assert torch.equal(cache.state.keys, old_keys)


@torch.inference_mode()
def test_margin_budget_only_schedules_omissions_and_never_authorizes_a_copy():
    site = next(sites())
    model = frozen_model().double()
    tokens = torch.from_numpy(site.current)
    cursor = torch.from_numpy(site.cursor)
    truth = direct(model, tokens)
    cache = Guarded(model).cache(torch.from_numpy(site.baseline))
    previous = torch.zeros(len(tokens), dtype=torch.long)
    for fraction in (.05, .25, 1.):
        decision = Budgeted(model, fraction).decide(cache, cursor, tokens, limit=1.)
        assert (decision.omitted >= previous).all()
        assert (decision.omitted <= torch.from_numpy(31 - site.position)).all()
        audit(decision, truth.attended, truth.logits.argmax(-1), cache.radius.winner[cursor])
        previous = decision.omitted


def test_neighbor_checks_all_bytes_selects_earliest_and_declines_two_changes():
    words = [bytes([2]) + bytes(31), bytes(31) + bytes([3]), bytes([4]) * 32]
    owners, _, _ = neighbors(words, [bytes(32), bytes([1, 1]) + bytes(30), bytes(31) + bytes([2])])
    np.testing.assert_array_equal(owners, [0, -1, 1])
    with pytest.raises(ValueError, match='exact input'):
        neighbors(words, [words[0]])


def test_revision_removes_exact_and_duplicate_inputs_and_retains_cold_flags():
    original = bytes(32)
    earlier = bytes([9]) + bytes(31)
    unseen = bytes(31) + bytes([4])
    labels = {original: 0, earlier: 1, unseen: 2}
    revision = revision_inputs('test', 1, [original], [unseen, original, earlier, unseen], labels,
                               {original, earlier}, dict(previous_shared=2, history=1))
    np.testing.assert_array_equal(revision.novel, [True, False])
    np.testing.assert_array_equal(revision.site.position, [31, 0])
    assert revision.stats['templates'] == 1 and revision.stats['cold_eligible'] == 1
    empty = revision_inputs('test', 2, [original], [original], labels, set(labels), dict(previous_shared=0, history=0))
    assert empty.site.current.shape == (0, 32)


@torch.inference_mode()
def test_fair_suffix_late_control_and_state_storage():
    reader = Guarded(frozen_model().double())
    site = next(sites())
    cache = reader.cache(torch.from_numpy(site.baseline))
    state = cache.state
    current, cursor = torch.from_numpy(site.current), torch.from_numpy(site.cursor)
    suffix = reader.suffix(state.tokens, state.keys, state.values, cursor, current)
    expected = reader.table_answer(current)
    torch.testing.assert_close(suffix.logits, expected.logits, atol=1e-10, rtol=0.)
    actual, keep = reader.late(cache, cursor, current)
    assert torch.equal(actual, expected.logits.argmax(-1))
    assert keep.any() and not keep.all()
    assert storage(state) == 8 * UPDATE * len(site.baseline)
    assert storage(state) + storage(cache[1:-1]) + storage(cache.radius) == 8 * CACHED * len(site.baseline)


def test_charged_ledger_cannot_hide_a_second_attention_or_prior_build():
    base = cost('suffix', 2, 1, 1, 1, CONTEXT, FULL_PAIRS)
    assert base['online'] == 2 * TABLE_MAC and base['build'] == TABLE_MAC
    trial = cost('budget', 3, 2, 1, 1, 5, 12, old=1, skipped=2, retry=1)
    assert trial['saved'] == FINISH + 2 * TAIL and trial['replay'] > FINISH
    assert trial['charged'] == trial['base'] + trial['planning'] + trial['replay'] - trial['saved'] + trial['setup'] + TABLE_MAC
    with pytest.raises(ValueError, match='accounting'):
        cost('budget', 1, 1, 1, 1, 3, 0, skipped=3)


@torch.inference_mode()
def test_live_controls_process_mixed_batches_and_empty_revisions():
    fp, double = frozen_model(), frozen_model().double()
    old = bytes(range(32))
    changes = [old[:3] + bytes([55]) + old[4:], bytes([5]) * 32, old[:-1] + bytes([0])]
    tokens = torch.tensor([list(word) for word in changes], dtype=torch.long)
    truth = fp(tokens)[:, -1].argmax(-1).numpy()
    for name in PLANS:
        reader = Live(name, fp, double)
        result = revision_request(reader, old, (changes, tokens))[0]
        np.testing.assert_array_equal(result, truth)
        assert not len(revision_request(reader, old, ([], tokens[:0]))[0])


def test_clipping_never_erases_an_unsafe_change_and_sends_zero_for_no_radius():
    delta = np.zeros((4, COMPONENTS))
    delta[0] = 1 / 8
    delta[1, 0] = 100.
    delta[2] = .01
    delta[3] = 1.
    values = encode(delta, np.array([1., 1., 1., 0.]))
    assert (np.linalg.norm(values[:2], axis=1) >= .5).all()
    assert not values[3].any() and np.linalg.norm(values[2]) < .5


@pytest.mark.parametrize('design', DESIGNS)
def test_full_band_meter_retains_every_prior_slot_and_conservative_lower_bound(design):
    from analysis.cassette_chord import GRID
    from simulations.cassette_chord import port_trace
    from simulations.cassette_fixed_rom import ALLOWANCE, TONES

    model = model_for(design)
    limits = guard(model)
    rng = np.random.default_rng(20261225)
    drives = (.1 + .45 * rng.random((21, 64))) * np.exp(2j * np.pi * rng.random((21, 64)))
    waves = (drives @ np.exp(2j * np.pi * TONES[:64, None] * GRID)).real
    meter = Meter(model)
    results = np.r_[meter.signal(drives[:10]), meter.signal(drives[10:])]
    expected = (2 * (waves ** 2).mean(axis=1) if model is None else
                port_trace(model, GRID, np.arange(len(waves)), waves))
    np.testing.assert_allclose(results, expected, atol=1e-10, rtol=0.)
    assert (np.linalg.norm(drives, axis=1) > MINIMUM).all()
    assert (results - ALLOWANCE >= limits['floor']).all()
    assert not limits['enabled'] or limits['threshold'] < limits['floor']


@pytest.mark.parametrize('design', ['glass', 'wired'])
def test_dense_power_by_real_quadrature_with_previous_launch_and_silence(design):
    from simulations.cassette_fixed_rom import DRIVE, SLOT, TONES, WINDOW

    model = model_for(design)
    rates, forced, free = model
    rng = np.random.default_rng(20261226)
    drives = .5 * np.exp(2j * np.pi * rng.random((4, COMPONENTS)))
    drives[2] = 0.
    readings = Meter(model).signal(drives)
    nodes, weights = np.polynomial.legendre.leggauss(16)
    time = DRIVE - WINDOW + (np.arange(128)[:, None] + (nodes + 1) / 2).ravel() * WINDOW / 128
    harmonic = np.exp(2j * np.pi * TONES[:COMPONENTS, None] * time)
    decay = np.exp(rates[:, None] * time)
    prior = np.zeros_like(rates)
    for drive, reading in zip(drives, readings):
        terminal = (drive @ harmonic).real
        initial = free[:, :COMPONENTS] @ drive
        velocity = ((drive * forced[:COMPONENTS]) @ harmonic + (initial + prior) @ decay).real
        integrated = np.mean((terminal * velocity).reshape(-1, len(weights)) @ weights)
        assert reading == pytest.approx(integrated, abs=1e-10, rel=0.)
        at_end = (initial + prior) * np.exp(rates * DRIVE) - initial
        prior = at_end * np.exp(rates * (SLOT - DRIVE))


def test_only_certified_small_norm_reads_may_copy_and_every_other_case_is_priced():
    settings = list(screens())
    stream = Stream(settings)
    delta = np.zeros((6, 64))
    delta[0, :2] = [-2., 2.]
    delta[1] = .125
    delta[2, 2] = 100.
    radii = np.ones(6)
    radii[3] = 0.
    correct = np.array([False, False, False, False, True, True])
    signals = list(stream.replay(delta, radii, correct))
    assert all(row['copied'] <= 2 and row['zero'] == 1 for row in signals)
    bills = list(ledger(settings, signals))
    assert len(bills) == 18
    for row in bills:
        assert row['refused'] + row['copied'] == 6
        assert row['total_nj'] == pytest.approx(row['frontend_nj'] + row['finish_nj'] * row['refused'] / 6)
    with pytest.raises(ValueError, match='copy count'):
        price('capped', False, 10, 1, 100.)


def test_box_uses_strict_edges_zero_is_never_eligible_and_idle_is_not_refunded():
    stream = BoxStream(screens())
    delta = np.zeros((5, 64))
    delta[1:, 0] = [.125, .25, .5, .01]
    radius = np.ones(len(delta))
    radius[0] = 0
    rows = list(stream.replay(delta, radius, np.ones(len(delta), bool)))
    assert all(row['small'] == 1 for row in rows)
    primary = [row for row in rows if row['cap'] == .25 and row['design'] == 'terminal'][0]
    assert primary['launches'] == 1 and primary['large'] == 3
    for row in box_ledger(rows):
        assert row['copied'] <= row['small'] + row['launches']
        if row['enabled']:
            assert row['idle_nj'] > 4.568
        else:
            assert row['frontend_nj'] == pytest.approx(1.127)


def test_compiled_flip_image_roundtrips_every_bit_and_rejects_unregistered_changes():
    site = next(sites())
    labels = (site.answers[site.cursor].astype(int) + 1) % SIZE
    full = verify_image(site, labels)
    assert full['literal'] == 868 and full['flips'] == 992
    quiet = verify_image(site, site.answers[site.cursor])
    assert quiet['indexed'] == 196 and not quiet['flips']
    image = bytes.fromhex(full['data'])
    original = site.baseline[0]
    for changes in ([], [0, 2], [31]):
        word = original.copy()
        word[changes] = (word[changes] + 1) % SIZE
        assert lookup(image, site.baseline, site.answers, 0, word) is None
    word = original.copy()
    word[0] = (word[0] + 2) % SIZE
    assert lookup(image, site.baseline, site.answers, 0, word) is None