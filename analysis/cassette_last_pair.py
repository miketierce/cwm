"""R92. Can the last two ordinary R89 launches return the written sign without KXY?"""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_phase_write import CYCLE, HOME, JITTER, PHASE, SLOTS
from analysis.cassette_state_path import (
    BASE, JOINT, LENGTH, ROOT, SEEDS, circulate, compute, experiment, maps, prepare, save, sources, synchronize, unpack,
)
from simulations.cassette_phase_ring import Ring


PROTOCOL = ROOT / 'docs/CASSETTE_LAST_PAIR_PROTOCOL.md'
WAYS = ('intact', 'pair', 'first_only', 'last_only')
END = 4 + 3 * len(HOME)


def pair_sources():
    return sources() + [Path(__file__), PROTOCOL]


def identity():
    mapping = maps()
    for start, payload in product(range(8), (0, 1)):
        position = PHASE[start]
        for symbol in HOME[:-1]:
            position = mapping[symbol][position]
        control, first, second = unpack(CYCLE[position])
        last = int(not second) ^ int(position & 1) ^ (1 - payload)
        if not control or (int(first) == last) != payload:
            raise ValueError('no differential relation')
        yield dict(start=start, payload=payload, before=CYCLE[position], first=int(first), last=last)


class LatePair(Ring):
    """Record actual C choices and independent late-window contributions for scoring only."""

    def alternatives(self, first, second, carry):
        tick = self.field.tick
        offset = (tick - 3) % SLOTS
        if offset not in (END - 2, END - 1):
            return super().alternatives(first, second, carry)
        field = self.field
        if offset == END - 2:
            self.first = carry.copy()
            self.prior = field.state[:, 2, JOINT].copy() * field.ratio
        else:
            self.last = carry.copy()
            place = field.positions[tick, 2, JOINT]
            old = field.state[place, 2, JOINT]
            newest = np.zeros_like(old)
            for slot, bit in enumerate((first, second, carry)):
                terms = field.terms[slot, :, 0, place, 2]
                newest += np.where(bit, terms[1], terms[0]) * field.drive[tick, slot, :, None]
            previous = old - self.prior[place]
            signal = np.stack((newest + old, newest + previous, previous, newest))
            self.late = (signal * field.axes[tick, 2, JOINT]).real + field.noise[tick, 2].real
        return super().alternatives(first, second, carry)


def campaign(bank, samples, rate, clocks, gaps, seed, bounded):
    level = samples[0].lane.cutoff
    receiver = LatePair(bank, rate, clocks, gaps, LENGTH, seed, level, bounded)
    state = prepare(receiver, unpack(seed % 8))
    observed, votes, desired = [], [], []
    for code in np.random.default_rng(seed).permutation(256):
        left, right = int(code >> 4), int(code & 15)
        payload = compute(receiver, left, right)[0][-1]
        written = synchronize(receiver, state, final_bit=~payload)
        observed.append(receiver.late)
        votes.append(payload)
        desired.append(receiver.first == receiver.last)
        state = circulate(receiver, written[0])[0]
    magnitudes = abs(np.stack(observed, axis=1))
    same = np.stack(desired)
    requested = np.stack(votes)
    for path in ('plate', 'filter'):
        models = np.array([(sample.edge == 'filter') == (path == 'filter') for sample in samples])
        for jitter, rms in enumerate(JITTER[:1] if bounded else JITTER):
            correct = same[:, jitter][:, models]
            target = requested[:, jitter][:, models]
            for mode, signals in zip(WAYS, magnitudes):
                values = signals[:, jitter][:, models]
                read = values > level
                yield dict(path=path, regime='bounded' if bounded else 'rms', rms_us=None if bounded else rms,
                           seed=seed, mode=mode, decisions=values.size, agreements=correct.sum(),
                           encoding_errors=(correct != target).sum(), errors=(read != correct).sum(),
                           versus_vote=(read != target).sum(), same_min_mv=values[correct].min(),
                           same_max_mv=values[correct].max(), different_min_mv=values[~correct].min(),
                           different_max_mv=values[~correct].max())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'original')
    output = parser.parse_args().output
    mapping = list(identity())
    bank, samples, _, hashes, rate, clocks, gaps = experiment()
    cases = [row for seed, bounded in product(SEEDS, (False, True))
             for row in campaign(bank, samples, rate, clocks, gaps, seed, bounded)]
    save(output, {'cases.csv': cases, 'identity.csv': mapping}, hashes, pair_sources(), seeds=SEEDS, ways=WAYS,
         slots=LENGTH, level_mv=samples[0].lane.cutoff)
    for row in cases:
        if row['mode'] == 'intact' and row['path'] == 'plate':
            print(row['seed'], row['rms_us'] or 'bounded', 'encoding errors/late errors, same min/max, different min/max',
                  *[round(row[key], 2) for key in ('encoding_errors', 'errors', 'same_min_mv', 'same_max_mv',
                                                  'different_min_mv', 'different_max_mv')])


if __name__ == '__main__':
    main()