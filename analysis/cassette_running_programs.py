"""R48. Execute the frozen arithmetic on running and restarted clock models."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from analysis.cassette_composition import carry_depth
from analysis.cassette_continuous_study import BASE, ROOT, load, save
from analysis.cassette_execution_study import carry_reference, operands, truth
from analysis.cassette_four_programs import compile_four
from simulations.cassette_continuous import METHODS
from simulations.cassette_four_level import adder, decode
from simulations.cassette_gate import HISTORY
from simulations.cassette_relational import phasor_noise


START = {'add': 20266814, 'carry': 20266914, 'matrix': 20267014}
JITTER = (.5, .25)
CONTROLS = ('broken', 'early_off', 'carry_off')
ARMS = METHODS + ('negative_low', 'negative_high') + CONTROLS


def tables(observations, arms):
    maps = []
    for arm in arms:
        method = arm if arm in METHODS else 'center_polarity' if arm.startswith('negative_') else 'center_periodic'
        terms = np.stack([sample.maps[method] for sample in observations], axis=-1)
        if arm.startswith('negative_'):
            sign = 1 if arm == 'negative_high' else -1
            terms[..., 0, :] *= (1 + sign * .01) * np.exp(1j * np.deg2rad(2 * sign))
        elif arm == 'early_off':
            terms[:, :, 0] = 0.
        elif arm == 'broken':
            terms[:] = 0.
            for index, sample in enumerate(observations):
                terms[0, :, 2, :, index] = (.02 * sample.lane.cutoff * 1j ** np.arange(4)[:, None]
                                           * np.array([-1., 1.]))
        elif arm not in METHODS and arm != 'carry_off':
            raise ValueError('unknown clock variant')
        maps.append(terms)
    return np.stack(maps)


class RunningField:
    """Clock all paths on paired draws. No reference answer is available to this class."""

    def __init__(self, bank, observations, terms, length, seed, jitter=JITTER):
        self.terms = terms
        self.shape = (len(jitter), len(terms), len(observations))
        self.scale = np.array([sample.lane.axis / sample.lane.cutoff for sample in observations])
        self.decay = np.array([sample.lane.decay for sample in observations])
        self.state = np.zeros(self.shape, complex)
        self.tick = 0
        random = np.random.default_rng(seed)
        size = (length + HISTORY, 3, 1)
        amplitude = random.uniform(.9, 1.1, size)
        phase = 2j * np.pi * bank.frequency * 1e-6 * random.standard_normal(size)
        self.drive = amplitude * np.exp(phase * np.asarray(jitter))
        self.noise = phasor_noise(random, size[0], bank.quiet)
        for bits in random.integers(2, size=(HISTORY, 3)):
            self.read(bits)

    def idle(self):
        self.state *= self.decay
        self.tick += 1

    def read(self, bits, missing=None, reference=1.):
        turn = self.tick % 4
        value = self.state + self.noise[self.tick]
        self.state = self.state * self.decay
        for slot, bit in enumerate(bits):
            response = self.terms[:, :, turn, slot]
            drive = self.drive[self.tick, slot, :, None, None]
            if missing is not None:
                drive = drive * (missing != slot)
            value += np.where(bit, response[:, 0, 1], response[:, 0, 0]) * drive
            self.state += np.where(bit, response[:, 1, 1], response[:, 1, 0]) * drive
        self.tick += 1
        return (reference * self.scale * (-1j) ** turn * value).real


def execute(plan, digits, field, arms=ARMS):
    registers = np.zeros((plan.start + 2 * len(plan.gates), *field.shape), dtype=bool)
    registers[1] = True
    carries = np.empty((len(digits), len(plan.gates), *field.shape), dtype=bool)
    words = np.zeros((len(digits), len(plan.outputs), *field.shape), dtype=np.uint16)
    accept = np.array([name != 'carry_off' for name in arms])[:, None]
    for word, values in enumerate(digits):
        for value, sources in zip(values, plan.inputs):
            for shift, address in enumerate(sources):
                registers[address] = (value >> shift) & 1
        for step, sources in enumerate(plan.gates):
            total, carry = decode(field.read(registers[list(sources)]))
            destination = plan.start + 2 * step
            registers[destination] = total
            registers[destination + 1] = carry & accept
            carries[word, step] = registers[destination + 1]
        for output, sources in enumerate(plan.outputs):
            for shift, address in enumerate(sources):
                words[word, output] |= registers[address].astype(np.uint16) << shift
    return words, carries


def score(task, digits, words, carries):
    correct = (words == truth(task, digits)[:, :, None, None, None]).all(axis=1)
    exact = correct.mean(axis=0)
    minimum = np.ones_like(exact)
    if task == 'matrix':
        depth = carry_depth(task, digits)
    else:
        depth, groups, counts = carry_reference(*digits.T)
        bits = ((words[:, 0, None] >> np.arange(8)[None, :, None, None, None]) & 1) + 2 * carries
        matched = bits == counts[:, :, None, None, None]
        minimum = np.minimum.reduce([matched[groups == number].mean(axis=0) for number in np.unique(groups)])
    strata = np.minimum.reduce([correct[depth == size].mean(axis=0) for size in np.unique(depth)
                                if np.count_nonzero(depth == size) >= 16])
    return exact, np.minimum(minimum, strata)


def trials(bank, observations):
    terms = tables(observations, ARMS)
    for task, start in START.items():
        plan = compile_four(task) if task == 'matrix' else adder()
        for seed in range(start, start + 3):
            digits = operands(task, seed)
            frames = len(digits) * len(plan.gates)
            field = RunningField(bank, observations, terms, frames, seed + 10000)
            words, carries = execute(plan, digits, field)
            exact, weakest = score(task, digits, words, carries)
            for point in np.ndindex(exact.shape):
                jitter, variant, index = point
                sample = observations[index]
                yield dict(window=bank.window, edge=sample.edge, capture=sample.capture, tail=sample.tail,
                           task=task, seed=seed, rms_us=JITTER[jitter], arm=ARMS[variant], words=len(digits),
                           errors=int(round((1 - exact[point]) * len(digits))), exact=exact[point],
                           weakest=weakest[point], passed=bool(exact[point] >= .99 and weakest[point] >= .95))


def summary(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[key] for key in ('window', 'edge', 'task', 'rms_us', 'arm'))].append(row)
    for (window, edge, task, jitter, arm), group in groups.items():
        yield dict(window=window, edge=edge, task=task, rms_us=jitter, arm=arm, cases=len(group),
                   passed=sum(row['passed'] for row in group), words=sum(row['words'] for row in group),
                   errors=sum(row['errors'] for row in group), worst_exact=min(row['exact'] for row in group),
                   weakest=min(row['weakest'] for row in group))


def program_sources():
    return [Path(__file__), ROOT / 'analysis/cassette_four_programs.py', ROOT / 'analysis/cassette_columns.py',
            ROOT / 'analysis/cassette_composition.py', ROOT / 'docs/CASSETTE_PACKING_PROTOCOL.md']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'programs')
    output = parser.parse_args().output
    paths, hashes = load()
    rows = [row for bank, observations, _ in paths for row in trials(bank, observations)]
    totals = list(summary(rows))
    save(output, {'cases.csv': rows, 'summary.csv': totals}, hashes, program_sources(), starts=START, rms_us=JITTER)
    for row in totals:
        if row['rms_us'] == .5 and row['arm'] in ('restart', 'center_periodic', 'center_polarity'):
            print(row['window'], row['edge'], row['task'], row['arm'], row['passed'], '/', row['cases'],
                  row['errors'], 'errors', round(row['worst_exact'], 6))


if __name__ == '__main__':
    main()