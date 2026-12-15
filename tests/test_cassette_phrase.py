import numpy as np
import pytest

from analysis.cassette_draft_decode import generate
from analysis.cassette_exception import COUNT, SIZE, frozen
from analysis.cassette_execution_report import rows
from analysis.cassette_opposed import Detector
from analysis.cassette_phase_plane import MAGNITUDE, OUTPUT, layout_rows
from analysis.cassette_phrase import DEPTHS, assembly, compile_words, resolve, select_words, verify_words, wire_words, wiring
from analysis.cassette_phrase_cost import charge
from analysis.cassette_phrase_decode import audit_path, generate_words, recurrence, verify_batch, work
from analysis.cassette_rom_service import direct


def test_default_can_reach_a_later_exception_without_an_initial_hit():
    rom = dict(direct1=np.zeros(2, int), direct2=np.array([1, 1, 0, 0]), sparse=np.array([[1, 0]]))
    ordinary, special = compile_words(rom, 4)
    np.testing.assert_array_equal(ordinary[0], [1, 0, 0, 1])
    np.testing.assert_array_equal(special[0], [0, 0, 1, 0])
    with pytest.raises(ValueError):
        compile_words(rom, 0)


def test_all_frozen_phrases_equal_repeated_single_decisions():
    _, rom, _ = frozen()
    direct_ids, _ = direct(rom)
    ordinary, special = compile_words(rom, max(DEPTHS))
    assert ordinary.shape == (SIZE ** 2, 8) and special.shape == (892, 8)
    addresses = np.arange(COUNT)
    words = ordinary[addresses % SIZE ** 2]
    words[rom['sparse'][:, 0]] = special
    for column in words.T:
        value = direct_ids[addresses]
        np.testing.assert_array_equal(column, value)
        addresses = (addresses % SIZE ** 2) * SIZE + value


def test_comparator_polarity_is_part_of_the_continuation_address():
    _, rom, _ = frozen()
    layout = layout_rows()
    ordinary, special = compile_words(rom, 8)
    outputs = wire_words(rom, layout, special)
    model = Detector(layout)
    branch, counts = resolve(model)
    observed = select_words(branch, ordinary, outputs)
    np.testing.assert_array_equal(observed[rom['sparse'][:, 0]], special)
    assert counts.max() == 1 and counts.sum() == len(special)
    merged = select_words(branch, ordinary, outputs[model.signals()[2]])
    np.testing.assert_array_equal(merged[:, 0], observed[:, 0])
    changed = (merged != observed).any(axis=1)
    assert changed.sum() == 34
    budgets = list(wiring(layout, ordinary, special, outputs))
    assert [row['straps'] for row in budgets] == [567, 601, 601, 601]
    assert all(row['joined'] + row['split'] == 47 for row in budgets)
    assert [row['code_bits'] for row in budgets] == [6, 8, 9, 9]
    image = assembly(layout, ordinary, outputs)
    assert image['line_codes'].shape == (601, 1) and image['vocabulary'].shape == (285, 8)
    assert np.unique(image['branch_to_line']).size == 601
    checks = list(verify_words(rom, direct(rom)[0], observed, ordinary, special, outputs, branch, layout))
    assert [row['lost_if_merged'] for row in checks] == [0, 34, 34, 34]


def test_two_detected_keys_fall_back_instead_of_emitting_an_arbitrary_word():
    parts = layout_rows()[0]
    branch, counts = resolve(Detector([parts, parts]))
    assert counts.max() == 2 and (branch == -1).all()


def test_speculative_windows_shift_on_guesses_and_discard_accidental_later_matches():
    inputs = np.array([[0, 1, 2], [0, 2, 3]])
    guesses = np.array([[3, 9, 10], [6, 7, 8]])
    targets, accepted, triples = verify_batch(inputs, guesses, lambda contexts: contexts[:, -1] + 1)
    np.testing.assert_array_equal(targets, [[3, 4, 10, 11], [4, 7, 8, 9]])
    np.testing.assert_array_equal(accepted, [1, 0])
    np.testing.assert_array_equal(triples[0], [[0, 1, 2], [1, 2, 3], [2, 3, 9]])


