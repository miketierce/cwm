import numpy as np
import pytest

from analysis.cassette_level import (
    ANCHOR, VARIABLE, WEIGHTS, alphabet, alternatives, axis_gaps, boxes, combined, converter, example,
    from_rest, ideal_states, incomparable, integrate_witnesses, joint_screen, nested_pairs, polar,
    power_ratio, probes, sample_points, scalar_screen, separated, square, ternary, three_ranges,
)
from analysis.cassette_level_bank import compile_bank
from analysis.cassette_level_cost import FRAMES, SLOTS, digits, price, restricted_costs
from analysis.cassette_level_decoder import audit, boundaries, decisions, pairs, stream
from analysis.cassette_level_service import code_gates, decode, replay, tile_trials
from analysis.cassette_level_study import main
from analysis.cassette_spatial import truth_columns
from analysis.cassette_spatial_replay import schedule
from simulations.cassette_chord import SCALE, power_terms, released, work
from simulations.cassette_delay_compare import HIGH, LOW, motion
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, TONES, WINDOW
from simulations.cassette_level import class_ranges, enclosure, extrema, lag_terms, pickup, projected
from simulations.cassette_spatial import hub


def test_common_gain_is_an_actual_quadratic_response_not_a_voltage_level():
    patches, words = example()
    assert len(set(words)) == 8 and sum(map(len, patches)) == 9
    tile = hub(patches)
    model = combined(tile, WEIGHTS)
    for code in range(8):
        for gain in (LOW, HIGH):
            assert from_rest(model, code, gain) == pytest.approx(from_rest(model, code) * gain ** 2, abs=1e-12)
    with pytest.raises(ValueError, match='gain'):
        combined(tile, [1., 2., 5.])


def test_overlapping_intervals_give_explicit_distinct_word_witnesses():
    levels, pairs = scalar_screen()
    assert len(levels) == 8 and len(pairs) == 28
    for pair in pairs:
        first, second = levels[pair['first']], levels[pair['second']]
        assert first['word'] != second['word']
        if not pair['overlap']:
            assert pair['gap'] > 0. and pair['common'] is None
            continue
        for label in ('first', 'second'):
            assert LOW - 1e-12 <= pair[label + '_gain'] <= HIGH + 1e-12
            assert abs(pair[label + '_offset']) <= ALLOWANCE + 1e-12
            assert pair[label + '_clean'] + pair[label + '_offset'] == pytest.approx(pair['common'])


def test_current_amplitude_range_rules_out_both_same_sign_orders():
    result = power_ratio()
    assert result['blocked'] and result['obstruction'] > 0
    assert result['upper'] < result['golden'] < result['ratio']
    assert result['ratio'] == pytest.approx((HIGH / LOW) ** 2)
    assert incomparable(np.array([1, 3, 7, 7])) == ()
    assert len(incomparable(np.array([5, 6, 7]))) == 2
    assert len(incomparable(np.array([1, 2, 4, 0]))) == 3
    for table in truth_columns():
        ids = incomparable(table)
        for tone in ids:
            for other in ids:
                if tone != other:
                    assert table[tone] | table[other] not in (table[tone], table[other])


def test_arbitrary_phase_average_equals_the_diagonal_even_with_cross_terms():
    from itertools import product

    model = combined(hub(example()[0]), (1., -2., 3.))
    terms = power_terms(model)
    prior = np.zeros_like(model[0])
    ids = [ANCHOR, *VARIABLE]
    amplitudes = np.array([.5, .45, .55, .51])
    readings = []
    for phase in product((1., -1., 1j, -1j), repeat=4):
        drives = np.zeros(65, complex)
        drives[ids] = amplitudes * phase
        readings.append(work(terms, drives, prior))
    expected = terms[1].diagonal().real[ids] @ (amplitudes ** 2)
    assert min(readings) < expected < max(readings)
    assert np.mean(readings) == pytest.approx(expected, abs=1e-12)


