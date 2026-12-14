"""Post-hoc falsifier: infer the current word from separately acquired ring-ups."""

from __future__ import annotations

import argparse
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_similarity_challenge import analog_flags, dual_pilots, ratio, route_pair
from analysis.cassette_similarity_study import OUTPUT
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_replay import perturbed
from analysis.cassette_word_challenge import signal
from simulations.cassette_history import WARMUP
from simulations.cassette_preflight import ROOT, native
from simulations.cassette_similarity import BLOCK, PERIOD_US, READ_US, SEED, WIDTH_US, WORD, distance, frames, score, taps
from simulations.coupled_cassette import NULL_DIRECTORY, TERM_DIRECTORY, _offline_module, run_entries


def rising_taps(template, config, entry, scorer):
    """A rectangular chip = a step on minus the same step one width later."""
    fs = entry['settings']['sample_rate_hz']
    frequency = template['frequency']
    with np.load(ROOT / entry['raw_file'], allow_pickle=False) as raw, \
            np.load(ROOT / entry['meta_file'], allow_pickle=False) as meta:
        keep = (meta['target'] == config['window']) & (meta['kind'] == 'up')
        keep &= (meta['status'] == 'ok') & (meta['ovf'] == 0) & (meta['clipA'] == 0) & (meta['clipB'] == 0)
        if not np.allclose(meta['f_act'][keep], frequency, atol=.001, rtol=0):
            raise ValueError('grounded and rise carriers differ')
        starts = meta['edge_s'][keep]
        conditions = meta['cond'][keep]

        def channel(key):
            counts = raw['ring_' + key][keep]
            return counts.astype(float) * (256 if counts.dtype == np.int8 else 1) * float(raw['mv_per_count_' + key])

        rx, tx = channel('A'), channel('B')
    times = np.arange(rx.shape[1]) / fs
    ages = READ_US + PERIOD_US * np.arange(len(WORD))
    ends = np.array([ages, ages + WIDTH_US]) * 1e-6
    if starts.max() + ends.max() + .5 * scorer.sr.ENV_WIN_S >= times[-1]:
        raise ValueError('ring-up window truncated')
    readings = []
    for start, observed, source in zip(starts, rx, tx):
        offset = int((start + .00035) * fs)
        pilot = scorer.rc.demod(source[offset:], frequency, fs) * np.exp(-2j * np.pi * frequency * offset / fs)
        voltage = scorer.sr.envelope(observed, frequency, fs) * np.exp(-1j * np.angle(pilot))
        early, late = np.interp(start + ends, times, voltage)
        readings.append((late - early) * config['command'])
    return np.array(readings), conditions


def agreement(rise, fall):
    """One gain is removed for shape diagnostics only, not to fit held-out thresholds."""
    gain = np.vdot(fall, rise) / np.vdot(fall, fall)
    return dict(raw_error=np.linalg.norm(rise - fall) / np.linalg.norm(rise),
                shape_error=np.linalg.norm(rise - gain * fall) / np.linalg.norm(rise),
                relative_gain=abs(gain), phase_deg=np.angle(gain, deg=True))


def check_arms(templates, configs):
    entries = sorted(run_entries(ROOT, TERM_DIRECTORY), key=lambda row: row['run_id'])
    scorer = _offline_module(ROOT / NULL_DIRECTORY / 'score_null.py', 'similarity_rise_reference')
    audit, held = [], {}
    for config in configs:
        name = config['window']
        template = templates[name]
        for entry, source in zip(entries, ('train', 'test')):
            rise, conditions = rising_taps(template, config, entry, scorer)
            expected = dict(template, test=template[source])
            fall = taps(expected, config['command'], config['poles'][0], 0, 1.)[0, 0]
            if source == 'test':
                held[name] = rise
            each = [agreement(row, fall)['shape_error'] for row in rise]
            audit.append(dict(window=name, run=source, captures=len(rise),
                              median_single_shape=np.median(each), max_single_shape=max(each),
                              up_groups_error=agreement(rise[conditions == 'open'].mean(axis=0),
                                                        rise[conditions == 'grounded'].mean(axis=0))['shape_error'],
                              **agreement(rise.mean(axis=0), fall)))
    return audit, held


