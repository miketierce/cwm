"""R22-R23: causal differential detection and selective verification of an analog word."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from analysis.cassette_similarity_challenge import analog_flags
from analysis.cassette_word_challenge import signal
from simulations.cassette_history import WARMUP
from simulations.cassette_relational import phasor_noise
from simulations.cassette_similarity import BLOCK, WORD, calibrated, distance, score


SEED = 20261213 + 2200000
STRESSES = ('stable', 'down', 'up', 'ramp', 'reference_only')
REFRESH = 17
REJECT = .34
ACCEPT = .92


def pilot_ratio(power, traffic, stride=BLOCK):
    if stride == BLOCK:
        return calibrated(power, traffic)
    values = np.maximum(power[traffic.pilots], 1e-20)
    return power[traffic.unknown] / np.repeat(values, stride)


def refresh_traffic(traffic, frequency, rms, seed):
    """Additional known launches actually consume time and leave their own wake."""
    random = np.random.default_rng(seed)
    groups = len(traffic.unknown) // REFRESH
    size = groups * (REFRESH + 1)
    pilots = np.arange(groups) * (REFRESH + 1)
    unknown = (pilots[:, None] + np.arange(1, REFRESH + 1)).ravel()
    inputs = np.empty((WARMUP + size, len(WORD)), complex)
    inputs[:WARMUP] = traffic.inputs[:WARMUP]
    inputs[WARMUP + unknown] = traffic.inputs[WARMUP + traffic.unknown]
    shape = (groups, len(WORD))
    inputs[WARMUP + pilots] = (WORD * random.uniform(.9, 1.1, shape)
                               * np.exp(1j * np.pi * frequency * 1e-6 * random.normal(size=shape)))
    inputs[WARMUP + pilots[::4]] = traffic.inputs[WARMUP + traffic.pilots]
    noise = phasor_noise(random, (1, size), rms)
    noise[0, unknown] = traffic.noise[0, traffic.unknown]
    noise[0, pilots[::4]] = traffic.noise[0, traffic.pilots]
    return replace(traffic, pilots=pilots, unknown=unknown, inputs=inputs, noise=noise,
                   other_noise=phasor_noise(random, size, rms))


def voltage(traffic, stress, stride=BLOCK):
    """One 68-unknown block starts at unity. Extra probes see the change, not a reset."""
    time = np.tile(np.arange(1, BLOCK + 1), len(traffic.unknown) // BLOCK)
    position = np.zeros(len(traffic.other_noise), float)
    position[traffic.unknown] = time
    position[traffic.pilots] = time[::stride] - 1
    delta = .08 * (position > 0)
    common = {'stable': 0., 'up': delta, 'down': -delta,
              'ramp': .08 * position / BLOCK, 'reference_only': 0.}[stress]
    gain = np.broadcast_to(1. + common, position.shape)
    return gain, gain + delta if stress == 'reference_only' else gain


def bridge(power, reference, traffic):
    """Equivalent to comparing power against a scaled live reference at each threshold."""
    return calibrated(power / np.maximum(reference, 1e-20), traffic)


def channels(traffic, fast, primary, partner, nominal, seed):
    """Common signal and companion pilot. The companion never receives the unknown signs."""
    count = len(traffic.other_noise)
    random = np.random.default_rng(seed)
    amplitude = abs(nominal[0] @ WORD)
    pilot_word = np.broadcast_to(WORD, traffic.inputs.shape)
    inputs = traffic.inputs[WARMUP:]
    return dict(signal=signal(primary, traffic.inputs, count),
                fast=signal(primary, fast.inputs, len(fast.other_noise)),
                matched=signal(primary, pilot_word, count), other=signal(partner, pilot_word, count),
                accumulator=(inputs @ WORD) * (amplitude / len(WORD)),
                verify_noise=phasor_noise(random, count, fields_rms(traffic)),
                monitor_error=random.normal(0., .01, count))


def fields_rms(traffic):
    return np.sqrt(np.mean(abs(traffic.noise[0]) ** 2))


def levels(traffic, fast, fields, stress):
    common, extra = voltage(traffic, stress)
    frequent, _ = voltage(fast, stress, REFRESH)
    measured = abs(common * fields['signal'] + traffic.noise[0]) ** 2
    electronic = abs(common * fields['accumulator'] + fields['verify_noise']) ** 2
    fast_power = abs(frequent * fields['fast'] + fast.noise[0]) ** 2
    monitor = (extra * (1 + fields['monitor_error'])) ** 2
    split = abs(common * fields['signal'] / np.sqrt(2) + traffic.noise[0]) ** 2
    readings = dict(held=calibrated(measured, traffic), refresh=pilot_ratio(fast_power, fast, REFRESH),
                    live_rx=bridge(measured, monitor, traffic),
                    accumulator=calibrated(electronic, traffic), electronic_live=bridge(electronic, monitor, traffic))
    for name in ('matched', 'other'):
        reference = abs(extra * fields[name] / np.sqrt(2) + traffic.other_noise) ** 2
        readings[name] = bridge(split, reference, traffic)
    return readings


def decisions(level, verifier, policy):
    """An irreversible reject precedes any access to a buffered input."""
    if policy not in ('survivors', 'middle'):
        raise ValueError('unknown verification policy')
    direct = level >= ACCEPT if policy == 'middle' else np.zeros(len(level), bool)
    verify = (level >= REJECT) & ~direct
    output = np.full(len(level), 2, int)
    output[direct] = 0
    output[verify] = analog_flags(verifier[verify])
    return output, verify


def evaluate(truth, output, verify=None, rejected=None):
    record = score(truth, output)
    stats = {key: record[key] for key in ('exact_recall', 'exact_worst_fp', 'near0', 'near1', 'near_worst_fp',
                                         'near_precision', 'near_hits', 'near_misses', 'near_false',
                                         'exact_ok', 'near_ok', 'three_ok')}
    stats['joint'] = record['exact_ok'] and record['near_ok']
    if verify is None:
        return stats
    lost = [int(np.sum(rejected & (truth == count))) for count in (0, 1)]
    survival = min(1 - lost[count] / np.sum(truth == count) for count in (0, 1))
    forwarded = np.mean(verify)
    blocks = verify.reshape(-1, BLOCK).sum(axis=1)
    return dict(**stats, lost_exact=lost[0], lost_one=lost[1], min_survival=survival,
                forwarded=forwarded, verified=int(np.sum(verify)), p95_per_block=float(np.percentile(blocks, 95)),
                max_per_block=int(blocks.max()),
                cascade_ok=bool(stats['joint'] and survival >= .995 and forwarded <= .2))


def screen(traffic, readings):
    truth = distance(traffic.signs)
    verifier = readings['electronic_live']
    for name, level in readings.items():
        yield name, 'direct', evaluate(truth, analog_flags(level))
        if name not in ('accumulator', 'electronic_live'):
            for policy in ('survivors', 'middle'):
                prediction, verify = decisions(level, verifier, policy)
                yield name, policy, evaluate(truth, prediction, verify, level < REJECT)