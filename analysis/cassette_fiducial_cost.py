"""R416. Direct sign history, time state and conversion budgets for the two tasks."""

from itertools import product

import numpy as np

from analysis import cassette_fiducial_edge as edge
from analysis import cassette_fiducial_loss as loss
from analysis import cassette_fiducial_strike as strike
from analysis.cassette_cyclefold_validation import RATES
from analysis.cassette_flight_history import BITS
from simulations.cassette_cyclefold import PERIOD
from simulations.cassette_flight import RATE


TICKS = int(round(PERIOD * RATE))
HITS = 1 / PERIOD
TASKS = (('R411', 'past4', 4), ('R414', 'past3', 3), ('R414', 'word', 3))


def update(history, ticks, sign):
    limit = (2 * len(history) + 1) * TICKS // 2
    count = min(ticks, limit)
    gap = (count + TICKS // 2) // TICKS
    if gap < 1 or sign not in (-1, 1):
        raise ValueError('no distinct strike')
    prior = ((0,) * (gap - 1) + history)[:len(history)]
    return prior, (sign, *prior[:-1])


def timer_check():
    drift = .0005 * TICKS + .25e-6 * RATE
    uncertainty = (6.1e-6 + max(strike.RATIOS) * strike.DURATION) * RATE + 1
    for depth in (3, 4):
        for wanted in product((-1, 0, 1), repeat=depth):
            for stale, current, direction in product((-1, 1), repeat=3):
                previous = depth + 1
                memory = (stale,) + (0,) * (depth - 1)
                ages = [age for age in range(depth, 0, -1) if wanted[age - 1]] + [0]
                elapsed = []
                for age in ages:
                    raw = (previous - age) * (TICKS + direction * drift) + direction * uncertainty
                    ticks = int(np.ceil(raw) if direction > 0 else np.floor(raw))
                    elapsed.append(ticks)
                    answer, memory = update(memory, ticks, wanted[age - 1] if age else current)
                    previous = age
                if answer != wanted or memory != (current, *wanted[:-1]):
                    raise ValueError('timer lost a blank position')
                yield dict(depth=depth, prior=' '.join(map(str, wanted)), direction=direction, stale=stale,
                           current=current, elapsed=' '.join(map(str, elapsed)), answer=' '.join(map(str, answer)))


def bill(study, task, depth, name, level, scale, count, passed, latest):
    guide = name in ('guide', 'hybrid', 'delayed')
    holds = name in ('hold100', 'hold10')
    early = HITS if name == 'peak' else 0.
    reads = (depth + int(name == 'delayed')) if guide or holds else 0
    ungated = (34 if name == 'delayed' else 27) if guide else reads
    timer = 0 if guide else (2 * depth + 1) * TICKS // 2
    return dict(study=study, task=task, reader=name, level=level, scale=scale, fixtures=count, passed=passed,
                comparators=2, source_sensor=1, supports=2 * int(guide), contacts=2 * int(guide),
                length_mm=203.04 if guide else 0., loss=edge.NOMINEE[1] if guide else None,
                timer_ticks=timer, timer_bits=timer.bit_length(), history_bits=0 if guide else depth * (1 if holds else 2),
                current_polarity=int(name == 'hybrid' or (not guide and task == 'word')),
                holds=depth + 1 if holds else 0, early_sign_or_store_s=0. if guide else HITS,
                prior_adc_s=early, wake_ticks=loss.TICKS if guide or holds else 0,
                guard_bins=(34 if name == 'delayed' else 29) if guide else reads,
                reads=reads, full_bins=ungated, packed_bytes=(reads * BITS + 7) // 8,
                at_ten=early + 10 * reads, at_every=early + HITS * reads,
                latest_us=latest, remaining_us=1000. - latest)


def ledger(files):
    edge_time = next(edge.edges())['latest_us']
    for study, task, depth in TASKS:
        first = study == 'R411'
        summary = files['live_summary' if first else 'return_summary']
        for row in summary:
            base = study, task, depth
            setting = row['level'], row['scale'], row['fixtures']
            if task == 'word':
                yield bill(*base, 'hybrid', *setting, row['passed'], row['early_us'])
                yield bill(*base, 'delayed', *setting, row['signed'], row['latest_us'])
            else:
                yield bill(*base, 'guide', *setting, row['passed'], row['latest_us' if first else 'early_us'])
        controls = files['live_direct' if first else 'return_direct']
        for scale in RATES:
            for name, tau in (('timer', 0.), ('peak', 0.), ('hold100', 100.), ('hold10', 10.)):
                group = [row for row in controls if row['scale'] == scale and row['tau_ms'] == tau]
                field = 'polarity_pass' if name == 'timer' else 'passed'
                passed = sum(row[field] for row in group)
                latest = 1.5 + 1e6 * (loss.WAKE + (depth - .5) / RATE) if tau else edge_time
                yield bill(study, task, depth, name, 0, scale, len(group), passed, latest)