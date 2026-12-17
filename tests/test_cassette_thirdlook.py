import numpy as np
import pytest

from analysis.cassette_thirdlook import ORIGINAL, PICKS, TRAIN, TRIPLES, assess, original, replay, sparse
from analysis.cassette_thirdlook_analog import QUARTETS, forget, quartets, screen as screen_strengths
from analysis.cassette_thirdlook_clock import FOCUS, counterexample, legacy, shared
from analysis.cassette_thirdlook_control import DEAD_ZONE, WEAK, direct
from analysis.cassette_thirdlook_cost import bill
from analysis.cassette_thirdlook_depth import STRENGTHS, diagonal, recover
from analysis.cassette_thirdlook_live import reference, register, summary as analog_summary
from analysis.cassette_thirdlook_notch import paired, state, summarize, translated
from analysis.cassette_thirdlook_register import SCHEDULE, enclosure, evaluate, fixed, installation, nominated, pilot
from analysis.cassette_thirdlook_design import freeze, hardware, margins, observe, verify_rule
from analysis.cassette_thirdlook_schedule import Bank, cover, prune, support
from analysis.cassette_thirdlook_study import EXPECTED, main, reconcile, sources, stacked
from analysis.cassette_thirdlook_symbol import WORDS, breakdown, classify, decode, interference, thresholds
from analysis.cassette_thirdlook_validation import FILTERS, installations, voltage
from analysis.cassette_thirdlook_walk import AGES, compile_windows, impulse, layout, limits
from analysis.cassette_flight_history import adc
from analysis.cassette_cyclefold import DEVICE
from analysis.cassette_cyclefold_validation import cases, mechanical
from simulations.cassette_cyclefold import PERIOD
from simulations.cassette_flight import RATE


def test_r382_pair_is_an_actual_copy_not_just_the_same_decision():
    row, signals = next(replay())
    assert (row['early'], row['late']) == (144, 60)
    np.testing.assert_allclose(signals[0, PICKS], signals[1, PICKS], atol=1e-12, rtol=0.)
    assert row['equal'] < 29


def test_three_free_positions_include_missing_events_and_unknown_older_motion():
    assert len(TRIPLES) == 4960
    rival = sparse(ORIGINAL)
    np.testing.assert_array_equal(np.flatnonzero(rival.radius[:32]), ORIGINAL)
    np.testing.assert_array_equal(rival.radius[32:], 1.)
    with pytest.raises(ValueError):
        sparse((1, 1, 4))
    matrix, extra = original()
    for readings in (matrix, matrix[PICKS]):
        row, example = assess(readings, rival, extra)
        assert abs(row['margin'] - row['distance']) < 1e-6
        assert (abs(example['pair'][0] - TRAIN.center) <= TRAIN.radius + 1e-12).all()
        assert (abs(example['pair'][1]) <= rival.radius + 1e-12).all()
        np.testing.assert_array_equal(adc(example['pair'] @ readings.T + example['noise']), example['codes'])
        if len(readings) == 2:
            assert row['collision'] and not row['passed']


def test_extra_time_distinguishes_a_known_pair_but_must_face_all_other_pairs():
    records = np.stack([signals for _, signals in replay()])
    rows = list(legacy(records))
    assert max(rows, key=lambda row: row['minimum'])['sample'] == 19
    assert rows[19]['disjoint'] == 96
    assert all(rows[index]['disjoint'] == 0 for index in PICKS)
    matrix, extra = original()
    observed = matrix[list(FOCUS)]
    row, evidence = counterexample(observed, extra)
    if row['collision']:
        assert np.count_nonzero(evidence['pair'][1, :32]) <= 3
        assert row['slack'] > extra and shared(observed, evidence['pair'])[0]
    else:
        assert row['tried'] == 4962


def test_unobserved_fourth_event_is_needed_for_direct_sign_comparison():
    for count in (3, 4):
        matrix = np.eye(count, 384) / 1.05
        row, _ = counterexample(matrix, 0.)
        assert row['passed'] == int(count == 4)
        assert row['collision'] == int(count == 3)


