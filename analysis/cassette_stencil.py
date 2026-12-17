"""R347. Is the support-related error recoverable at another sampling phase?"""

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_flight import NOISE
from analysis.cassette_flight_history import BITS
from analysis.cassette_rendezvous_design import Program
from analysis.cassette_rendezvous_error import without
from analysis.cassette_rendezvous_phase import grid
from analysis.cassette_rendezvous_pilot import calibrated
from analysis.cassette_rendezvous_return import COUNT, MULTIPLIERS, hardware, series
from analysis.cassette_rendezvous_shape import SPAN
from analysis.cassette_rendezvous_study import OUTPUT as PRIOR
from analysis.cassette_rendezvous_validation import perturb
from simulations.cassette_flight import SLOT, WAKE
from simulations.cassette_flight_guide import INDICES
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_causal import trace
from simulations.cassette_rendezvous_shape import SAMPLES


SHIFTS = np.arange(-8, 9) / 4.
CENTER = len(SHIFTS) // 2


def program(name='moved_shared'):
    with np.load(PRIOR / 'model.npz', allow_pickle=False) as model:
        return Program(float(model[name + '_phase']), float(model[name + '_gain']), model[name + '_weights'])


def matrices(wave, times, errors, ratio, shifts=SHIFTS):
    wake = WAKE + errors.wake_us * 1e-6
    starts = INDICES * SLOT + errors.input_us * 1e-6
    gain = ratio * (1 + errors.gains[0]) * (1 + errors.gain)
    points = times + (shifts[:, None] + errors.jitter_us[:4]) * 1e-6
    guard = SAMPLES + errors.jitter_us * 1e-6
    samples = wave.sample(np.r_[guard, points.ravel()], wake, starts)[0] * (gain / (2 * SPAN))
    peak = np.linalg.norm(samples[:len(guard)], ord=np.inf) + NOISE
    return samples[len(guard):].reshape(len(shifts), 4, -1), peak


def capture(pulse, errors, multiplier, compliance, drag):
    line, distances, ratio = hardware(errors, multiplier, compliance, drag)
    wave = trace(line, pulse.pulses()[0], distances, LOWPASS * (1 + errors.cutoff))
    return matrices(wave, grid(pulse.phase), errors, ratio)


def replay(count=COUNT):
    pulse = program()
    archived = {(int(row['fixture']), int(row['level'])): row
                for row in rows(PRIOR / 'reflected.csv', plan='pin_shape', pilots=1)}
    with np.load(PRIOR / 'reflected.npz', allow_pickle=False) as data:
        frozen = {name: data[name] for name in data.files if name.startswith('pin_shape_')
                  and name.endswith(('_install', '_matrix'))}
    for index, initial, changes, history, noise, compliance, drag in series(count):
        installed = without(initial, ('input_us', 'jitter_us'))
        current = perturb(initial, changes, 1)
        for level in MULTIPLIERS:
            reference, install_guard = capture(pulse, installed, level, compliance, drag)
            measured, peak = capture(pulse, current, level, compliance, drag)
            install_peak = max(install_guard, abs(reference).sum(axis=-1).max() + NOISE)
            if install_peak >= 1. - 2. ** -BITS:
                raise ValueError('R344 reference outside available range')
            key = f'pin_shape_{level}_'
            error = max(abs(reference[CENTER] - frozen[key + 'install'][index]).max(),
                        abs(measured[CENTER] - frozen[key + 'matrix'][index]).max())
            if not np.isfinite(error) or error > 1e-7:
                raise ValueError('changed R344 response')
            for position, shift in enumerate(SHIFTS):
                row, _, _ = calibrated(pulse.reader().inverse, reference[position], measured[position],
                                       1, history, noise[:4])
                end = (WAKE + grid(pulse.phase)[-1]) * 1e6 + current.wake_us + current.jitter_us[3] + shift
                if end > 1000.:
                    row['served'] = 0
                if peak >= 1. - 2. ** -BITS:
                    row.update(overload=1, served=0)
                if position == CENTER:
                    original = archived[index, level]
                    if abs(row['upper'] - float(original['upper'])) > 1e-7 or row['served'] != int(original['served']):
                        raise ValueError('changed R344 calibration')
                yield dict(fixture=index, level=level, phase=position, shift_us=shift, residual=error,
                           compliance_us=level * compliance, install_peak=install_peak, guard=peak,
                           latest_us=end, **row), reference[position], measured[position]


def preferable(entries):
    return min(entries, key=lambda item: (item['overload'], item['upper'], abs(item['shift_us'])))