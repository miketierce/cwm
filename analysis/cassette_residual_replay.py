"""R97. Replay both XOR codes on matched adverse producer pulses and consumer state."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_residual_load import (
    BASE, COUNT, JOINT, OPERATIONS, SPAN, Port, compute, experiment, hardware, load_sources, run, save, stimuli, vote,
)
from simulations.cassette_gap_order import TRIPLES
from simulations.cassette_phase_ring import Ring
from simulations.cassette_residual import PAIRS


def corner(bank, sample, rate, clock, gap, packet, coast, row):
    """Run the serialized four triples from rest, then the two short releases, then the load."""
    turn = int(row['turn'])
    receiver = Ring(bank, rate, [clock], [gap], SPAN, 97, sample.lane.cutoff)
    field = receiver.field
    for index, taps in enumerate(('current', 'fitted')):
        pre = getattr(gap, taps)[:, turn][:, None]
        pair = getattr(clock, taps)[:, :, turn]
        field.terms[:, :, index, :, :, 0] = np.concatenate((pre, pair), axis=1).transpose(2, 3, 0, 1)
    gains = np.fromstring(row['gains'], sep=' ')
    phases = np.fromstring(row['phases'], sep=' ')
    drives = gains * np.exp(1j * phases)
    if len(drives) != 14 or abs(gains - 1.).max() > .1 + 1e-10 or abs(phases).max() > np.pi * bank.frequency * .5e-6 + 1e-10:
        raise ValueError('bad adverse drives')
    field.drive[:] = 1.
    field.drive[:4] = drives[:12].reshape(4, 3, 1)
    field.drive[4, 1:] = drives[12:, None]
    field.positions.fill(1)
    field.positions[4, 1, JOINT] = int(row['shift']) + 1
    field.noise.fill(0.)
    field.noise[4, 1] = int(row['direction']) * 3 * bank.quiet
    field.axes.fill(1.)
    field.axes[4, 1, JOINT] = np.exp(1j * np.deg2rad(float(row['axis_deg'])))
    field.errors.fill(0.)
    field.retain.fill(1.)
    receiver.rotation.fill(1.)
    codes = [int(code) for code in row['first_three']] + [int(row['triple'])]
    left, right, carry = TRIPLES[codes].T
    first, second = (int(bits @ (1 << np.arange(4))) for bits in (left, right))
    actual = compute(receiver, first, second)[0]
    np.testing.assert_array_equal(actual[:-1, 0, 0], carry[1:])
    payload = actual[-1]
    raw_pair = PAIRS[int(row['pair'])]
    np.testing.assert_array_equal(payload ^ (row['mode'] == 'xor'), raw_pair[0])
    return receiver, payload, int(raw_pair[1])


def challenge(bank, samples, rate, clocks, gaps, parts, histories):
    models, coast, _ = parts
    lookup = {(sample.edge, sample.capture, sample.tail): index for index, sample in enumerate(samples)}
    for row in histories:
        model = lookup[row['edge'], int(row['capture']), float(row['tail'])]
        receiver, payload, symbol = corner(bank, samples[model], rate, clocks[model], gaps[model], models[model], coast[model], row)
        identity = dict(edge=row['edge'], capture=row['capture'], tail=row['tail'], source=row['mode'],
                        triple=row['triple'], pair=row['pair'], turn=row['turn'])
        modes = ('equal',) if row['mode'] == 'equal' else OPERATIONS[1:]
        for mode, removal in product(modes, ('none', 'prior', 'first')):
            lane = receiver.fork()
            if removal == 'prior':
                lane.field.state.fill(0.)
            port = Port(lane, [models[model]], coast[model:model + 1], int(row['turn']))
            port.start(payload ^ (mode == 'early_xor'), float(removal != 'first'))
            limit = float(row['threshold_mv'])
            enabled, value = port.finish(symbol ^ (mode == 'late_xor'), threshold=limit)
            if mode != 'late_xor' and removal == 'none':
                np.testing.assert_allclose(value, float(row['observed_mv']), rtol=0, atol=1e-8)
            expected = bool((payload[0, 0] == symbol) ^ (mode != 'equal'))
            for candidate in (False, True):
                current = not candidate
                output, _ = vote(lane.fork(), enabled, 0, current, candidate)
                desired = candidate if expected else current
                yield dict(**identity, mode=mode, removal=removal, candidate=candidate, vote=int(payload[0, 0]),
                           symbol=symbol, expected=expected, enabled=bool(enabled[0, 0]), observed_mv=value[0, 0],
                           limit_mv=limit, margin_mv=(abs(value[0, 0]) - limit) * (1 if expected else -1),
                           output=bool(output[0, 0]), wrong=bool(output[0, 0] != desired))


def hidden(base, bank, samples, rate, clocks, gaps, parts):
    models, coast, _ = parts
    for row in rows(base / 'load/errors.csv', rms_us=.25):
        seed, mode, index = int(row['seed']), row['mode'], int(row['index'])
        receiver = Ring(bank, rate, clocks, gaps, COUNT * SPAN, seed, samples[0].lane.cutoff)
        data = tuple(item[:index + 1] for item in stimuli(seed))
        original = run(Port(receiver.fork(), models, coast), data, mode)
        data[-1][-1] ^= 1
        forced = run(Port(receiver.fork(), models, coast), data, mode)
        for position in (0, 1, 2, 3, 5):
            np.testing.assert_array_equal(original[position], forced[position])
        wrong = original[1][-1, 0] != (row['request'] == 'True')
        active = np.array([sample.edge != 'filter' for sample in samples]) & wrong
        if active.sum() != int(row['affected']):
            raise ValueError('different R96 packet failure')
        timing = np.angle(receiver.field.drive[index * SPAN + 4, 1:, 0]) * 1e6 / (2 * np.pi * bank.frequency)
        for model in np.flatnonzero(active):
            sample = samples[model]
            yield dict(seed=seed, index=index, mode=mode, edge=sample.edge, capture=sample.capture, tail=sample.tail,
                       vote=original[0][-1, 0, model], symbol=data[2][-1], first_us=timing[0], second_us=timing[1],
                       signal_mv=original[-1][-1, 0, model], enabled=original[1][-1, 0, model],
                       before=original[3][-1, 0, model], original=original[4][-1, 0, model],
                       alternate=forced[4][-1, 0, model], alternate_desired=data[-1][-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    bank, samples, methods, hashes, rate, clocks, gaps = experiment()
    parts = hardware(bank, samples, methods, rate, clocks)
    histories = rows(base / 'mixed/histories.csv', path='plate')
    cases = list(challenge(bank, samples, rate, clocks, gaps, parts, histories))
    examples = list(hidden(base, bank, samples, rate, clocks, gaps, parts))
    save(base / 'replay', {'cases.csv': cases, 'masked.csv': examples}, hashes, load_sources() + [Path(__file__)],
         histories=len(histories), earlier=['mixed/histories.csv', 'load/errors.csv'])
    for mode, removal in product(OPERATIONS, ('none', 'prior', 'first')):
        group = [row for row in cases if row['mode'] == mode and row['removal'] == removal]
        print(mode, removal, 'wrong register', sum(row['wrong'] for row in group), '/', len(group),
              'weakest', round(min(row['margin_mv'] for row in group), 5))
    print('masked', len(examples), 'uncovered with opposite candidate',
          sum(row['alternate'] != row['alternate_desired'] for row in examples))


if __name__ == '__main__':
    main()