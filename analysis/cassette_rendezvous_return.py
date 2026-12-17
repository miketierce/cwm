"""R344. Single-source observation on a passive half-line."""

from collections import defaultdict

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import BITS, adc
from analysis.cassette_rendezvous import Reader, mix, solve
from analysis.cassette_rendezvous_challenge import physical
from analysis.cassette_rendezvous_end import geometry
from analysis.cassette_rendezvous_error import without
from analysis.cassette_rendezvous_phase import grid
from analysis.cassette_rendezvous_pilot import calibrated
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_rendezvous_validation import measurements, perturb, settings
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_rendezvous import KEPT
from simulations.cassette_rendezvous_causal import STEPS, trace, traces
from simulations.cassette_rendezvous_filament import Pinned
from simulations.cassette_rendezvous_shape import LOWPASS, SAMPLES


SEEDS = (20261260, 20261261, 20261262)
END_SEED = 20261263
COUNT = 96
MULTIPLIERS = (1, 8)


def full_reader():
    line, distances = geometry(0., 0., 2)
    channels = trace(line, 'ordinary', distances).sample()
    matrix = channels[0] / (2 * SPAN)
    return Reader('difference', SPAN, np.arange(KEPT), solve(matrix).inverse)


def hardware(errors, multiplier, compliance, drag):
    _, distances = geometry(0., 0., 2)
    device, _, ratio = physical(errors)
    line = device.line._replace(mass_us=(device.pickup_us, device.line.mass_us[0]),
                                drag=(device.pickup_drag, device.line.drag[0]))
    pickup, source = errors.position_um * 1e-6
    actual = distances + np.array([source - pickup, source + pickup])
    return Pinned(line, multiplier * compliance / ratio, drag * ratio), actual, ratio


def reflected(programs, full, errors, multiplier, compliance, drag, steps=STEPS):
    line, distances, ratio = hardware(errors, multiplier, compliance, drag)
    ordinary, shaped = traces(line, ['ordinary', programs['shared'].pulses()[0]], distances,
                              LOWPASS * (1 + errors.cutoff), steps=steps)
    wake = WAKE + errors.wake_us * 1e-6
    starts = INDICES * SLOT + errors.input_us * 1e-6
    gain = ratio * (1 + errors.gains[0]) * (1 + errors.gain)
    standard = SAMPLES + errors.jitter_us * 1e-6
    for name, program, wave in (('pin_plain', programs['ordinary'], ordinary),
                                ('pin_shape', programs['shared'], shaped), ('pin_reference', None, ordinary)):
        phase = grid(program.phase) + errors.jitter_us[:4] * 1e-6 if program is not None else standard
        times = np.r_[phase, standard] if program is not None else standard
        channels = wave.sample(times, wake, starts) * gain
        reader = program.reader() if program is not None else full
        guard = np.linalg.norm(mix(channels, reader.mode), ord=np.inf) / reader.span + NOISE
        yield name, reader, reader.measure(channels), phase, guard


def series(count=COUNT):
    generator = np.random.default_rng(END_SEED)
    for index, initial, changes, history, noise in settings(count, SEEDS):
        yield index, initial, changes, history, noise, generator.uniform(0., .25), generator.uniform(0., .1)


def mixed(programs, pin_programs, baseline, full, errors, compliance, drag):
    for multiplier in MULTIPLIERS:
        for result in reflected(pin_programs, full, errors, multiplier, compliance, drag):
            yield multiplier, result
    for result in measurements(programs, baseline, errors):
        if result[0] in ('two36', 'balance', 'electrical', 'ring'):
            yield 0, result


def validate(programs, pin_programs, baseline, count=COUNT):
    raw, records = defaultdict(list), []
    full = full_reader()
    for index, initial, changes, history, noise, compliance, drag in series(count):
        for name, value in initial._asdict().items():
            raw['base_' + name].append(value)
        for name, value in changes.items():
            raw['change_' + name].append(value)
        for name, value in dict(compliance=compliance, drag=drag, history=history, noise=noise).items():
            raw[name].append(value)
        installed = without(initial, ('input_us', 'jitter_us'))
        current = perturb(initial, changes, 1)
        arguments = (programs, pin_programs, baseline, full)
        calibration = {(level, result[0]): result[2] for level, result in
                       mixed(*arguments, installed, compliance, drag)}
        for level, (name, reader, matrix, times, peak) in mixed(*arguments, current, compliance, drag):
            key = f'{name}_{level}'
            reference = calibration[level, name]
            values = noise[reader.indices]
            raw[key + '_install'].append(reference)
            raw[key + '_matrix'].append(matrix)
            raw[key + '_capture'].append(adc(matrix @ history + values))
            end = 0. if name == 'ring' else WAKE * 1e6 + current.wake_us + 1e6 * times.max()
            for count_pilots in (0, 1):
                row, samples, answer = calibrated(reader.inverse, reference, matrix, count_pilots, history, values)
                if count_pilots:
                    raw[key + '_pilot'].append(samples)
                raw[f'{key}_answer{count_pilots}'].append(answer)
                if peak >= 1. - 2. ** -BITS or end > 1000.:
                    row.update(overload=int(peak >= 1. - 2. ** -BITS), served=0)
                records.append(dict(fixture=index, level=level, plan=name, reads=len(matrix), calibration=samples.size,
                                    latest_us=end, peak=peak, compliance_us=level * compliance, drag=drag, **row))
        if (index + 1) % 24 == 0:
            print('fresh reflected guides', index + 1, flush=True)
    return records, {key: np.stack(values) for key, values in raw.items()}


def refine(pin_programs, entries):
    full = full_reader()
    for level in MULTIPLIERS:
        group = [row for row in entries if row['level'] == level and row['plan'] == 'pin_shape' and row['pilots'] == 1]
        chosen = {min(group, key=lambda row: abs(row['upper'] - TOLERANCE))['fixture'],
                  max(group, key=lambda row: row['upper'])['fixture']}
        for index, initial, changes, history, noise, compliance, drag in series(max(chosen) + 1):
            if index not in chosen:
                continue
            matrices = []
            for errors in (without(initial, ('input_us', 'jitter_us')), perturb(initial, changes, 1)):
                variants = reflected(pin_programs, full, errors, level, compliance, drag, steps=2 * STEPS)
                _, reader, matrix, _, _ = next(item for item in variants if item[0] == 'pin_shape')
                matrices.append(matrix)
            result, _, _ = calibrated(reader.inverse, *matrices, 1, history, noise[:4])
            original, = [row for row in group if row['fixture'] == index]
            yield dict(level=level, fixture=index, original=original['upper'], refined=result['upper'],
                       change=abs(result['upper'] - original['upper']), same=int(result['served'] == original['served']))