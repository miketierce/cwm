"""R169. Simultaneous set queries: separated stimulus, voltage-only readers and audits."""

from math import comb

import numpy as np

from analysis.cassette_chord import GRID, PRIOR, THRESHOLD, folded, pooled, split, voltage
from analysis.cassette_exception import SIZE
from analysis.cassette_run_gate import WIDTH
from simulations.cassette_chord import COMMON_GATE, LIMIT, SCALE, electrical_modes, junction_model, port_trace
from simulations.cassette_delay_compare import HIGH, LOW
from simulations.cassette_fixed_rom import ALLOWANCE, TONES, WINDOW


SEED = 20261216
PROBES = ('ordinary', 'one', 'stack')
PER_ROW = LIMIT * len(PROBES)


def domain(selected):
    for size in range(1, LIMIT + 1):
        count = len(selected) * comb(WIDTH, size)
        clear = sum(comb(WIDTH - int(width), size) for width in selected.sum(axis=1))
        yield dict(size=size, sets=count, clear=clear, veto=count - clear)


def patterns(row, mask):
    selected = np.flatnonzero(mask)
    ordinary = np.flatnonzero(~mask & (np.arange(SIZE) != row % SIZE))
    if len(selected):
        distances = abs(ordinary[:, None] - selected).min(axis=1)
        ordinary = ordinary[np.argsort(distances, kind='stable')]
    for size in range(1, LIMIT + 1):
        for maximum in (0, 1, size):
            chosen = selected[:maximum]
            yield np.r_[chosen, ordinary[:size - len(chosen)]]


def stimulus(selected, stressed, offset=0.):
    """The dense answer image, not the receiver, decides ground truth."""
    with np.load(PRIOR / 'images.npz', allow_pickle=False) as saved:
        answers, default = saved['dense'], saved['default']
    rng = np.random.default_rng(SEED)
    waves = np.empty((len(selected), PER_ROW, len(GRID)))
    truth = np.empty(waves.shape[:2], bool)
    for row, mask in enumerate(selected):
        for index, ids in enumerate(patterns(row, mask)):
            rank = ids - (ids > row % SIZE)
            veto = answers[SIZE + row * WIDTH + rank] != default[row]
            truth[row, index] = veto.any()
            if stressed:
                gain = np.where(veto, LOW, HIGH)
                phase = rng.uniform(-np.pi, np.pi, len(ids))
                if veto.sum() > 1:
                    phase[veto] = np.pi * (np.arange(veto.sum()) % 2)
            else:
                gain, phase = 1., 0.
            waves[row, index] = voltage(ids, gain, phase, offset=offset)
    return waves, truth


def electrical(waves, selected, stressed, reader):
    answers = np.zeros(waves.shape[:-1], bool)
    for row in np.flatnonzero(selected.any(axis=1)):
        sampled = waves[row].copy()
        if stressed:
            sampled[:, 0] += ALLOWANCE * np.sqrt(len(GRID) / 2)
        answers[row] = reader(sampled, selected[row])
    return answers


def glass_signals(waves, selected, pickups):
    """Each shared port receives its own chronological substream of full voltage records."""
    groups, wiring = split(selected, 4)
    uses = [[] for _ in groups]
    for row, ports in enumerate(wiring):
        for port in ports:
            uses[port].append(row)
    signals = np.zeros((*waves.shape[:2], 4))
    cutoffs = np.full((len(selected), 4), np.inf)
    for info in pickups:
        if info['lanes'] != 4 or not info['certified']:
            raise ValueError('need the qualified four-lane bank')
        index = info['port']
        active = np.asarray(uses[index])
        model = junction_model(groups[index], 300)
        slots = active[:, None] * waves.shape[1] + np.arange(waves.shape[1])
        samples = waves[active].reshape(-1, waves.shape[2])
        scores = port_trace(model, GRID, slots.ravel(), samples).reshape(slots.shape)
        lane = np.flatnonzero(groups[index])[0] % 4
        signals[active, :, lane] = scores
        cutoffs[active, lane] = info['threshold']
    if {info['port'] for info in pickups} != {index for index, uses_here in enumerate(uses) if uses_here}:
        raise ValueError('incomplete physical routing')
    return signals, cutoffs


