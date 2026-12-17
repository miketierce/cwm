"""R358. Held-out installations, changed supports, and a live timing-pilot comparison."""

from collections import defaultdict
from typing import NamedTuple

import numpy as np

from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import BITS, adc
from analysis.cassette_rendezvous_challenge import Errors, controls
from analysis.cassette_rendezvous_error import without
from analysis.cassette_rendezvous_phase import grid
from analysis.cassette_rendezvous_pilot import calibrated
from analysis.cassette_rendezvous_return import MULTIPLIERS, full_reader, hardware
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_rendezvous_validation import PROGRAMS, measurements, perturb, settings
from analysis.cassette_stencil import CENTER, SHIFTS, matrices, program
from analysis.cassette_stencil_pilot import ratios, selections
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_causal import traces
from simulations.cassette_rendezvous_shape import SAMPLES


COUNT = 96
SEEDS = (20261264, 20261265, 20261266)
SUPPORT_SEED = 20261267
STEPS = 256
LIMIT = 1. - 2. ** -BITS


class Fixture(NamedTuple):
    index: int
    initial: Errors
    changes: dict
    history: np.ndarray
    noise: np.ndarray
    compliance: np.ndarray
    drag: np.ndarray
    flex: np.ndarray
    leak: np.ndarray
    inner_um: float
    extra_us: np.ndarray

    def errors(self, live):
        if live:
            return perturb(self.initial, self.changes, 1)
        return without(self.initial, ('input_us', 'jitter_us'))

    def ends(self, level, live, spring=0.):
        compliance = (np.asarray(spring) + level * self.compliance) * (1 + live * self.flex)
        drag = self.drag * (1 + live * self.leak)
        return compliance, drag


def fixtures(count=COUNT):
    yield from cohort(count, SEEDS, SUPPORT_SEED)


def cohort(count, seeds, support_seed):
    support = np.random.default_rng(support_seed)
    for record in settings(count, seeds):
        yield Fixture(*record, support.uniform(0., .25, 2), support.uniform(0., .1, 2),
                      support.uniform(-.2, .2, 2), support.uniform(-.2, .2, 2),
                      support.uniform(-10., 10.), support.uniform(-.05, .05, len(SAMPLES)))


def fixture_data(cases):
    data = defaultdict(list)
    for case in cases:
        for field in Fixture._fields[3:]:
            data[field].append(getattr(case, field))
        for name, value in case.initial._asdict().items():
            data['base_' + name].append(value)
        for name, value in case.changes.items():
            data['change_' + name].append(value)
    return {key: np.stack(values) for key, values in data.items()}


def programs():
    return dict(shape=program(), plain=program('moved_ordinary'), full=full_reader())


def pinned(case, level, live, plans, steps=STEPS):
    errors = case.errors(live)
    compliance, drag = case.ends(1, live)
    ports, distances, ratio = hardware(errors, level, compliance[0], drag[0])
    shape = plans['shape']
    plain, trained = traces(ports, ['ordinary', shape.pulses()[0]], distances,
                            LOWPASS * (1 + errors.cutoff), steps=steps)
    scheduled = grid(shape.phase)
    sweep, guard = matrices(trained, scheduled, errors, ratio)
    peak = max(guard, abs(sweep).sum(axis=-1).max() + NOISE)
    wake = WAKE + errors.wake_us * 1e-6
    ends = (wake + scheduled[-1]) * 1e6 + errors.jitter_us[3] + SHIFTS
    if peak >= LIMIT or ends.max() > 1000.:
        raise ValueError('ineligible timing grid')
    times = grid(plans['plain'].phase) + errors.jitter_us[:4] * 1e-6
    full = SAMPLES + errors.jitter_us * 1e-6
    starts = INDICES * SLOT + errors.input_us * 1e-6
    gain = ratio * (1 + errors.gains[0]) * (1 + errors.gain)
    raw = plain.sample(np.r_[times, full], wake, starts)[0] * (gain / (2 * SPAN))
    ordinary_peak = np.linalg.norm(raw, ord=np.inf) + NOISE
    controls_at_pin = dict(shape=(shape.reader(), sweep[CENTER], ends[CENTER], peak),
                           plain=(plans['plain'].reader(), raw[:4], (wake + times[-1]) * 1e6, ordinary_peak),
                           full=(plans['full'], raw[4:], (wake + full[-1]) * 1e6, ordinary_peak))
    return sweep, ends, controls_at_pin


def lag_controls(case, live, frozen, baseline, steps=STEPS):
    errors = case.errors(live)
    result = {}
    for name, reader, matrix, times, peak in measurements(frozen, baseline, errors, steps):
        if name in ('balance', 'electrical', 'two36', 'ring'):
            end = 0. if name == 'ring' else (WAKE + times.max()) * 1e6 + errors.wake_us
            result[name] = reader, matrix, end, peak
    return result


def lag(cases, steps=STEPS):
    plans = programs()
    frozen = {name: program('opposed_' + name) for name in PROGRAMS}
    baseline = controls()
    entries, timing, choices, raw = [], [], [], defaultdict(list)
    for case in cases:
        for level in (0, *MULTIPLIERS):
            if not level:
                reference, current = (lag_controls(case, live, frozen, baseline, steps) for live in (False, True))
            else:
                install, _, reference = pinned(case, level, False, plans, steps)
                matrix, ends, current = pinned(case, level, True, plans, steps)
                raw[f'timing_{level}_install'].append(install)
                raw[f'timing_{level}_matrix'].append(matrix)
                scores = ratios(install)
                trials = []
                for phase, shift in enumerate(SHIFTS):
                    result, _, _ = calibrated(plans['shape'].reader().inverse, install[phase], matrix[phase],
                                              1, case.history, case.noise[:4])
                    trials.append(dict(fixture=case.index, level=level, phase=phase, shift_us=shift,
                                       latest_us=ends[phase], score_low=scores[phase, 0], score=scores[phase, 1],
                                       score_high=scores[phase, 2], **result))
                timing.extend(trials)
                for decision in selections(trials, install):
                    choices.append(dict(fixture=case.index, level=level, **decision))
            for name, (reader, matrix, end, peak) in current.items():
                key = f'{name}_{level}_'
                install = reference[name][1]
                values = case.noise[reader.indices]
                row, samples, answer = calibrated(reader.inverse, install, matrix, 1, case.history, values)
                peak = max(peak, reference[name][3])
                if peak >= LIMIT or end > 1000.:
                    row.update(overload=int(peak >= LIMIT), served=0)
                entries.append(dict(fixture=case.index, level=level, plan=name, reads=len(matrix),
                                    latest_us=end, peak=peak, **row))
                for label, value in dict(install=install, matrix=matrix, pilot=samples, answer=answer,
                                         capture=adc(matrix @ case.history + values)).items():
                    raw[key + label].append(value)
                if case.index == 0:
                    raw[key + 'inverse'].append(reader.inverse)
                    raw[key + 'indices'].append(reader.indices)
        if (case.index + 1) % 24 == 0:
            print('held-out lag', case.index + 1, flush=True)
    return entries, timing, choices, {name: np.stack(values) for name, values in raw.items()}