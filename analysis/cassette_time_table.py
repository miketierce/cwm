"""R102. One prior bit chooses a single projection of two independently supplied signs."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_commutation import check
from analysis.cassette_gap_programs import JITTER, summarize
from analysis.cassette_gap_study import LIMIT, METHOD, ROOT, save
from analysis.cassette_return import BASE, WINDOWS, archives, experiment, responses
from analysis.cassette_return_programs import stream_sources
from analysis.cassette_stagger import PROTOCOL as STAGGER_PROTOCOL, SPACING
from simulations.cassette_clock import TICKS_PER_US
from simulations.cassette_relational import phasor_noise
from simulations.cassette_residual import PAIRS


PROTOCOL = ROOT / 'docs/CASSETTE_TIME_TABLE_PROTOCOL.md'
SEEDS = (20269914, 20269915, 20269916)
MODES = ('addressed', 'early', 'late', 'swap', 'no_first', 'no_second')
LENGTH = 4


def programs(seed):
    codes = np.array(list(np.ndindex(*([4] * LENGTH))))
    order = np.random.default_rng(seed).permutation(len(codes) * 2)
    return codes[order // 2], order & 1


def reference(codes, initial):
    outputs = np.empty_like(codes, dtype=bool)
    state = initial.astype(bool)
    for index, code in enumerate(codes.T):
        state = np.choose(code, (False, ~state, state, True))
        outputs[:, index] = state
    return outputs


class Addressed:
    """Six possible response coefficients, only the armed sample reaches the comparator."""

    def __init__(self, models):
        self.now, self.old = [np.stack([getattr(model, key)[:, :, 0] for model in models], axis=-1)
                              for key in ('current', 'previous')]
        self.ratio = np.array([item.ratio for item in models])
        self.motion = np.zeros_like(self.now[:, :, 0, 0])
        self.channels = np.arange(len(models))

    def pulse(self, position, symbol, launch):
        return (self.now[:, :, position, symbol] * launch, self.old[:, :, position, symbol] * launch)

    def excite(self, signs, drive):
        residual, older = self.pulse(0, signs[0], drive[0])
        current, later = self.pulse(1, signs[1], drive[1])
        self.field = self.motion + residual + current
        self.motion = self.motion * self.ratio + older + later

    def read(self, address, placement, axis, noise):
        selected = address.astype(int)
        raw = self.field[selected, placement[selected], self.channels]
        return (raw * axis[selected]).real + noise[selected]


def disturbances(bank, seed, length, jitter, bounded):
    rng = np.random.default_rng(seed + 10000)
    shape = (length, 2)
    amplitude = rng.uniform(.9, 1.1, shape)
    timing = rng.standard_normal(shape) * jitter
    noise = phasor_noise(rng, shape, bank.quiet).real
    if bounded:
        timing = timing.clip(-LIMIT, LIMIT)
        noise = noise.clip(-3 * bank.quiet, 3 * bank.quiet)
    drive = amplitude * np.exp(2j * np.pi * bank.frequency * 1e-6 * timing)
    axis = np.exp(1j * np.deg2rad(rng.choice([-2., 0., 0., 2.], shape)))
    return drive, rng.integers(3, size=shape), axis, noise


def execute(models, codes, preset, draws, mode):
    field = Addressed(models)
    drive, places, axes, noise = draws
    gains = np.array([mode != 'no_first', mode != 'no_second'])
    outcomes = np.empty((2, *codes.shape, len(models)), bool)
    tick = 0
    for index, program in enumerate(codes):
        flags = np.broadcast_to(np.array([preset[index], 1 - preset[index]])[:, None], (2, len(models))).astype(bool)
        for bit, code in enumerate(program):
            if mode in ('early', 'late'):
                selected = np.full_like(flags, mode == 'late')
            else:
                selected = flags ^ (mode == 'swap')
            field.excite(PAIRS[code], drive[tick] * gains)
            flags = field.read(selected, places[tick], axes[tick], noise[tick]) > 0
            outcomes[:, index, bit] = flags
            tick += 1
    return outcomes


def trials(bank, samples, models, seed, jitter, bounded):
    codes, initial = programs(seed)
    expected = reference(codes, initial)
    other = reference(codes, 1 - initial)
    survives = np.logical_and.accumulate((codes == 1) | (codes == 2), axis=1)
    np.testing.assert_array_equal(expected ^ other, survives)
    draws = disturbances(bank, seed, codes.size, jitter, bounded)
    for mode in MODES:
        output, twin = execute(models, codes, initial, draws, mode)
        incoming = np.empty_like(output)
        incoming[:, 0] = initial[:, None]
        incoming[:, 1:] = output[:, :-1]
        local = PAIRS[codes[:, :, None], (~incoming).astype(int)]
        wrong = output != expected[:, :, None]
        inherited = wrong & (output == local)
        effect = (output ^ twin) != survives[:, :, None]
        for path in ('plate', 'filter'):
            subset = np.array([(sample.edge == 'filter') == (path == 'filter') for sample in samples])
            mismatch = wrong[..., subset]
            yield dict(seed=seed, mode=mode, path=path, regime='bounded' if bounded else 'rms',
                       rms_us=None if bounded else jitter, stages=mismatch.size, programs=mismatch[:, -1].size,
                       errors=mismatch.sum(), inherited=inherited[..., subset].sum(), finals=mismatch[:, -1].sum(),
                       twin_errors=(twin[..., subset] != other[:, :, None]).sum(),
                       influence_errors=effect[..., subset].sum(), influence_final=effect[:, -1, subset].sum(),
                       **{name: mismatch[codes == key].sum() for key, name in enumerate(('clear', 'toggle', 'hold', 'set'))})


def ledger(bank, methods, rate):
    clock = methods['plate'][METHOD]
    width = bank.timing['probe']
    gap = SPACING - width
    gate = check(clock, gap, True, 32, LIMIT)
    early, late = (value[0] + SPACING + width for value in WINDOWS.values())
    sample = int(np.ceil(TICKS_PER_US * 1e6 / rate))
    spare = (480 + early - late - 4) * clock.period - 2 * sample
    return dict(cycles=480, width=width, gap=gap, early=early, late=late, decision_ticks=spare,
                decision_us=spare / TICKS_PER_US, stage_ms=480e3 / bank.frequency,
                readouts=1, launches=2, comparator=1, feedback_bits=1, shared_ok=gate['shared_ok'],
                independent_ok=gate['independent_ok'], spare_ticks=gate['spare_ticks'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'table')
    output = parser.parse_args().output
    bank, samples, methods, hashes, rate, clocks, _ = experiment()
    windows = [value[0] for value in WINDOWS.values()]
    models = list(responses(bank, samples, methods, clocks, archives()['later'], windows, SPACING))
    cases = [row for seed, (jitter, bounded) in product(SEEDS, ((.25, True), (JITTER[0], False), (JITTER[1], False)))
             for row in trials(bank, samples, models, seed, jitter, bounded)]
    summary = list(summarize(cases, ('path', 'mode', 'regime', 'rms_us')))
    timing = ledger(bank, methods, rate)
    files = {'cases.csv': cases, 'summary.csv': summary, 'timing.csv': [timing]}
    save(output, files, hashes, stream_sources() + [Path(__file__), ROOT / 'analysis/cassette_stagger.py',
                                                   STAGGER_PROTOCOL, PROTOCOL], seeds=SEEDS, spacing=SPACING)
    print(timing)
    for row in summary:
        if row['mode'] == 'addressed' or row['path'] == 'plate' and row['rms_us'] == .25:
            print(row['path'], row['rms_us'] or 'bounded', row['mode'], 'wrong/total, inherited, finals, twin, map',
                  *[row[key] for key in ('errors', 'stages', 'inherited', 'finals', 'twin_errors', 'influence_errors')])


if __name__ == '__main__':
    main()