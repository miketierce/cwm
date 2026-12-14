"""R109. Single-change complement and paired identity on a running bit."""

import argparse
import json
from collections import defaultdict
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_gap_programs import JITTER, summarize
from analysis.cassette_join_swap import POLICIES
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_modal_control import banks
from analysis.cassette_return_programs_stress import changed
from analysis.cassette_return_stress import BASE, ROOT, STRESSES, parameters, save, setup
from analysis.cassette_return_stress_report import clock, drives, settings
from analysis.cassette_state_report import literal
from analysis.cassette_time_table import Addressed, PAIRS, disturbances
from simulations.cassette_join import CLEAR, HOLD, SET, START, TOGGLE


OUTPUT = BASE.parent / 'complement_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_COMPLEMENT_PROTOCOL.md'
UPDATES = ('order', 'address')
VARIANTS = {'earlier': 60, 'later': 60, 'capped': 1}
SEEDS = (20270314, 20270315, 20270316)


def controls(flips, policy):
    """Encode commands without access to the stored result."""
    if policy not in POLICIES:
        raise ValueError(policy)
    exchange = flips & (policy in ('order', 'paired'))
    reverse = flips & (policy in ('address', 'paired'))
    return np.where(exchange, TOGGLE, HOLD), reverse


def transitions():
    for policy in POLICIES:
        commands, reverse = controls(np.array([False, True]), policy)
        for flip, state in product(range(2), repeat=2):
            read = state ^ int(reverse[flip])
            code = int(commands[flip])
            target = state ^ (flip if policy in UPDATES else 0)
            if PAIRS[code, 1 - read] != target:
                raise ValueError('bound would certify the wrong sign')
            for previous in (START, *np.unique(commands), CLEAR, SET):
                yield dict(policy=policy, scope='entry' if previous in (CLEAR, SET) else 'service',
                           previous=previous, flip=flip, incoming=state, code=code, read=read, target=target)


def margins(wiring):
    """Select signed, all-history R106 bounds, not the absolute size of a miss."""
    bounds = {name: np.full((count, 2, START + 1, len(PAIRS)), np.nan) for name, count in VARIANTS.items()}
    for row in rows(BASE / 'joins/bounds.csv'):
        matrix = bounds[row['archive']]
        key = tuple(int(row[field]) for field in ('index', 'read', 'previous', 'code'))
        if not np.isnan(matrix[key]):
            raise ValueError('duplicate R106 bound')
        matrix[key] = float(row['minimum_mv'])
    for archive, matrix in bounds.items():
        if not np.isfinite(matrix).all():
            raise ValueError('incomplete R106 bounds')
        for policy, scope in product(POLICIES, ('service', 'entry')):
            used = sorted({(row['read'], row['previous'], row['code']) for row in wiring
                           if row['policy'] == policy and row['scope'] == scope})
            selected = np.stack([matrix[:, read, previous, code] for read, previous, code in used], axis=1)
            variant, column = np.unravel_index(selected.argmin(), selected.shape)
            read, previous, code = used[column]
            yield dict(archive=archive, policy=policy, scope=scope, joins=len(used), models=len(matrix),
                       passed=(selected.min(axis=1) > 0).sum(), minimum_mv=selected.min(),
                       index=variant, read=read, previous=previous, code=code)


