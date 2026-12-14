"""Two independently driven regions with a shared, switchable mode (R9-R11).

Time is measured in amplitude lifetimes. Activity is squared complex envelope,
not joules. Switching preserves the envelope; there is no actuator work term.
"""

from __future__ import annotations

from itertools import product

import numpy as np
from scipy.linalg import expm

from simulations.cassette_relational import (
    COUPLINGS, MISMATCH, PICKUP, SEED, boundary, generator, load_site, phasor_noise,
)


LINKS = np.diff(np.eye(3), axis=0)
ENDS = [0, 2]
TIMES = np.arange(1, 41) * .05
AFTER = .2
DELAYS_US = (0, 140, 200, 330)
GAIN_PAIRS = ((1., 1.), (.8, 1.2), (1.2, .8))
PHASES = (0, 90, 180, 270)
OLD = np.array([.75, .25])
TARGET = OLD[::-1]
STEP = .025
HORIZON = 10.
SAMPLES = np.arange(1, round(HORIZON / STEP) + 1) * STEP
EARLY = round(2 / STEP)
OPTIONS = ('drive_swap', 'assist', 'shuttle')
REPEATS = 16


def chamber_map(anchor, coupling, mismatch, openings=(1., 1.), gains=(1., 1.), shifted=False):
    """Retain the old diagonal physics, varying both coupling and loss on each link."""
    fractions = np.asarray(openings, float)
    gains = np.asarray(gains, float)
    if (fractions.shape != (2,) or gains.shape != (2,) or not np.isfinite([fractions, gains]).all()
            or np.any(fractions < 0) or np.any(fractions > 1) or np.any(gains < 0)):
        raise ValueError('expected two opening fractions and two nonnegative link gains')
    base = generator(anchor, coupling, mismatch, shifted)
    correction = LINKS.T @ np.diag(fractions * gains - 1) @ LINKS
    return base + (-.3 + 1j * coupling) * correction


def evolve(matrix, start, drive, duration):
    """Exact constant-input evolution, using the final axis for the three sites."""
    if duration < 0:
        raise ValueError('duration must be nonnegative')
    steady = -np.asarray(drive) @ np.linalg.inv(matrix).T
    return steady + (start - steady) @ expm(duration * matrix).T


def outer(left, right):
    return left[..., :, None] * right.conj()[..., None, :]


def balance(matrix, start, end, drive, duration):
    """Integrate forcing, loss and signed L->B, B->R flow for one constant segment.

    The integral of the free component's outer product solves a Lyapunov equation.
    Split each dashpot loss equally at its two ends. Its remaining antisymmetric
    contribution is counted as flow, not counted again as dissipation.
    """
    start, end, drive = np.broadcast_arrays(start, end, drive)
    inverse = np.linalg.inv(matrix)
    steady = -drive @ inverse.T
    transient = (end - start) @ inverse.T
    integral = duration * steady + transient
    operator = np.kron(matrix, np.eye(3)) + np.kron(np.eye(3), matrix.conj())
    change = outer(end - steady, end - steady) - outer(start - steady, start - steady)
    free = np.linalg.solve(operator, change.reshape(-1, 9).T).T.reshape(change.shape)
    moments = free + outer(integral, steady) + outer(steady, transient)
    power = np.diagonal(moments, axis1=-2, axis2=-1).real
    cross = np.diagonal(moments, offset=1, axis1=-2, axis2=-1)
    links = np.diag(matrix, 1)
    flow = -2 * links.imag * cross.imag - links.real * np.diff(power, axis=-1)
    edge_loss = 2 * links.real * (power[..., :-1] + power[..., 1:] - 2 * cross.real)
    intrinsic_loss = -2 * matrix.real.sum(axis=1) * power
    work = 2 * (integral.conj() * drive).real
    expected = work - intrinsic_loss + flow @ LINKS - .5 * edge_loss @ abs(LINKS)
    residual = abs(end) ** 2 - abs(start) ** 2 - expected
    if not np.isfinite(residual).all() or np.max(abs(residual)) > 1e-8:
        raise ValueError('per-site activity balance failed')
    return work, intrinsic_loss, edge_loss, flow


def gates(anchor, coupling, mismatch, floor=0., gains=(1., 1.), shifted=False):
    modes = {name: chamber_map(anchor, coupling, mismatch, openings, gains, shifted)
             for name, openings in [('closed', (floor, floor)), ('open', (1., 1.)),
                                    ('left', (1., floor)), ('right', (floor, 1.))]}
    modes['termination'] = load_site(modes['open'], 1, boundary(anchor, 'historical'))
    return modes


