"""R104. Run fixed-clock programs with shared drift, then replay legal adverse endings."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_gap_programs import JITTER, summarize
from analysis.cassette_return_stress import (
    BASE, PRIOR, SEEDS, STRESSES, WINDOW_NAMES, parameters, save, setup, sources,
)
from analysis.cassette_time_table import Addressed, PAIRS, disturbances, execute, programs, reference
from simulations.cassette_return_stress import Packet, shape, shifted


MODES = ('frozen', 'slow', 'fast', 'shape', 'slow_shape', 'fast_shape')


def at_turn(model, turn):
    return Packet(model.current[:, :, turn:turn + 1], model.previous[:, :, turn:turn + 1], model.ratio)


def trace(model, params, settings, length):
    seconds, frequency, angle, guard = params
    read, code, previous, turn = [int(settings[key]) for key in ('read', 'code', 'previous', 'turn')]
    if previous == 4 or read not in PAIRS[previous]:
        raise ValueError('a preceding instruction must select this read')
    change = np.zeros((2, 2), complex)
    for port in range(2):
        change[read, port] = complex(float(settings[f'delta_{port}_re']), float(settings[f'delta_{port}_im']))
    hz = float(settings['drift_hz'])
    if np.max(abs(change)) > float(settings['shape_mv']) + 1e-9 or abs(hz) > float(settings['limit_hz']):
        raise ValueError('shape or drift outside declared challenge')
    gains, phases = (np.array([float(settings[f'{name}_{index}']) for index in range(4)]) for name in ('gain', 'phase'))
    if np.max(abs(gains - 1)) > .1 + 1e-10 or np.max(abs(phases)) > angle + 1e-10:
        raise ValueError('invalid launch error')
    previous_drive, final_drive = (gains * np.exp(1j * phases)).reshape(2, 2)
    perturbed = shifted(model, seconds, frequency, hz, shape(model, change))
    receiver = Addressed([at_turn(perturbed, turn)])
    axis = np.exp(1j * np.deg2rad(float(settings['axis_deg'])))
    place = 1 + int(settings['shift'])
    codes = np.array([previous] * (length - 1) + [code])
    preset = next(bit for bit in (0, 1) if reference(codes[None], np.array([bit]))[0, -2] == read)
    target = reference(codes[None], np.array([preset]))[0]
    flag = np.array([preset], bool)
    for index, command in enumerate(codes):
        final = index == length - 1
        drive = final_drive if final else previous_drive
        receiver.excite(PAIRS[command], drive[:, None])
        noise = -(2 * int(target[index]) - 1) * guard if final else 0.
        value = receiver.read(flag, np.full(2, place), np.full(2, axis), np.full(2, noise))[0]
        if final and length == 2:
            np.testing.assert_allclose(value, float(settings['value_mv']), atol=1e-8, rtol=0)
        result = bool(value > 0)
        yield dict(length=length, preset=preset, step=index, code=command, selected=WINDOW_NAMES[int(flag[0])],
                   value_mv=value, expected=int(target[index]), observed=int(result), wrong=result != bool(target[index]))
        flag[0] = result


def replays(base, bank, samples, rate, groups):
    cases = rows(base / 'stress/cases.csv', linked=True, stress='joint', passed=False)
    for row in cases:
        index = int(row['index'])
        params = parameters(bank, rate, samples[index].lane.cutoff)
        model = groups[row['archive']][index]
        identity = {key: row[key] for key in ('archive', 'index', 'edge', 'capture', 'tail', 'turn', 'drift_hz')}
        for length in (2, 4, 8):
            for stage in trace(model, params, row, length):
                yield dict(**identity, **stage)


def changed(model, params, mode, perturbation):
    if mode == 'frozen':
        return model
    hz = STRESSES['joint'][0]
    drift = -hz if mode.startswith('slow') else hz if mode.startswith('fast') else 0.
    delta = shape(model, perturbation) if mode.endswith('shape') else 0.
    return shifted(model, params[0], params[1], drift, delta)


def trial(bank, models, rate, level, seed, jitter, bounded, archive, modes=MODES):
    codes, initial = programs(seed)
    draws = disturbances(bank, seed, codes.size, jitter, bounded)
    truth = np.stack([reference(codes, preset) for preset in (initial, 1 - initial)])
    rng = np.random.default_rng([seed, 104])
    errors = STRESSES['joint'][1] * level * np.exp(2j * np.pi * rng.random((2, 2)))
    params = parameters(bank, rate, level)
    baseline = None
    for mode in modes:
        clocks = [changed(model, params, mode, errors) for model in models]
        output = execute(clocks, codes, initial, draws, 'addressed')
        wrong = output != truth[..., None]
        if mode == 'frozen':
            baseline = wrong.copy()
        incoming = np.empty_like(output)
        incoming[:, :, 0] = np.stack((initial, 1 - initial))[:, :, None]
        incoming[:, :, 1:] = output[:, :, :-1]
        local = PAIRS[codes[None, :, :, None], (~incoming).astype(int)] != output
        for arm, failures in enumerate(wrong):
            inherited = failures & ~local[arm]
            yield dict(archive=archive, seed=seed, arm=('scheduled', 'twin')[arm], mode=mode,
                       regime='clipped' if bounded else 'rms', rms_us=None if bounded else jitter,
                       stages=failures.size, errors=failures.sum(), local=local[arm].sum(), inherited=inherited.sum(),
                       late_errors=(failures & incoming[arm]).sum(), programs=failures[:, -1].size,
                       finals=failures[:, -1].sum(), newly_wrong=(failures & ~baseline[arm]).sum(),
                       corrected=(~failures & baseline[arm]).sum(),
                       **{name: failures[codes == code].sum() for code, name in enumerate(('clear', 'toggle', 'hold', 'set'))})


def streams(bank, rate, level, models, seeds=SEEDS, modes=MODES):
    for name, group in models.items():
        for seed in seeds:
            for jitter, bounded in ((.25, True), (JITTER[0], False), (JITTER[1], False)):
                yield from trial(bank, group, rate, level, seed, jitter, bounded, name, modes)


def summary(cases):
    return list(summarize(cases, ('archive', 'arm', 'mode', 'regime', 'rms_us')))


def program_sources():
    return sources() + [Path(__file__), PRIOR / 'table/summary.csv']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    bank, samples, _, hashes, rate, groups = setup()
    histories = list(replays(base, bank, samples, rate, groups))
    plates = {key: [model for sample, model in zip(samples, group) if sample.edge != 'filter']
              for key, group in groups.items()}
    records = list(streams(bank, rate, samples[0].lane.cutoff, plates))
    totals = summary(records)
    save(base / 'programs', {'histories.csv': histories, 'cases.csv': records, 'summary.csv': totals},
         hashes, program_sources(), seeds=SEEDS, jitter_us=JITTER, modes=MODES, earlier='stress/cases.csv')
    for row in histories:
        if row['step'] == row['length'] - 1:
            print(row['archive'], row['edge'], row['capture'], row['length'], row['value_mv'], row['wrong'])
    for row in totals:
        if row['arm'] == 'scheduled' and row['regime'] == 'rms':
            print(row['archive'], row['rms_us'], row['mode'], 'errors/inherited/final/new/fixed',
                  *[row[key] for key in ('errors', 'inherited', 'finals', 'newly_wrong', 'corrected')])


if __name__ == '__main__':
    main()