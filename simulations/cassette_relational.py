"""Wire plus glass: clocked sensing and passive boundary control (R1-R8)."""

from __future__ import annotations

from itertools import product

import numpy as np
from scipy.linalg import expm

from simulations.cassette_preflight import chain_for


SEED = 20261212
COUPLINGS = (.3, 1., 3., 10.)
MISMATCH = (0., 1., 3.)
INTERVALS = (.2, 1., 5.)
NOISE = (.001, .01)
PICKUP = .02 * np.exp(.7j)
TICK = .2
FILL = 40
HOLD = 50
POLICIES = ('coast', 'open_loop', 'door_only', 'drive_only', 'combined', 'direct_start')
TARGETS = (.75, .5, .25)
PROBES = 9
PAIRS = 256
SHIFTS = ('none', 'half', 'historical', 'one_linewidth')


def generator(anchor, coupling, mismatch, shifted=False):
    """Carrier-frame approximation in amplitude lifetimes; steady transfer = i H/Q."""
    chain = chain_for(anchor, 3, coupling, .3, mismatch)
    quality = anchor['quality']
    drift = anchor['between_run_frequency_displacement_hz'] * quality / anchor['frequency_hz'] if shifted else 0.
    return quality * (-chain.damping + 1j * (chain.stiffness - np.eye(3))) + 2j * drift * np.eye(3)


def boundary(anchor, kind):
    if kind == 'historical':
        return 1 - 1 / anchor['paired_tau_ratio'] + 2j * anchor['shift_linewidths']
    if kind == 'one_linewidth':
        return 2j
    raise ValueError('unknown load contrast')


def load_site(matrix, site, increment):
    changed = matrix.copy()
    changed[site, site] += increment
    if np.linalg.eigvalsh(changed.real).max() >= 0:
        raise ValueError('non-passive loading')
    return changed


def driven_maps(matrix, increment, tick=TICK):
    """Exact constant-input envelope step for A driving and a two-state B load."""
    loads = (matrix, load_site(matrix, 1, increment))
    steady = np.array([np.linalg.solve(-load, [1., 0., 0.]) for load in loads])
    free = np.stack([expm(tick * load) for load in loads])
    forced = np.einsum('ijk,ik->ij', np.eye(3) - free, steady)
    return steady, free, forced


def phasor_noise(random, shape, rms):
    return (random.standard_normal(shape) + 1j * random.standard_normal(shape)) * (rms / np.sqrt(2))


def regulate(anchor, coupling, mismatch, kind, disturbed, seed):
    """R8. All policies see the same disturbances, with one tick of feedback latency."""
    increment = boundary(anchor, kind)
    steady, _, _ = driven_maps(generator(anchor, coupling, mismatch), increment)
    high = int(np.argmax(abs(steady[:, 2])))
    local_full = abs(steady[high, 2]) ** 2
    total_full = np.sum(abs(steady[high]) ** 2)
    low_fraction = abs(steady[1 - high, 2]) ** 2 / local_full
    _, free, forced = driven_maps(generator(anchor, coupling, mismatch, shifted=True), increment)
    settings = list(product(TARGETS, POLICIES))
    targets = np.array([target for target, _ in settings])
    names = np.array([name for _, name in settings])
    uses_door = np.isin(names, ['door_only', 'combined'])
    uses_drive = np.isin(names, ['drive_only', 'combined', 'direct_start'])
    prefill = names != 'direct_start'
    random = np.random.default_rng(seed)
    source = np.ones(FILL + HOLD, dtype=complex)
    if disturbed:
        source[FILL:] = np.repeat([.85, 1.15, .9, 1.1, 1.], 10) * np.exp(
            1j * np.deg2rad(np.repeat([12, -12, 6, -6, 0], 10)))
    wire_noise = phasor_noise(random, len(source), .002)
    rx_noise = phasor_noise(random, len(source), .001)
    state = np.zeros((len(names), 3), complex)
    command = prefill.astype(float)
    load = np.full(len(names), high)
    level = np.zeros(len(names))
    trace = np.empty((len(source), len(names), 5))
    for step, gain in enumerate(source):
        if step == FILL:
            command = np.where(names == 'coast', 0., np.where(names == 'door_only', 1., np.sqrt(targets)))
        if step >= FILL:
            load[uses_door & (level > targets + .02)] = 1 - high
            load[uses_door & (level < targets - .02)] = high
        if step > FILL:
            error = np.sqrt(targets) - np.sqrt(level)
            command[uses_drive] = np.clip(command[uses_drive] + .10 * error[uses_drive], 0., 1.)
        delivered = command * gain
        state = np.einsum('ijk,ik->ij', free[load], state) + forced[load] * delivered[:, None]
        wire = delivered + wire_noise[step]
        rx = state[:, 2] + PICKUP * delivered + rx_noise[step]
        level = abs(rx - PICKUP * wire) ** 2 / local_full
        trace[step] = np.column_stack([abs(state[:, 2]) ** 2 / local_full,
                                       np.sum(abs(state) ** 2, axis=1) / total_full, level, command, load])
    return settings, trace, low_fraction


