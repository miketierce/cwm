"""R108. Change pulse order and read address together on the two vulnerable command joins."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_gap_programs import JITTER, summarize
from analysis.cassette_join_study import MODES, PROTOCOL as JOIN_PROTOCOL, SEEDS as MATCHED
from analysis.cassette_modal_control import banks, modal_sources
from analysis.cassette_return_programs_stress import at_turn, changed
from analysis.cassette_return_stress import BASE, ROOT, STRESSES, parameters, save, setup
from analysis.cassette_time_table import Addressed, PAIRS, disturbances, programs, reference
from simulations.cassette_join import START, trigger
from simulations.cassette_return_stress import PORTS, shape, shifted


PROTOCOL = ROOT / 'docs/CASSETTE_JOIN_SWAP_PROTOCOL.md'
POLICIES = ('plain', 'order', 'address', 'paired')
SEEDS = (20270214, 20270215, 20270216)


def routing(codes, policy):
    if policy not in POLICIES:
        raise ValueError(policy)
    program = codes.ravel()
    marked = trigger(np.r_[START, program[:-1]], program)
    exchange = marked & (policy in ('order', 'paired'))
    reverse = marked & (policy in ('address', 'paired'))
    launch = np.where(exchange, 3 - program, program)
    return marked, launch, reverse


def transitions(policy):
    """All possible physical joins, allowing any incoming state even after an exchanged pair."""
    for prefix in ((), (0,), (1,), (2,), (3,)):
        for code, state in product(range(4), range(2)):
            prior = prefix[0] if prefix else START
            marked, launch, reverse = routing(np.array([*prefix, code]), policy)
            read = state ^ int(reverse[-1])
            target = PAIRS[code, 1 - state]
            actual = PAIRS[launch[-1], 1 - read]
            if prefix:
                for earlier in range(4):
                    _, physical, _ = routing(np.array([earlier, prior]), policy)
                    if trigger(physical[-1], code) != marked[-1]:
                        raise ValueError('trigger depends on logical rather than physical predecessor')
            if (actual != target) != (marked[-1] and policy in ('order', 'address')):
                raise ValueError('unexpected truth table')
            yield dict(policy=policy, previous=prior, code=code, incoming=state, triggered=marked[-1],
                       physical=launch[-1], read=read, target=target, ideal=actual)


def margins(base, truth):
    bounds = rows(base / 'joins/bounds.csv')
    for policy in POLICIES:
        used = {(int(row['read']), int(row['previous']), int(row['physical'])) for row in truth if row['policy'] == policy}
        for archive in ('earlier', 'later', 'capped'):
            group = [row for row in bounds if row['archive'] == archive and
                     (int(row['read']), int(row['previous']), int(row['code'])) in used]
            models = {row['index'] for row in group}
            failed = {row['index'] for row in group if float(row['minimum_mv']) <= 0}
            if not models or len(group) != len(used) * len(models):
                raise ValueError('incomplete join matrix')
            worst = min(group, key=lambda row: float(row['minimum_mv']))
            yield dict(archive=archive, policy=policy, physical_joins=len(used), models=len(models),
                       physical_passed=len(models) - len(failed), preserves_logic=policy in ('plain', 'paired'),
                       **{key: worst[key] for key in ('index', 'read', 'previous', 'code', 'minimum_mv')})


def run(models, codes, initial, draws, policy):
    """Launch errors stay in their time slots. Only the armed aperture enters feedback."""
    _, launch, reverse = routing(codes, policy)
    drive, places, axes, noise = draws
    field = Addressed(models)
    values = np.empty((2, codes.size, len(models)))
    incoming = np.empty_like(values, bool)
    for tick, code in enumerate(launch):
        if tick % codes.shape[1] == 0:
            preset = initial[tick // codes.shape[1]]
            incoming[:, tick] = np.array([preset, 1 - preset])[:, None]
        else:
            incoming[:, tick] = values[:, tick - 1] > 0
        field.excite(PAIRS[code], drive[tick])
        values[:, tick] = field.read(incoming[:, tick] ^ reverse[tick], places[tick], axes[tick], noise[tick])
    return incoming, values


def replays(base, params, groups):
    prior = rows(base / 'joins/histories.csv', policy='plain')
    for witness in rows(base / 'stress/cases.csv', stress='joint', linked=True, passed=False):
        archive, index = witness['archive'], witness['index']
        model = groups[archive][int(index)]
        delta = np.zeros((2, 2), complex)
        delta[int(witness['read'])] = [complex(float(witness[f'delta_{port}_re']), float(witness[f'delta_{port}_im']))
                                       for port in PORTS]
        clock = shifted(model, params[0], params[1], float(witness['drift_hz']), shape(model, delta))
        circuit = at_turn(clock, int(witness['turn']))
        for length in (2, 4, 8):
            original = [row for row in prior if (row['archive'], row['index'], row['length']) == (archive, index, str(length))]
            codes = np.array([[int(row['code']) for row in original]])
            preset = np.array([int(original[0]['preset'])])
            gains, phases = (np.array([[float(row[f'{key}_{port}']) for port in PORTS] for row in original])
                             for key in ('gain', 'phase'))
            places = np.full((length, 2), 1 + int(witness['shift']))
            axes = np.full((length, 2), np.exp(1j * np.deg2rad(float(witness['axis_deg']))))
            noise = np.array([[float(row['noise_mv'])] * 2 for row in original])
            for policy in POLICIES:
                marked, launch, reverse = routing(codes, policy)
                incoming, values = run([circuit], codes, preset, (gains * np.exp(1j * phases), places, axes, noise), policy)
                if policy == 'plain':
                    np.testing.assert_allclose(values[0, :, 0], [float(row['value_mv']) for row in original], rtol=0, atol=1e-8)
                for tick, row in enumerate(original):
                    state = int(incoming[0, tick, 0])
                    value = values[0, tick, 0]
                    expected = int(row['expected'])
                    yield dict(archive=archive, index=index, edge=row['edge'], capture=row['capture'], length=length,
                               policy=policy, tick=tick, code=codes[0, tick], physical=launch[tick], triggered=marked[tick],
                               incoming=state, read=state ^ int(reverse[tick]), value_mv=value, observed=int(value > 0),
                               expected=expected, wrong=(value > 0) != expected)


def trials(bank, params, level, models, seeds=SEEDS, policies=POLICIES):
    for seed in seeds:
        codes, initial = programs(seed)
        truth = np.stack([reference(codes, preset) for preset in (initial, 1 - initial)]).reshape(2, -1, 1)
        rng = np.random.default_rng([seed, 104])
        delta = STRESSES['joint'][1] * level * np.exp(2j * np.pi * rng.random((2, 2)))
        for jitter, bounded in ((.25, True), (JITTER[0], False), (JITTER[1], False)):
            draws = disturbances(bank, seed, codes.size, jitter, bounded)
            for archive, group in models.items():
                for mode in MODES:
                    clocks = [changed(model, params, mode, delta) for model in group]
                    for policy in policies:
                        incoming, values = run(clocks, codes, initial, draws, policy)
                        marked, launch, reverse = routing(codes, policy)
                        outcome = values > 0
                        wrong = outcome != truth
                        local = outcome != PAIRS[codes.ravel()[None, :, None], (~incoming).astype(int)]
                        physical = outcome != PAIRS[launch[None, :, None], (~(incoming ^ reverse[None, :, None])).astype(int)]
                        if policy == 'plain':
                            baseline = wrong
                        for arm, failures in enumerate(wrong):
                            final = failures[codes.shape[1] - 1::codes.shape[1]]
                            yield dict(archive=archive, seed=seed, arm=('scheduled', 'twin')[arm], policy=policy,
                                       mode=mode, regime='clipped' if bounded else 'rms', rms_us=None if bounded else jitter,
                                       stages=failures.size, errors=failures.sum(), at_join=failures[marked].sum(),
                                       marked=failures[marked].size, inverted=local[arm, marked].sum(), local=local[arm].sum(),
                                       physical_errors=physical[arm].sum(), programs=final.size, finals=final.sum(),
                                       newly_wrong=(failures & ~baseline[arm]).sum(), corrected=(~failures & baseline[arm]).sum())


def validate(base, records):
    keys = ('archive', 'seed', 'arm', 'mode', 'regime', 'rms_us')

    def index(row):
        return tuple(str(row[key] or '') for key in keys)

    prior = {index(row): row for row in rows(base / 'joins/programs.csv', policy='plain')}
    for record in records:
        target = prior.pop(index(record))
        for key in ('stages', 'errors', 'local', 'at_join', 'programs', 'finals'):
            if int(target[key]) != record[key]:
                raise ValueError(f'changed R107 {key}')
    if prior:
        raise ValueError('missing original arm')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    bank, samples, methods, hashes, rate, groups = setup()
    level = samples[0].lane.cutoff
    params = parameters(bank, rate, level)
    models = {name: [model for sample, model in zip(samples, group) if sample.edge != 'filter']
              for name, group in groups.items()}
    models['capped'] = [banks(bank, samples, methods, rate, groups)[0]['capped']]
    truth = [row for policy in POLICIES for row in transitions(policy)]
    matched = list(trials(bank, params, level, models, MATCHED, ('plain',)))
    validate(base, matched)
    cases = list(trials(bank, params, level, models))
    totals = list(summarize(cases, ('archive', 'arm', 'policy', 'mode', 'regime', 'rms_us')))
    histories = list(replays(base, params, groups))
    files = {'wiring.csv': truth, 'margins.csv': list(margins(base, truth)), 'histories.csv': histories,
             'programs.csv': cases, 'summary.csv': totals}
    sources = modal_sources() + [Path(__file__), PROTOCOL, JOIN_PROTOCOL, ROOT / 'simulations/cassette_join.py',
                                 ROOT / 'analysis/cassette_join_study.py']
    save(base / 'swaps', files, hashes, sources, matched_rows=len(matched), seeds=SEEDS, modes=MODES, jitter_us=JITTER,
         earlier=['stress/cases.csv', 'joins/bounds.csv', 'joins/histories.csv', 'joins/programs.csv'])
    print('matched R107', len(matched))
    for policy in POLICIES:
        finals = [row for row in histories if row['policy'] == policy and row['triggered']]
        print(policy, 'adverse errors', sum(row['wrong'] for row in finals), '/', len(finals))
    for row in totals:
        if row['arm'] == 'scheduled' and row['mode'] == 'slow_shape' and row['regime'] == 'rms':
            print(row['archive'], row['rms_us'], row['policy'], 'wrong/join/inverted/marked/final/new/fixed',
                  *[row[key] for key in ('errors', 'at_join', 'inverted', 'marked', 'finals', 'newly_wrong', 'corrected')])


if __name__ == '__main__':
    main()