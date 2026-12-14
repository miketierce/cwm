"""R118. Can one archived load switch a selected exception with fixed electronics?"""

import argparse
import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from itertools import combinations, product
from pathlib import Path

import numpy as np

from analysis.cassette_draft import BASE as FROZEN, ROOT, contexts, corpus, traces
from analysis.cassette_draft_decode import propose
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from tools.template_bank_hypothesis_sim import E3_ROOT, PATTERNS, load_e3


SIZE = 65
COUNT = SIZE ** 3
OUTPUT = FROZEN.parent / 'exception_20261214'
PROTOCOL = ROOT / 'docs/CASSETTE_EXCEPTION_PROTOCOL.md'
HOLDOUT = ROOT / 'paper/v19r.md'
HOLDOUT_HASH = 'fa3f37dfc267479d0f3767c2685cffa16e8efdbbe49e4837b4e5caeea3c92551'
PRECISION = .00005
SAMPLES = 8064
RATE = 781250.
SYMBOLS = np.arange(SIZE)


def select_pair(rom, partition, pairs):
    """Only compilation answers contribute to the choice of physical programs."""
    suffix = contexts(partition)[:, -2:]
    arriving, target = pairs.astype(int).T
    address = (suffix[:, 0] * SIZE + suffix[:, 1]) * SIZE + arriving
    base = rom['direct2'][address % SIZE ** 2]
    keys, corrections = rom['sparse'].T
    replacement = np.full(COUNT, -1)
    replacement[keys] = corrections
    gain = (replacement[address] == target).astype(int) - (base == target)
    benefits = np.bincount(address, weights=gain, minlength=COUNT).astype(int)
    frequency = np.bincount(address, minlength=COUNT)
    groups = defaultdict(list)
    for index, value in zip(keys, corrections):
        if benefits[index] <= 0:
            raise ValueError('not a positive compilation override')
        groups[index % SIZE ** 2, value].append(int(index))
    candidates = [(-int(benefits[left] + benefits[right]), left, right)
                  for group in groups.values() for left, right in combinations(group, 2)]
    _, left, right = min(candidates)
    chosen = sorted((left, right), key=lambda index: (-benefits[index], index))
    return [dict(program=program, key=index, first=index // SIZE ** 2, row=index % SIZE ** 2,
                 correction=int(replacement[index]), base=int(rom['direct2'][index % SIZE ** 2]),
                 gain=int(benefits[index]), occurrences=int(frequency[index]), eligible_pairs=len(candidates))
            for program, index in enumerate(chosen)]


def frozen():
    alphabet, (_, compilation, _) = corpus()
    with np.load(FROZEN / 'draft/rom.npz', allow_pickle=False) as saved:
        rom = {name: saved[name] for name in ('direct1', 'direct2', 'sparse')}
    with np.load(FROZEN / 'target/answers.npz', allow_pickle=False) as saved:
        np.testing.assert_array_equal(saved['alphabet'], alphabet)
        programs = select_pair(rom, compilation, saved['compilation'])
    if len(alphabet) != SIZE or len(rom['sparse']) != 892:
        raise ValueError('wrong target or draft')
    triples = np.column_stack(np.unravel_index(np.arange(COUNT), (SIZE,) * 3))
    dense = np.tile(rom['direct2'], SIZE)
    keys, values = rom['sparse'].T
    dense[keys] = values
    np.testing.assert_array_equal(dense, propose(rom, 'sparse', triples))
    return alphabet, rom, programs


@dataclass(frozen=True)
class Setting:
    band: int
    receiver: str
    load: str
    start: int
    direction: int
    polarity: int

    def frequencies(self):
        return self.band - 3000 + 50 * (self.start + self.direction * SYMBOLS)


NOMINAL = Setting(56000, '25mm NW', 'A', 28, 1, 1)


def measurements():
    data = load_e3()
    curves = {}
    for label, records in data['records'].items():
        conditions = data['conditions'][label]
        if conditions['config'] != dict(fine_halfwidth_hz=3000, fine_step_hz=50, n_avg=8, timebase=7, n_samples=SAMPLES):
            raise ValueError('changed E3 sampling')
        for (band, receiver), record in records.items():
            sweep = record['sweep']
            np.testing.assert_array_equal(sweep['freqs'], np.arange(band - 3000, band + 3001, 50))
            values = np.array(sweep['mags'])
            if values.shape != (121,) or not np.isfinite(values).all() or np.any(values <= 0):
                raise ValueError('missing or invalid E3 magnitude')
            curves[label, band, receiver] = values
    return curves


