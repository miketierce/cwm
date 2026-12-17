"""R340. Installation and use with independent timing, load and gain changes."""

from collections import defaultdict

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, adc
from analysis.cassette_rendezvous import mix
from analysis.cassette_rendezvous_challenge import draw, motion, observations, physical
from analysis.cassette_rendezvous_error import without
from analysis.cassette_rendezvous_pilot import PILOTS, calibrated
from analysis.cassette_rendezvous_shape import SPAN
from simulations.cassette_flight import WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous import KEPT
from simulations.cassette_rendezvous_causal import STEPS, trace
from simulations.cassette_rendezvous_shape import SAMPLES


COUNT = 128
SEEDS = (20261257, 20261258, 20261259)
PROGRAMS = ('ordinary', 'balance', 'two24', 'two36')
LEVELS = (1, 3)


def drift(generator):
    return dict(speed_ppm=generator.uniform(-100., 100.), damping=generator.uniform(-.05, .05),
                drag=generator.uniform(-.02, .02), gains=generator.uniform(-.002, .002, 2),
                wake_us=generator.uniform(-.2, .2), skew_us=generator.uniform(-.1, .1),
                cutoff=generator.uniform(-.002, .002), gain=generator.uniform(-.002, .002))


def perturb(errors, changes, level):
    return errors._replace(**{name: getattr(errors, name) + value * level for name, value in changes.items()})


def settings(count=COUNT, seeds=SEEDS):
    assemblies, changes, events = (np.random.default_rng(seed) for seed in seeds)
    for index in range(count):
        initial = draw(assemblies)
        variations = drift(changes)
        history = events.uniform(-1., 1., len(INDICES))
        noise = events.uniform(-NOISE, NOISE, 2 * KEPT)
        yield index, initial, variations, history, noise


def measurements(programs, controls, errors, steps=STEPS):
    selected = {key: programs[key] for key in PROGRAMS}
    for name, reader, channels, times in observations(selected, controls, errors, steps):
        matrix = reader.measure(channels)
        guard = np.linalg.norm(mix(channels, reader.mode), ord=np.inf) / reader.span + NOISE
        if name == 'balance':
            balanced = programs['balance']
            weights = balanced.weights[:, 0, None, None]
            ports, distances, ratio = physical(errors)
            wave = trace(ports, 'ordinary', distances, LOWPASS * (1 + errors.cutoff), steps=steps)
            standard = SAMPLES + errors.jitter_us * 1e-6
            paired = motion(wave, np.r_[times, standard], errors, ratio) * weights
            bridge = balanced.reader()
            comparison = bridge.measure(paired)
            np.testing.assert_allclose(comparison, matrix, rtol=0., atol=1e-9)
            peak = np.linalg.norm(mix(paired, 'difference'), ord=np.inf) / SPAN + NOISE
            yield 'electrical', bridge, comparison, times, peak
        yield name, reader, matrix, times, guard


def validate(programs, baseline, count=COUNT):
    entries, raw = [], defaultdict(list)
    for index, initial, changes, history, noise in settings(count):
        for name, value in initial._asdict().items():
            raw['base_' + name].append(value)
        for name, value in changes.items():
            raw['change_' + name].append(value)
        raw['history'].append(history)
        raw['noise'].append(noise)
        installation = without(initial, ('input_us', 'jitter_us'))
        reference = {name: matrix for name, _, matrix, _, _ in measurements(programs, baseline, installation)}
        for name, matrix in reference.items():
            raw[name + '_install'].append(matrix)
        for level in LEVELS:
            current = perturb(initial, changes, level)
            for name, reader, matrix, times, peak in measurements(programs, baseline, current):
                key = f'{name}_{level}'
                values = noise[reader.indices]
                raw[key + '_matrix'].append(matrix)
                raw[key + '_capture'].append(adc(matrix @ history + values))
                end = 0. if name == 'ring' else WAKE * 1e6 + current.wake_us + 1e6 * times.max()
                for count_pilots in PILOTS:
                    row, samples, answer = calibrated(reader.inverse, reference[name], matrix, count_pilots,
                                                      history, values)
                    if level == 1 and count_pilots:
                        raw[f'{name}_pilot{count_pilots}'].append(samples)
                    raw[f'{key}_answer{count_pilots}'].append(answer)
                    if peak >= 1. - 2. ** -BITS or end > 1000.:
                        row.update(overload=int(peak >= 1. - 2. ** -BITS), served=0)
                    entries.append(dict(fixture=index, level=level, plan=name, reads=len(matrix),
                                        calibration=samples.size, latest_us=end, peak=peak, **row))
        if (index + 1) % 16 == 0:
            print('fresh rendezvous guides', index + 1, flush=True)
    return entries, {key: np.stack(values) for key, values in raw.items()}


def totals(records):
    groups = defaultdict(list)
    for row in records:
        groups[row.get('level', 0), row['plan'], row['pilots']].append(row)
    for (level, name, count), group in groups.items():
        if len({row['fixture'] for row in group}) != len(group):
            raise ValueError('duplicate calibration trial')
        worst = max(group, key=lambda item: item['upper'])
        yield dict(level=level, plan=name, pilots=count, fixtures=len(group), served=sum(row['served'] for row in group),
                   correct=sum(row['correct'] for row in group), failed=sum(row['failed'] for row in group),
                   overload=sum(row['overload'] for row in group), worst=worst['upper'], fixture=worst['fixture'],
                   worst_realized=max(row['realized'] for row in group),
                   closest=min(abs(row['upper'] - TOLERANCE) for row in group))


def refine(programs, records):
    for level in LEVELS:
        group = [row for row in records if row['level'] == level and row['plan'] == 'two36' and row['pilots'] == 1]
        chosen = {min(group, key=lambda row: abs(row['upper'] - TOLERANCE))['fixture'],
                  max(group, key=lambda row: row['upper'])['fixture']}
        for index, initial, changes, history, noise in settings(max(chosen) + 1):
            if index not in chosen:
                continue
            matrices = []
            for errors in (without(initial, ('input_us', 'jitter_us')), perturb(initial, changes, level)):
                item, = observations({'two36': programs['two36']}, {}, errors, steps=STEPS * 2)
                _, reader, channels, _ = item
                matrices.append(reader.measure(channels))
            result, _, _ = calibrated(reader.inverse, *matrices, 1, history, noise[:4])
            original, = [row for row in group if row['fixture'] == index]
            yield dict(level=level, fixture=index, original=original['upper'], refined=result['upper'],
                       change=abs(original['upper'] - result['upper']), same=int(result['served'] == original['served']))