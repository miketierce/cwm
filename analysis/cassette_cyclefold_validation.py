"""R375. One event per turn on independently perturbed guides and direct controls."""

from collections import defaultdict
from typing import NamedTuple

import numpy as np

from analysis.cassette_cyclefold import DEVICE
from analysis.cassette_cyclefold_control import EVENTS, LAMBDA, Observation, digital, leaky, leaky_reader, service
from analysis.cassette_cyclefold_reader import HISTORY, remainder
from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_stencil_service import finite
from analysis.cassette_stencil_validation import Fixture, cohort, fixture_data
from simulations.cassette_cyclefold import LAPS, PERIOD, STEPS, response
from simulations.cassette_flight import WAKE
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES


SEEDS = (20261276, 20261277, 20261278, 20261279, 20261280, 20261281, 20261282)
COUNT = 96
LEVELS = (1, 8)
RATES = (1, 5)
SIZES = (2, 3, 5, 29)


class Record(NamedTuple):
    fixture: Fixture
    period_ppm: float
    interval_us: np.ndarray
    launch_us: np.ndarray
    sample_us: np.ndarray
    strengths: np.ndarray
    conversion: np.ndarray
    component: float
    change: float

    def starts(self, scale):
        if not scale:
            return -HISTORY * PERIOD
        offsets = np.r_[0., np.cumsum(self.interval_us)]
        return -HISTORY * self.interval(scale) + (self.launch_us - offsets) * 1e-6

    def interval(self, scale):
        return PERIOD * (1. + 1e-6 * scale * self.period_ppm)


def cases(count=COUNT, seeds=SEEDS):
    timing, inputs, analog = (np.random.default_rng(seed) for seed in seeds[4:])
    for fixture in cohort(count, seeds[:3], seeds[3]):
        yield Record(fixture, timing.uniform(-100., 100.), timing.uniform(-.25, .25, LAPS - 1),
                     timing.uniform(-.25, .25, LAPS), timing.uniform(-.05, .05, LAPS),
                     inputs.uniform(-1., 1., LAPS), inputs.uniform(-NOISE, NOISE, LAPS),
                     analog.uniform(-.01, .01), analog.uniform(-.002, .002))


def inputs(records):
    values = fixture_data([record.fixture for record in records])
    values.update({name: np.stack([getattr(record, name) for record in records]) for name in Record._fields[1:]})
    return values


def pickup(record, live):
    errors = record.fixture.errors(live)
    gain = (1 + errors.gains[0]) * (1 + errors.gain)
    return gain, LOWPASS * (1 + errors.cutoff), WAKE + errors.wake_us * 1e-6, SAMPLES + errors.jitter_us * 1e-6


def analog(record, scale):
    gain, cutoff, wake, times = pickup(record, bool(scale))
    rate = LAMBDA * (1 + record.component + (record.change if scale else 0.))
    spacing = record.interval(scale) - (.75e-6 if scale else 0.)
    return leaky(record.starts(scale), rate, gain, cutoff, wake, times, spacing)


def mechanical(record, level, scales, span, steps=STEPS):
    live = bool(scales[0])
    if any(bool(scale) != live for scale in scales):
        raise ValueError('cannot reuse an installed guide as a live one')
    actual, ratio = finite(record.fixture, level, live, DEVICE)
    gain, cutoff, wake, times = pickup(record, live)
    wave = response(actual, cutoff, steps)
    factor = gain * ratio / span
    for scale in scales:
        spacing = record.interval(scale) - (.25e-6 if live else 0.)
        extra = remainder(actual, spacing, .25e-6 if live else 0., wake)
        yield Observation(wave.sample(record.starts(scale), times, wake) * factor, extra * factor, wake, times)


def store(raw, prefix, observation):
    raw[prefix + '_matrix'].append(observation.matrix)
    raw[prefix + '_uncert'].append(observation.uncert)
    raw[prefix + '_times'].append(observation.times)
    raw[prefix + '_wake'].append(observation.wake)