@pytest.mark.parametrize('depth', DEPTHS)
def test_word_verifier_charges_truncated_windows_and_preserves_serial_ids(depth):
    prompts = np.array([[0, 1, 2, 3], [2, 7, 1, 5], [0, 0, 7, 9]])
    def predict(context):
        return (context[:, -1] + 1) % 11

    serial, _ = generate(prompts, 17, predict, None)
    calls = []
    loads = []

    def measured(context):
        calls.append(len(context))
        return predict(context)

    def lookup(keys):
        loads.append(len(keys))
        last = keys % SIZE
        words = (last[:, None] + 1 + np.arange(depth)) % 11
        words[last % 3 == 0, depth // 2] = 12
        return words, np.full(len(keys), -1)

    generated, singles, trials = generate_words(prompts, 17, measured, lookup, depth)
    np.testing.assert_array_equal(generated, serial)
    counts = work(singles, trials, 17, depth)
    assert counts['attempts'] == sum(loads)
    assert counts['windows'] == sum(calls) == serial.size + counts['discarded']
    assert counts['submitted'] + counts['unsubmitted'] == depth * sum(loads)
    assert all(item['start'] + item['submitted'] < 17 for item in trials)


def test_only_complete_context_repetition_is_an_exact_state_repeat():
    serial = np.array([[4, 5, 4, 5, 4, 5]])
    states = np.lib.stride_tricks.sliding_window_view(np.array([[1, 4, 5, 6, *serial[0]]]), 4, axis=1)
    record, = recurrence(states, serial)
    assert (record['previous'], record['repeated_at'], record['period']) == (4, 6, 2)
    assert record['tail_period'] == 2


def test_serial_walk_rejects_an_unearned_prefix():
    states = np.zeros((1, 5, 3), int)
    serial = np.array([[0, 2, 0, 0]])
    trials = [[dict(start=1, key=0, submitted=2, accepted=2, branch=0)]]
    with pytest.raises(ValueError, match='serial walk'):
        list(audit_path(states, serial, np.zeros(1, int), trials, 2))


def test_depth_one_has_the_same_complete_bill_as_the_old_hybrid():
    _, rom, _ = frozen()
    layout = layout_rows()
    ordinary, special = compile_words(rom, 8)
    parts = next(wiring(layout, ordinary, special, wire_words(rom, layout, special)))
    baseline, = rows(OUTPUT / 'verification.csv', method='indexed')
    work_row = {key: int(value) for key, value in baseline.items() if key != 'method'}
    work_row.update(depth=1, submitted=work_row['attempts'], method='full')
    for device in ('aperture', 'wired', 'dense', 'indexed'):
        if device in ('aperture', 'wired'):
            old, = rows(MAGNITUDE / 'costs.csv', method='hybrid', path=device, qualify=False)
        else:
            old, = rows(OUTPUT / 'direct.csv', method=device)
        new = charge(work_row, device, parts)
        for field in ('support_nj', 'per_id_1_5_nj', 'per_id_2_nj'):
            assert new[field] == pytest.approx(float(old[field]), abs=1e-7)


def test_wider_windows_are_billed_even_after_rejection_and_qualification_is_separate():
    row = dict(method='full', depth=8, singles=1, submitted=11, attempts=2, windows=14, tokens=7,
               discarded=7, rounds=3, wrong=0)
    parts = dict(keys=2, pickups=1, plates=6, comparisons=2, straps=2, strap_bits=112, opposed=1,
                 joined=0, contacts=37, vocabulary=270, code_bits=9, code_contacts=11)
    result = charge(row, 'aperture_code', parts)
    assert result['target_ms'] == 8.5 and result['slots'] == 2
    assert result['storage_bytes'] == 2 * SIZE ** 2 + 8 * 270 + 3
    assert result['per_id_2_nj'] - result['per_id_1_5_nj'] == pytest.approx(5500 / 7)
    assert charge(row, 'awake', parts, True)['slots'] == 67
    assert charge(row, 'repeated_dense')['operations'] - charge(row, 'dense')['operations'] == 9
    with pytest.raises(ValueError):
        charge(row, 'wired', parts, True)


def test_matched_code_paths_cancel_common_target_and_dictionary_costs():
    _, rom, _ = frozen()
    layout = layout_rows()
    ordinary, special = compile_words(rom, 8)
    specs = list(wiring(layout, ordinary, special, wire_words(rom, layout, special)))[-1]
    row = dict(method='full', depth=8, singles=1, submitted=9, attempts=2, windows=12, tokens=8,
               discarded=4, rounds=3, wrong=0)
    physical = charge(row, 'aperture_code', specs)
    direct_bill = charge(row, 'wired_code', specs)
    assert physical['storage_bytes'] == direct_bill['storage_bytes']
    idle = (4.568 + 7e-6) * (1 + 8e-6 * physical['storage_bytes'])
    difference = 7 + 12 + idle + .567 + .001 * (614 + 3 * 47 - 892)
    assert physical['support_nj'] - direct_bill['support_nj'] == pytest.approx(2 * difference)