def test_coverage_uses_the_largest_rival_contribution_and_both_signs():
    matrix = np.eye(4, 384) / 1.05
    program = Bank(np.arange(4), np.vstack((np.eye(4), np.eye(4))), np.full(8, .05))
    log, compact = cover(matrix, program, 0.)
    assert len(log) == 4 and log[-1]['remaining'] == 0
    low, margins = support(matrix, compact, 0.)
    assert low.min() > 0. and margins.shape == (4, 4962) and margins.max(axis=0).min() > 0.
    assert compact.decision(matrix @ TRAIN.center) and compact.decision(-matrix @ TRAIN.center)
    assert not compact.decision(matrix @ sparse((0, 1, 2)).radius)
    assert not compact.decision(matrix @ (TRAIN.center * (-1.) ** np.arange(384)))


def test_pruning_retains_directions_and_thresholds_for_each_proposed_clock():
    matrix, extra = original()
    archive = {}
    trials, _ = prune(matrix, extra, [('sparse', ORIGINAL, sparse(ORIGINAL))], [0], 0, archive)
    assert len(archive) == len(trials)
    for row in trials:
        saved = archive[f"prune_0_{row['reads']}_{row['removed']}"]
        assert saved.shape == (1, row['reads'] + 1)
        if row['selected']:
            picks = np.fromstring(row['indices'], sep=' ', dtype=int)
            projected = saved[0, :-1] @ matrix[picks]
            assert projected @ TRAIN.center - abs(projected) @ TRAIN.radius > saved[0, -1]


@pytest.mark.parametrize('slip', (-7, 0, 7))
def test_geometry_keeps_the_source_clock_and_moves_arrivals(slip):
    guide = layout(slip, 17, 120.)
    arrivals = (guide.gap + 2 * AGES * guide.length) / guide.line.speed - AGES * PERIOD
    assert arrivals.min() * RATE == pytest.approx(17.)
    np.testing.assert_allclose(np.diff(arrivals) * RATE, slip, atol=1e-10)
    quick, span, extra = impulse(guide)
    full, long_span, _ = impulse(guide, full=True)
    length = quick.shape[1]
    discrepancy = abs(quick - full[:, :length] * long_span / span).sum(axis=1)
    assert max(discrepancy + abs(full[:, length:]).sum(axis=1) * long_span / span) < extra


def test_absence_excludes_three_arbitrary_signs_not_just_the_old_ages():
    matrix = .7 * np.eye(4, 384)
    matrix[1, [0, 7, 11, 16, 51]] = [.001, -.003, .005, .004, -.001]
    low, high, _, _ = limits(matrix)
    assert low.min() > .08
    assert high[1, 1] == pytest.approx(.013)
    record, details, program = compile_windows(matrix, 1., 1e-5)
    assert record['passed'] and len(details) == 4
    assert program.decision(adc(matrix @ TRAIN.center))
    assert not program.decision(adc(matrix @ sparse((1, 2, 3)).radius))


def test_complete_guide_and_sparse_support_bounds_at_frozen_times():
    plans, summaries, models = freeze()
    assert set(plans) == {'forward', 'reverse'}
    for name, plan in plans.items():
        original_row, = [row for row in summaries if row['plan'] == name]
        assert original_row['passed'] and original_row['latest_us'] < 1000.
        low, high = margins(plan.program, models[name + '_matrix'], original_row['extra'])
        assert high.shape == (4, 4962) and min(low.min(), high.max(axis=0).min()) > 0.
        np.testing.assert_array_equal(abs(models[name + '_matrix'][plan.program.picks]).argmax(axis=1), AGES)
    np.testing.assert_array_equal(plans['reverse'].program.picks, [25, 19, 12, 5])
    np.testing.assert_array_equal(plans['reverse'].program.thresholds, [157, 100, 64, 39])