def results(record, level, schedules, steps=STEPS):
    if level:
        span = schedules[3].span
        installed, = mechanical(record, level, (0,), span, steps)
        observations = mechanical(record, level, RATES, span, steps)
        current = {f'beam{size}': schedules[size] for size in SIZES}
    else:
        installed = analog(record, 0)
        observations = (analog(record, scale) for scale in RATES)
        current = {'leak': leaky_reader()}
    return current, installed, observations


def validate(records, schedules):
    rows, direct, examples = [], [], defaultdict(list)
    archives = {level: defaultdict(list) for level in (0, *LEVELS)}
    for record in records:
        fixture = record.fixture.index
        gain = pickup(record, True)[0]
        comparison, codes = digital(record.launch_us, record.sample_us, gain, record.strengths, record.conversion)
        direct.append(dict(fixture=fixture, **comparison))
        examples['digital'].append(codes)
        for level, raw in archives.items():
            current, installed, signals = results(record, level, schedules)
            store(raw, 'install', installed)
            for scale, signal in zip(RATES, signals):
                store(raw, f'live{scale}', signal)
                for name, reader in current.items():
                    for count in (0, EVENTS):
                        result, example = service(reader, installed, signal, record.strengths, record.fixture.noise, count)
                        example_id = None if example is None else len(examples['corner'])
                        rows.append(dict(fixture=fixture, level=level, scale=scale, plan=name, example_id=example_id,
                                         **result))
                        if example is not None:
                            for key, array in example.items():
                                if key != 'corner':
                                    array = np.pad(array, [(0, 0)] * (array.ndim - 1) + [(0, len(SAMPLES) - array.shape[-1])])
                                examples[key].append(array)
        if (fixture + 1) % 24 == 0:
            print('running installations', fixture + 1, flush=True)
    arrays = {level: {key: np.stack(values) for key, values in group.items()} for level, group in archives.items()}
    return rows, direct, arrays, {key: np.stack(values) for key, values in examples.items()}


def summarize(entries):
    groups = defaultdict(list)
    for row in entries:
        groups[row['level'], row['scale'], row['plan'], row['pilot_turns']].append(row)
    for (level, scale, name, turns), rows in groups.items():
        if len({row['fixture'] for row in rows}) != len(rows):
            raise ValueError('duplicate live case')
        tested = [row for row in rows if not row['overload']]
        yield dict(level=level, scale=scale, plan=name, pilot_turns=turns, fixtures=len(rows),
                   passed=sum(row['passed'] for row in rows), failed=sum(row['failed'] for row in rows),
                   overload=len(rows) - len(tested), correct=sum(row['realized'] <= TOLERANCE for row in tested),
                   peak=max(row['peak'] for row in rows), worst=max((row['upper'] for row in tested), default=None),
                   corner=max((row['corner'] for row in tested), default=None))


def refine(records, entries, raw, reader):
    for level in LEVELS:
        for scale in RATES:
            rows = [row for row in entries if row['level'] == level and row['scale'] == scale and row['plan'] == 'beam3'
                    and row['pilot_turns'] and not row['overload']]
            closest = min(rows, key=lambda item: abs(item['upper'] - TOLERANCE))
            worst = max(rows, key=lambda item: item['upper'])
            for reason, row in (('nearest', closest), ('worst', worst)):
                index = row['fixture']
                record = records[index]
                initial, = mechanical(record, level, (0,), reader.span, STEPS * 2)
                live, = mechanical(record, level, (scale,), reader.span, STEPS * 2)
                updated, _ = service(reader, initial, live, record.strengths, record.fixture.noise)
                residual = max(np.linalg.norm(signal.matrix - raw[level][key + '_matrix'][index], ord=np.inf)
                               for key, signal in (('install', initial), (f'live{scale}', live)))
                if (updated['overload'] or updated['passed'] != row['passed']
                        or abs(updated['upper'] - row['upper']) > 1e-5 or residual > 1e-5):
                    raise ValueError('resolution changed service')
                yield dict(fixture=index, level=level, scale=scale, reason=reason, original=row['upper'],
                           refined=updated['upper'], change=abs(row['upper'] - updated['upper']), aggregate=residual)