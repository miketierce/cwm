import numpy as np

from analysis.cassette_complement import POLICIES, execute, programs, register, transitions
from simulations.cassette_join import CLEAR, HOLD, SET, START, TOGGLE
from simulations.cassette_return_stress import PAIRS, Packet


def test_sign_is_certified_against_the_intended_result_and_legal_history():
    wiring = list(transitions())
    for policy in POLICIES:
        service = [row for row in wiring if row['policy'] == policy and row['scope'] == 'service']
        sources = {START, HOLD, TOGGLE} if policy in ('order', 'paired') else {START, HOLD}
        assert {row['previous'] for row in service} == sources
        assert len(service) == 4 * len(sources)
    for row in wiring:
        assert (row['scope'] == 'entry') == (row['previous'] in (CLEAR, SET))
        invert = row['policy'] in ('order', 'address') and row['flip']
        assert PAIRS[row['code'], 1 - row['read']] == (row['incoming'] ^ invert)
        if row['policy'] == 'address':
            assert row['read'] == row['target']


def test_enabled_register_and_physical_paths_cover_all_words_and_presets():
    flips, initial = programs(109)
    assert len(np.unique(np.column_stack((initial, flips)), axis=0)) == 512
    direct = register(flips, initial)
    np.testing.assert_array_equal(direct[0], (initial[:, None] + flips.cumsum(axis=1)) % 2)
    np.testing.assert_array_equal(direct[1], ~direct[0])
    taps = np.ones((2, 3, 1, 2, 2), complex) * [-1., 1.]
    taps[0, :, :, 0] = taps[1, :, :, 1] = 0.
    model = Packet(taps, .05 * taps, .1)
    drives = np.ones((flips.size, 2))
    noise = np.zeros_like(drives)
    draws = drives, drives.astype(int), drives, noise
    for policy in POLICIES:
        incoming, values = execute([model], flips, initial, draws, policy)
        expected = direct if policy in ('order', 'address') else np.broadcast_to(incoming[:, :, :1, 0], direct.shape)
        np.testing.assert_array_equal(values[..., 0] > 0, expected)
        assert abs(abs(values[0, 1, 0, 0]) - 1.) > .04
    noise[0] = 3. if not direct[0, 0, 0] else -3.
    incoming, values = execute([model], flips, initial, draws, 'address')
    assert incoming[0, 0, 1, 0] != direct[0, 0, 0]
    np.testing.assert_array_equal(values[0, 0, :, 0] > 0, ~direct[0, 0])
    np.testing.assert_array_equal(values[0, 1:, :, 0] > 0, direct[0, 1:])