def programs(seed):
    words = np.array(list(product((False, True), repeat=8)))
    order = np.random.default_rng(seed).permutation(len(words) * 2)
    return words[order // 2], order & 1


def register(flips, preset):
    """Enabled register with inverted feedback, no carrier or waveform model."""
    state = np.stack((preset, 1 - preset)).astype(bool)
    outputs = np.empty((2, *flips.shape), bool)
    for tick, enable in enumerate(flips.T):
        state = np.where(enable, ~state, state)
        outputs[:, :, tick] = state
    return outputs


def execute(models, flips, preset, draws, policy):
    commands, reverse = controls(flips, policy)
    drive, places, axes, noise = draws
    field = Addressed(models)
    values = np.empty((2, *flips.shape, len(models)))
    incoming = np.empty_like(values, bool)
    for tick, (word, position) in enumerate(np.ndindex(flips.shape)):
        if position == 0:
            state = np.array([preset[word], 1 - preset[word]], bool)[:, None]
        else:
            state = values[:, word, position - 1] > 0
        incoming[:, word, position] = state
        field.excite(PAIRS[commands[word, position]], drive[tick])
        address = state ^ reverse[word, position]
        values[:, word, position] = field.read(address, places[tick], axes[tick], noise[tick])
    return incoming, values


def challenge(groups, params, wiring):
    histories = defaultdict(list)
    for row in rows(BASE / 'joins/histories.csv', policy='plain'):
        histories[row['archive'], row['index'], int(row['length'])].append(row)
    for case in rows(BASE / 'stress/cases.csv', linked=True, stress='joint', passed=False):
        archive, index = case['archive'], case['index']
        circuit, place, axis = settings(groups[archive][int(index)], params, case)
        for length, previous in product((2, 4, 8), (SET, CLEAR)):
            trace = histories[archive, index, length]
            if [int(row['code']) for row in trace] != [SET] * (length - 1) + [TOGGLE]:
                raise ValueError('changed adverse sequence')
            launches = np.array([drives(row, 2) for row in trace])
            noise = np.array([[float(row['noise_mv'])] * 2 for row in trace])
            if previous == CLEAR:
                noise = -noise
            draws = launches, np.full(noise.shape, place), np.full(noise.shape, axis), noise
            voltages = {code: literal([circuit], np.array([previous] * (length - 1) + [code]), draws)[:, :, 0]
                        for code in (TOGGLE, HOLD)}
            state = int(trace[0]['preset']) ^ int(previous == CLEAR)
            for tick in range(length - 1):
                state = int(voltages[TOGGLE][tick, state] > 0)
                if state != int(previous == SET):
                    raise ValueError('wrong prefix before parity entry')
            if previous == SET:
                np.testing.assert_allclose(voltages[TOGGLE][-1, state], float(trace[-1]['value_mv']), atol=1e-8, rtol=0)
            for row in wiring:
                if row['previous'] == previous:
                    value = voltages[row['code']][-1, row['read']]
                    yield dict(archive=archive, index=index, length=length, **row, preset=row['incoming'] != state,
                               value_mv=value, wrong=(value > 0) != row['target'])


def check_selected(lags, incoming, values, reverse):
    address = (incoming ^ reverse[..., None]).reshape(2, -1, len(lags[0, 0])).astype(int)
    direct = lags[np.arange(len(lags))[:, None], address, np.arange(lags.shape[-1])]
    np.testing.assert_allclose(direct.reshape(values.shape), values, atol=1e-8, rtol=0)
    if (abs(direct) <= 1e-8).any():
        raise ValueError('indeterminate sign in independent sum')


def trials(bank, params, level, models, seed, failures):
    flips, preset = programs(seed)
    start = np.stack((preset, 1 - preset))[:, :, None]
    direct = register(flips, preset)
    np.testing.assert_array_equal(direct, (start + flips.cumsum(axis=1)) % 2)
    rng = np.random.default_rng([seed, 104])
    delta = STRESSES['joint'][1] * level * np.exp(2j * np.pi * rng.random((2, 2)))
    for archive, group in models.items():
        clocks = [changed(model, params, 'slow_shape', delta) for model in group]
        independent = [clock(model, params, 0, -5., delta) for model in group]
        for jitter, bounded in ((.25, True), (JITTER[0], False), (JITTER[1], False)):
            draws = disturbances(bank, seed, flips.size, jitter, bounded)
            sums = {swap: literal(independent, np.where(flips & swap, TOGGLE, HOLD), draws) for swap in (False, True)}
            for policy in POLICIES:
                incoming, values = execute(clocks, flips, preset, draws, policy)
                check_selected(sums[policy in ('order', 'paired')], incoming, values, flips & (policy in ('address', 'paired')))
                expected = direct if policy in UPDATES else np.broadcast_to(start, direct.shape)
                actual = values > 0
                wrong = actual != expected[..., None]
                local = actual != (incoming ^ (flips[..., None] & (policy in UPDATES)))
                lost = actual[0] == actual[1]
                for arm, name in enumerate(('scheduled', 'twin')):
                    identity = dict(archive=archive, seed=seed, policy=policy, arm=name,
                                    regime='clipped' if bounded else 'rms', rms_us=None if bounded else jitter)
                    for word, tick, index in np.argwhere(local[arm]):
                        key = arm, word, tick, index
                        failures.append(dict(**identity, word=word, tick=tick, index=index,
                                             preset=int(start[arm, word, 0]), flip=int(flips[word, tick]),
                                             incoming=int(incoming[key]), value_mv=values[key],
                                             expected=int(expected[arm, word, tick]), wrong=wrong[key]))
                    yield dict(**identity, stages=wrong[arm].size, errors=wrong[arm].sum(), local=local[arm].sum(),
                               inherited=(wrong[arm] & ~local[arm]).sum(), lost_preset=lost.sum(),
                               words=wrong[arm, :, -1].size, bad_words=wrong[arm].any(axis=1).sum(),
                               finals=wrong[arm, :, -1].sum())


def sources():
    prior = BASE / 'inventory.json'
    inventory = json.loads(prior.read_text())
    inputs = []
    for folder, section in ((ROOT, 'inputs'), (BASE, 'outputs')):
        for name, expected in inventory[section].items():
            path = folder / name
            if file_hash(path) != expected:
                raise ValueError(f'changed R108 file: {name}')
            if section == 'inputs' or name in ('joins/bounds.csv', 'joins/histories.csv', 'stress/cases.csv'):
                inputs.append(path)
    return inputs + [prior, PROTOCOL, Path(__file__), ROOT / 'tests/test_cassette_complement.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT / 'logic')
    output = parser.parse_args().output
    if output.exists():
        parser.error('use a fresh output directory')
    inputs = sources()
    bank, samples, methods, hashes, rate, groups = setup()
    level = samples[0].lane.cutoff
    params = parameters(bank, rate, level)
    models = {name: [model for sample, model in zip(samples, group) if sample.edge != 'filter']
              for name, group in groups.items()}
    models['capped'] = [banks(bank, samples, methods, rate, groups)[0]['capped']]
    if {name: len(group) for name, group in models.items()} != VARIANTS:
        raise ValueError('changed response bank')
    wiring = list(transitions())
    entries = list(challenge(groups, params, wiring))
    failures = []
    cases = [row for seed in SEEDS for row in trials(bank, params, level, models, seed, failures)]
    totals = list(summarize(cases, ('archive', 'policy', 'arm', 'regime', 'rms_us')))
    files = {'wiring.csv': wiring, 'margins.csv': list(margins(wiring)), 'entries.csv': entries,
             'programs.csv': cases, 'summary.csv': totals}
    if failures:
        files['local_errors.csv'] = failures
    checked = sum(int(row['stages']) for row in totals)
    save(output, files, hashes, inputs, seeds=SEEDS, mode='slow_shape', jitter_us=JITTER,
         checked_signs=checked, register_updates=2 * programs(SEEDS[0])[0].size * len(SEEDS), clock_hz=bank.frequency)
    print('checked signs', checked, 'entry challenges', len(entries), 'local errors', len(failures))
    for row in totals:
        if row['errors']:
            print(*(row[key] for key in ('archive', 'policy', 'arm', 'regime', 'rms_us', 'errors', 'local', 'finals')))


if __name__ == '__main__':
    main()