def circuit_signals(waves, selected, circuits):
    """Linear branch contributions sum before any comparison; each coil has its own history."""
    signals = np.zeros((*waves.shape[:2], 4))
    cutoffs = np.full((len(selected), 4), np.inf)
    for branch in range(SIZE):
        active = np.flatnonzero(selected[:, branch])
        if not len(active):
            continue
        slots = active[:, None] * waves.shape[1] + np.arange(waves.shape[1])
        samples = waves[active].reshape(-1, waves.shape[2])
        scores = port_trace(electrical_modes(TONES[branch]), GRID, slots.ravel(), samples)
        signals[active, :, branch % 4] += scores.reshape(slots.shape)
    for record in circuits:
        if record['lanes'] == 4:
            if not record['certified']:
                raise ValueError('unqualified circuit row')
            row = record['row']
            lanes = np.unique(np.flatnonzero(selected[row]) % 4)
            cutoffs[row, lanes] = np.fromstring(record['thresholds'], sep=' ')
    return signals, cutoffs


def checked_read(truth, excess, name, stressed):
    margins = np.where(truth, excess, -excess) - ALLOWANCE
    if not (margins > 0).all():
        raise ValueError(f'inconsistent {name} decision with metering error')
    yield from counts(truth, excess > 0, name, stressed, 0., margins)


def sum_trials(selected, pickups, circuits, merged):
    for stressed in (False, True):
        waves, truth = stimulus(selected, stressed)
        for kind, signals, cutoffs in (('glass', *glass_signals(waves, selected, pickups)),
                                       ('circuit', *circuit_signals(waves, selected, circuits))):
            if kind == 'circuit':
                excess = (signals - cutoffs[:, None]).max(axis=-1)
                yield from checked_read(truth, excess, 'rlc4', stressed)
            active = np.isfinite(cutoffs)
            np.testing.assert_array_equal(active.any(axis=1), selected.any(axis=1))
            excess = np.where(active[:, None], signals - COMMON_GATE, -np.inf).max(axis=-1)
            yield from checked_read(truth, excess, kind + '_common', stressed)
            joined = [record['row'] for record in merged if record[kind]]
            excess[joined] = signals[joined].sum(axis=-1) - COMMON_GATE
            yield from checked_read(truth, excess, kind + '_sum', stressed)


def counts(truth, result, name, stressed, offset, margins=None):
    for size in range(1, LIMIT + 1):
        region = slice((size - 1) * len(PROBES), size * len(PROBES))
        expected = truth[:, region]
        actual = result[:, region]
        yield dict(reader=name, stressed=stressed, offset_hz=offset, size=size, cases=expected.size,
                   veto=expected.sum(), clear=(~expected).sum(), missed=(expected & ~actual).sum(),
                   false=(~expected & actual).sum(),
                   worst_margin=margins[:, region].min() if margins is not None else None)


def replay(selected, pickups):
    for stressed, offset in ((False, 0.), (True, 0.), (True, 100.), (True, 600.)):
        waves, truth = stimulus(selected, stressed, offset)
        for name, reader in (('folded8', folded), ('pooled5', pooled)):
            result = electrical(waves, selected, stressed, reader)
            if not offset:
                np.testing.assert_array_equal(result, truth)
            yield from counts(truth, result, name, stressed, offset)
        if not offset:
            signals, cutoffs = glass_signals(waves, selected, pickups)
            excess = (signals - cutoffs[:, None]).max(axis=-1)
            yield from checked_read(truth, excess, 'lane4', stressed)


def cancellation(selected, row=31):
    mask = selected[row]
    good = np.flatnonzero(~mask & (np.arange(SIZE) != row % SIZE))[0]
    first, second = np.flatnonzero(mask)[:2]
    template = np.exp(-2j * np.pi * TONES[mask, None] * GRID).sum(axis=0)
    for ids, phase in (([good], [0.]), ([first], [0.]), ([good, first, second], [0., .2, .2 + np.pi])):
        wave = voltage(ids, phase=phase)
        yield dict(row=row, ids=' '.join(map(str, ids)), phases=' '.join(map(str, phase)), veto=mask[ids].any(),
                   broadband=np.sqrt(2 * np.mean(wave ** 2)), coherent=2 * abs(template @ wave) / len(GRID),
                   pooled=pooled(wave, mask))