def calibrate(modes):
    """Freeze packet durations without access to test link strengths or delays."""
    close = expm(AFTER * modes['closed'])
    peaks = {name: [] for name in ('open', 'termination', 'simultaneous', 'staged')}
    for duration in TIMES:
        opened = expm(duration * modes['open'])
        staged = expm(duration / 2 * modes['right']) @ expm(duration / 2 * modes['left'])
        peaks['open'].append(abs(opened[2, 0]) ** 2)
        peaks['termination'].append(abs(expm(duration * modes['termination'])[2, 0]) ** 2)
        peaks['simultaneous'].append(abs((close @ opened)[2, 0]) ** 2)
        peaks['staged'].append(abs((close @ staged)[2, 0]) ** 2)
    return {name: float(TIMES[np.argmax(values)]) for name, values in peaks.items()}


def schedule(policy, duration, lag, reverse=False):
    if policy in ('open', 'termination'):
        return [(policy, duration)]
    if policy == 'closed':
        return [('closed', duration + AFTER)]
    start = [('closed', lag)] if lag else []
    if policy == 'simultaneous':
        return start + [('open', duration), ('closed', AFTER)]
    if policy not in ('staged', 'wrong_order'):
        raise ValueError('unknown packet schedule')
    first, second = ('right', 'left') if reverse != (policy == 'wrong_order') else ('left', 'right')
    return start + [(first, duration / 2)] + start + [(second, duration / 2), ('closed', AFTER)]


def packet(modes, segments, reverse=False):
    """No excitation: whatever appears at the far end came from the prepared field."""
    order = [2, 1, 0] if reverse else [0, 1, 2]
    state = np.eye(3, dtype=complex)[order[0]]
    initial = state.copy()
    flux = np.zeros(2)
    loss = 0.
    for name, span in segments:
        matrix = modes[name]
        end = expm(span * matrix) @ state
        _, decay, link_loss, flow = balance(matrix, state, end, np.zeros(3), span)
        flux += flow
        loss += decay.sum() + link_loss.sum()
        state = end
    if reverse:
        flux = -flux[::-1]
    duration = sum(span for _, span in segments)
    donor, middle, received = abs(state[order]) ** 2
    same_time = abs((expm(duration * modes['open']) @ initial)[order[2]]) ** 2
    if abs(donor + middle + received + loss - 1) > 1e-8 or loss < -1e-10:
        raise ValueError('coast must conserve initial activity less passive losses')
    return dict(elapsed_tau=duration, donor=donor, middle=middle, received=received,
                dissipated=loss, into_boundary=flux[0], into_receiver=flux[1],
                same_time_open=same_time, gain=received - same_time)


def packet_sweep(anchors):
    records = []
    for anchor, coupling, mismatch in product(anchors, COUPLINGS, MISMATCH):
        times = calibrate(gates(anchor, coupling, mismatch))
        times.update(closed=times['simultaneous'], wrong_order=times['staged'])
        for gains, floor in product(GAIN_PAIRS, (0., .1)):
            modes = gates(anchor, coupling, mismatch, floor, gains, shifted=True)
            for delay in DELAYS_US:
                lag = delay * 1e-6 / anchor['tau_s']
                for policy, span in times.items():
                    if policy in ('open', 'termination', 'closed') and delay:
                        continue
                    if policy in ('open', 'termination') and floor:
                        continue
                    for reverse in (False, True):
                        rule = schedule(policy, span, lag, reverse)
                        result = packet(modes, rule, reverse)
                        records.append(dict(window=anchor['window'], coupling=coupling, mismatch=mismatch,
                                            left_gain=gains[0], right_gain=gains[1], floor=floor, delay_us=delay,
                                            policy=policy, command_tau=span, reverse=reverse, **result))
    return records


def preparation(nominal, actual):
    """Calibrate both isolated chambers to the same full intensity at bounded drive."""
    ends = np.diag(nominal['closed'])[ENDS]
    full = 1 / np.max(abs(ends))
    source = np.zeros((len(PHASES), 3), complex)
    source[:, ENDS] = -ends * full
    source[:, 2] *= np.exp(1j * np.deg2rad(PHASES))
    original, swapped = source.copy(), source.copy()
    original[:, ENDS] *= np.sqrt(OLD)
    swapped[:, ENDS] *= np.sqrt(TARGET)
    filled = evolve(actual['closed'], np.zeros_like(source), source, 8.)
    start = evolve(actual['closed'], filled, original, 8.)
    return full, filled, start, original, swapped


