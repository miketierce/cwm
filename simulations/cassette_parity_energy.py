"""R110. Rail charge for whole-period unipolar commands on a series RC branch."""

import numpy as np

from simulations.cassette_clock import TICKS_PER_US
from simulations.cassette_return_stress import PAIRS, PERIOD


VOLTAGE = 3.3
EFFICIENCY = .9
DIRECT = ('integrated', 'enable', 'xor')
HYBRID = ('order', 'address')


def pulse_train(clock, width, gap, turn, code):
    if clock.bipolar or width <= 0 or gap < 0:
        raise ValueError('expected nonoverlapping unipolar bursts')
    starts = np.arange(width) + np.array([0, width + gap])[:, None]
    bits = PAIRS[code]
    rising = starts * clock.period + clock.delay[turn, 2, bits, None]
    falling = rising + clock.width[turn, 2, bits, None]
    return rising.ravel(), falling.ravel()


def terminal(rising, falling, slot_ticks, capacitance_nf=4.12, resistance=220., voltage=VOLTAGE):
    """Initially discharged. Account for incomplete HIGHs and the entire final LOW."""
    if not all(np.isfinite(value) and value > 0 for value in (capacitance_nf, resistance, voltage, slot_ticks)):
        raise ValueError('invalid branch or duration')
    rising, falling = np.asarray(rising), np.asarray(falling)
    if rising.ndim != 1 or rising.shape != falling.shape or not rising.size:
        raise ValueError('expected one rise and fall per pulse')
    high = falling - rising
    low = np.r_[rising[1:], slot_ticks] - falling
    if not (rising[0] >= 0 and (high > 0).all() and (low >= 0).all()):
        raise ValueError('overlap or edge outside packet')
    tau_ticks = resistance * capacitance_nf * 1e-3 * TICKS_PER_US
    supply_nj = heat_nj = start = 0.
    for on, off in zip(high, low):
        charge = -np.expm1(-on / tau_ticks)
        peak = start + (voltage - start) * charge
        supply_nj += voltage * capacitance_nf * (peak - start)
        heat_nj += .5 * capacitance_nf * ((voltage - start) ** 2 * -np.expm1(-2 * on / tau_ticks)
                                         + peak ** 2 * -np.expm1(-2 * off / tau_ticks))
        start = peak * np.exp(-off / tau_ticks)
    stored_nj = .5 * capacitance_nf * start ** 2
    np.testing.assert_allclose(heat_nj + stored_nj, supply_nj, rtol=1e-12, atol=1e-12)
    return dict(highs=len(high), high_ticks=high.sum(), supply_nj=supply_nj,
                heat_nj=heat_nj, stored_nj=stored_nj, end_v=start)


def branch_cases(clock, width, gap):
    ticks = PERIOD * clock.period
    for turn, code in np.ndindex(4, 2):
        rising, falling = pulse_train(clock, width, gap, turn, 1 + code)
        cost = terminal(rising, falling, ticks)
        if cost['end_v'] > 1e-12:
            raise ValueError('cannot assume the next slot begins discharged')
        yield dict(turn=turn, code=1 + code, slot_ticks=ticks, width_ticks=int(falling[0] - rising[0]), **cost)


def activity(flips, preset, results):
    """Cyclic stream, including visible changes on loading a new word's preset."""
    states = np.column_stack((preset, results)).astype(bool).ravel()
    commands = flips.astype(bool).ravel()

    def rises(bits):
        return np.count_nonzero(bits & ~np.roll(bits, 1))

    return dict(requests=commands.size, presets=len(preset), flips=commands.sum(),
                input_rises=rises(commands), output_rises=rises(states))


def costs(counts, branch, samples):
    """Per-request rail allowances; converter idle is already on the input side."""
    requests = counts['requests']
    duration_ms = branch['slot_ticks'] / (TICKS_PER_US * 1000.)
    per_ua = VOLTAGE * duration_ms
    presets = counts['presets'] / requests
    flips = counts['flips'] / requests

    def item(path, block, events=0., pf=10., ua=1., fixed_nj=0., input_nj=0.):
        static = ua * per_ua
        dynamic = events * pf * VOLTAGE ** 2 / 1000.
        rail = static + dynamic + fixed_nj
        return dict(path=path, block=block, events=events, pf=pf, ua=ua, static_nj=static, dynamic_nj=dynamic,
                    fixed_nj=fixed_nj, rail_nj=rail, conversion_nj=rail * (1 / EFFICIENCY - 1),
                    idle_input_nj=input_nj, input_nj=rail / EFFICIENCY + input_nj)

    yield item('common', 'converter', ua=0., input_nj=per_ua)
    yield item('common', 'wire_slot', 1 + counts['input_rises'] / requests)
    yield item('common', 'input_preset', 1 + presets)
    yield item('common', 'register', 1 + presets)
    yield item('common', 'output_load', counts['output_rises'] / requests, pf=20.)
    yield item('common', 'startup', ua=0., fixed_nj=1000 / 1024)
    yield item('integrated', 'existing_enable', flips, pf=1., ua=.1)
    yield item('enable', 'inverted_feedback', flips)
    yield item('xor', 'xor', 1.)
    yield item('order', 'sign_routing', 1.)
    yield item('address', 'xor', 1.)
    yield item('packet', 'reference', branch['slot_ticks'], pf=.001)
    yield item('packet', 'phase_gate', PERIOD + 3)
    yield item('packet', 'driver', branch['highs'])
    yield item('packet', 'terminal', ua=0., fixed_nj=branch['supply_nj'])
    yield item('packet', 'acquisition', samples)
    yield item('packet', 'projection_decision', samples + 1)
    yield item('packet', 'calibration', ua=0., fixed_nj=1000 / 1024)


def totals(items):
    common = sum(row['input_nj'] for row in items if row['path'] == 'common')
    for path in DIRECT + HYBRID:
        selected = [row for row in items if row['path'] == path or (path in HYBRID and row['path'] == 'packet')]
        extra = sum(row['input_nj'] for row in selected)
        drive = sum(row['input_nj'] for row in selected if row['block'] == 'terminal')
        yield dict(path=path, common_nj=common, support_nj=extra - drive, terminal_nj=drive,
                   exclusive_nj=extra, total_nj=common + extra)


def crossover(branch, hybrid):
    """Subtract only identical loads. Positive headroom is required for a strict saving."""
    per_ua = VOLTAGE * branch['slot_ticks'] / (TICKS_PER_US * 1000.)
    for ua in (1., 10., 100., 200.):
        direct = (ua * per_ua + VOLTAGE ** 2) / EFFICIENCY
        yield dict(avoidable_ua=ua, avoidable_pf=1000., direct_only_nj=direct,
                   drive_only_threshold_ua=branch['supply_nj'] / per_ua,
                   full_threshold_ua=hybrid['exclusive_nj'] * EFFICIENCY / per_ua,
                   available_for_support_nj=direct - hybrid['terminal_nj'],
                   full_savings_nj=direct - hybrid['exclusive_nj'])