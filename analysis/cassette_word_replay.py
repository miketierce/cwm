"""Selected-window falsification: sensitivity to a noisy response estimate and drift."""

from __future__ import annotations

import argparse
import hashlib
from itertools import product
import json
from pathlib import Path

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_history_tail import TAIL_SCALES, estimate, extended
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_challenge import signal
from analysis.cassette_word_study import OUTPUT
from simulations.cassette_history import REPEATS, SEED, WARMUP
from simulations.cassette_preflight import ROOT, native, select
from simulations.cassette_relational import phasor_noise
from simulations.cassette_word import GROUPS, WORD, detector, errors, sequence


def frame_stream(frequency, rms, seed, random_frames=0):
    """Insert a known word per 68 unknown frames, retaining its wake in the acoustic path."""
    if random_frames:
        if random_frames % 68:
            raise ValueError('expected complete 68-frame blocks')
        truth = np.random.default_rng(seed).choice([-1., 1.], size=(WARMUP + random_frames, len(WORD)))
        labels = abs(truth[WARMUP:] @ WORD) == len(WORD)
    else:
        truth, labels = sequence(seed)
    count = len(labels)
    spacing = 68
    pilots = WARMUP + np.arange(count // spacing) * (spacing + 1)
    indices = np.delete(np.arange(WARMUP, WARMUP + count + len(pilots)), np.arange(len(pilots)) * (spacing + 1))
    symbols = np.empty((WARMUP + count + len(pilots), len(WORD)))
    symbols[:WARMUP] = truth[:WARMUP]
    symbols[indices] = truth[WARMUP:]
    symbols[pilots] = WORD
    random = np.random.default_rng(seed + 5000)
    gains = random.uniform(.9, 1.1, symbols.shape)
    phase = random.normal(size=symbols.shape) * np.pi * frequency * 1e-6
    inputs = symbols * gains * np.exp(1j * phase)
    noise = phasor_noise(random, count + len(pilots), rms)
    reference = 1 + random.normal(scale=.01, size=len(pilots))
    return inputs, noise, labels, truth[WARMUP:], pilots - WARMUP, indices - WARMUP, reference


def judge(accepted, labels, truth):
    score = errors(accepted, labels, truth)
    return dict(**score, passed=score['sensitivity'] >= .95 and score['worst_slot'] <= .05
                and all(score[key] <= .01 for key in GROUPS[1:]))


def uniform_traffic(template, command, blocks=512):
    """Follow-up only: random data with one pilot per block, no added electronic gain cue."""
    guard = 2500
    poles, _ = estimate(template)
    nominal = extended(template, 250, 7, poles, guard, 1.)[1]['train'][0, :, 0] * command
    amplitude = abs(nominal @ WORD)
    _, threshold, _ = detector(nominal)
    seed = SEED + 900000
    stream = frame_stream(template['frequency'], template['test_noise'], seed, 68 * blocks)
    inputs, noise, target, truth, pilots, indices, _ = stream
    reference = signal(np.array([WORD * amplitude / 8]), inputs, len(noise))
    for index, response in enumerate(template['test_captures']):
        for condition, scale in product(('captured', 'drift'), TAIL_SCALES):
            template_arm = perturbed(template, response, condition, poles)
            paths = extended(template_arm, 250, 7, poles, guard, scale)[1]
            taps = paths['test'][:, :, 0] * command
            field = signal(taps, inputs, len(noise))
            for name, waveform in [('glass_model', field), ('accumulator', reference)]:
                level = abs(waveform + noise) ** 2
                pilot = np.repeat(level[pilots] / amplitude ** 2, 68)
                accepted = level[indices] >= threshold * pilot
                hits = int(np.sum(target & accepted))
                false = int(np.sum(~target & accepted))
                distance = (8 - abs(truth @ WORD)) // 2
                yield dict(arm=name, seed=seed, capture=index, tail_scale=scale, condition=condition,
                           trials=len(target), pilots=blocks, targets=int(target.sum()), hits=hits, false=false,
                           one_flip_false=int(np.sum(accepted & (distance == 1))),
                           sensitivity=hits / target.sum(), precision=hits / max(hits + false, 1),
                           false_per_hour=3600 * false / (.005 * (len(target) + blocks)))


def perturbed(template, response, condition, poles):
    if condition == 'captured':
        return dict(template, test=response)
    tau = -1 / poles[0].real
    offset_hz = template['frequency'] * 141e-6
    exponent = (1 - 1 / 1.081) / tau + 2j * np.pi * offset_hz * 1e-6
    shifted = response * .926 * np.exp(template['times'][:, None] * exponent)
    return dict(template, test=shifted)


def replay_cases(template, command, guard):
    """Original epoch stays frozen. Each later trace defines a separate virtual plant."""
    poles, _ = estimate(template)
    nominal = extended(template, 250, 7, poles, guard, 1.)[1]['train'][0, :, 0] * command
    amplitude = abs(nominal @ WORD)
    _, threshold, _ = detector(nominal)
    streams = [frame_stream(template['frequency'], template['test_noise'], SEED + 600000 + repeat)
               for repeat in range(REPEATS)]
    for index, response in enumerate(template['test_captures']):
        for condition, scale in product(('captured', 'drift'), TAIL_SCALES):
            template_arm = perturbed(template, response, condition, poles)
            duration, paths = extended(template_arm, 250, 7, poles, guard, scale)
            taps = paths['test'][:, :, 0] * command
            for repeat, stream in enumerate(streams):
                inputs, noise, labels, signs, pilots, unknown, monitor = stream
                field = signal(taps, inputs, len(noise))
                dot = (inputs[WARMUP:] @ WORD) * (amplitude / len(WORD))
                for gain in (.92, 1., 1.08):
                    params = dict(capture=index, condition=condition, tail_scale=scale, seed=SEED + 600000 + repeat,
                                  gain=gain, guard_us=guard, frame_us=duration, pilot_count=len(pilots))
                    intensity = abs(gain * field + noise) ** 2
                    levels = {'clock': threshold,
                              'rx_pilot': threshold * np.repeat((gain * monitor) ** 2, 68),
                              'word_pilot': threshold * np.repeat(intensity[pilots] / amplitude ** 2, 68)}
                    for name, level in levels.items():
                        yield dict(**params, arm=name, **judge(intensity[unknown] >= level, labels, signs))
                    electronic = abs(gain * dot + noise) ** 2
                    yield dict(**params, arm='accumulator',
                               **judge(electronic[unknown] >= levels['rx_pilot'], labels, signs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT.parent / 'word_replay_20261213')
    parser.add_argument('--traffic-only', action='store_true')
    args = parser.parse_args()
    output = args.output
    templates, hashes = grounded_templates(ROOT)
    config = design(templates)[0]
    template = templates[config['window']]
    if args.traffic_only:
        if (output / 'traffic.csv').exists():
            raise FileExistsError(output / 'traffic.csv')
        traffic = list(uniform_traffic(template, config['command']))
        write_table(output / 'traffic.csv', traffic)
        for arm in ('glass_model', 'accumulator'):
            cases = select(traffic, arm=arm)
            print(arm, cases[0]['targets'], '/', cases[0]['trials'], 'paired cases:', len(cases))
            for field in ('sensitivity', 'precision', 'false', 'false_per_hour'):
                values = [row[field] for row in cases]
                print(field, min(values), np.median(values), max(values))
        return
    records = [case for guard in (0, 2500, 5000) for case in replay_cases(template, config['command'], guard)]
    summary = []
    for condition, guard, name in product(('captured', 'drift'), (0, 2500, 5000),
                                         ('clock', 'rx_pilot', 'word_pilot', 'accumulator')):
        cases = select(records, condition=condition, guard_us=guard, arm=name)
        count = sum(int(row['passed']) for row in cases)
        robust = sum(all(row['passed'] for row in select(cases, capture=index))
                     for index in range(template['test_n']))
        summary.append(dict(condition=condition, guard_us=guard, arm=name, cases=len(cases), passes=count,
                            all_pass_captures=robust, lowest_sensitivity=min(row['sensitivity'] for row in cases),
                            max_flip=max(row['flip'] for row in cases), min_precision=min(row['precision'] for row in cases)))
        print(condition, guard, name, count, '/', len(cases), 'all corners', robust, '/', template['test_n'])
    for path in (Path(__file__), Path(__file__).with_name('cassette_word_carriers.py'),
                 Path(__file__).with_name('cassette_history_tail.py'), ROOT / 'simulations/cassette_word.py'):
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    output.mkdir(parents=True, exist_ok=False)
    write_table(output / 'summary.csv', summary)
    write_table(output / 'scores.csv', records)
    metadata = dict(selection=config['window'], hashes=hashes, traces=template['test_n'],
                    frequency_hz=template['frequency'], noise_rms_mv=template['test_noise'])
    (output / 'manifest.json').write_text(json.dumps(metadata, default=native, allow_nan=False, indent=2) + '\n')


if __name__ == '__main__':
    main()