def powered_plan(policy, times, lag=0., horizon=HORIZON):
    if policy in ('unchanged', 'drive_swap'):
        return [('closed', horizon)]
    if policy == 'door_only':
        return [('open', horizon)]
    if policy == 'cycle_only':
        half = times['staged'] / 2
        return [('left' if step % 2 == 0 else 'right', min(half, horizon - step * half))
                for step in range(int(np.ceil(horizon / half))) if step * half < horizon]
    if policy not in ('assist', 'shuttle'):
        raise ValueError('unknown powered policy')
    mode = 'simultaneous' if policy == 'assist' else 'staged'
    plan = schedule(mode, times[mode], lag)[:-1]
    remaining = horizon - sum(duration for _, duration in plan)
    if remaining < -1e-12:
        raise ValueError('pulse does not fit decision horizon')
    return plan + ([('closed', remaining)] if remaining > 1e-12 else [])


def trajectory(modes, plan, start, drive, samples=SAMPLES, account=False):
    """Sample each constant-load segment analytically, including sub-tick switches."""
    state = start
    path = np.empty((len(samples), *state.shape), complex)
    elapsed = 0.
    ledger = np.zeros((*state.shape[:-1], 4))
    for name, duration in plan:
        matrix = modes[name]
        until = elapsed + duration
        indices = (samples > elapsed + 1e-10) & (samples <= until + 1e-10)
        if indices.any():
            poles, vectors = np.linalg.eig(matrix)
            steady = -drive @ np.linalg.inv(matrix).T
            weights = (state - steady) @ np.linalg.inv(vectors).T
            phase = np.exp(np.outer(samples[indices] - elapsed, poles))
            path[indices] = (phase[:, None, :] * weights[None]) @ vectors.T + steady
        end = evolve(matrix, state, drive, duration)
        if account:
            work, decay, losses, flow = balance(matrix, state, end, drive, duration)
            ledger += np.column_stack([work.sum(axis=-1), decay.sum(axis=-1) + losses.sum(axis=-1), flow])
        state = end
        elapsed = until
    if abs(samples[-1] - elapsed) > 1e-9 or np.max(abs(path[-1] - state)) > 1e-8:
        raise ValueError('sampled and exact end states disagree')
    return path, ledger