def test_assembly_preserves_the_new_damping_and_original_guide_limit():
    record = next(cases(1))
    device = layout(-7, 19, 120.)
    changed, _ = hardware(record, 1, device)
    assert changed.line.damping == pytest.approx(120. * (1 + record.fixture.errors(True).damping))
    assert changed.length == pytest.approx(device.length)
    old, = mechanical(record, 1, (1,), 3.)
    new, = observe(record, 1, DEVICE, 3., (1,))
    np.testing.assert_allclose(old.matrix, new.matrix, atol=1e-12, rtol=0.)
    assert old.uncert == new.uncert


def test_direct_comparators_include_early_storage_and_missing_pulses():
    record = next(cases(1))
    marked, raw = direct(record, 1, 0.)
    stored, analog = direct(record, 1, 100.)
    assert marked['passed'] and stored['passed']
    assert marked['latest_us'] < 333.34 < stored['latest_us'] < 1000.
    assert analog[4, -1] > analog[4, 0] and analog[0, -1] < raw[0, -1]
    assert (analog[1] > raw[1]).all()
    for signal in (analog, raw):
        assert (signal[2] > DEAD_ZONE).all() and (signal[3] < DEAD_ZONE).all()
        np.testing.assert_array_equal(-signal[2], adc(-WEAK * signal[0] + signal[1]))


def test_disjoint_infinite_history_and_electrical_pole_guards():
    records, changes = installations(1)
    record = records[0]
    assert not np.array_equal(record.starts(1), next(cases(1)).starts(1))
    assert changes.shape == (1, 2, 3)
    for ratios in FILTERS.values():
        signal, guards = voltage(record, changes[0], ratios, 1)
        assert guards.shape == (4, 29)
        np.testing.assert_allclose(guards[:, 5], abs(signal.matrix).sum(axis=1))
        assert signal.matrix.shape == (4, 384) and signal.uncert > 0.
    designs, _, _ = freeze()
    device, reader = designs['reverse']
    for signal in observe(record, 1, device, reader.span, (1, 5)):
        row, witness = verify_rule(reader, signal)
        assert not (row['failed'] and row['passed'])
        if witness is not None:
            codes = adc(signal.matrix[reader.picks] @ witness['history'] + witness['noise'])
            np.testing.assert_array_equal(codes, witness['codes'])
            assert (reader.decision(codes) != bool(row['expected'])) == bool(row['failed'])


def test_reading_four_presence_bits_is_not_an_amplitude_guarantee():
    plans, rows, models = freeze()
    for name, design in plans.items():
        matrix = models[name + '_matrix'][design.program.picks]
        extra = next(row['extra'] for row in rows if row['plan'] == name)
        individual = list(diagonal(matrix, extra))
        details = []
        (result, _, fit), = recover([(name, matrix, extra)], details)
        assert len(details) == len(individual) == 4
        np.testing.assert_allclose(fit.lower, np.diag(STRENGTHS @ fit.witnesses.T), atol=1e-8)
        assert result['upper'] <= max(row['upper'] for row in individual) + 1e-6
        assert abs(matrix @ fit.witnesses.T).max() < .000345


def test_square_ambiguity_matches_lp_and_handles_zero_directions():
    from analysis.cassette_cyclefold_running import score

    assert len(QUARTETS) == 23751
    random = np.random.default_rng(53)
    matrix = random.uniform(-.00002, .00002, (29, 384))
    matrix[:4, :4] = .2 * np.eye(4)
    matrix[4] = matrix[3]
    for index, (row, witness) in enumerate(quartets(matrix, 1e-6)):
        if index > 25:
            break
        selected = matrix[QUARTETS[index]]
        lp, _ = score(selected, STRENGTHS, 1e-6, 0.)
        assert abs(row['lower'] - lp['numerical']) < 1e-6
        assert abs(selected @ witness).max() < .000345
        if index == 25:
            assert row['null'] and row['impossible']


