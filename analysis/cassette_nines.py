"""R147. Compare positional checksums with exact recurrence of a sliding state."""

import argparse
import json
from collections import Counter, deque
from math import gcd
from pathlib import Path

import numpy as np

from analysis.cassette_cursor_study import OUTPUT as PRIOR, sources as prior_sources, stream
from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import ROOT, SIZE, frozen
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_phrase_study import OUTPUT as PHRASE
from analysis.cassette_reuse import CAPACITY
from analysis.cassette_reuse_study import OUTPUT as REUSE
from analysis.cassette_rom_service import direct


OUTPUT = PRIOR.parent / 'nines_20261214'


class Runs:
    """A saturated length per lag: consecutive symbol equalities ending right now."""

    def __init__(self, lags, width=CONTEXT):
        self.lags = tuple(lags)
        if not self.lags or min(self.lags) < 1 or width < 1:
            raise ValueError('positive lags and context width required')
        self.width = width
        self.history = deque(maxlen=max(self.lags))
        self.counts = [0] * len(self.lags)
        self.updates = 0

    def push(self, symbol):
        for index, lag in enumerate(self.lags):
            if lag <= len(self.history):
                self.updates += 1
                if symbol == self.history[-lag]:
                    self.counts[index] = min(self.width, self.counts[index] + 1)
                else:
                    self.counts[index] = 0
        self.history.append(symbol)

    def matches(self):
        return tuple(lag for lag, count in zip(self.lags, self.counts) if count == self.width)


def residues(symbols, width, radix, modulus):
    """One initial reduction, then remove the outgoing digit and append one digit."""
    if not 0 < width <= len(symbols) or modulus < 2 or radix < 1:
        raise ValueError('invalid window or residue')
    value = 0
    for digit in symbols[:width]:
        value = (radix * value + int(digit)) % modulus
    result = [value]
    factor = pow(radix, width, modulus)
    for outgoing, incoming in zip(symbols, symbols[width:]):
        value = (radix * value - factor * int(outgoing) + int(incoming)) % modulus
        result.append(value)
    return np.array(result)


def filters(symbols):
    return dict(sum9=residues(symbols, CONTEXT, 1, 9), key9=residues(symbols, CONTEXT, SIZE, 9),
                key64=residues(symbols, CONTEXT, SIZE, SIZE - 1), last=symbols[CONTEXT - 1:])