def test_signed_intervals_cannot_pack_independent_flags_but_can_encode_a_nested_pair():
    neither, _, negative, both = ideal_states(1., -2.)
    assert both[1] < neither[0] and both[0] < negative[1]
    neither, positive, negative, both = ideal_states(1., -3.)
    assert max(negative[1], both[1]) < neither[0] < neither[1] < positive[0]
    assert both[0] < negative[1]
    table = np.array([0, 1, 2, 0], dtype=np.uint32)
    assert square(table, 0)[1] == (0, 1, 2, 3)
    table[2] = 3
    assert not square(table, 0)[0] and nested_pairs(table) == [(1, 3)]


def test_two_member_background_cannot_create_a_square_missing_with_one_member():
    from itertools import combinations

    for table in (np.array([0, 1, 2, 3, 7, 15]), np.array([0, 1, 2, 4, 5, 12])):
        for first, second in combinations(range(1, len(table)), 2):
            rest = set(range(1, len(table))) - {first, second}
            for left, right in combinations(rest, 2):
                base = table[left] | table[right]
                if len({base, base | table[first], base | table[second], base | table[first] | table[second]}) == 4:
                    assert square(table, 0)[0]


def test_arbitrary_history_and_unknown_extra_tones_stay_in_their_intervals():
    model = pickup(hub(example()[0]), (13, 19), (1., -3.))
    terms = power_terms(model)
    limits = three_ranges(model, 13, 19, 12)
    prior = np.zeros_like(model[0])
    rng = np.random.default_rng(20261218)
    for tick in range(80):
        code = tick % 4
        ids = [[3, 4, 51, 53], [13, 21, 22], [19, 20, 18], [13, 19, 14, 20]][code]
        drives = np.zeros(65, complex)
        gains = rng.uniform(LOW, HIGH, len(ids))
        drives[ids] = SCALE * gains * np.exp(1j * rng.uniform(-np.pi, np.pi, len(ids)))
        value = work(terms, drives, prior)
        assert limits[code, 0] <= value - ALLOWANCE <= value + ALLOWANCE <= limits[code, 1]
        prior = np.exp(model[0] * SLOT) * prior + released(model) @ drives


def test_separated_alphabet_and_adc_respect_identical_labels():
    bounds = enclosure(combined(hub(example()[0]), WEIGHTS))
    assert len(extrema(bounds, alternatives(7))) == 2
    with pytest.raises(ValueError):
        extrema(bounds, [1, 1])
    assert separated(np.array([[0., 1.], [1., 3.], [1.1, 1.5], [1.6, 3.]])) == [0, 2, 3]
    ideal = ideal_states(1., -3.)
    assert list(converter(ideal, [0, 1, 2, 2]))[-1]['certified']
    assert not list(converter(ideal, [0, 1, 2, 3]))[-1]['certified']
    records = list(ternary())
    for weight in (-3., 3.):
        assert len({(row['left'], row['right']) for row in records if row['weight'] == weight}) == 1


def test_relative_phase_uses_the_real_delayed_burst_and_includes_both_sidebands():
    model = combined(hub(example()[0]), WEIGHTS)
    for left, right in zip(lag_terms(model, 0.), power_terms(model)):
        np.testing.assert_allclose(left, right, rtol=0, atol=1e-12)
    with pytest.raises(ValueError, match='inside'):
        lag_terms(model, DRIVE)
    nodes, weights = np.polynomial.legendre.leggauss(16)
    time = DRIVE - WINDOW + (np.arange(128)[:, None] + (nodes + 1) / 2).ravel() * WINDOW / 128
    drives = np.zeros(65, complex)
    drives[alternatives(7)] = SCALE * np.array([LOW, HIGH, 1., LOW]) * np.exp(1j * np.arange(4))
    prior = released(model) @ drives.conj()
    velocity = (drives @ motion(model, time) + prior @ np.exp(model[0][:, None] * time)).real
    for delay in (2.5e-6, 1.3e-4, .001):
        terminal = (drives @ np.exp(2j * np.pi * TONES[:, None] * (time - delay))).real
        exact = np.mean((velocity * terminal).reshape(-1, len(weights)) @ weights)
        assert work(lag_terms(model, delay), drives, prior) == pytest.approx(exact, abs=1e-10)
        low, high = boxes(model, delay)[7, 1]
        assert low <= exact - ALLOWANCE <= exact + ALLOWANCE <= high


