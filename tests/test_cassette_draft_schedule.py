import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_draft_schedule import incremental, schedule


def test_recovery_is_one_useful_step_and_never_a_speculative_successor():
    prompt = np.zeros(CONTEXT, int)
    rom = dict(direct1=np.zeros(2, int), late=np.tile([1, 0, 1], (4, 1)))
    serial = np.array([0, 1, 0, 1, 0, 1, 0, 1])
    full = schedule(prompt, serial, rom, 'difference', False)
    recovery = schedule(prompt, serial, rom, 'difference', True)
    assert full['attempts'] == full['rejected'] == 6
    assert full['after_miss'] == full['missed_again'] == 5
    assert recovery['attempts'] == recovery['rejected'] == 3
    assert recovery['recoveries'] == 3
    assert full['rounds'] == recovery['rounds'] == 8
    assert recovery['windows'] == 11 < full['windows']
    assert recovery['used'] == 3 and recovery['wasted'] == 2
    assert recovery['active'] < full['active']


def test_recovery_can_skip_a_good_draft():
    prompt = np.zeros(CONTEXT, int)
    rom = dict(direct1=np.zeros(2, int), late=np.tile([1, 0, 1], (4, 1)))
    serial = np.array([0, 1, 1, 1])
    full = schedule(prompt, serial, rom, 'difference', False)
    recovery = schedule(prompt, serial, rom, 'difference', True)
    assert full['rounds'] == 3 and recovery['rounds'] == 4
    assert recovery['windows'] == full['windows'] == 5
    assert full['after_miss'] == 1 and full['missed_again'] == 0


def test_standing_costs_differ_from_launch_and_selected_read_costs():
    summary = dict(policy='continuous', rounds=2, active=5, used=3, tokens=3, attempts=1, prefetched=2)
    components = {block: dict(static_nj=1., dynamic_nj=2.)
                  for block in ('phase_gate', 'driver', 'acquisition', 'projection_decision')}
    for block in ('reference', 'terminal', 'calibration', 'xor'):
        components[block] = dict(input_nj=3.)
    bill = incremental(summary, components, .5)
    assert bill['provisioned'] == 28
    assert bill['phase_gate_nj'] == (28 + 5 * 2) / .5
    assert bill['acquisition_nj'] == (28 + 3 * 2) / .5
    assert bill['additional_nj'] == 6 + 2 * (76 + 68) + 84 + 15 - 42
    assert bill['additional_rom_rows'] == 1