def orbit(period, step):
    if min(period, step) <= 0:
        raise ValueError('positive period and stride required')
    return tuple(index * step % period for index in range(period // gcd(period, step)))


def replay(symbols, answers, lags, mode, draft=None):
    """Only committed IDs enter the detector. Read the archived answer when a target call is due."""
    detector = Runs(lags)
    for symbol in symbols[:CONTEXT]:
        detector.push(symbol)
    positions, result = [], []
    while len(result) < len(answers):
        position = len(result)
        positions.append(position)
        matches = detector.matches()
        if mode != 'text' and matches:
            period = min(matches)
            segment = np.array([*symbols[:CONTEXT], *result][-period:])
            result.extend(np.resize(segment, len(answers) - position))
            break
        take = 1
        if mode == 'phrase' and position > 0:
            for offset in range(min(8, len(answers) - position - 1)):
                end = CONTEXT + position + offset
                key = int(symbols[end - 3:end] @ np.array([SIZE ** 2, SIZE, 1]))
                if draft[key] != answers[position + offset]:
                    break
                take += 1
        for offset in range(take):
            result.append(answers[position + offset])
            if mode != 'text':
                detector.push(result[-1])
        if mode == 'text' and position + 1 < len(answers):
            detector.push(symbols[CONTEXT + position])
    np.testing.assert_array_equal(result, answers)
    return np.asarray(positions), detector.updates


def audit(symbols, answers, positions, lags):
    """Audit every lag, including those a newest-first lookup would skip after an exact hit."""
    windows = np.lib.stride_tricks.sliding_window_view(symbols, CONTEXT)[:len(answers)]
    candidates = positions[:, None] - np.asarray(lags)
    steps, columns = np.nonzero(candidates >= 0)
    current = positions[steps]
    earlier = candidates[steps, columns]
    equal = windows[current] == windows[earlier]
    same = equal.all(axis=1)
    changed = answers[current] != answers[earlier]
    if (same & changed).any():
        raise ValueError('equal states disagree on a greedy answer')
    serial = np.ones(len(steps), bool)
    if same.any():
        first = np.full(len(positions), len(lags))
        np.minimum.at(first, steps[same], columns[same])
        serial = columns <= first[steps]
    inspected = np.where(same, CONTEXT, 1 + np.argmax(~equal[:, ::-1], axis=1))
    counts = Counter(pairs=len(earlier), full_symbols=CONTEXT * len(earlier),
                     serial_tags=int(serial.sum()), serial_symbols=int(inspected[serial].sum()),
                     last_then_full=int(len(earlier) + (CONTEXT - 1) * equal[:, -1].sum()),
                     true_pairs=int(same.sum()), hits=len(np.unique(steps[same])))
    for name, values in filters(symbols).items():
        survivors = values[current] == values[earlier]
        if (same & ~survivors).any():
            raise ValueError('invalid prefilter')
        counts[name + '_aliases'] = int((survivors & ~same).sum())
        counts[name + '_wrong'] = int((survivors & changed).sum())
    exact = np.zeros((len(windows), len(lags)), bool)
    exact[current, columns] = same
    detector = Runs(lags)
    wanted = np.zeros(len(windows), bool)
    wanted[positions] = True
    for end, symbol in enumerate(symbols[:CONTEXT + positions[-1]], 1):
        detector.push(symbol)
        if end >= CONTEXT and wanted[end - CONTEXT]:
            expected = tuple(np.asarray(lags)[exact[end - CONTEXT]])
            if detector.matches() != expected:
                raise ValueError('counter and independent full match disagree')
    return counts


def phase_table(cycle, draft):
    """Start after the one erroneous position; compare ideal and actual moves on the cycle."""
    period = len(cycle)
    valid = []
    for position, expected in enumerate(cycle):
        prefix = [cycle[(position + shift) % period] for shift in (-3, -2, -1)]
        key = int(np.asarray(prefix) @ np.array([SIZE ** 2, SIZE, 1]))
        valid.append(draft[key] == expected)
    if valid.count(False) != 1:
        raise ValueError('expected a single broken prediction on the archived orbit')
    origin = (valid.index(False) + 1) % period
    for step in (1, 2, 3, 5, 9):
        ideal = orbit(period, step)
        positions = []
        cursor = 0
        misses = 0
        while cursor not in positions:
            positions.append(cursor)
            take = 1
            for lane in range(step - 1):
                if not valid[(origin + cursor + lane) % period]:
                    misses += 1
                    break
                take += 1
            cursor = (cursor + take) % period
        yield dict(guesses=step - 1, stride=step, period=period, gcd=gcd(period, step),
                   ideal=' '.join(map(str, ideal)), actual=' '.join(map(str, positions)),
                   returns_to=cursor, misses=misses, ideal_phases=len(ideal), actual_phases=len(positions))


def rotation(segment):
    tokens = tuple(map(int, segment))
    return min(tokens[shift:] + tokens[:shift] for shift in range(len(tokens)))


def delays(contexts):
    """Count every equal delay and the shortest one, not multiples of the same period."""
    first = np.zeros(contexts.shape[:2], int)
    for lag in range(1, CAPACITY + 1):
        present = (contexts[:, lag:] == contexts[:, :-lag]).all(axis=2)
        shortest = first[:, lag:]
        shortest[present & (shortest == 0)] = lag
        yield dict(lag=lag, equal=present.sum(), shortest=(shortest == lag).sum(),
                   also_one=(present & (shortest == 1)).sum())


def serial_traces(contexts):
    cycles = rows(PHRASE / 'cycles.csv')
    records = []
    for block, row in enumerate(cycles):
        if block != int(row['prompt']):
            raise ValueError('unexpected prompt order')
        answers = np.fromstring(row['generated'], sep=' ', dtype=int)
        symbols = np.r_[contexts[block, 0], answers]
        windows = np.lib.stride_tricks.sliding_window_view(symbols, CONTEXT)
        start, stop = int(row['previous']), int(row['repeated_at'])
        if not np.array_equal(windows[start], windows[stop]) or len(np.unique(windows[:stop], axis=0)) != stop:
            raise ValueError('the claimed first state repeat is not exact')
        segment = answers[start:stop]
        np.testing.assert_array_equal(np.resize(segment, len(answers) - start), answers[start:])
        if any(np.array_equal(np.roll(segment, step), segment) for step in range(1, len(segment))):
            raise ValueError('not a primitive period')
        records.append((symbols, answers, rotation(segment)))
    if len(records) != len(contexts) or len({cycle for _, _, cycle in records}) != 1:
        raise ValueError('not a common orbit')
    return records


def cost_bound(summary, reference):
    """Only replace equality work. Retain controller, existing history and all other charges."""
    bits = summary['lags'] * CONTEXT.bit_length()
    extra = (bits + 7) // 8
    updates = summary['updates']
    baseline = float(reference['per_id_1_5_nj'])
    leakage = 8e-6 * extra * float(reference['total_ms'])
    removed = .007 * (summary['full_symbols'] - updates) - leakage
    outputs = summary['outputs']
    return dict(mode=summary['mode'], lags=summary['lags'], updates=updates, counter_bits=bits,
                counter_bytes=extra, extra_idle_nj=leakage, reference_nj=baseline,
                optimistic_saving_per_id=removed / outputs, unit_break_even_pj=1000 * removed / updates,
                at_6pj=baseline + (.006 * updates - removed) / outputs,
                at_1nj=baseline + (updates - removed) / outputs)


def study():
    alphabet, rom, _ = frozen()
    draft, _ = direct(rom)
    contexts, truth = stream(alphabet)
    traces = serial_traces(contexts)
    cycle = traces[0][2]
    files = dict(phase=list(phase_table(cycle, draft)), delays=list(delays(contexts)), work=[], blocks=[], costs=[])
    reference = {row['route']: row for row in rows(REUSE / 'verification.csv')}
    schedules = {('serial', 1): 'local_0_none_lag9_none', ('serial', CAPACITY): 'local_0_none_parallel_none',
                 ('phrase', 1): 'word_8_last_lag9_none', ('phrase', CAPACITY): 'word_8_last_parallel_none'}
    for mode in ('serial', 'phrase', 'text'):
        for lags in ((9,), tuple(range(1, CAPACITY + 1))):
            totals = Counter()
            for block, (symbols, answers, _) in enumerate(traces):
                if mode == 'text':
                    symbols = np.r_[contexts[block, 0], contexts[block, 1:, -1]]
                    answers = truth[block]
                positions, maintenance = replay(symbols, answers, lags, mode, draft)
                result = audit(symbols, answers, positions, lags)
                result.update(updates=maintenance, checks=len(positions), outputs=len(answers))
                totals.update(result)
                files['blocks'].append(dict(mode=mode, lags=len(lags), block=block, **result))
            summary = dict(mode=mode, lags=len(lags), **totals)
            files['work'].append(summary)
            if mode == 'text':
                checked = [row for row in files['delays'] if row['lag'] in lags]
                field = 'equal' if len(lags) == 1 else 'shortest'
                if totals['hits'] != sum(row[field] for row in checked) or totals['true_pairs'] != sum(row['equal'] for row in checked):
                    raise ValueError('lag histogram disagrees with full comparison')
            else:
                name = schedules[mode, len(lags)]
                expected = reference[name]
                if (totals['pairs'] != int(expected['state_tests']) or totals['hits'] != int(expected['cycles'])
                        or totals['checks'] - totals['hits'] != int(expected['rounds'])):
                    raise ValueError('rolling detector changed the previous schedule')
                device = 'local' if mode == 'serial' else 'aperture_code'
                prior, = rows(REUSE / 'costs.csv', route=name, device=device, qualify=False)
                files['costs'].append(cost_bound(summary, prior))
    return files, cycle


def sources():
    prior_sources()
    manifest = PRIOR / 'inventory.json'
    previous = json.loads(manifest.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R146 dependency: {name}')
    return [manifest, REUSE / 'verification.csv', REUSE / 'costs.csv', PHRASE / 'cycles.csv',
            Path(__file__), ROOT / 'tests/test_cassette_nines.py', ROOT / 'docs/CASSETTE_NINES_PROTOCOL.md']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args().output
    if folder.exists():
        parser.error('use a fresh output directory')
    inputs = sources()
    files, cycle = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    manifest = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in inputs},
                    outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()},
                    period=len(cycle), rotation=cycle, numpy=np.__version__)
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R146; new hashes', len(inputs), len(manifest['outputs']), 'cycle', cycle)
    for row in files['work']:
        print(row['mode'], row['lags'], 'whole / early exit / updates', row['full_symbols'],
              row['serial_symbols'], row['updates'], 'aliases mod 9 / 64', row['key9_aliases'], row['key64_aliases'])


if __name__ == '__main__':
    main()