def test_fast_screen_and_complete_lp_agree_with_the_exhaustive_result():
    record = dict(slip=-7, first=19, loss=120.)
    matrix, span, extra = impulse(layout(-7, 19, 120.))
    record.update(span=span, extra=extra)
    chosen, bound, count = screen_strengths(matrix, extra)
    np.testing.assert_array_equal(chosen, [5, 12, 18, 26])
    assert bound == pytest.approx(.078131884, abs=1e-6) and not count
    (row, _, _), = forget([(record, None, None, matrix)])
    assert row['upper'] == pytest.approx(row['old'] + row['recent'] + row['electronics'], abs=1e-8)


def test_recirculating_pilot_bounds_all_integer_perturbations_and_earlier_events():
    record = next(cases(1))
    design, matrix, extra = nominated()
    initial = dict(installation(record, 1, design))
    decoder, codes = pilot(initial['stationary'])
    center, low, high = codes
    np.testing.assert_allclose(decoder.inverse @ center, np.eye(4), atol=1e-12)
    assert np.all(low <= center) and np.all(center <= high)
    selected = initial['wander'].matrix[SCHEDULE]
    bound, ordinary, _, _ = enclosure(decoder.inverse, decoder.radius, selected, extra)
    assert (bound >= ordinary).all()
    for combination in (low, high, np.where(np.eye(4), low, high)):
        actual, _, _, _ = enclosure(np.linalg.inv(combination), np.zeros((4, 4)), selected, extra)
        assert np.all(actual <= bound + 1e-9)
    with pytest.raises(ValueError, match='uncertified'):
        enclosure(np.eye(4), np.eye(4), selected, extra)
    for candidate in (decoder, fixed(matrix, extra, SCHEDULE)):
        result, witness = evaluate(candidate, initial['wander'], record)
        assert result['realized'] <= result['upper']
        assert result['corner'] == pytest.approx(abs(candidate.inverse @ witness['adverse'] - witness['history'][:4]).max())


def test_signed_amplitude_cohort_keeps_installation_and_live_responses_separate():
    from analysis.cassette_thirdlook_register import SEEDS

    record = next(cases(1, SEEDS))
    design, matrix, extra = nominated()
    selected = fixed(matrix, extra, SCHEDULE)
    entries, controls, binary, raw = register([record], design, selected, {}, {})
    assert len(entries) == len(list(analog_summary(entries))) == 16
    assert len(controls) == 6 and len(binary) == 4
    assert raw['evidence']['pilot_1'].shape == (1, 3, 4, 4)
    assert not np.array_equal(raw['register_1']['register_1_stationary_1_matrix'],
                              raw['register_1']['register_1_wander_1_matrix'])
    nominal, _ = reference(record, 1, 100.)
    assert nominal['passed'] and nominal['corner'] <= nominal['upper']


def test_ternary_classification_covers_every_order_and_still_charges_previous_turns():
    assert WORDS.shape == (81, 4)
    matrix = .5 * STRENGTHS
    limits = np.full(4, 128)
    good, words = classify(matrix, .0001, limits, .25)
    assert good['passed'] and words.all()
    np.testing.assert_array_equal(decode(adc(.25 * WORDS @ matrix[:, :4].T), limits), WORDS)
    matrix[3, 68] = .09
    missed, words = classify(matrix, .0001, limits, .25)
    assert not missed['passed'] and missed['age'] == 3 and not words.all()
    plans, _, arrays = freeze()
    physical = plans['reverse'].program
    codes = thresholds(physical, arrays['reverse_matrix'])
    np.testing.assert_array_equal(codes, [220, 134, 84, 51])


def test_missing_event_can_be_filled_by_independent_older_motion():
    from analysis.cassette_thirdlook_design import Design
    from analysis.cassette_thirdlook_walk import Windows

    matrix = .5 * STRENGTHS
    matrix[0, 7] = .08
    limits = np.full(4, 128)
    evaluated, _ = classify(matrix, .0001, limits, .25)
    rows = [dict(plan='example', level=1, scale=1, fixture=0, minimum=.25, extra=0., **evaluated)]
    plans = {'example': Design(DEVICE, Windows(AGES, np.ones(4), limits, 1.))}
    raw = dict(example_limits=limits[None], example_1_1_matrix=matrix[None])
    details = list(interference(rows, plans, raw))
    result, = breakdown(details)
    assert result['actual'] == result['only_older'] == 0
    assert result['only_recent'] == result['alone'] == result['peak_older'] == 1