def test_polar_intervals_wrap_and_decline_angles_near_the_origin():
    rect = np.array([[[-2., -1.], [-.1, .1]], [[-3., -2.], [0., .1]],
                     [[1., 2.], [-.1, .1]], [[-.1, .1], [-.1, .1]]])
    radius, gaps = polar(rect)
    assert radius[3, 0] == 0 and (gaps[3] <= 0).all()
    assert gaps[0, 1] < 0 and gaps[0, 2] > 0
    assert len(alphabet(gaps)) == 2 and len(alphabet(axis_gaps(rect))) == 3


def test_projected_coordinates_match_axis_boxes_and_enclose_actual_signals():
    model = combined(hub(example()[0]), WEIGHTS)
    ids = np.array([ANCHOR, *VARIABLE])
    samples = probes()
    assert sum(map(len, samples)) == 512
    supports = [values[0] > 0 for values in samples]
    normals = np.array([[1., 0.], [0., 1.], [.6, -.8]])
    delay = .0002325
    bounds = projected(model, ids, supports, delay, normals)
    np.testing.assert_allclose(bounds[:, :2], boxes(model, delay), atol=1e-12, rtol=0)
    direct = sample_points(power_terms(model), samples)
    lag = sample_points(lag_terms(model, delay), samples)
    for index, pair in enumerate(zip(direct, lag)):
        actual = np.column_stack(pair) @ normals.T
        assert (actual >= bounds[index, :, 0]).all() and (actual <= bounds[index, :, 1]).all()


def test_nearest_pair_can_be_replayed_without_the_distance_search():
    row = next(joint_screen())
    integrate_witnesses([row])
    assert row['error_first_x'] < 1e-10 and row['error_second_y'] < 1e-10
    model = combined(hub(example()[0]), WEIGHTS)
    assert row['lower'] <= row['upper']
    for label in ('first', 'second'):
        drives = np.zeros(65, complex)
        drives[[ANCHOR, *VARIABLE]] = SCALE * np.fromstring(row['gains_' + label], sep=' ')
        for axis, delay in (('x', 0.), ('y', row['delay_us'] * 1e-6)):
            actual = work(lag_terms(model, delay), drives, np.zeros_like(model[0]))
            assert actual == pytest.approx(row[axis + '_' + label], abs=1e-12)
            assert abs(actual - row['common_' + axis]) <= row['offset'] + 1e-12


def test_nested_class_extrema_cover_all_legal_scalar_contributors():
    from itertools import combinations

    values = np.array([[-3., -.1, 1., -.4, .2, -1.], [-1., .4, 2., .3, .4, .3]])
    small = np.array([False, False, True, False, True, False])
    large = np.array([True, False, False, False, False, False])
    bounds = class_ranges(values, small, large, np.ones(6, bool))
    for size in range(1, 5):
        for choice in combinations(range(6), size):
            ids = list(choice)
            label = 2 if large[ids].any() else int(small[ids].any())
            low, high = values[:, ids].sum(axis=1)
            assert bounds[label, 0] <= low - ALLOWANCE + 1e-12
            assert bounds[label, 1] >= high + ALLOWANCE - 1e-12


def test_meter_matching_preserves_every_singleton_and_both_members():
    tables = truth_columns()[:4]
    summaries, channels = compile_bank(tables)
    for item in summaries:
        assert item['original'] == item['pairs'] + item['meters']
        members = [row for row in channels if row['last'] == item['last'] and row['design'] == item['design']]
        restored = np.zeros(65, np.uint32)
        for row in members:
            restored[np.fromstring(row['ids'], sep=' ', dtype=int)] = row['output']
            if row['sign']:
                assert row['output'] | row['other_output'] == row['other_output'] != row['output']
                assert row['gate'] < row['second'] and row['margin'] > 0
                restored[np.fromstring(row['other_ids'], sep=' ', dtype=int)] = row['other_output']
        np.testing.assert_array_equal(restored, tables[item['last']])


