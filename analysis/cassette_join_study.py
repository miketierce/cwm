"""R106-R107. Guard two bad command joins, tracking the actual bit and all older motion."""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_gap_programs import JITTER, summarize
from analysis.cassette_modal_control import banks, modal_sources
from analysis.cassette_return_programs_stress import at_turn, changed, trace
from analysis.cassette_return_stress import BASE, ROOT, STRESSES, WINDOW_NAMES, parameters, save, setup
from analysis.cassette_time_table import Addressed, PAIRS, disturbances, programs, reference
from simulations.cassette_join import HOLD, POLICIES, QUIET, START, allowed, join_bounds, schedule, trigger
from simulations.cassette_return_stress import PORTS, shape, shifted


PROTOCOL = ROOT / 'docs/CASSETTE_JOIN_PROTOCOL.md'
SEEDS = (20270114, 20270115, 20270116)
MODES = ('frozen', 'slow_shape')


def follow(models, codes, initial, draws, extra, policy):
    """One wave trajectory; two choices of initial bit. Presets come after any protective slot."""
    field = Addressed(models)
    flags = np.zeros((2, len(models)), bool)
    for tick, code, role in schedule(codes, policy):
        if code == QUIET:
            field.motion *= field.ratio
            yield tick, code, role, flags, None, flags
            continue
        if role == 'use' and tick % codes.shape[1] == 0:
            preset = initial[tick // codes.shape[1]]
            flags = np.broadcast_to(np.array([preset, 1 - preset], bool)[:, None], flags.shape)
        drive, places, axes, noise = (values[tick] for values in (draws if role == 'use' else extra))
        field.excite(PAIRS[code], drive)
        values = field.read(flags, places, axes, noise)
        output = values > 0
        yield tick, code, role, flags, values, output
        flags = output


def replay(model, params, settings, length, policy):
    seconds, frequency, angle, guard = params
    original = list(trace(model, params, settings, length))
    codes = np.array([[step['code'] for step in original]])
    initial = np.array([original[0]['preset']])
    expected = reference(codes, initial).ravel()
    read = int(settings['read'])
    changes = np.zeros((2, 2), complex)
    changes[read] = [complex(float(settings[f'delta_{port}_re']), float(settings[f'delta_{port}_im']))
                     for port in PORTS]
    perturbed = shifted(model, seconds, frequency, float(settings['drift_hz']), shape(model, changes))
    circuit = at_turn(perturbed, int(settings['turn']))
    place = 1 + int(settings['shift'])
    axis = np.exp(1j * np.deg2rad(float(settings['axis_deg'])))
    gains, phases = (np.array([float(settings[f'{key}_{index}']) for index in range(4)]) for key in ('gain', 'phase'))
    previous, final = (gains * np.exp(1j * phases)).reshape(2, 2)
    drive = np.array([previous] * (length - 1) + [final])
    noise = np.zeros((length, 2))
    noise[-1] = -(2 * int(expected[-1]) - 1) * guard
    places, axes = np.full_like(noise, place, dtype=int), np.full(noise.shape, axis)

    state = int(expected[-1 if policy == 'after' else -2])
    sign = 2 * state - 1
    terms = sign * axis * circuit.current[state, place, 0, PORTS, PAIRS[HOLD]]
    turn = np.exp(1j * np.clip(-np.angle(-terms), -angle, angle))
    adverse = turn * np.where((terms * turn).real < 0, 1.1, .9)
    extra = np.broadcast_to(adverse, drive.shape), places, axes, np.full_like(noise, -sign * guard)
    stream = follow([circuit], codes, initial, (drive, places, axes, noise), extra, policy)
    for slot, (tick, code, role, incoming, values, result) in enumerate(stream):
        goal = int(expected[tick - int(role in ('hold', 'silent'))])
        observed = int(result[0, 0])
        value = None if values is None else values[0, 0]
        if policy == 'plain':
            np.testing.assert_allclose(value, original[tick]['value_mv'], rtol=0, atol=1e-8)
        launch = drive[tick] if role == 'use' else np.zeros(2) if role == 'silent' else adverse
        yield dict(policy=policy, length=length, preset=initial[0], slot=slot, tick=tick, code=code, role=role,
                   incoming=int(incoming[0, 0]), selected='' if values is None else WINDOW_NAMES[int(incoming[0, 0])],
                   expected=goal, observed=observed, value_mv=value, wrong=goal != observed,
                   noise_mv=noise[tick, 0] if role == 'use' else None if value is None else -sign * guard,
                   **{f'gain_{port}': abs(launch[port]) for port in PORTS},
                   **{f'phase_{port}': np.angle(launch[port]) for port in PORTS})


def replays(base, bank, samples, rate, groups):
    for row in rows(base / 'stress/cases.csv', linked=True, stress='joint', passed=False):
        index = int(row['index'])
        params = parameters(bank, rate, samples[index].lane.cutoff)
        model = groups[row['archive']][index]
        identity = {key: row[key] for key in ('archive', 'index', 'edge', 'capture', 'tail', 'turn', 'drift_hz')}
        for length in (2, 4, 8):
            for policy in POLICIES:
                for step in replay(model, params, row, length, policy):
                    yield dict(**identity, **step)


def certificates(models, params, level):
    hz, fraction = STRESSES['joint']
    cases, totals = [], []
    for archive, group in models.items():
        bounds = np.stack([join_bounds(model, *params, hz, fraction * level) for model in group])
        shape = bounds.shape[1:]
        masks = {policy: np.array([allowed(policy, *index) for index in np.ndindex(shape)]).reshape(shape)
                 for policy in POLICIES}
        for index in np.ndindex(bounds.shape):
            variant, read, previous, code = index
            cases.append(dict(archive=archive, index=variant, read=read, previous=previous, code=code,
                              minimum_mv=bounds[index], **{key: mask[index[1:]] for key, mask in masks.items()}))
        for policy, mask in masks.items():
            margins = np.where(mask, bounds, np.inf)
            variant, read, previous, code = np.unravel_index(margins.argmin(), margins.shape)
            totals.append(dict(archive=archive, policy=policy, models=len(group), joins=mask.sum(),
                               passed=(margins.min(axis=(1, 2, 3)) > 0).sum(), index=variant, read=read,
                               previous=previous, code=code, minimum_mv=margins.min(),
                               newer_mv=margins[:, 0].min(), older_mv=margins[:, 1].min()))
    return cases, totals


def costs(bank, seed):
    codes, _ = programs(seed)
    for policy in POLICIES:
        slots = list(schedule(codes, policy))
        driven = sum(code != QUIET for _, code, _ in slots)
        yield dict(seed=seed, policy=policy, useful=codes.size, slots=len(slots), added=len(slots) - codes.size,
                   before_preset=sum(role in ('silent', 'hold') and tick % codes.shape[1] == 0
                                     for tick, _, role in slots), launches=2 * driven, reads=driven,
                   milliseconds=len(slots) * 480e3 / bank.frequency,
                   useful_per_second=codes.size * bank.frequency / (480 * len(slots)))


def trial(bank, rate, level, models, archive, seed, jitter, bounded):
    codes, initial = programs(seed)
    draws = disturbances(bank, seed, codes.size, jitter, bounded)
    extra = disturbances(bank, seed + 10000, codes.size, jitter, bounded)
    truth = np.stack([reference(codes, preset) for preset in (initial, 1 - initial)]).reshape(2, -1, 1)
    risky = trigger(np.r_[START, codes.ravel()[:-1]], codes.ravel())
    rng = np.random.default_rng([seed, 104])
    errors = STRESSES['joint'][1] * level * np.exp(2j * np.pi * rng.random((2, 2)))
    params = parameters(bank, rate, level)
    for mode in MODES:
        clocks = [changed(model, params, mode, errors) for model in models]
        for policy in POLICIES:
            output = np.empty((2, codes.size, len(models)), bool)
            returned = np.empty((2, len(codes), len(models)), bool)
            added = np.zeros(2, int)
            extra_errors = np.zeros(2, int)
            local = np.zeros(2, int)
            for tick, code, role, incoming, values, result in follow(clocks, codes, initial, draws, extra, policy):
                if role == 'use':
                    output[:, tick] = result
                    local += (result != PAIRS[code, (~incoming).astype(int)]).sum(axis=1)
                elif values is not None:
                    extra_errors += (result != truth[:, tick - int(role == 'hold')]).sum(axis=1)
                    added += len(models)
                if role in ('use', 'after') and (tick + 1) % codes.shape[1] == 0:
                    returned[:, tick // codes.shape[1]] = result
            wrong = output != truth
            if policy == 'plain':
                baseline = wrong
            for arm, failures in enumerate(wrong):
                last = failures[codes.shape[1] - 1::codes.shape[1]]
                yield dict(archive=archive, seed=seed, arm=('scheduled', 'twin')[arm], policy=policy, mode=mode,
                           regime='clipped' if bounded else 'rms', rms_us=None if bounded else jitter,
                           stages=failures.size, errors=failures.sum(), local=local[arm], at_join=failures[risky].sum(),
                           extra_reads=added[arm], extra_errors=extra_errors[arm], programs=last.size, finals=last.sum(),
                           returned_errors=(returned[arm] != truth[arm, codes.shape[1] - 1::codes.shape[1]]).sum(),
                           newly_wrong=(failures & ~baseline[arm]).sum(), corrected=(~failures & baseline[arm]).sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    bank, samples, methods, hashes, rate, groups = setup()
    level = samples[0].lane.cutoff
    controls, _, _ = banks(bank, samples, methods, rate, groups)
    models = {name: [model for sample, model in zip(samples, group) if sample.edge != 'filter']
              for name, group in groups.items()}
    models['capped'] = [controls['capped']]
    cases, margins = certificates(models, parameters(bank, rate, level), level)
    histories = list(replays(base, bank, samples, rate, groups))
    programs_run = [row for archive, group in models.items() for seed in SEEDS
                    for jitter, bounded in ((.25, True), (JITTER[0], False), (JITTER[1], False))
                    for row in trial(bank, rate, level, group, archive, seed, jitter, bounded)]
    totals = list(summarize(programs_run, ('archive', 'arm', 'policy', 'mode', 'regime', 'rms_us')))
    files = {'bounds.csv': cases, 'margins.csv': margins, 'histories.csv': histories,
             'costs.csv': [row for seed in SEEDS for row in costs(bank, seed)],
             'programs.csv': programs_run, 'summary.csv': totals}
    save(base / 'joins', files, hashes, modal_sources() + [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_join.py'],
         seeds=SEEDS, modes=MODES, jitter_us=JITTER, earlier='stress/cases.csv', extra_seed_offset=20000)
    for row in margins:
        print(row['archive'], row['policy'], row['passed'], 'minimum', round(row['minimum_mv'], 5))
    for row in totals:
        if row['arm'] == 'scheduled' and row['mode'] == 'slow_shape' and row['regime'] == 'rms':
            print(row['archive'], row['rms_us'], row['policy'], 'wrong/at join/extra/final/new/fixed',
                  *[row[key] for key in ('errors', 'at_join', 'extra_errors', 'finals', 'newly_wrong', 'corrected')])


if __name__ == '__main__':
    main()