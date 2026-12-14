"""R12-R14: fixed electrical deadlines for the passive three-mode cassette."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.linalg import expm

from simulations.cassette_exchange import ENDS, gates
from simulations.cassette_relational import phasor_noise


DEADLINES = (500, 750, 1000, 1500)
STRENGTHS = (1., 3., 6., 10.)
FLOORS = (0., .01, .05)
GRID_US = 50
GUARD_US = 150
WAIT_US = 200
GAP_US = 200
CORNERS = ((0, 0), (-50, -50), (50, 50), (-50, 50), (50, -50))
CONTROLS = ('closed', 'open', 'termination', 'retained')
MIN_LEVEL = .10
MIN_GAIN = .05
SEED = 20261213
WARMUP = 64
SYMBOLS = 2048
NOISE = .01
OFFSET_US = .5


@dataclass(frozen=True)
class Plan:
    mode: str
    start: int = 0
    width: int = 0
    tap: int = 0


def propagators(anchor, coupling, mismatch, floor, gains=None):
    """Cache exact free evolution on the 50 us grid; calibration never sees test gains."""
    modes = gates(anchor, coupling, mismatch, floor, (1., 1.) if gains is None else gains,
                  shifted=gains is not None)
    result = {}
    for name, matrix in modes.items():
        step = expm(matrix * (GRID_US * 1e-6 / anchor['tau_s']))
        maps = [np.eye(3, dtype=complex)]
        for _ in range((max(DEADLINES) + GAP_US) // GRID_US):
            maps.append(step @ maps[-1])
        result[name] = np.array(maps)
    return result


def slot(maps, plan, deadline, corners=CORNERS):
    """Return operators indexed by edge corner, direction, sample, output, input.

    Samples are early guard, readout, late guard and end of slot. Only the
    retained electronic reading is taken early; the field still evolves to the
    end of the slot. The stages reverse order for the opposite launch.
    """
    samples = np.array([deadline - GUARD_US, plan.tap or deadline, deadline + GUARD_US,
                        deadline + GAP_US])
    if plan.mode in CONTROLS:
        mode = 'open' if plan.mode == 'retained' else plan.mode
        return np.broadcast_to(maps[mode][samples // GRID_US], (len(corners), 2, 4, 3, 3))
    if plan.mode not in ('simultaneous', 'staged'):
        raise ValueError('unknown schedule')
    offsets = np.asarray(corners)
    start = plan.start + offsets[:, 0, None]
    stop = np.maximum(start, plan.start + plan.width + offsets[:, 1, None])
    if plan.mode == 'simultaneous':
        stretches = [('closed', 0, start), ('open', start, stop), ('closed', stop, samples)]
    else:
        offset = plan.width + WAIT_US
        stretches = [('closed', 0, start), ('first', start, stop), ('closed', stop, start + offset),
                     ('second', start + offset, stop + offset), ('closed', stop + offset, samples)]
    result = np.eye(3, dtype=complex)
    for name, lower, upper in stretches:
        elapsed = np.maximum(0, np.minimum(upper, samples) - lower)
        index = elapsed // GRID_US
        if name in ('first', 'second'):
            links = ('left', 'right') if name == 'first' else ('right', 'left')
            piece = np.stack([maps[link][index] for link in links], axis=1)
        else:
            piece = maps[name][index][:, None]
        result = piece @ result
    return np.broadcast_to(result, (len(corners), 2, 4, 3, 3))


def levels(operators):
    return np.stack([abs(operators[:, side, :3, ENDS[1 - side], donor]) ** 2
                     for side, donor in enumerate(ENDS)], axis=1)


def choose_plans(nominal, deadline):
    """Maximize the weaker-direction score only on nominal held-clock transfers."""
    if deadline not in DEADLINES:
        raise ValueError('deadline not in protocol')
    opened = nominal['open'][1:deadline // GRID_US + 1]
    early = np.minimum(abs(opened[:, 2, 0]), abs(opened[:, 0, 2]))
    plans = {name: Plan(name) for name in CONTROLS}
    plans['retained'] = Plan('retained', tap=GRID_US * (1 + int(np.argmax(early))))
    for mode in ('simultaneous', 'staged'):
        best = [-np.inf, -np.inf]
        for start in range(WAIT_US, deadline, GRID_US):
            room = deadline - start
            if mode == 'staged':
                room = (room - WAIT_US) // 2
            for width in range(GRID_US, room + 1, GRID_US):
                plan = Plan(mode, start, width)
                pulse = levels(slot(nominal, plan, deadline, CORNERS[:1]))
                tick = pulse[..., 1]
                margin = tick - 2 * np.maximum(pulse[..., 0], pulse[..., 2])
                scores = (tick.min(), min((tick - MIN_LEVEL).min(), margin.min()))
                for index, suffix in enumerate(('', '_timed')):
                    if scores[index] > best[index]:
                        best[index] = scores[index]
                        plans[mode + suffix] = plan
    return plans


def score_deadline(operators):
    """Compare at fixed times, never subtract independently optimized extrema."""
    measurements = {name: levels(value) for name, value in operators.items()}
    result = {}
    for name, intensities in measurements.items():
        tick = intensities[..., 1]
        guard = np.maximum(intensities[..., 0], intensities[..., 2])
        gain = tick - measurements['open'][..., 1]
        retained_gain = tick - measurements['retained'][..., 1]
        delivery = tick >= MIN_LEVEL
        timed = delivery & (tick >= 2 * guard) & (name != 'retained')
        result[name] = dict(tick_nominal=tick[0].min(), tick_worst=tick.min(), guard_worst=guard.max(),
                            open_margin=gain.min(), retention_margin=retained_gain.min(),
                            no_jitter=delivery[0].all(), no_jitter_timed=timed[0].all(),
                            delivered=delivery.all(), selective=timed.all(),
                            over_open=(delivery & (gain >= MIN_GAIN)).all(),
                            over_retention=(delivery & (retained_gain >= MIN_GAIN)).all())
    return result


@dataclass(frozen=True)
class Train:
    signs: np.ndarray
    jitter: np.ndarray
    clock: np.ndarray
    noise: np.ndarray


def packet_train(seed):
    random = np.random.default_rng(seed)
    signs = random.choice([-1, 1], WARMUP + SYMBOLS)
    for direction in range(2):
        signs[WARMUP + direction::2] = random.permutation(np.tile([-1, 1], SYMBOLS // 4))
    return Train(signs, random.integers(len(CORNERS), size=len(signs)),
                 random.standard_normal(len(signs)), phasor_noise(random, len(signs), NOISE))


def packet_fields(operators, inputs, perturb_edges, phase_us, frequency):
    """Exact continuous stream for a batch of designs, without clearing residuals.

    The covariance recursion carries the sum of the individual packet powers
    without cross terms. It uses neither signs nor labels. The coherent field,
    most recent kick and previous kick see the very same sequence of switches.
    """
    batch = len(operators)
    arms = np.arange(batch)
    state = np.zeros((batch, 3), complex)
    previous = np.zeros_like(state)
    density = np.zeros((batch, 3, 3), complex)
    length = len(inputs.signs)
    full, latest, prior = np.empty((3, batch, length), complex)
    incoherent = np.empty((batch, length))
    kicks = inputs.signs * np.exp(2j * np.pi * frequency * 1e-6 * phase_us[:, None] * inputs.clock)
    for step in range(length):
        side = step % 2
        donor, receiver = ENDS[side], ENDS[1 - side]
        transitions = operators[arms, perturb_edges * inputs.jitter[step], side]
        readout = transitions[:, 1, receiver]
        end = transitions[:, 3]
        state[:, donor] += kicks[:, step]
        density[:, donor, donor] += 1.
        full[:, step] = np.einsum('bi,bi->b', readout, state)
        latest[:, step] = readout[:, donor] * kicks[:, step]
        prior[:, step] = np.einsum('bi,bi->b', readout, previous)
        incoherent[:, step] = np.einsum('bi,bij,bj->b', readout, density, readout.conj()).real
        state = np.einsum('bij,bj->bi', end, state)
        previous = end[:, :, donor] * kicks[:, step, None]
        density = end @ density @ end.conj().swapaxes(1, 2)
    return full, latest, prior, incoherent


def features(fields, inputs, nominal):
    """The calibrated carrier phase is fixed before the held-out stream."""
    full, latest, prior, incoherent = fields
    rx = full + inputs.noise
    response = np.stack([nominal[:, 0, side, 1, ENDS[1 - side], ENDS[side]] for side in range(2)], axis=1)
    reference = np.exp(-1j * np.angle(response))[:, np.arange(len(inputs.signs)) % 2]
    signs = (rx * reference).real >= 0
    isolated = ((latest + inputs.noise) * reference).real >= 0
    pair = latest + prior
    readings = np.stack([abs(rx) ** 2, abs(pair + inputs.noise) ** 2,
                         abs(np.sqrt(np.maximum(incoherent, 0)) + inputs.noise) ** 2], axis=1)
    return readings, signs, isolated, full - latest, latest


def labels(inputs, side):
    indices = np.arange(WARMUP + side, len(inputs.signs), 2)
    current = inputs.signs[indices]
    equal = current == inputs.signs[indices - 1]
    if equal.all() or not equal.any():
        raise ValueError('both sign relationships are needed')
    return indices, current > 0, equal


def calibrate_reader(operators, inputs, frequency):
    """Freeze separate same/opposite midpoint and polarity for each direction and control."""
    zeros = np.zeros(len(operators))
    fields = packet_fields(operators, inputs, zeros.astype(int), zeros, frequency)
    readings = features(fields, inputs, operators)[0]
    calibration = []
    for side in range(2):
        indices, _, equal = labels(inputs, side)
        positive = readings[:, :, indices[equal]].mean(axis=-1)
        negative = readings[:, :, indices[~equal]].mean(axis=-1)
        calibration.append(((positive + negative) / 2, positive > negative))
    return calibration


def balanced(predictions, truth):
    return .5 * (predictions[..., truth].mean(axis=-1) + (~predictions[..., ~truth]).mean(axis=-1))


def score_stream(operators, inputs, frequency, nominal, calibration, edges, phase_us):
    fields = packet_fields(operators, inputs, edges, phase_us, frequency)
    readings, signs, isolated, older, current = features(fields, inputs, nominal)
    results = {}
    for side, prefix in enumerate(('lr', 'rl')):
        indices, bit, equal = labels(inputs, side)
        threshold, high = calibration[side]
        prediction = (readings[:, :, indices] > threshold[:, :, None]) == high[:, :, None]
        stored = signs[:, indices] == signs[:, indices - 1]
        scores = {
            'single': balanced(isolated[:, indices], bit),
            'sign': balanced(signs[:, indices], bit),
            'stored': balanced(stored, equal),
            'old_rms': np.sqrt(np.mean(abs(older[:, indices]) ** 2, axis=1)),
            'new_rms': np.sqrt(np.mean(abs(current[:, indices]) ** 2, axis=1)),
        }
        for index, name in enumerate(('intensity', 'two', 'incoherent')):
            scores[name] = balanced(prediction[:, index], equal)
        for name, values in scores.items():
            results[prefix + '_' + name] = values
        results[prefix + '_positive_correct'] = signs[:, indices[bit]].sum(axis=1)
        results[prefix + '_negative_correct'] = (~signs[:, indices[~bit]]).sum(axis=1)
        results[prefix + '_same'] = np.full(len(operators), int(equal.sum()))
        results[prefix + '_same_correct'] = prediction[:, 0, equal].sum(axis=1)
        results[prefix + '_opposite_correct'] = (~prediction[:, 0, ~equal]).sum(axis=1)
    return results


def qualify(record, retained):
    """Every pass is bidirectional. The clock-only constant answer has BA = 0.5."""
    directions = ('lr_', 'rl_')
    sign_ok = all(record[side + 'sign'] >= .95 and record[side + 'single'] - record[side + 'sign'] <= .05
                  for side in directions)
    relation_ok = all(record[side + 'intensity'] >= .95 and abs(record[side + 'incoherent'] - .5) <= .05
                      for side in directions)
    stored_gain = min(record[side + 'intensity'] - record[side + 'stored'] for side in directions)
    early_gain = min(record[side + 'intensity'] - retained[side + 'stored'] for side in directions)
    return dict(sign_ok=sign_ok, relation_ok=relation_ok, stored_gain=stored_gain, early_gain=early_gain,
                beats_stored=relation_ok and stored_gain >= MIN_GAIN,
                beats_both=relation_ok and min(stored_gain, early_gain) >= MIN_GAIN)