def test_ternary_read_handles_either_sign_and_saturated_codes():
    row = dict(sign=-1, output=2, other_output=3, gate=-.2, second=.1, neither_low=-.04, neither_high=.04,
               small_low=.15, small_high=.45, large_low=-5., large_high=-.45)
    values = np.array([[-5.], [-.45], [0.], [.15]])
    expected = np.array([3, 3, 0, 2])
    np.testing.assert_array_equal(decode(values, [row], 'threshold')[:, 0], expected)
    lower, upper = code_gates(row)
    np.testing.assert_array_equal(decode(values, [dict(row, gate=lower, second=upper)], 'adc8')[:, 0], expected)
    assert code_gates(dict(row, small_low=.041)) is None
    positive = dict(row, sign=1, gate=.1, second=.5)
    np.testing.assert_array_equal(decode([[.05], [.3], [.75]], [positive], 'threshold')[:, 0], [0, 2, 3])


def test_banks_replay_raw_voltages_with_binary_fallback_paid_in_advance():
    tables = truth_columns()[:3]
    _, channels = compile_bank(tables)
    installs, trials, stress = replay(schedule(tables), tables, channels)
    assert len(installs) == 18 and all(row['original'] == row['readers'] + row['ternary'] for row in installs)
    assert len(trials) == 42 and all(not row['errors'] for row in trials)
    assert all(not row['wrong'] for row in stress if row['condition'] == 'nominal')


def test_ternary_reader_keeps_both_cutoffs_and_charges_analog_precision():
    assert [digits(value, 3) for value in (1, 2, 3, 4, 9, 10)] == [0, 1, 1, 2, 2, 3]
    reference = dict(total_nj=0., words=FRAMES, reads=2 * FRAMES, storage_bytes=512, adc_pj=100.,
                     local_nj=0., sensor_nj=2 * FRAMES, common_nj=0., route_nj=0., drive_uw=1., worst_ms=4.001)
    groups = [dict(original=2, readers=2, ternary=0, close=0) for _ in range(65)]
    no_pairs = price(reference, groups, 'glass65', 'threshold')
    reference['total_nj'] = no_pairs['total_nj']
    assert price(reference, groups, 'glass65', 'adc8')['saved_nj'] == 0.
    groups[0].update(readers=1, ternary=1)
    threshold = price(reference, groups, 'glass65', 'threshold')
    adc = price(reference, groups, 'glass65', 'adc8')
    assert threshold['storage_bytes'] == 513
    assert threshold['precision_nj'] == adc['precision_nj'] == pytest.approx(.1 * SLOTS)
    assert adc['total_nj'] - threshold['total_nj'] == pytest.approx(.008 * SLOTS)
    assert threshold['sensor_nj'] == 2 * FRAMES - SLOTS
    assert threshold['local_nj'] == pytest.approx(.012 * SLOTS)


def test_ternary_and_two_singletons_supply_the_full_question_mark_word():
    tables = truth_columns()[:13]
    records = list(tile_trials(schedule(tables), tables[12], list(ternary())))
    assert len(records) == 8
    for row in records:
        if row['condition'] == 'nominal':
            assert row['replayed'] == 2 * (256 + 11 + 6)
            assert row['wrong'] == row['wrong_together'] == 0


def test_archive_requires_a_new_directory(tmp_path):
    with pytest.raises(SystemExit) as error:
        main(['--output', str(tmp_path)])
    assert error.value.code == 2 and not list(tmp_path.iterdir())


def test_seven_pattern_decoder_uses_frozen_delayed_readings_and_charges_both_axes():
    model = combined(hub(example()[0]), WEIGHTS)
    rules = list(boundaries(model))
    assert len(rules) == 21 and min(rule['margin'] for rule in rules) > 0
    labels, waves = zip(*stream())
    scores = np.array(list(pairs(model, waves)))
    np.testing.assert_array_equal(decisions(scores, rules), labels)
    assert (decisions(scores, []) == -1).all()
    nominal = next(audit(rules))
    assert nominal['certified'] and nominal['failed_inputs'] == 0
    delayed, direct = restricted_costs(dict(common_nj=8.047 * FRAMES))
    assert delayed['states'] == direct['states'] == 7
    assert delayed['sensor'] == pytest.approx(9.0295)