def regulation_sweep(anchors):
    cases, traces = [], []
    for anchor, coupling, mismatch, kind, disturbed, seed in product(
            anchors, COUPLINGS, MISMATCH, ('historical', 'one_linewidth'), (False, True), range(SEED, SEED + 3)):
        settings, trace, low = regulate(anchor, coupling, mismatch, kind, disturbed, seed)
        for index, (target, policy) in enumerate(settings):
            local, total, measured, drive, load = trace[:, index].T
            error = abs(local[FILL:] - target)
            in_band = error <= .05
            last_miss = np.flatnonzero(~in_band)
            first = 0 if not last_miss.size else int(last_miss[-1]) + 1
            settled = (first + 1) * TICK if first <= HOLD - 5 else None
            tail = slice(-HOLD // 2, None)
            local_ok = in_band[tail].mean() >= .9
            field_ok = np.mean(abs(total[tail] - target) <= .05) >= .9
            fill_ok = abs(local[FILL - 1] - 1) <= .05 if policy != 'direct_start' else None
            labels = dict(window=anchor['window'], coupling=coupling, mismatch=mismatch,
                          kind=kind, disturbed=disturbed, seed=seed, target=target, policy=policy)
            cases.append(dict(**labels, low_fraction=low, fill_level=local[FILL - 1], fill_ok=fill_ok,
                              local_mae=error[tail].mean(), field_mae=abs(total[tail] - target).mean(),
                              local_ok=local_ok, field_ok=field_ok, settled_tau=settled,
                              overshoot=max(0., local[FILL:].max() - target),
                              effort=TICK * np.sum(drive ** 2), switches=np.count_nonzero(np.diff(load))))
            if anchor is anchors[1] and coupling == 3 and mismatch == 0 and seed == SEED and target == .5:
                for step, values in enumerate(trace[:, index]):
                    traces.append(dict(**labels, tau=(step + 1 - FILL) * TICK, local=values[0],
                                       total=values[1], observed=values[2], command=values[3], load=values[4]))
    return cases, traces


def probe_maps(anchor, coupling, mismatch, interval, shifted, perturbation):
    """One transition per hidden state and cyclic (drive, load, sense) assignment."""
    base = generator(anchor, coupling, mismatch, shifted)
    matrices = np.empty((2, 3, 3, 3), complex)
    for bit, role in product(range(2), range(3)):
        loaded = load_site(base, (role + 1) % 3, boundary(anchor, 'historical'))
        loaded[1, 1] += 2j * bit * perturbation
        matrices[bit, role] = loaded
    return np.stack([expm(interval * matrix) for matrix in matrices.reshape(-1, 3, 3)]).reshape(matrices.shape)


def impulses(maps, roles, commands):
    """Paired noiseless response; the velocity-like kick precedes each interval."""
    if len(roles) != len(commands):
        raise ValueError('expected one assignment per command')
    state = np.zeros((2, 3), complex)
    outputs = []
    for role, command in zip(roles, commands):
        state[:, role] += command
        state = np.einsum('bij,bj->bi', maps[:, role], state)
        outputs.append(state[:, (role + 2) % 3])
    return np.array(outputs).T


def probe_draws(seed, variable, noise, repeated):
    """Pair the two states on the same unknown delivered gain, not on sensor noise."""
    random = np.random.default_rng(seed)
    gains = random.uniform(.8, 1.2, PAIRS) * np.exp(1j * random.uniform(-np.pi / 6, np.pi / 6, PAIRS))
    gain = np.repeat(gains if variable else np.ones(PAIRS), 2)[:, None]
    command = np.ones(PROBES) / np.sqrt(PROBES) if repeated else np.eye(PROBES)[0]
    delivered = gain * command
    wire = delivered + phasor_noise(random, delivered.shape, .002)
    estimate = np.cumsum(wire * command, axis=1) / np.cumsum(command ** 2)
    rx_noise = phasor_noise(random, delivered.shape, noise)
    return dict(gain=gain, command=command, wire=wire, estimate=estimate,
                background=PICKUP * delivered + rx_noise, noise=noise)


def trajectory(maps, calibration, draws, policy, replay=None, broken=False):
    """Return receiver, nominal prediction at unit source, and causal action log."""
    commands = draws['command']
    command_count = len(draws['gain'])
    if policy in ('fixed', 'rotating'):
        roles = np.arange(PROBES) % 3 if policy == 'rotating' else np.zeros(PROBES, int)
        nominal = impulses(calibration, roles, commands)[:1]
        response = np.tile(impulses(maps, roles, commands), (command_count // 2, 1))
        rx = draws['background'] + (0 if broken else response * draws['gain'])
        return rx, nominal, np.broadcast_to(roles, rx.shape)
    if policy not in ('feedback', 'yoked') or (policy == 'yoked' and replay is None):
        raise ValueError('unknown probing policy or missing replay')
    indices = np.arange(command_count)
    state = np.zeros((command_count, 3), complex)
    predicted = np.zeros_like(state)
    rx = draws['background'].copy()
    model = np.zeros_like(rx)
    decisions = np.zeros(rx.shape, int)
    active = np.zeros(command_count, int)
    for step, command in enumerate(commands):
        if replay is not None:
            active = replay[:, step]
        decisions[:, step] = active
        pickup = (active + 2) % 3
        state[indices, active] += command
        predicted[indices, active] += command
        state = np.einsum('bij,bj->bi', maps[indices % 2, active], state)
        predicted = np.einsum('bij,bj->bi', calibration[0, active], predicted)
        model[:, step] = predicted[indices, pickup]
        if not broken:
            rx[:, step] += state[indices, pickup] * draws['gain'][:, 0]
        residual = rx[:, step] - (model[:, step] + PICKUP * command) * draws['estimate'][:, step]
        active = (active + (abs(residual) < 3 * draws['noise'])) % 3
    return rx, model, decisions


def accuracy(train, test):
    """Balanced, alternating absent/present pairs. Fit regularized Fisher weights on train only."""
    def features(values):
        if np.iscomplexobj(values):
            return np.concatenate([values.real, values.imag, abs(values)], axis=1)
        return values

    design = features(train)
    centroids = design.reshape(-1, 2, design.shape[1]).mean(axis=0)
    centered = design - np.tile(centroids, (len(design) // 2, 1))
    scatter = centered.T @ centered
    regularizer = .001 * scatter.trace() / len(scatter) + 1e-12
    weights = np.linalg.solve(scatter + np.eye(len(scatter)) * regularizer, centroids[1] - centroids[0])
    predicted = (features(test) - centroids.mean(axis=0)) @ weights > 0
    return float(np.mean(predicted == (np.arange(len(predicted)) % 2)))


def observe(maps, calibration, draws, policy, replay=None):
    rx, nominal, actions = trajectory(maps, calibration, draws, policy, replay)
    estimate = draws['estimate']
    background = draws['background']
    if policy == 'feedback':
        background, _, _ = trajectory(maps, calibration, draws, policy, broken=True)
    shuffled = np.roll(estimate, len(estimate) // 2, axis=0)
    residual = rx / estimate - PICKUP * draws['command'] - nominal
    return dict(wire=draws['wire'], receiver=rx, command_residual=rx - nominal - PICKUP * draws['command'],
                paired=residual, first=residual[:, :1],
                shuffled=rx / shuffled - PICKUP * draws['command'] - nominal,
                broken=background / estimate - PICKUP * draws['command'],
                nominal_only=estimate * (nominal + PICKUP * draws['command']), actions=actions)


def score_probes(train, test):
    scores = {key: accuracy(train[key], test[key]) for key in train if key != 'actions'}
    pivot = int(np.mean(abs(train['receiver']) ** 2, axis=0).argmax())
    self_features = [values['receiver'] * np.exp(-1j * np.angle(values['receiver'][:, pivot:pivot + 1]))
                     for values in (train, test)]
    scores['self_reference'] = accuracy(*self_features)
    actions = [np.eye(3)[values['actions']].reshape(len(values['actions']), -1) for values in (train, test)]
    scores['actions_only'] = accuracy(*actions)
    scores['over_wire_pp'] = 100 * (scores['paired'] - scores['wire'])
    best_rx = max(scores['receiver'], scores['self_reference'], scores['command_residual'])
    scores['over_receiver_pp'] = 100 * (scores['paired'] - best_rx)
    scores['over_first_pp'] = 100 * (scores['paired'] - scores['first'])
    controls = all(abs(scores[key] - .5) <= .05 for key in ('wire', 'broken'))
    scores['state_ok'] = controls and scores['paired'] >= .75 and scores['over_wire_pp'] >= 10
    scores['reference_ok'] = (scores['state_ok'] and scores['over_receiver_pp'] >= 5
                              and scores['paired'] - scores['shuffled'] >= .05)
    return scores


def yoked_schedule(actions):
    """Use a different pair's feedback sequence, balanced across donor classes."""
    pairs = np.arange(len(actions) // 2)
    donors = 2 * np.roll(pairs, 1) + pairs % 2
    return np.repeat(actions[donors], 2, axis=0)


def observability(maps, rotate, noise):
    """Only C is seen initially. Compare two fields separated by one unit at B."""
    product_map = np.eye(3, dtype=complex)
    rows = [product_map[2]]
    for step in range(PROBES):
        role = step % 3 if rotate else 0
        product_map = maps[0, role] @ product_map
        rows.append(product_map[(role + 2) % 3])
    operator = np.array(rows)
    singular = np.linalg.svd(operator, compute_uv=False)
    separation = abs(operator[:, 1])
    threshold = 3 * np.sqrt(2) * noise
    return dict(policy='rotating' if rotate else 'fixed', initial_difference=separation[0],
                peak_difference=separation.max(), threshold=threshold, resolvable=separation.max() > threshold,
                smallest_singular=singular[-1], usable_rank=int(np.sum(singular > threshold)),
                condition=singular[0] / max(singular[-1], 1e-30))


def matched_error(matrix, interval, shift, expected):
    """Compare known-state scalar modal filters to fixed-role matrix propagation."""
    matrix = load_site(matrix, 1, 2j * shift)
    poles, vectors = np.linalg.eig(matrix)
    residues = vectors[2] * np.linalg.solve(vectors, [1., 0., 0.])
    taps = np.exp(interval * np.outer(np.arange(1, PROBES + 1), poles)) @ residues
    commands = np.ones(PROBES) / np.sqrt(PROBES)
    predicted = np.convolve(commands, taps)[:PROBES]
    return float(np.max(abs(predicted - expected)))


def probe_sweep(anchors):
    trials, policies, visibility, traces = [], [], [], []
    configurations = product(anchors, COUPLINGS, MISMATCH, INTERVALS)
    for config_id, (anchor, coupling, mismatch, interval) in enumerate(configurations):
        base = dict(window=anchor['window'], coupling=coupling, mismatch=mismatch, interval_tau=interval)
        historical = anchor['shift_linewidths']
        seed = SEED + 2 * config_id
        for name, delta in zip(SHIFTS, (0., historical / 2, historical, 1.)):
            maps = [probe_maps(anchor, coupling, mismatch, interval, shifted, delta) for shifted in (False, True)]
            roles = np.zeros(PROBES, int)
            signal = impulses(maps[1], roles, np.ones(PROBES) / np.sqrt(PROBES))
            reference = load_site(generator(anchor, coupling, mismatch, True), 1, boundary(anchor, 'historical'))
            oracle = matched_error(reference, interval, delta, signal[1])
            if oracle > 1e-9:
                raise ValueError('modal and state models disagree')
            if name == 'historical':
                for noise, rotate in product(NOISE, (False, True)):
                    visibility.append(dict(**base, noise=noise, **observability(maps[1], rotate, noise)))
                for repeated in (False, True):
                    command = np.ones(PROBES) / np.sqrt(PROBES) if repeated else np.eye(PROBES)[0]
                    states = impulses(maps[1], roles, command)
                    for step in range(PROBES):
                        left, right = states[:, step]
                        traces.append(dict(**base, repeated=repeated, step=step + 1,
                                           elapsed_tau=(step + 1) * interval, drive=command[step],
                                           absent_re=left.real, absent_im=left.imag,
                                           present_re=right.real, present_im=right.imag,
                                           change=abs(right - left)))
            for noise, variable, repeated in product(NOISE, (False, True), (False, True)):
                draws = [probe_draws(seed + session, variable, noise, repeated) for session in range(2)]
                fixed = [observe(matrix, maps[0], inputs, 'fixed') for matrix, inputs in zip(maps, draws)]
                labels = dict(**base, noise=noise, source_varies=variable, repeated=repeated,
                              shift=name, shift_linewidths=delta, seed=seed)
                scores = score_probes(*fixed)
                trials.append(dict(**labels, **scores, oracle_error=oracle,
                                   blind_model_error=np.max(abs(signal[1] - signal[0]))))
                if not (name == 'historical' and repeated and variable):
                    continue
                policies.append(dict(**labels, policy='fixed', **scores))
                for policy in ('rotating', 'feedback', 'yoked'):
                    observed = [observe(matrix, maps[0], inputs, policy,
                                        schedules[session] if policy == 'yoked' else None)
                                for session, (matrix, inputs) in enumerate(zip(maps, draws))]
                    if policy == 'feedback':
                        schedules = [yoked_schedule(record['actions']) for record in observed]
                    policies.append(dict(**labels, policy=policy, **score_probes(*observed)))
    return dict(probes=trials, schedules=policies, visibility=visibility, evolution=traces)