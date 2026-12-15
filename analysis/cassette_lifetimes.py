"""R151-R154. Can a past burst, rather than electronic replay, supply the reference?"""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_cursor_study import stream
from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import ROOT, frozen
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_lifetime_phase import guards, isolated_phase, writer_costs, writer_trials
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_nines import serial_traces
from analysis.cassette_reuse import repeat
from analysis.cassette_two_cursor import fast_stream
from analysis.cassette_two_cursor_study import OUTPUT as PRIOR, sources as prior_sources
from simulations.cassette_delay_compare import ALLOWANCE, HIGH, LEVEL, LOW, solution
from simulations.cassette_fixed_rom import DRIVE, SLOT, TONES, WINDOW
from simulations.cassette_lifetimes import (
    CALL, FAST, LAG, SLOW, compare_phase, difference, evidence, pair_terms, read_matrices, residual, stream_basis, swap,
)


OUTPUT = PRIOR.parent / 'lifetimes_20261214'
GAIN = len(TONES)
OTHER = ~np.eye(GAIN, dtype=bool)


def classify(scores, level):
    same = scores.diagonal()
    different = scores[OTHER]
    return dict(level=level, false_change=(same > level).sum(), missed_change=(different <= level).sum(),
                same_min=same.min(), same_max=same.max(), different_min=different.min(),
                different_max=different.max(), gap=different.min() - same.max(),
                reverse_gap=same.min() - different.max())


def exchanges(terms, info):
    contrasts = GAIN ** 2 * swap(terms)
    values = GAIN * residual(terms)
    for label, index in (('low', contrasts.argmin()), ('high', contrasts.argmax())):
        left, right = np.unravel_index(index, contrasts.shape)
        yield dict(**info, side=label, left=left, right=right, contrast=contrasts[left, right],
                   same_left=values[left, left], same_right=values[right, right],
                   crossed_left=values[right, left], crossed_right=values[left, right])


def isolated(models):
    cases, swaps, collisions = [], [], []
    for old_q, new_q in ((SLOW, FAST), (FAST, FAST), (SLOW, SLOW), (FAST, SLOW)):
        for lag in (1, LAG):
            for gap in (0., CALL):
                separation = lag * (SLOT + gap)
                info = dict(old_q=old_q, new_q=new_q, lag=lag, call_ms=gap * 1000, separation_ms=separation * 1000)
                terms = pair_terms(models[old_q], models[new_q], separation)
                bound = evidence(models[old_q], separation).max()
                old = np.sqrt(terms[0])
                scores = residual(terms)
                for gain in (1, GAIN):
                    effect = abs(scores - scores.diagonal()) * gain
                    cases.append(dict(**info, gain=gain, **classify(gain * scores, gain * LEVEL / GAIN),
                                      old_min=gain * old.min(), old_max=gain * old.max(), old_bound=gain * bound,
                                      largest_same_current_gap=effect.max(),
                                      overlapping=(effect[OTHER] <= 2 * ALLOWANCE).sum()))
                if (old_q, new_q) == (SLOW, FAST):
                    swaps.extend(exchanges(terms, info))
                    if lag == LAG:
                        older, current = np.unravel_index(effect.argmax(), effect.shape)
                        equal = GAIN * scores[current, current]
                        unequal = GAIN * scores[older, current]
                        common = (equal + unequal) / 2
                        if older == current or max(abs(common - equal), abs(common - unequal)) > ALLOWANCE:
                            raise ValueError('no equal-meter witness')
                        collisions.append(dict(**info, old=older, current=current, same=equal, different=unequal,
                                               same_error=common - equal, different_error=common - unequal, common=common))
    return dict(isolated=cases, swaps=swaps, collisions=collisions)


def decay(model):
    for lag in range(1, LAG + 1):
        amount = GAIN * evidence(model, lag * SLOT)
        yield dict(lag=lag, separation_ms=1000 * lag * SLOT, maximum=amount.max(), strongest=amount.argmax(),
                   below_meter=(amount < ALLOWANCE).sum(), ratio=amount.max() / ALLOWANCE)


def models():
    return {quality: solution(quality=quality) for quality in (FAST, SLOW)}


def readings(regions, matrices, symbols, first, second):
    active = stream_basis(regions[FAST], symbols, CONTEXT, first)[LAG:]
    for name, quality, stores in (('shared', SLOW, 1), ('rotation', SLOW, LAG + 1), ('matched', FAST, 1)):
        reference = stream_basis(regions[quality], symbols, CONTEXT, second, stores)[LAG:]
        yield name, GAIN * difference(matrices[quality], active, reference)
    yield 'fast_only', GAIN * difference(matrices[SLOW], active, np.zeros_like(active))


