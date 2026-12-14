"""R45. Independent clock replay after the first-cycle bound failed.

Test the frozen R42/R43 rotating byte, long carry and matrix programs using
three fresh streams at 0.5 and 0.25 us RMS, new seeds 20266514/614/714 + 0..2.
Use each R44 edge model plus a hypothetical free-running source gated at
whole cycles. Require the same per-case word, triple and carry-stratum screens.
Check the average model against the original executor on the same operands.
"""

import argparse
from pathlib import Path

import numpy as np

from analysis.cassette_clock_bounds import METHODS, contributions
from analysis.cassette_columns import PROTOCOL
from analysis.cassette_composition import carry_depth
from analysis.cassette_execution_study import BASE, ROOT, carry_reference, operands, record, truth
from analysis.cassette_four_programs import compile_four
from analysis.cassette_four_slots import banks
from analysis.cassette_four_study import four_sources
from analysis.cassette_mixer_study import OUTPUT
from analysis.cassette_tail_archive import archive
from simulations.cassette_clock import fundamental
from simulations.cassette_four_level import Mode, adder, decode, simulate
from simulations.cassette_gate import HISTORY
from simulations.cassette_relational import phasor_noise


START = {'add': 20266514, 'carry': 20266614, 'matrix': 20266714}
VARIANTS = (*METHODS, 'periodic')
JITTER = (.5, .25)


def coefficients(bank, settings, template):
    periodic = np.empty((4, 3, 2), complex)
    for row in bank.commands:
        if row['path'] == 'plate':
            index = row['turn'], row['slot'], row['bit']
            periodic[index] = fundamental(row['period'], row['high'], row['delay'])
    plate = [row for row in settings if row['path'] == 'plate' and row['window'] == bank.window]
    weights = np.array([row['gain'] * np.exp(1j * np.deg2rad(row['phase_deg'])) for row in plate])
    tables, indices = [], []
    for index, terms in contributions(bank, settings, template):
        raw = bank.lanes[index].taps[:2] / weights
        terms['periodic'] = raw[:, None, :, None] * periodic
        tables.append(np.stack([terms[key] for key in VARIANTS]))
        indices.append(index)
    return np.array(indices), np.stack(tables, axis=-1)


def replay(plan, digits, bank, coefficients_by_path, seed):
    paths, tables = coefficients_by_path
    lanes = [bank.lanes[index] for index in paths]
    count = HISTORY + len(plan.gates) * len(digits)
    random = np.random.default_rng(seed)
    gains = random.uniform(.9, 1.1, (count, 3, 1))
    angles = 2j * np.pi * bank.frequency * 1e-6 * random.standard_normal((count, 3, 1))
    drive = gains * np.exp(angles * np.array(JITTER))
    noise = phasor_noise(random, count, bank.quiet)
    shape = (len(JITTER), len(VARIANTS), len(paths))
    registers = np.zeros((plan.start + 2 * len(plan.gates), *shape), dtype=bool)
    registers[1] = True
    words = np.zeros((len(digits), len(plan.outputs), *shape), dtype=np.uint16)
    carries = np.zeros((len(digits), len(plan.gates), *shape), dtype=bool)
    scale = np.array([lane.axis / lane.cutoff for lane in lanes])
    decay = np.array([lane.decay for lane in lanes])
    residual = np.zeros(shape, complex)

    def read(index, bits):
        nonlocal residual
        current = residual + noise[index]
        residual = residual * decay
        for slot, selected in enumerate(bits):
            table = tables[:, :, index % 4, slot]
            factor = drive[index, slot, :, None, None]
            current += np.where(selected, table[:, 0, 1], table[:, 0, 0]) * factor
            residual += np.where(selected, table[:, 1, 1], table[:, 1, 0]) * factor
        return (scale * (-1j) ** (index % 4) * current).real

    for index, bits in enumerate(random.integers(2, size=(HISTORY, 3))):
        read(index, bits)
    for word, values in enumerate(digits):
        for value, inputs in zip(values, plan.inputs):
            for shift, address in enumerate(inputs):
                registers[address] = (value >> shift) & 1
        for step, sources in enumerate(plan.gates):
            sample = read(HISTORY + word * len(plan.gates) + step, registers[list(sources)])
            output = plan.start + step * 2
            registers[output], registers[output + 1] = decode(sample)
            carries[word, step] = registers[output + 1]
        for output, bits in enumerate(plan.outputs):
            for shift, address in enumerate(bits):
                words[word, output] |= registers[address].astype(np.uint16) << shift
    modes = [Mode('test', jitter=value) for value in JITTER]
    baseline = simulate(plan, digits, bank, modes, seed)
    np.testing.assert_array_equal(words[:, :, :, 0], baseline.words[..., paths])
    np.testing.assert_array_equal(carries[:, :, :, 0], baseline.carries[..., paths])
    return words, carries


