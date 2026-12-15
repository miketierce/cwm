import numpy as np
import pytest

from analysis.cassette_event_bank import ports
from analysis.cassette_exception import frozen
from analysis.cassette_execution_report import rows
from analysis.cassette_phrase_study import OUTPUT as PRIOR
from analysis.cassette_reuse import CAPACITY, POLICIES, DraftStore, Route, counters, generate, previous, repeat
from analysis.cassette_reuse_cost import bill, crossovers
from analysis.cassette_reuse_host import greedy, readers, summarize
from analysis.cassette_reuse_study import selectors, text_blocks
from simulations.cassette_fixed_rom import DRIVE, SLOT
from simulations.cassette_joint_rom import APERTURE
from simulations.cassette_magnitude import mean_read
from simulations.cassette_reuse import coast_bound


def test_only_full_state_repetition_supports_skipping_the_target():
    history = np.array([8, 1, 2, 3, 9, 1, 2, 3])
    for policy in ('serial', 'parallel'):
        lag, _, _ = previous(history, 3, policy)
        assert lag == 4
        assert previous(history, 4, policy)[0] == 0
        assert repeat(history, lag, 1)[0] == 9 and history[-4] != history[-8]


def test_newest_overlapping_window_supplies_the_period_not_unwritten_data():
    history = np.tile(np.arange(3), 16)
    assert previous(history, 32, 'parallel') == (3, 16, 1)
    assert previous(history, 32, 'serial') == (3, 3, 3)
    assert previous(history, 32, 'lag9') == (9, 1, 1)
    np.testing.assert_array_equal(repeat(history, 3, 8), [0, 1, 2, 0, 1, 2, 0, 1])
    assert previous(history[:32], 32, 'parallel') == (0, 0, 0)
    with pytest.raises(ValueError):
        repeat(history, 0, 1)


@pytest.mark.parametrize('policy', ['last', 'serial', 'parallel', 'direct'])
def test_cold_cache_uses_complete_tags_and_evicts_old_entries(policy):
    store = DraftStore(policy)
    common = 123
    guess = np.arange(8)
    assert store.lookup(common)[0] is None
    store.remember(common, guess)
    guess[0] = 99
    np.testing.assert_array_equal(store.lookup(common)[0], np.arange(8))
    assert store.lookup(common + CAPACITY)[0] is None
    for step in range(1, CAPACITY + 1):
        store.remember(common + step, guess)
    assert store.lookup(common)[0] is None


@pytest.mark.parametrize('policy', POLICIES)
def test_reissue_eliminates_loads_but_not_target_calls(policy):
    prompts = np.zeros((2, 5), int)
    requests = []
    evaluations = []

    def load(key, width):
        requests.append(key)
        return np.zeros(width, int)

    def predict(context):
        evaluations.append(len(context))
        return np.zeros(len(context), int)

    tokens, work, reads = generate(prompts, 11, predict, Route(3, store=policy), load)
    np.testing.assert_array_equal(tokens, 0)
    assert all(row['rounds'] == 4 and row['submitted'] == 7 for row in work)
    assert len(requests) == sum(map(len, reads)) == (6 if policy == 'none' else 2)
    assert sum(evaluations) == 22


@pytest.mark.parametrize('policy', ['parallel', 'serial', 'lag9'])
def test_full_context_repeat_stops_model_requests_and_copies_exact_tail(policy):
    prompts = np.tile(np.arange(9), 4)[None, -32:]
    evaluated = []

    def predict(context):
        evaluated.extend(context)
        return (context[:, -1] + 1) % 9

    tokens, (summary,), _ = generate(prompts, 55, predict, Route(0, state=policy, bank=False), None)
    np.testing.assert_array_equal(tokens[0], np.arange(55) % 9)
    assert len(evaluated) == summary['windows'] == 9
    assert summary['lag'] == 9 and summary['copied'] == 46


def test_short_content_alias_must_be_verified_before_it_can_be_reused():
    prompts = np.array([[0, 0, 1, 2, 3, 4, 1, 2]])

    def predict(context):
        return np.where(context[:, 0] == 0, np.where(context[:, 1] == 0, 3, 9), 6)

    serial, _, _ = generate(prompts, 13, predict, Route(0, bank=False), None)
    spec, (record,), _ = generate(prompts, 13, predict, Route(8, recent='parallel', bank=False), None)
    np.testing.assert_array_equal(spec, serial)
    assert spec[0, 1] == 9 and record['recent_hits'] >= 1 and record['discarded'] >= 8
    assert record['windows'] == 13 + record['discarded'] and not record['loads']


@pytest.mark.parametrize('parts', [(2012, 2121, 2504, 2686), (2012, 2582, 2077, 2005, 2178, 2012)])
def test_late_velocity_bound_contains_the_previous_aperture_carry(parts):
    delays = np.array([0., .0015, .005, DRIVE - APERTURE]) + SLOT - DRIVE
    limits = coast_bound(parts, *ports(parts), delays, .02)
    assert np.all(np.diff(limits[:3]) < 0)
    _, prior = mean_read(parts, *ports(parts))
    assert 1.02 * prior[0] <= limits[3] <= 1.1 * prior[0]
    with pytest.raises(ValueError):
        coast_bound(parts, *ports(parts), -1., .02)