def compare_stream(score, symbols, answers, expected):
    actual = symbols[LAG:] != symbols[:-LAG]
    changed = score > LEVEL
    flags = np.lib.stride_tricks.sliding_window_view(changed, CONTEXT)
    candidates = np.flatnonzero(~flags.any(axis=1)) + LAG
    first = int(candidates[0]) if len(candidates) else None
    remaining = len(answers) - first if first is not None else 0
    errors = None if first is None else 0
    if remaining > 0:
        continuation = repeat(symbols[:CONTEXT + first], LAG, remaining)
        errors = int((continuation != answers[first:]).sum())
    return dict(checks=len(score), equal=int((~actual).sum()), false=int((changed & ~actual).sum()),
                missed=int((~changed & actual).sum()), equal_max=score[~actual].max(), change_min=score[actual].min(),
                expected=expected, first=first, premature=first is not None and first < expected,
                exact=first == expected, absent=first is None, would_copy=remaining, wrong_if_copied=errors)


def replay(regions, matrices, traces):
    phases = np.exp(2j * np.pi * TONES * .25e-6)
    settings = [('nominal', np.ones(GAIN), np.ones(GAIN), (0.,)),
                ('opposed', LOW * phases, HIGH * phases.conjugate(), (-ALLOWANCE, ALLOWANCE))]
    for block, (sequence, answers, _) in enumerate(traces):
        expected = fast_stream(sequence[:CONTEXT], answers, 'lag9')['meeting']
        if expected is None:
            raise ValueError('no known lag-nine return')
        symbols = sequence[:CONTEXT + expected]
        for stage, first, second, errors in settings:
            for name, scores in readings(regions, matrices, symbols, first, second):
                for error in errors:
                    yield dict(block=block, design=name, drive=stage, offset=error,
                               **compare_stream(scores + error, symbols, answers, expected))


def merge(trials):
    groups = {}
    for item in trials:
        groups.setdefault((item['design'], item['drive'], item['offset']), []).append(item)
    for (name, stage, error), group in groups.items():
        totals = {key: sum(row[key] for row in group)
                  for key in ('checks', 'equal', 'false', 'missed', 'premature', 'exact', 'absent')}
        if totals['premature'] + totals['exact'] + totals['absent'] != len(group):
            raise ValueError('unaccounted loop decision')
        high = max(row['equal_max'] for row in group)
        low = min(row['change_min'] for row in group)
        yield dict(design=name, drive=stage, offset=error, **totals, equal_max=high, change_min=low, gap=low - high,
                   wrong_if_copied=sum(row['wrong_if_copied'] or 0 for row in group))


def indistinguishable(regions, matrices):
    """Synthetic independent check: alter only the oldest ID, before the first metered comparison."""
    inputs = np.arange(CONTEXT + LAG) % LAG
    altered = inputs.copy()
    altered[0] = 2
    unit = np.ones(GAIN)
    original = dict(readings(regions, matrices, inputs, unit, unit))
    changed = dict(readings(regions, matrices, altered, unit, unit))
    for name in ('shared', 'rotation'):
        for tick, (left, right) in enumerate(zip(original[name], changed[name])):
            common = (left + right) / 2
            if max(abs(left - common), abs(right - common)) >= ALLOWANCE:
                raise ValueError('not a stream collision')
            yield dict(design=name, tick=tick + LAG, old=inputs[tick], altered_old=altered[tick],
                       current=inputs[tick + LAG], original=left, altered=right,
                       original_error=common - left, altered_error=common - right, measured=common)


def bills(checks):
    baseline = rows(PRIOR / 'change_costs.csv')
    digital, = [row for row in baseline if row['device'] == 'digital']
    if checks != int(digital['checks']):
        raise ValueError('changed service work')
    rounds, count = int(digital['rounds']), int(digital['tokens'])
    blocks = (checks - rounds) // (CONTEXT - LAG)
    if blocks != 72 or checks != blocks * (CONTEXT - LAG) + rounds:
        raise ValueError('changed prompt warmup')
    writes = checks + blocks * LAG
    for design, slow_regions in (('fast_only', 0), ('shared', 1), ('matched', 1), ('rotation', LAG + 1)):
        rotated = int(slow_regions > 1)
        branches = 1 + int(slow_regions > 0)
        operations = 3 * count + blocks + (count - rounds) + (branches + 2 * rotated) * writes + 3 * checks
        duration = rounds + 1000 * SLOT * writes + operations * 1e-6
        storage = 11 + rotated
        idle = duration * (1 + 8e-6 * storage)
        drive = branches * 1000 * DRIVE * writes
        receive = branches * 1000 * WINDOW * checks
        logic = .001 * (GAIN * branches * writes + (branches + (branches - 1) + 3) * checks)
        total = 1000 + rounds * 1000 + operations + idle + drive + receive + logic
        yield dict(design=design, conditional=True, plates=(1 + slow_regions) * GAIN, writes=writes, checks=checks,
                   rounds=rounds, tokens=count, operations=operations, storage_bytes=storage, total_ms=duration,
                   idle_nj=idle, drive_nj=drive, receive_nj=receive, logic_nj=logic,
                   ms_per_id=duration / count, per_id_nj=total / count)


