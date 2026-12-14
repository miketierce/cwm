"""R96-R97. An unread released pulse and an arriving symbol condition the next actual load."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_mixed_bounds import BASE, ROOT, SEEDS, experiment, packets, save, sources
from analysis.cassette_phase_write import compute, rings, summarize, totals, vote
from analysis.cassette_winner import JOINT
from simulations.cassette_residual import decide


PROTOCOL = ROOT / 'docs/CASSETTE_LATE_INVERT_PROTOCOL.md'
OPERATIONS = ('equal', 'early_xor', 'late_xor')
CONTROLS = ('no_first', 'no_second', 'clear', 'digital')
COUNT = 512
SPAN = 6


class Port:
    """At the gap only the complex motion crosses from one symbol to the next."""

    def __init__(self, receiver, models, coast, turn=0):
        self.receiver = receiver
        self.current = np.stack([item.current[:, turn] for item in models], axis=-1)
        self.pending = None
        field = receiver.field
        if receiver.split:
            self.history = np.zeros((3, *receiver.shape), complex)
            self.echo = np.stack([item.previous[:, turn] for item in models], axis=-1)
            self.ratio = np.array([item.ratio for item in models])
        else:
            self.history = field.state[:, :, JOINT]
            self.echo = field.terms[2, :, 1].transpose(1, 2, 0, 3)
            self.coast = coast
            self.ratio = field.ratio

    def pulse(self, port, bit, gain):
        field = self.receiver.field
        drive = gain * field.drive[field.tick, port + 1, :, None]
        values = self.current[:, port]
        present = np.where(bit, values[:, 1, None], values[:, 0, None]) * drive
        if self.receiver.split:
            taps = self.echo[:, port]
            echo = np.where(bit, taps[:, 1, None], taps[:, 0, None]) * drive
        else:
            taps = self.echo
            echo = np.where(bit, taps[:, :, 1, None], taps[:, :, 0, None]) * drive
            if port == 0:
                echo *= self.coast
        return present, echo

    def start(self, bit, gain=1.):
        if self.pending is not None:
            raise ValueError('unread first pulse')
        self.pending = self.pulse(0, bit, gain)

    def finish(self, symbol, gain=1., clear=False, threshold=None):
        if self.pending is None:
            raise ValueError('no packet')
        field = self.receiver.field
        tick = field.tick
        released, old = self.pending
        self.pending = None
        if clear:
            self.history.fill(0.)
            released.fill(0.)
            old.fill(0.)
        present, new = self.pulse(1, symbol, gain)
        prior = self.history if self.receiver.split else self.history[:, 1]
        place = field.positions[tick, 1, JOINT]
        axis = field.axes[tick, 1, JOINT]
        value = (axis * (prior[place] + released[place] + present[place])).real + field.noise[tick, 1].real
        self.history[:] = self.history * self.ratio + old + new
        if self.receiver.split:
            self.history *= self.ratio ** (SPAN - 1)
        field.tick += 1
        return decide(value, self.receiver.level if threshold is None else threshold), value


def stimuli(seed):
    random = np.random.default_rng(seed)
    order = random.permutation(COUNT)
    return order >> 5, (order >> 1) & 15, order & 1, random.integers(2, size=COUNT)


def hardware(bank, samples, methods, rate, clocks):
    models = list(packets(bank, samples, methods, rate, clocks))
    spacing = bank.timing['probe'] + bank.timing['wait']
    coast = np.array([sample.lane.decay ** (spacing / bank.timing['frame']) for sample in samples])
    pole = next(model for model, sample in zip(models, samples) if sample.edge == 'filter' and sample.tail == 1.)
    return models, coast, pole


def run(port, data, mode):
    receiver = port.receiver
    register = np.zeros(receiver.shape, bool)
    history = []
    for left, right, symbol, candidate in zip(*data):
        result = compute(receiver, int(left), int(right))[0][-1]
        port.start(result ^ (mode == 'early_xor'), float(mode != 'no_first'))
        enable, signal = port.finish(int(symbol) ^ (mode == 'late_xor'), float(mode != 'no_second'), mode == 'clear')
        if mode == 'digital':
            enable = result == symbol
        output, branch = vote(receiver, enable, 0, register, bool(candidate))
        history.append((result, enable, branch, register, output, signal))
        register = output
    return tuple(np.stack(items) for items in zip(*history))


def counts(data, mode, history):
    left, right, symbol, candidate = data
    result, enable, mixed, incoming, observed, _ = history
    xor = mode in ('early_xor', 'late_xor')
    parity = np.unpackbits((right & ~left).astype(np.uint8)[:, None], axis=1).sum(axis=1) % 2
    request = (parity == symbol) ^ xor
    source = np.maximum.accumulate(np.where(request, np.arange(1, len(request) + 1), 0))
    expected = np.r_[0, candidate][source]
    np.testing.assert_array_equal(incoming[1:], observed[:-1])
    local = np.where(enable, candidate[:, None, None], incoming)
    intended = np.where(request[:, None, None], candidate[:, None, None], incoming)
    errors = observed != expected[:, None, None]
    return dict(vote_errors=result != parity[:, None, None], requests=np.broadcast_to(request[:, None, None], enable.shape),
                enabled=enable, packet_errors=enable != ((result == symbol[:, None, None]) ^ xor),
                wrong_enable=enable != request[:, None, None], branch_errors=mixed != enable,
                local_errors=observed != local, inherited=errors & (observed == intended), wrong=errors,
                changed=incoming != observed)


def campaign(bank, samples, rate, clocks, gaps, hardware_set, seed, bounded):
    models, coast, pole = hardware_set
    data = stimuli(seed)
    cases, examples = [], []
    for receiver, paths in rings(bank, samples, rate, clocks, gaps, COUNT * SPAN, seed, bounded):
        for mode in OPERATIONS + CONTROLS:
            lane = receiver.fork()
            port = Port(lane, [pole] if lane.split else models, coast)
            trace = run(port, data, mode)
            if lane.field.tick != COUNT * SPAN:
                raise ValueError('slot count changed')
            scores = counts(data, mode, trace)
            aggregate = {key: values.sum(axis=0) for key, values in scores.items()}
            aggregate['instructions'] = np.full(lane.shape, COUNT)
            cases.extend(totals(aggregate, paths, bounded, seed=seed, mode=mode))
            if not bounded and 'plate' in paths and mode in OPERATIONS:
                for jitter, rms in enumerate((.25, .5)):
                    for index in np.flatnonzero((scores['wrong_enable'][:, jitter] & paths['plate']).any(axis=1)):
                        affected = scores['wrong_enable'][index, jitter] & paths['plate']
                        model = int(np.argmax(affected))
                        key = index, jitter, model
                        examples.append(dict(seed=seed, mode=mode, rms_us=rms, index=index, model=model,
                                             **{name: part[index] for name, part in zip(('left', 'right', 'symbol', 'candidate'), data)},
                                             vote=trace[0][key], observed_mv=trace[-1][key], request=scores['requests'][key],
                                             enabled=trace[1][key], before=trace[3][key], after=trace[4][key],
                                             local_packet=scores['packet_errors'][key], affected=affected.sum()))
    return cases, examples


def load_sources():
    return sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_mixed_bounds.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'load')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks, gaps = experiment()
    hardware_set = hardware(bank, samples, methods, rate, clocks)
    cases, examples = [], []
    for seed, bounded in product(SEEDS, (True, False)):
        data, records = campaign(bank, samples, rate, clocks, gaps, hardware_set, seed, bounded)
        cases.extend(data)
        examples.extend(records)
    summary = list(summarize(cases, ('mode', 'path', 'regime', 'rms_us')))
    files = {'cases.csv': cases, 'summary.csv': summary, 'errors.csv': examples}
    save(output, files, hashes, load_sources(), seeds=SEEDS, commands=COUNT, slots_per_command=SPAN, arm='joint')
    for row in summary:
        if row['path'] == 'plate' or row['mode'] == 'late_xor':
            print(row['path'], row['rms_us'] or 'bounded', row['mode'], 'N/producer/packet/enable/consumer/inherited/wrong',
                  *[row[key] for key in ('instructions', 'vote_errors', 'packet_errors', 'wrong_enable',
                                        'local_errors', 'inherited', 'wrong')])


if __name__ == '__main__':
    main()