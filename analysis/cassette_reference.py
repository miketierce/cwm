"""Retrospective paired-channel control for the wire-plus-glass study (R0)."""

from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from simulations.coupled_cassette import TERM_DIRECTORY, complex_envelope, run_entries


def capture_features(receiver, wire, hz, fs, stop):
    """Use the common acquisition clock. The source feature ends before turnoff."""
    time = np.arange(len(wire)) / fs - stop
    before = time < 0
    pre = complex_envelope(wire[before], hz, fs)
    reference = pre[(time[before] >= -.00045) & (time[before] <= -.00025)].mean()
    if not np.isfinite(reference) or abs(reference) < 1e-12:
        raise ValueError('missing pre-stop reference')
    early = (time >= .00055) & (time <= .00080)
    late = (time >= .00115) & (time <= .00140)
    envelope = complex_envelope(receiver, hz, fs)
    response = np.array([envelope[early].mean(), envelope[late].mean()])
    terminal = complex_envelope(wire, hz, fs)
    return {'wire': [reference], 'receiver': response, 'magnitude': abs(response),
            'paired': response / reference, 'self_reference': [response[1] / response[0]],
            'post_terminal': [np.mean(abs(terminal[early]))]}


def capture_pairs(root: Path, entry):
    fs = entry['settings']['sample_rate_hz']
    grouped = defaultdict(dict)
    excluded = Counter()
    with np.load(root / entry['raw_file'], allow_pickle=False) as raw, \
            np.load(root / entry['meta_file'], allow_pickle=False) as archive:
        meta = {name: archive[name] for name in ('kind', 'target', 'cycle', 'cond', 'f_act', 'edge_s',
                                                'status', 'ovf', 'clipA', 'clipB')}
        channels = []
        for channel in ('A', 'B'):
            counts = raw['ring_' + channel]
            scale = float(raw['mv_per_count_' + channel]) * (256 if counts.dtype == np.int8 else 1)
            channels.append(counts.astype(float) * scale)
    for index in np.flatnonzero(meta['kind'] == 'down'):
        if str(meta['target'][index]).startswith('qual:'):
            excluded['timing_qualification'] += 1
            continue
        if meta['ovf'][index] or meta['clipA'][index] or meta['clipB'][index]:
            excluded['clip_or_overflow'] += 1
            continue
        if meta['status'][index] != 'ok':
            excluded[str(meta['status'][index])] += 1
            continue
        stop = meta['edge_s'][index]
        if not .0005 <= stop <= .002 or len(channels[0][index]) / fs - stop < .0016:
            raise ValueError('invalid stored trigger or short capture')
        key = str(meta['target'][index]), int(meta['cycle'][index])
        condition = str(meta['cond'][index])
        if condition in grouped[key]:
            raise ValueError('duplicate termination in cycle')
        grouped[key][condition] = capture_features(channels[0][index], channels[1][index],
                                                   meta['f_act'][index], fs, stop)
    pairs = defaultdict(list)
    for (window, cycle), group in sorted(grouped.items()):
        if set(group) == {'grounded', 'open'}:
            pairs[window].append((cycle, group['grounded'], group['open']))
        else:
            excluded['unpaired'] += len(group)
    return pairs, dict(excluded)


def replay_reference(root: Path, historical_windows):
    entries = sorted(run_entries(root, TERM_DIRECTORY), key=lambda entry: entry['run_id'])
    if [entry['run_id'] for entry in entries] != ['F2_20261029_215522', 'F2_20261029_221306']:
        raise ValueError('expected the original two O5 runs')
    (train, first_drops), (test, second_drops) = [capture_pairs(root, entry) for entry in entries]
    if len(train) != 6 or train.keys() != test.keys():
        raise ValueError('missing frequency window')
    records = []
    for window in train:
        for method in train[window][0][1]:
            examples = np.array([[left[method], right[method]] for _, left, right in train[window]])
            centers = examples.mean(axis=0)
            if not np.isfinite(centers).all():
                raise ValueError('non-finite training feature')
            for cycle, left, right in test[window]:
                values = np.array([left[method], right[method]])
                distances = np.linalg.norm(values[:, None] - centers, axis=-1)
                if not np.isfinite(distances).all():
                    raise ValueError('non-finite held-out distance')
                predicted = distances.argmin(axis=1)
                records.append(dict(window=window, accepted_before=window in historical_windows,
                                    train_pairs=len(train[window]), test_pairs=len(test[window]),
                                    sufficient=min(len(train[window]), len(test[window])) >= 5,
                                    cycle=cycle, method=method, grounded_correct=int(predicted[0] == 0),
                                    open_correct=int(predicted[1] == 1)))
    summary = {'train_exclusions': first_drops, 'test_exclusions': second_drops,
               'pairs': {key: [len(train[key]), len(test[key])] for key in train}}
    for name, windows in [('all', train), ('historical_four', historical_windows)]:
        summary[name] = {}
        for method in sorted({row['method'] for row in records}):
            subset = [row for row in records if row['method'] == method and row['window'] in windows]
            correct = [sum(row[label + '_correct'] for row in subset) for label in ('grounded', 'open')]
            summary[name][method] = dict(pairs=len(subset), correct=correct, ba=sum(correct) / (2 * len(subset)))
    return summary, records