def study():
    alphabet, _, _ = frozen()
    contexts, answers = stream(alphabet)
    traces = serial_traces(contexts)
    regions = models()
    matrices = {quality: read_matrices(regions[FAST], model) for quality, model in regions.items()}
    trials = list(replay(regions, matrices, traces))
    summary = list(merge(trials))
    adjacent = writer_trials(regions, contexts, answers)
    return dict(**isolated(regions), decay=list(decay(regions[SLOW])), trials=trials, streaming=summary,
                ambiguity=list(indistinguishable(regions, matrices)), costs=list(bills(summary[0]['checks'])),
                phase=list(isolated_phase(regions)), guards=list(guards(regions)), **adjacent,
                writer_costs=list(writer_costs(adjacent['writer'])))


def sources():
    prior_sources()
    manifest = PRIOR / 'inventory.json'
    previous = json.loads(manifest.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R150 dependency: {name}')
    return [manifest, PRIOR / 'change_costs.csv', PRIOR / 'costs.csv', ROOT / 'simulations/cassette_delay_compare.py',
            Path(__file__), ROOT / 'analysis/cassette_lifetime_phase.py', ROOT / 'simulations/cassette_lifetimes.py',
            ROOT / 'tests/test_cassette_lifetimes.py', ROOT / 'docs/CASSETTE_LIFETIMES_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_LIFETIME_STREAM_PROTOCOL.md', ROOT / 'docs/CASSETTE_LIFETIME_PHASE_PROTOCOL.md',
            ROOT / 'docs/CASSETTE_LIFETIME_GUARD_PROTOCOL.md']


def reconcile(files):
    prior, = rows(PRIOR / 'writer.csv', method='last_round')
    for record in files['streaming']:
        if record['checks'] != files['costs'][0]['checks']:
            raise ValueError('different lag-nine workload')
    for source in ('fast', 'electrical'):
        for case in ('nominal', 'opposed'):
            for gated in (False, True):
                group = [row for row in files['writer'] if (row['source'], row['case'], row['gated']) == (source, case, gated)]
                if len(group) != int(prior['blocks']) or sum(row['expected'] for row in group) != int(prior['hits']):
                    raise ValueError('different writer workload')
                if gated and any(row['unsafe'] or row['wrong_if_reused'] for row in group):
                    raise ValueError('invalid suggestion reuse')


def plot(path, decay_table):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    regions = models()
    slow, fast = regions[SLOW], regions[FAST]
    raw = GAIN * residual(pair_terms(slow, fast, SLOT))
    _, score = compare_phase(slow, fast, SLOT)
    fig, (left, center, right) = plt.subplots(1, 3, figsize=(14.5, 4.9), layout='constrained')
    lags = [row['lag'] for row in decay_table]
    values = [row['maximum'] for row in decay_table]
    left.semilogy(lags, values, 'o-', lw=2, color='#245d91', label='Largest possible old contribution')
    left.axhline(ALLOWANCE, ls='--', color='#ae4726', label='Meter allowance 0.02')
    left.set(title='How long can the reference matter?', xlabel='Separation in 4.568 ms slots',
             ylabel='Amplified RMS bound', xticks=lags, ylim=(2e-7, 2.))
    left.legend(loc='upper center', bbox_to_anchor=(.5, -.16), frameon=False, fontsize=9)
    for axis, data, label, title in ((center, raw, 'Residual: low means equal', 'Subtract the two velocities'),
                                     (right, score, 'Agreement: high means equal', 'Allow a phase difference')):
        ids = np.arange(GAIN)
        other = data[OTHER].reshape(GAIN, GAIN - 1)
        axis.fill_between(ids, other.min(axis=1), other.max(axis=1), color='#e5ad79', alpha=.65,
                          label='Range for different new IDs')
        axis.plot(ids, data.diagonal(), color='#046e5b', lw=1.6, label='Same ID')
        axis.axhline(LEVEL, color='#373737', ls='--', lw=1.2, label='Threshold')
        axis.set(title=title, xlabel='Old symbol ID, separation of one slot', ylabel=label,
                 xlim=(0, GAIN - 1), xticks=[0, 16, 32, 48, 64], ylim=(0, 1.3 if axis is center else 1.05))
    center.legend(loc='upper center', bbox_to_anchor=(1.02, -.16), frameon=False, fontsize=9, ncol=3)
    for axis in (left, center, right):
        axis.spines[['top', 'right']].set_visible(False)
        axis.grid(axis='y', alpha=.18)
    fig.suptitle('Simulated Q600 reference and Q150 current pickup   |   Isolated bursts, 65x front ends', fontsize=14)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    import matplotlib
    import scipy

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args().output
    if folder.exists():
        parser.error('use a fresh output directory')
    inputs = sources()
    files = study()
    reconcile(files)
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    plot(folder / 'lifetimes.png', files['decay'])
    manifest = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
                    outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, numpy=np.__version__,
                    scipy=scipy.__version__, matplotlib=matplotlib.__version__)
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R150; new hashes', len(inputs), len(manifest['outputs']))
    for row in files['streaming']:
        if row['drive'] == 'nominal':
            print(row['design'], 'lag-nine early / on time / absent', row['premature'], row['exact'], row['absent'])
    for row in files['writer_costs']:
        print(row['design'], row['gated'], 'adjacent rounds, ms and nJ per ID', row['rounds'],
              round(row['ms_per_id'], 6), round(row['per_id_nj'], 4))


if __name__ == '__main__':
    main()