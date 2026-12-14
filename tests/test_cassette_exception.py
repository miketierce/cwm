import numpy as np
import pytest

from analysis.cassette_exception import (
    NOMINAL, SIZE, SYMBOLS, challenges, family, fit, lookup, readings, separation, wire_response,
)


def test_shared_threshold_rejects_incompatible_states_without_refitting_return():
    first, second = 46, 20
    curves = {(name, NOMINAL.band, NOMINAL.receiver): np.ones(121) for name in ('bare', 'A')}
    curves['bare', NOMINAL.band, NOMINAL.receiver][NOMINAL.start + first] = 5.
    curves['A', NOMINAL.band, NOMINAL.receiver][NOMINAL.start + second] = 3.
    threshold, margin = fit(curves, NOMINAL, [first, second])
    assert (threshold, margin) == (2., 1.)
    curves['bare2', NOMINAL.band, NOMINAL.receiver] = np.full(121, 2.5)
    assert fit(curves, NOMINAL, [first, second]) == (threshold, margin)
    scores = np.stack([readings(curves, NOMINAL, state) for state in ('bare', 'A', 'bare2')])
    assert separation(scores, [first, second, first])[1] == 0
    assert fit(curves, NOMINAL, [second, first])[1] < 0


def test_encoder_uses_an_affine_subset_of_real_bins_and_filter_finds_neighbors():
    designs = list(family())
    assert len(set(designs)) == 6840
    for setting in designs:
        freqs = setting.frequencies()
        assert np.all(np.diff(freqs) == setting.direction * 50)
        assert abs(freqs - setting.band).max() <= 3000
    for symbol in SYMBOLS:
        response = wire_response(NOMINAL.frequencies(), symbol)
        np.testing.assert_array_equal(response > .8, SYMBOLS == symbol)
        assert response[symbol] == pytest.approx(1.)


def test_only_detector_can_change_key_and_other_exceptions_are_not_nonkeys():
    triples = np.array([[2, 0, 3], [5, 0, 3], [6, 0, 3], [2, 0, 4]])
    first = 2 * SIZE ** 2 + 3
    other = 5 * SIZE ** 2 + 3
    rom = dict(direct1=np.zeros(SIZE, int), direct2=np.zeros(SIZE ** 2, int), sparse=np.array([[first, 7], [other, 7]]))
    program = dict(key=first, row=3, first=2, correction=7)
    detected = np.isin(SYMBOLS, [2, 5, 6])
    outputs, fired = lookup(rom, program, detected, triples)
    np.testing.assert_array_equal(outputs, [7, 7, 7, 0])
    assert fired.sum() == 3
    path = ('synthetic', 0, 'test', detected, None, None)
    entry, = challenges(rom, [program], [path])
    assert entry['neighbors'] == 192 and entry['false_neighbors'] == 2
    assert entry['false_nonkeys'] == entry['false_other'] == 1
    assert entry['wrong_corrections'] == 1 and entry['wrong_value_on_key'] == 0