def readings(curves, setting, label):
    positions = setting.start + setting.direction * SYMBOLS
    return curves[label, setting.band, setting.receiver][positions]


def separation(scores, desired):
    """A common comparator must admit the weakest key and reject the strongest rival."""
    correct = SYMBOLS == np.asarray(desired)[:, None]
    positive = scores[correct].min()
    negative = scores[~correct].max()
    return (positive + negative) / 2, (positive - negative) / 2


def fit(curves, setting, desired):
    scores = np.stack([readings(curves, setting, label) for label in ('bare', setting.load)])
    threshold, margin = separation(setting.polarity * scores, desired)
    return setting.polarity * threshold, margin


def family():
    for band, receiver, load, offset, direction, polarity in product(
            (56000, 86000, 91000, 232000, 321000), ('25mm NW', '25mm NE'), PATTERNS,
            range(121 - SIZE + 1), (1, -1), (1, -1)):
        start = offset if direction == 1 else offset + SIZE - 1
        yield Setting(band, receiver, load, start, direction, polarity)


def calibrate(curves, desired):
    fits = [(setting, *fit(curves, setting, desired)) for setting in family()]
    best = max(fits, key=lambda item: item[2])
    nominal = next(item for item in fits if item[0] == NOMINAL)
    return {'nominal': nominal, 'enrolled': best}, fits


def family_audit(curves, desired, fits):
    records = []
    for setting, threshold, margin in fits:
        scores = np.stack([readings(curves, setting, label) for label in ('bare', setting.load, 'bare2')])
        _, hindsight = separation(setting.polarity * scores, [*desired, desired[0]])
        returned = setting.polarity * (scores[-1] - threshold)
        final = np.where(SYMBOLS == desired[0], returned, -returned).min()
        records.append((setting.load, margin, min(margin, final), hindsight))
    for load in PATTERNS:
        subset = np.array([row[1:] for row in records if row[0] == load])
        yield dict(load=load, designs=len(subset), fit_pass=(subset[:, 0] > PRECISION).sum(),
                   return_pass=(subset[:, 1] > PRECISION).sum(), oracle_pass=(subset[:, 2] > PRECISION).sum(),
                   best_fit_mv=subset[:, 0].max(), best_frozen_mv=subset[:, 1].max(), best_oracle_mv=subset[:, 2].max())


def wire_response(frequencies, desired):
    """Finite rectangular correlation of a unit analytic tone at a fixed reference."""
    offset = (frequencies - frequencies[desired]) / RATE
    return np.abs(np.sinc(SAMPLES * offset) / np.sinc(offset))


def detectors(curves, programs, choices):
    for stage, program in enumerate((0, 1, 0)):
        desired = programs[program]['first']
        for name, (setting, threshold, _) in choices.items():
            label = ('bare', setting.load, 'bare2')[stage]
            amplitudes = readings(curves, setting, label)
            signed = setting.polarity * (amplitudes - threshold)
            yield name, stage, label, signed > 0, amplitudes, signed
        wire = wire_response(NOMINAL.frequencies(), desired)
        yield 'filter', stage, 'reference', wire > .8, wire, wire - .8
        yield 'flat', stage, 'wire', np.ones(SIZE, bool), np.ones(SIZE), np.full(SIZE, .2)
        yield 'compare', stage, 'register', SYMBOLS == desired, None, None


def lookup(rom, program, detector, triples):
    first, second, third = triples.T
    suffix = second * SIZE + third
    fired = (suffix == program['row']) & detector[first]
    return np.where(fired, program['correction'], rom['direct2'][suffix]), fired


def challenges(rom, programs, paths):
    triples = np.column_stack(np.unravel_index(np.arange(COUNT), (SIZE,) * 3))
    exception = np.zeros(COUNT, bool)
    exception[rom['sparse'][:, 0]] = True
    full = propose(rom, 'sparse', triples)
    for name, stage, label, detector, _, signed in paths:
        program = programs[stage % 2]
        key = program['key']
        output, fired = lookup(rom, program, detector, triples)
        target = np.arange(COUNT) == key
        nearby = (triples != triples[key]).sum(axis=1) == 1
        false = ~target & fired
        margin = None if signed is None else np.where(SYMBOLS == program['first'], signed, -signed).min()
        yield dict(path=name, stage=stage, state=label, key=key, queries=COUNT, missed=int(not fired[key]),
                   false=int(false.sum()), false_nonkeys=(false & ~exception).sum(), false_other=(false & exception).sum(),
                   neighbors=nearby.sum(), false_neighbors=(nearby & false).sum(),
                   wrong_value_on_key=(target & fired & (output != full)).sum(),
                   wrong_corrections=(fired & (output != full)).sum(), minimum_signed=margin)


