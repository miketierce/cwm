"""R50. Select a complete train inside low intervals, without retiming a HIGH tick."""

import argparse
from itertools import product
from pathlib import Path

import numpy as np

from analysis.cassette_continuous_study import BASE, ROOT, load, save
from simulations.cassette_clock import TICKS_PER_US


PROTOCOL = ROOT / 'docs/CASSETTE_COMMUTATION_PROTOCOL.md'
RUNNING = ('center_periodic', 'center_polarity')


def intervals(clock):
    before = (clock.delay + clock.width - clock.period).max(axis=(0, 2))
    after = clock.delay.min(axis=(0, 2))
    before[[0, 2]] = max(before[0], before[2])
    after[[0, 2]] = min(after[0], after[2])
    if np.any(before > 0) or np.any(after < 0):
        raise ValueError('the input clock is not centered on a low interval')
    return before, after, (before + after) // 2


def pulse_errors(ticks, delay, high, start, stop):
    """Signed edge offsets from a whole train. Each altered edge spans less than one cycle."""
    if max(abs(start), abs(stop)) >= ticks:
        raise ValueError('edge displaced a whole cycle')
    previous_end = delay + high - ticks
    lost = min(high, max(0, start - delay)) + min(high, max(0, previous_end - stop))
    extra = min(high, max(0, previous_end - start)) + min(high, max(0, stop - delay))
    return int(lost), int(extra)


def check(clock, gap_cycles, independent_epochs, dead_ticks, source_us, gate_us=.25):
    if dead_ticks < 0 or dead_ticks % 2 or min(gate_us, source_us) < 0:
        raise ValueError('expected symmetric dead time and nonnegative uncertainty')
    before, after, optimal = intervals(clock)
    shifts = optimal if independent_epochs else np.zeros_like(optimal)
    radius = int(min((after - shifts).min(), (shifts - before).min()))
    gate = int(np.ceil(gate_us * TICKS_PER_US))
    source = int(np.ceil(source_us * TICKS_PER_US))
    half = dead_ticks // 2
    remaining = radius - gate - source - half
    gap = int(gap_cycles * clock.period - abs(shifts[1] - shifts[0]) - 2 * gate)
    failures = []
    negative = []
    for index in np.ndindex(clock.delay.shape):
        parameters = clock.period, int(clock.delay[index]), int(clock.width[index])
        center = shifts[index[1]]
        for opening, closing, phase in product((-gate, gate), (-gate, gate), (-source, source)):
            failures.append(pulse_errors(*parameters, center + half + opening - phase,
                                         center - half + closing - phase))
        for direction in (-1, 1):
            violation = center + direction * (radius + 1)
            negative.append(sum(pulse_errors(*parameters, violation, violation)))
    if not max(negative):
        raise ValueError('one tick beyond the controlling interval must alter a pulse')
    lost, added = np.max(failures, axis=0)
    if remaining > 0 and (lost or added):
        raise ValueError('the asserted guard lost a high interval')
    shared = remaining > 0 and gap > 0 and lost == added == 0
    return dict(epochs='split' if independent_epochs else 'common', source_us=source_us, gate_us=gate_us,
                dead_ticks=dead_ticks, outer_ticks=shifts[0], middle_ticks=shifts[1], radius_ticks=radius,
                spare_ticks=remaining, min_gap_ticks=gap, worst_lost_ticks=lost, worst_added_ticks=added,
                shared_ok=bool(shared), independent_ok=bool(shared and dead_ticks > 2 * gate),
                max_even_dead=2 * (radius - gate - source - 1) if radius > gate + source else None,
                worst_control=max(negative), corners=len(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'switch')
    output = parser.parse_args().output
    paths, hashes = load()
    rows = []
    for bank, _, methods in paths:
        for path, method, split, dead, bound in product(methods, RUNNING, (False, True), (0, 32), (.25, .5)):
            clock = methods[path][method]
            result = check(clock, bank.timing['wait'], split, dead, bound)
            rows.append(dict(window=bank.window, path=path, method=method, **result))
            if path == 'plate' and method == 'center_periodic':
                print(bank.window, result['epochs'], dead, bound, 'spare ticks', result['spare_ticks'],
                      'lost/added', result['worst_lost_ticks'], result['worst_added_ticks'],
                      'shared/independent', result['shared_ok'], result['independent_ok'])
    save(output, {'corners.csv': rows}, hashes, [Path(__file__), PROTOCOL])


if __name__ == '__main__':
    main()