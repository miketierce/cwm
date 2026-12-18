"""Verify the future offline scorer and replay the key existing decision records."""

import csv

import numpy as np
import pytest

from analysis import cassette_learning_bench as bench
from analysis.cassette_learning_control import accumulator
from analysis.cassette_learning_run import RESULTS


def test_swap_scorer_and_rejections():
    words = bench.challenge()
    readings = np.zeros((6, len(words)))
    readings[:2] = np.array([[20, -13, 6], [10, 20, 10]]) @ words.T
    valid = np.ones_like(readings, dtype=bool)
    assert all(item['passed'] for item in bench.score(words, readings, valid, 0, 1)['tasks'])
    readings[1] = readings[0]
    assert not any(item['passed'] for item in bench.score(words, readings, valid, 0, 1)['tasks'])
    with pytest.raises(ValueError):
        bench.score(words[::-1], readings, valid, 0, 1)
    valid[0, -1] = False
    with pytest.raises(ValueError):
        bench.score(words, readings, valid, 0, 1)


def test_all_primary_stream_decisions_follow_measured_scalar_in_model():
    directory = RESULTS / 'learning_stream_20261217'
    with np.load(directory / 'records.npz') as records:
        inputs, band, voltage = records['inputs'], records['band'], records['primary_voltage']
        actual = np.where(band, abs(voltage) < .0312, voltage >= 0)
        truth = accumulator(inputs, band, 1)
        np.testing.assert_array_equal(records['truth'], truth)
        np.testing.assert_array_equal(records['primary_bits'], np.packbits(actual, axis=-1))
        wrong = actual != truth[:, None]
        np.testing.assert_array_equal(records['primary_errors'], np.packbits(wrong, axis=-1))
        assert wrong.any(axis=-1).all()
    with (directory / 'scores.csv').open() as source:
        rows = [row for row in csv.DictReader(source) if row['plan'] == 'primary' and row['arm'] == 'intact']
    assert len(rows) == 128
    for row in rows:
        errors = wrong[int(row['task']), int(row['device'])]
        assert errors.sum() == int(row['total_errors'])
        assert 1 - errors.mean() == float(row['stream'])


def test_plate_convergence_and_controls_from_saved_states():
    directory = RESULTS / 'learning_resolution_20261217'
    with np.load(directory / 'records.npz') as records:
        choices = records['modes']
        with (directory / 'comparison.csv').open() as source:
            for row in csv.DictReader(source):
                suffix = '_' + row['task'] + '_' + row['device'] + '_reading'
                outputs = []
                for level in (row['coarse'], row['fine']):
                    reading = records['trim_' + level + suffix]
                    votes = np.where(choices, np.abs(reading[:, 0]) < .0312, reading[:, 0] >= 0)
                    outputs.append(votes)
                    np.testing.assert_array_equal(reading[1:, 1], records['inputs'][1:, 2] * np.where(votes[:-1], -1, 1))
                assert int(row['wrong']) == np.count_nonzero(outputs[0] != outputs[1])


def test_prices_count_support_and_amortization():
    with (RESULTS / 'learning_cost_20261217/prices.csv').open() as source:
        for row in csv.DictReader(source):
            fields = 'source driver conversion transduction receiver clock standby switching activation latch calibration investment'
            total = sum(float(row[name]) for name in fields.split())
            assert np.isclose(total / float(row['accuracy']), float(row['per_correct']), rtol=1e-12)
            if row['regime'] != 'limit':
                assert float(row['remaining_per_receiver']) < 0