def evaluate(task, plan, bank, model, seed):
    digits = operands(task, seed)
    words, carries = replay(plan, digits, bank, model, seed + 10000)
    correct = (words == truth(task, digits)[:, :, None, None, None]).all(axis=1)
    exact = correct.mean(axis=0)
    minimum = np.ones_like(exact)
    if task == 'matrix':
        depth = carry_depth(task, digits)
    else:
        depth, groups, totals = carry_reference(*digits.T)
        result = ((words[:, 0, None] >> np.arange(8)[None, :, None, None, None]) & 1) + 2 * carries
        bits = result == totals[:, :, None, None, None]
        minimum = np.minimum.reduce([bits[groups == label].mean(axis=0) for label in np.unique(groups)])
    strata = np.minimum.reduce([correct[depth == length].mean(axis=0) for length in np.unique(depth)
                                if np.count_nonzero(depth == length) >= 16])
    for point in np.ndindex(exact.shape):
        jitter, method, index = point
        weakest = min(minimum[point], strata[point])
        yield dict(window=bank.window, task=task, seed=seed, rms_us=JITTER[jitter], method=VARIANTS[method],
                   **bank.labels[model[0][index]], words=len(digits), exact=exact[point], weakest=weakest,
                   errors=int(round((1 - exact[point]) * len(digits))),
                   passed=bool(exact[point] >= .99 and weakest >= .95))


def summarize(rows):
    groups = {}
    for row in rows:
        key = tuple(row[name] for name in ('window', 'task', 'rms_us', 'method'))
        groups.setdefault(key, []).append(row)
    for (window, task, jitter, method), group in groups.items():
        yield dict(window=window, task=task, rms_us=jitter, method=method, cases=len(group),
                   passes=sum(row['passed'] for row in group), errors=sum(row['errors'] for row in group),
                   worst_exact=min(row['exact'] for row in group), weakest=min(row['weakest'] for row in group))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'startup')
    output = parser.parse_args().output
    paths, settings, hashes = banks()
    _, templates, _, _, _ = archive(OUTPUT)
    rows = []
    for bank in paths:
        model = coefficients(bank, settings, templates[bank.window])
        for task, start in START.items():
            plan = compile_four(task) if task == 'matrix' else adder()
            for seed in range(start, start + 3):
                rows.extend(evaluate(task, plan, bank, model, seed))
    summary = list(summarize(rows))
    extra = four_sources() + [Path(__file__), PROTOCOL, ROOT / 'analysis/cassette_four_programs.py',
                              ROOT / 'analysis/cassette_clock_bounds.py', ROOT / 'analysis/cassette_composition.py',
                              ROOT / 'analysis/cassette_columns.py']
    record(output, {'cases.csv': rows, 'summary.csv': summary}, hashes, extra=extra, starts=START, protocol=__doc__)
    for row in summary:
        print(*[row[key] for key in ('window', 'task', 'rms_us', 'method', 'passes', 'errors')],
              round(row['worst_exact'], 5))


if __name__ == '__main__':
    main()