def stress_stream(template, config, held):
    """Current taps come from rise captures. The old field is still an extrapolation."""
    seed = SEED + 2000
    streams = [dual_pilots(frames(template['frequency'], template['test_noise'], seed + repeat,
                                  blocks=256, uniform=True)) for repeat in range(3)]
    command = config['command']
    poles = config['poles']
    nominal = taps(dict(template, test=template['train']), command, poles[0], 0, 1.)[0]
    for index, condition, scale in product(range(len(held)), ('captured', 'drift'), (1., 1.5)):
        first = taps(perturbed(template, template['test'], condition, poles), command, poles[0], 0, scale)[0]
        second = taps(template, command, poles[0], 0, 2.5 - scale)[0]
        guarded = taps(perturbed(template, template['test'], condition, poles), command, poles[0], 2500, scale)[0]
        unshifted = taps(template, command, poles[0], 0, scale)[0]
        first[0] = held[index] * (first[0] / unshifted[0])
        guarded[0] = first[0]
        second[0] = held[(index + 1) % len(held)]
        second *= 1.05 * np.exp(1j * np.deg2rad(5))
        for repeat, stream in enumerate(streams):
            size = len(stream.other_noise)
            truth = distance(stream.signs)
            fields = {'coded': route_pair(first, second, stream, .05, True),
                      'routed': route_pair(first, second, stream, .05, False),
                      'guarded': signal(guarded, stream.inputs, size) + stream.noise[0],
                      'single': signal(first, stream.inputs, size) + stream.noise[0],
                      'accumulator': (stream.inputs[WARMUP:] @ WORD) * abs(nominal[0] @ WORD) / 8 + stream.noise[0]}
            for name, field in fields.items():
                level = ratio(field, stream)
                for offset in (-.02, 0., .02):
                    prediction = analog_flags(level, offset)
                    stats = score(truth, prediction)
                    yield dict(arm=name, offset=offset, capture=index, condition=condition, scale=scale,
                               seed=seed + repeat, **{key: stats[key] for key in (
                                   'exact_ok', 'near_ok', 'three_ok', 'near0', 'near1', 'near_precision',
                                   'near_worst_fp', 'near_hits', 'near_false', 'near_misses')})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'similarity_rise_20261213')
    output = parser.parse_args().output
    templates, hashes = grounded_templates(ROOT)
    configs = design(templates)
    audit, held = check_arms(templates, configs)
    selected = configs[0]['window']
    scores = list(stress_stream(templates[selected], configs[0], held[selected]))
    summary = []
    for name, offset in product(('coded', 'routed', 'guarded', 'single', 'accumulator'), (-.02, 0., .02)):
        cases = [row for row in scores if row['offset'] == offset and row['arm'] == name]
        summary.append(dict(arm=name, offset=offset, cases=len(cases),
                            exact=sum(row['exact_ok'] for row in cases), near=sum(row['near_ok'] for row in cases),
                            three=sum(row['three_ok'] for row in cases),
                            both=sum(row['exact_ok'] and row['near_ok'] for row in cases),
                            worst_recall=min(min(row['near0'], row['near1']) for row in cases),
                            worst_precision=min(row['near_precision'] for row in cases),
                            worst_fp=max(row['near_worst_fp'] for row in cases)))
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'agreement.csv', audit)
    write_table(output / 'cases.csv', scores)
    write_table(output / 'summary.csv', summary)
    for path in (Path(__file__), Path(__file__).with_name('cassette_similarity_challenge.py'),
                 ROOT / 'simulations/cassette_similarity.py'):
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    metadata = dict(hashes=hashes, window=selected, seed=SEED + 2000, blocks=256, block_size=BLOCK)
    (output / 'manifest.json').write_text(json.dumps(metadata, indent=2, default=native) + '\n')
    for row in summary:
        print(*[row[key] for key in ('arm', 'offset', 'cases', 'exact', 'near', 'three', 'both')],
              *[f'{row[key]:.4f}' for key in ('worst_recall', 'worst_precision', 'worst_fp')])


if __name__ == '__main__':
    main()