def test_actual_image_and_table_lookup_work_use_the_same_frozen_keys():
    _, rom, _ = frozen()
    banks, hardware, indexed, scanned, quiet = selectors(rom)
    keys = rom['sparse'][:, 0]
    np.testing.assert_array_equal(scanned[keys], np.arange(1, 893))
    assert scanned.max() == 892 and indexed.max() < scanned.max()
    assert all(item['below'] == hardware[8]['pickups'] for item in quiet[1:])
    np.testing.assert_array_equal(banks[1], banks[8][:, :1])
    np.testing.assert_array_equal(banks[8][keys, 0], rom['sparse'][:, 1])
    for read in readers(rom, banks[8]).values():
        for key in (0, int(keys[0]), int(keys[-1]), len(banks[8]) - 1):
            assert read(key) == bytes(banks[8][key])


def test_independent_text_queries_cannot_use_a_cached_target_for_a_short_tag(monkeypatch):
    from analysis import cassette_reuse_study as study

    contexts = np.zeros((3, 32), int)
    contexts[1, 1] = 1
    pairs = np.array([[0, 2], [0, 3], [0, 2]])
    monkeypatch.setattr(study, 'fresh', lambda alphabet: (contexts, np.array([0, 0, 1]), None))
    monkeypatch.setattr(study.np, 'load', lambda *args, **kwargs: pairs)
    output = text_blocks(None, np.array([[2]]), np.array([3]), np.array([42]))
    full, = [row for row in output['text'] if row['policy'] == 'parallel']
    assert full['hits'] == full['wrong_if_trusted'] == 1 and full['exact'] == 0
    assert full['loads'] == 2 and full['scanned'] == 84 and full['correct'] == 2
    assert output['aliases'][0]['different_positions'] == 1


def test_no_reuse_reproduces_frozen_time_storage_and_supply_including_startup():
    examples = rows(PRIOR / 'verification.csv', method='full')
    budgets = rows(PRIOR / 'costs.csv', method='full')
    for saved, metadata in zip(examples, rows(PRIOR / 'hardware.csv')):
        parts = {key: int(value) for key, value in metadata.items()}
        record = counters()
        record.update({key: int(value) for key, value in saved.items() if key != 'method'})
        record.update(route='no_reuse', store='none', state='none', recent='none', bank=True,
                      prompts=72, loads=record['attempts'], indexed=record['probes'])
        for old in budgets:
            if old['depth'] != saved['depth'] or old['device'] not in ('indexed', 'dense', 'wired_code', 'awake_code', 'aperture_code'):
                continue
            result = bill(record, old['device'], parts, old['qualify'] == 'True')
            for field in ('total_ms', 'per_id_1_5_nj', 'per_id_2_nj', 'support_nj', 'drive_nj', 'operations'):
                assert result[field] == pytest.approx(float(old[field]), abs=1e-7)


def test_a_complete_state_hit_avoids_both_target_and_physical_charge():
    route = Route(0, state='lag9', bank=False)
    _, (record,), _ = generate(np.zeros((1, 32), int), 64, lambda batch: batch[:, -1], route, None)
    record.update(route=route.name, depth=0, state='lag9', recent='none', store='none', bank=False, prompts=1, wrong=0)
    result = bill(record, 'local')
    assert result['target_ms'] == 9 and result['slots'] == 0 and record['copied'] == 55
    assert result['compared_bits'] == 224 and result['local_bytes'] == 10
    assert result['per_id_1_5_nj'] == result['per_id_2_nj']
    assert result['plus_1ms_per_round'] == pytest.approx((result['total_ms'] + 9) / 64)


def test_round_trip_crossover_charges_both_sides_and_never_implies_a_matched_win():
    summaries = [dict(route='local', bank=False, rounds=20),
                 dict(route='bank', bank=True, rounds=10, loads=3, scanned=20, indexed=0)]
    costs = [dict(route='local', device='local', qualify=False, total_ms=18)]
    costs.extend(dict(route='bank', device=label, qualify=False, total_ms=ms) for label, ms in
                 (('list', 16), ('aperture_code', 25), ('dense', 10), ('indexed', 12), ('wired_code', 11)))
    result, = crossovers(summaries, costs)
    assert result['common_stall_ms'] == pytest.approx(.7)
    assert result['delta_matched_ms'] == 14
    assert result['indexed_extra_us'] is None and result['list_extra_us'] == pytest.approx(450.)
    summaries[0]['rounds'] = 10
    assert next(crossovers(summaries, costs))['common_stall_ms'] is None


def test_host_control_measures_the_same_answer_and_summarizes_per_prompt():
    prompt = np.arange(32)[None, :]
    emitted = greedy(prompt, lambda batch: (batch[:, -1] + 1) % 65)
    np.testing.assert_array_equal(emitted[0], np.arange(32, 96) % 65)
    traces = [dict(route='greedy', run=turn, prompt=prompt, rounds=64, windows=64, elapsed_ns=value * 1e6)
              for turn, times in enumerate(((5, 20), (1, 30), (6, 10)), 1) for prompt, value in enumerate(times)]
    summary, = summarize(traces)
    assert summary['summed_ms'] == 25 and summary['ms_per_id'] == pytest.approx(25 / 128)