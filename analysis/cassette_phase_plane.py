"""R133. Replay the two rows that defeated a velocity-only clock."""

import numpy as np

from analysis.cassette_clock_envelope import INTERVALS
from analysis.cassette_crossing import OUTPUT as PRIOR, PRIOR as MAGNITUDE
from analysis.cassette_event_bank import owners, ports
from analysis.cassette_execution_report import rows
from analysis.cassette_joint_rom import FOLLOWUP
from analysis.cassette_opposed import restore
from analysis.cassette_rom_service import address
from simulations.cassette_crossing import DWELL, WINDOW
from simulations.cassette_fixed_rom import ALLOWANCE, TONES
from simulations.cassette_phase_plane import aperture, direction, full_state, observe, plane, read


OUTPUT = PRIOR.parent / 'phase_plane_20261214'
BLOCKED = (252, 564)


def layout_rows():
    return restore(rows(MAGNITUDE / 'hybrid_layout.csv'))


def saved_launch(record, field):
    key = int(record.get('query', record.get('rival')))
    ids = np.array(np.unravel_index(key, (len(TONES),) * 3))
    gain, phase, transfer = (np.array([float(record[f'{name}_{bus}']) for bus in range(3)])
                             for name in ('gain', 'phase', 'transfer'))
    state = read(field, ids, gain, phase, transfer)
    state[1] += float(record.get('offset', ALLOWANCE))
    monitor = gain.mean() * float(record.get('bias', .99))
    return state / monitor, ALLOWANCE / monitor


def directions(state, error, velocity_sign):
    clean = state - np.array([0., velocity_sign * error])
    return direction(state, [error, 0.]), direction(clean, error)


def replay_witnesses(layout):
    details, intervals = [], []
    for index in BLOCKED:
        parts = layout[index][0]
        terms = plane(parts, *ports(parts))
        threshold = FOLLOWUP * (3 / len(parts))
        grid = observe(terms, np.linspace(-WINDOW / 2, WINDOW / 2, 257))
        original = rows(PRIOR / 'witnesses.csv', test='rising', row=index)
        for record in original:
            state, error = saved_launch(record, grid)
            scale = float(record['threshold']) / threshold
            np.testing.assert_allclose(state[1].max() * scale, float(record['peak']), atol=1e-10, rtol=0)
            for point, tick in (('center', 128), ('peak', state[1].argmax())):
                position, velocity = state[:, tick]
                stored, reliable = directions(state[:, tick], error, np.sign(float(record['offset'])))
                details.append(dict(row=index, goal=record['goal'], query=record['query'], point=point,
                                    time_us=(tick / 256 - .5) * WINDOW * 1e6, displacement=position, velocity=velocity,
                                    radius=np.hypot(position, velocity), threshold=threshold,
                                    direction=stored, reliable_direction=reliable))
        wanted, = [record for record in original if record['goal'] == 'miss']
        examples = rows(PRIOR / 'intervals.csv', row=index)
        times = np.array([(int(row['interval']) + .5) * WINDOW / INTERVALS - WINDOW / 2 for row in examples])
        times = np.minimum(times, WINDOW / 2 - DWELL) + DWELL / 2
        field = observe(terms, times)
        target, target_error = saved_launch(wanted, field)
        for tick, record in enumerate(examples):
            other, other_error = saved_launch(record, field[:, :, :, tick:tick + 1])
            correct = target[:, tick]
            rival = other[:, 0]
            if rival[1] <= correct[1]:
                raise ValueError('wrong interval or launch')
            first, guarded_on = directions(correct, target_error, -1)
            second, guarded_off = directions(rival, other_error, 1)
            intervals.append(dict(row=index, interval=record['interval'], wanted=wanted['query'], rival=record['rival'],
                                  time_us=times[tick] * 1e6, on_d=correct[0], on_v=correct[1], off_d=rival[0],
                                  off_v=rival[1], on_direction=first, off_direction=second, opposed=first * second < 0,
                                  guarded_on=guarded_on, guarded_off=guarded_off, reliable=guarded_on * guarded_off < 0,
                                  displacement_gap=abs(correct[0] - rival[0]) - target_error - other_error))
    return details, intervals


def snapshot(parts, index, **conditions):
    field = observe(plane(parts, *ports(parts), **conditions), [0.])[:, :, :, 0].real
    position, velocity = full_state(field)
    wanted = np.zeros(len(position), bool)
    wanted[address(owners(parts))] = True
    threshold = FOLLOWUP * (3 / len(parts))
    for name, score in (('velocity', abs(velocity)), ('displacement', abs(position)), ('radius', np.hypot(position, velocity))):
        rival = np.where(wanted, -np.inf, score).argmax()
        weakest = np.where(wanted, score, np.inf).argmin()
        yield dict(row=index, method=name, threshold=threshold, keys=wanted.sum(),
                   missed=(wanted & (score <= threshold)).sum(), false=(~wanted & (score > threshold)).sum(),
                   weakest=weakest, min_hit=score[weakest], rival=rival, max_wrong=score[rival],
                   gap=score[weakest] - score[rival])


def matched_launches():
    """Rounded search witnesses, not settings available to the receiver. Delays in us."""
    balanced = 3.1 * .99 / 1.01 - 2.
    yield 252, ((245831, [1.1, balanced, .9], [.171, -.25, -.25], [.98] * 3, 1.01),
                (250056, [.9, 1.1, 1.1], [.25] * 3, [.98, 1.02, 1.02], .99))
    yield 564, ((245555, [1.1, .9, balanced], [.25, -.25, .25], [.98] * 3, 1.01),
                (241330, [.9, 1.1, 1.1], [-.25, .25, -.09625], [1.02] * 3, .99))


def collisions(layout, base, expected):
    for index, launches in matched_launches():
        parts, value = layout[index]
        terms = plane(parts, *ports(parts))
        members = address(owners(parts))
        for mode, solution in (('instant', terms), ('mean', aperture(terms))):
            field = observe(solution, [0.])
            states, records = [], []
            for sequence, (key, gain, delay, transfer, bias) in enumerate(launches):
                ids = np.array(np.unravel_index(key, (len(TONES),) * 3))
                if (key in members) != (sequence == 0) or (expected[key] == value) != (sequence == 0):
                    raise ValueError('not a pair requiring different answers')
                if sequence and expected[key] != base[key]:
                    raise ValueError('rival has a correction elsewhere')
                phase = 2 * np.pi * TONES[ids] * np.array(delay) * 1e-6
                raw = read(field, ids, gain, phase, transfer)[:, 0]
                states.append(raw)
                records.append(dict(row=index, mode=mode, query=key, wanted=not sequence, base=base[key],
                                    expected=expected[key], raw_d=raw[0], raw_v=raw[1], monitor=np.mean(gain) * bias,
                                    bias=bias, **{f'gain_{bus}': gain[bus] for bus in range(3)},
                                    **{f'delay_us_{bus}': delay[bus] for bus in range(3)},
                                    **{f'phase_{bus}': phase[bus] for bus in range(3)},
                                    **{f'transfer_{bus}': transfer[bus] for bus in range(3)}))
            np.testing.assert_allclose(records[0]['monitor'], records[1]['monitor'], rtol=0, atol=1e-14)
            common = np.mean(states, axis=0)
            for record, state in zip(records, states):
                correction = common - state
                if abs(correction).max() >= ALLOWANCE:
                    raise ValueError('readings do not overlap')
                yield dict(**record, offset_d=correction[0], offset_v=correction[1],
                           measured_d=common[0], measured_v=common[1], spare=ALLOWANCE - abs(correction).max())