def tone_table(paths, choices, programs, alphabet):
    for name, stage, label, detected, amplitude, signed in paths:
        program = programs[stage % 2]
        setting = choices[name][0] if name in choices else NOMINAL
        frequencies = setting.frequencies()
        for symbol in range(SIZE):
            yield dict(path=name, stage=stage, state=label, symbol=symbol, byte=int(alphabet[symbol]),
                       desired=int(symbol == program['first']), command_hz=frequencies[symbol] if signed is not None else None,
                       unit='mV' if name in choices else ('normalized' if signed is not None else 'logic'),
                       amplitude=amplitude[symbol] if amplitude is not None else None,
                       score=signed[symbol] if signed is not None else None, detected=int(detected[symbol]))


def prior_check(rom):
    with np.load(FROZEN / 'target/answers.npz', allow_pickle=False) as saved:
        trace = dict(traces(saved))['text']
    triples = np.column_stack((trace.visible[:, -2:], trace.arriving))
    base = propose(rom, 'direct2', triples) == trace.target
    with np.load(FROZEN / 'draft/rom.npz', allow_pickle=False) as saved:
        blind = saved['blind'][triples[:, 0] * SIZE + triples[:, 1]] == trace.target
    final = propose(rom, 'sparse', triples) == trace.target
    return dict(requests=len(triples), blind=blind.sum(), base=base.sum(), final=final.sum(),
                rescued=(final & ~base).sum(), spoiled=(base & ~final).sum(), gain_pp=100 * (final.mean() - base.mean()),
                base_bytes=rom['direct2'].nbytes, sparse_bytes=rom['sparse'].nbytes)


def verify_prior():
    inventory = FROZEN / 'inventory.json'
    followup = FROZEN / 'rebound/manifest.json'
    first = json.loads(inventory.read_text())
    last = json.loads(followup.read_text())
    if file_hash(inventory) != last['prior_sha256'] or file_hash(HOLDOUT) != HOLDOUT_HASH:
        raise ValueError('changed prior inventory or study text')
    for root, records in ((ROOT, first['inputs']), (ROOT, last['inputs']), (FROZEN, first['outputs']),
                          (FROZEN / 'rebound', last['outputs'])):
        for name, digest in records.items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R111-R117 file: {name}')
    return [inventory, followup, HOLDOUT, PROTOCOL, Path(__file__), ROOT / 'tests/test_cassette_exception.py',
            ROOT / 'tools/e3_perturbation.py', ROOT / 'tools/template_bank_hypothesis_sim.py',
            *sorted(E3_ROOT.glob('e3_*.json'))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=OUTPUT)
    folder = parser.parse_args().base / 'mechanism'
    if folder.exists():
        parser.error('use a fresh output root')
    sources = verify_prior()
    alphabet, rom, programs = frozen()
    desired = [item['first'] for item in programs]
    if desired != [46, 20] or any((item['row'], item['correction'], item['base']) != (2796, 57, 58) for item in programs):
        raise ValueError('different compilation pair')
    curves = measurements()
    choices, fits = calibrate(curves, desired)
    paths = list(detectors(curves, programs, choices))
    settings = [dict(path=name, **asdict(setting), origin_hz=setting.frequencies()[0], threshold_mv=threshold,
                     fit_margin_mv=margin) for name, (setting, threshold, margin) in choices.items()]
    files = {'programs': programs, 'settings': settings, 'family': list(family_audit(curves, desired, fits)),
             'tones': list(tone_table(paths, choices, programs, alphabet)), 'truth': list(challenges(rom, programs, paths)),
             'previous': [prior_check(rom)]}
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / (name + '.csv'), records)
    manifest = dict(inputs={str(path.relative_to(ROOT)): file_hash(path) for path in sources},
                    outputs={name + '.csv': file_hash(folder / (name + '.csv')) for name in files},
                    addresses=COUNT, candidates=len(fits), acquisition_samples=SAMPLES, sample_hz=RATE)
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('frozen prior, physical configurations and responses', len(sources), len(fits), len(files['tones']))
    print('previous', files['previous'][0])
    for setting in settings:
        print(setting)
    print('return passes with hindsight', sum(row['oracle_pass'] for row in files['family']))


if __name__ == '__main__':
    main()