def switch_response():
    """Integrate each real commutator exactly between successive quarter-cycle edges."""
    angular = 2j * np.pi * TONES
    channels = []
    for frequency in TONES:
        steps = round(4 * frequency * WINDOW)
        times = np.linspace(0., WINDOW, steps + 1)
        integrals = np.diff(np.exp(times[:, None] * angular), axis=0) / angular
        signs = np.tile([[1, 1], [-1, 1], [-1, -1], [1, -1]], (steps // 4, 1))
        channels.append(np.pi / (2 * WINDOW) * (signs.T @ integrals))
    return np.asarray(channels)


def switch_limits(response):
    ideal = np.eye(SIZE)
    residual = max(abs(response[:, 0] - ideal).max(), abs(response[:, 1] - 1j * ideal).max())
    if residual > 1e-10:
        raise ValueError('unexpected commutator leakage')
    error = ALLOWANCE * (np.pi / (2 * np.sqrt(2.)) + np.sqrt(2.) + 1.)
    return dict(residual=residual, absent_upper=error, present_lower=SCALE * LOW - error, threshold=THRESHOLD,
                certified=error < THRESHOLD < SCALE * LOW - error)


def switch_reader(response):
    """Map in-band terminal samples to continuous-time switch integrals for simulation only."""
    harmonic = 2 * np.exp(-2j * np.pi * TONES[:, None] * GRID) / len(GRID)
    filters = (response @ harmonic).real

    def read(waves, mask):
        values = waves @ filters[mask].reshape(-1, len(GRID)).T
        return (np.linalg.norm(values.reshape(len(waves), -1, 2), axis=-1) > THRESHOLD).any(axis=1)

    return read


def switch_trials(selected, response):
    reader = switch_reader(response)
    for stressed in (False, True):
        waves, truth = stimulus(selected, stressed)
        result = electrical(waves, selected, False, reader)
        np.testing.assert_array_equal(result, truth)
        yield from counts(truth, result, 'switch', stressed, 0.)


def alternate_trace(model, active, waves):
    """The parity of a wall-clock slot, not the number of uses, selects the copy."""
    slots = np.asarray(active)[:, None] * waves.shape[1] + np.arange(waves.shape[1])
    records = waves[active]
    scores = np.empty(slots.shape)
    for parity in (0, 1):
        choose = slots % 2 == parity
        scores[choose] = port_trace(model, GRID, slots[choose], records[choose])
    return scores


def parity_trials(selected, plates, circuit):
    for stressed in (False, True):
        waves, truth = stimulus(selected, stressed)
        for name, records in (('work2', plates), ('paired_rlc', circuit)):
            enabled = np.zeros(len(selected), bool)
            gates = np.zeros(len(selected))
            shared = {}
            for record in records:
                if not record['certified']:
                    continue
                row = record['row']
                enabled[row] = True
                if name == 'work2':
                    group = shared.setdefault(record['group'], [])
                    gates[row] = gates[group[0]] if group else record['threshold']
                    group.append(row)
                else:
                    gates[row] = record['threshold']
            scores = np.zeros(truth.shape)
            if name == 'work2':
                for active in shared.values():
                    active.sort()
                    model = junction_model(selected[active[0]], 300)
                    scores[active] = alternate_trace(model, active, waves)
            else:
                for branch in range(SIZE):
                    active = np.flatnonzero(enabled & selected[:, branch])
                    if len(active):
                        scores[active] += alternate_trace(electrical_modes(TONES[branch]), active, waves)
            excess = scores - gates[:, None]
            result = excess > 0
            fallback = selected.any(axis=1) & ~enabled
            result[fallback] = electrical(waves[fallback], selected[fallback], stressed, pooled)
            np.testing.assert_array_equal(result, truth)
            margins = np.where(enabled[:, None], np.where(truth, excess, -excess) - ALLOWANCE, np.inf)
            if margins.min() <= 0:
                raise ValueError('alternating power margin failed')
            yield from counts(truth, result, name, stressed, 0., margins)