def test_translating_ports_splits_single_images_without_changing_direct_delay():
    plans, _, arrays = freeze()
    reverse = plans['reverse']
    moved = translated(reverse.device, 1.75)
    assert moved.length == pytest.approx(reverse.device.length) and moved.gap == reverse.device.gap
    assert (moved.left - moved.right) / moved.line.speed * RATE == pytest.approx(3.5)
    first = state(reverse, 1.75, 1., (.25, .25), False)
    second = state(reverse, -1.75, 1., (.25, .25), False)
    np.testing.assert_allclose(first[1], second[1], rtol=0., atol=1e-10)
    scores = list(summarize([first, second], thresholds(reverse.program, arrays['reverse_matrix'])))
    assert len(scores) == 2 and scores[1]['margin'] + 1. >= scores[0]['margin']
    with pytest.raises(ValueError):
        translated(moved, 40.)


def test_pairing_retains_overloads_and_changes_not_just_totals():
    rows = [dict(plan=plan, level=level, scale=scale, fixture=fixture, passed=int(plan == 'baseline' or fixture == 0),
                 failed=0, overload=int(plan != 'baseline' and fixture == 1), margin_codes=4.)
            for plan in ('baseline', 'threshold', 'original', 'midpoint') for level in (1, 8)
            for scale in (1, 5) for fixture in range(2)]
    results = list(paired(rows))
    assert len(results) == 16
    assert all(row['worse'] == row['overload'] == int(row['plan'] != 'baseline') for row in results)


def test_bill_keeps_the_three_services_and_the_pilot_cost_separate():
    from analysis.cassette_thirdlook_design import Design
    from analysis.cassette_thirdlook_walk import Windows

    design = Design(layout(-7, 19, 120.), Windows(np.array([25, 19, 12, 5]), np.ones(4), np.ones(4), 1.))
    spec = dict(scale=1, fixtures=1, passed=1)
    reverse = bill('R392', 'promise', dict(spec, plan='reverse'), {'reverse': design}, {}, {})
    assert reverse['nominal_us'] == pytest.approx(572.91666667)
    assert reverse['live_bytes'] == 6 and reverse['tests'] == 4 and reverse['products'] == 0
    for task, bits in (('strengths', 48), ('symbols', 8), ('promise', 5)):
        marker = bill('R392', task, dict(spec, tau_ms=0.), {}, {}, {})
        assert marker['register_bits'] == bits and marker['early_adc_s'] > 324. and not marker['cold_pass']
    paid = bill('R398', 'strengths', dict(spec, plan='pilot', guide='register'), {'register': design}, {}, {})
    assert paid['pilot_turns'] == 68 and paid['pilot_conversions'] == 16 and paid['products'] == 16


def test_frozen_source_chain_and_counterexample_counts():
    from analysis.cassette_thirdlook import PRIOR

    files = set(sources())
    assert all(PRIOR / name in files for name in ('running.npz', 'detection.npz', 'window_1.npz', 'inventory.json'))
    assert EXPECTED['clocks'] == 3654 * 3 and EXPECTED['square'] == 2 * len(QUARTETS)
    assert stacked({'example': [np.zeros((2, 384))]})['example'].shape == (1, 2, 384)


def test_study_protects_an_existing_archive_and_rejects_missing_inputs(tmp_path):
    with pytest.raises(SystemExit):
        main(['--output', str(tmp_path)])
    with pytest.raises(ValueError, match='incomplete replay'):
        reconcile({key: [] for key in EXPECTED})
    assert not list(tmp_path.iterdir())