def track(path, full):
    levels = abs(path[:, :, ENDS] / full) ** 2
    errors = abs(levels - TARGET)
    early = errors[:EARLY].mean(axis=(0, 2))
    held = (errors[len(errors) // 2:].max(axis=2) <= .05).mean(axis=0) >= .9
    return early, held


def powered_sweep(anchors):
    rows, traces = [], []
    for anchor, coupling, mismatch in product(anchors, COUPLINGS, MISMATCH):
        nominal = gates(anchor, coupling, mismatch)
        times = calibrate(nominal)
        for gains, floor in product(GAIN_PAIRS, (0., .1)):
            modes = gates(anchor, coupling, mismatch, floor, gains, shifted=True)
            full, filled, start, original, swapped = preparation(nominal, modes)
            fill_ok = (abs(abs(filled[:, ENDS] / full) ** 2 - 1) <= .05).all(axis=1)
            ready = fill_ok & (abs(abs(start[:, ENDS] / full) ** 2 - OLD) <= .05).all(axis=1)
            for policy in ('unchanged', 'door_only', 'cycle_only', *OPTIONS):
                drive = swapped if policy in OPTIONS else original
                plan = powered_plan(policy, times)
                path, ledger = trajectory(modes, plan, start, drive, account=True)
                early, held = track(path, full)
                for index, phase in enumerate(PHASES):
                    work, loss, left_flux, right_flux = ledger[index] / full ** 2
                    labels = dict(window=anchor['window'], coupling=coupling, mismatch=mismatch,
                                  left_gain=gains[0], right_gain=gains[1], floor=floor, phase=phase, policy=policy)
                    rows.append(dict(**labels, full_ok=fill_ok[index], prepared=ready[index], held=held[index],
                                     early_mae=early[index], effort=HORIZON * np.sum(abs(drive[index]) ** 2),
                                     forcing=work, loss=loss, into_boundary=left_flux, into_receiver=right_flux,
                                     final_left=abs(path[-1, index, 0] / full) ** 2,
                                     final_middle=abs(path[-1, index, 1] / full) ** 2,
                                     final_right=abs(path[-1, index, 2] / full) ** 2))
                    if anchor is anchors[1] and mismatch == 0 and gains == (1., 1.) and floor == 0:
                        levels = abs(np.vstack([start[index], path[:, index]]) / full) ** 2
                        traces.extend(dict(**labels, tau=step * STEP, left=values[0], middle=values[1], right=values[2])
                                      for step, values in enumerate(levels[:EARLY + 1]))
    return rows, traces


def read_fields(nominal, actual, disturbed, seed):
    """An upstream phase tap and two independent end pickups, not an internal B reading."""
    _, _, expected, original, _ = preparation(nominal, nominal)
    full, filled, start, _, swapped = preparation(nominal, actual)
    random = np.random.default_rng(seed)
    indices = np.repeat(np.arange(len(PHASES)), REPEATS)
    count = len(indices)
    expected = expected[indices]
    source = original[indices]
    start = start[indices]
    phase = random.uniform(-np.pi, np.pi, count) * disturbed
    start[:, 2] *= np.exp(1j * phase)
    clock = np.exp(1j * random.uniform(-np.pi, np.pi, (count, 1)))
    wire = clock * source[:, :1] + phasor_noise(random, clock.shape, .002)
    rx = clock * (start[:, ENDS] + PICKUP * source[:, ENDS]) + phasor_noise(random, (count, 2), .001)
    sources = {'wire': wire / source[:, :1],
               'self': rx[:, :1] / (expected[:, :1] + PICKUP * source[:, :1])}
    estimates = {'command': expected}
    for name, reference in sources.items():
        measured = np.zeros_like(start)
        measured[:, ENDS] = rx * np.exp(-1j * np.angle(reference)) - PICKUP * source[:, ENDS]
        estimates[name] = measured
    good_fill = (abs(abs(filled[indices][:, ENDS] / full) ** 2 - 1) <= .05).all(axis=1)
    prepared = good_fill & (abs(abs(start[:, ENDS] / full) ** 2 - OLD) <= .05).all(axis=1)
    return full, start, swapped[indices], estimates, phase, prepared


def choose(nominal, times, lag, full, estimates, drive):
    """Choose once, using a fixed nominal model and only the observations supplied."""
    samples = np.append(SAMPLES[:EARLY], HORIZON)
    inputs = np.vstack(list(estimates.values()))
    commands = np.tile(drive, (len(estimates), 1))
    errors = []
    for policy in OPTIONS:
        plan = powered_plan(policy, times, lag)
        path, _ = trajectory(nominal, plan, inputs, commands, samples)
        errors.append(track(path, full)[0])
    actions = np.argmin(errors, axis=0).reshape(len(estimates), len(drive))
    return dict(zip(estimates, actions))


def decision_sweep(anchors):
    scenarios = [('ideal', 0., (1., 1.)), ('weak_left', .1, (.8, 1.2)), ('weak_right', .1, (1.2, .8))]
    for design, (anchor, coupling, mismatch) in enumerate(product(anchors, COUPLINGS, MISMATCH)):
        nominal = gates(anchor, coupling, mismatch)
        times = calibrate(nominal)
        for (scenario, floor, gains), disturbed in product(scenarios, (False, True)):
            actual = gates(anchor, coupling, mismatch, floor, gains, shifted=True)
            full, state, drive, estimates, phase, prepared = read_fields(nominal, actual, disturbed, SEED + design)
            for delay in DELAYS_US:
                lag = delay * 1e-6 / anchor['tau_s']
                actions = choose(nominal, times, lag, full, estimates, drive)
                actions['never'] = np.zeros(len(state), int)
                actions['replay'] = np.roll(actions['wire'].reshape(-1, REPEATS), 1, axis=1).ravel()
                results = []
                for policy in OPTIONS:
                    path, _ = trajectory(actual, powered_plan(policy, times, lag), state, drive)
                    results.append(track(path, full))
                errors, holds = [np.stack(values) for values in zip(*results)]
                for index, delta in enumerate(phase):
                    row = dict(window=anchor['window'], coupling=coupling, mismatch=mismatch,
                               scenario=scenario, delay_us=delay, disturbed=disturbed,
                               phase=PHASES[index // REPEATS], repeat=index % REPEATS,
                               offset_deg=np.rad2deg(delta), prepared=prepared[index],
                               effort=HORIZON * np.sum(abs(drive[index]) ** 2))
                    for name, choices in actions.items():
                        action = choices[index]
                        row[name + '_choice'] = OPTIONS[action]
                        row[name + '_error'] = errors[action, index]
                        row[name + '_hold'] = holds[action, index]
                    row['oracle_error'] = errors[:, index].min()
                    yield row