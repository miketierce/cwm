"""R363. Test the two-path reference against leaving the hardware at one setting."""

from collections import defaultdict
from itertools import product

import numpy as np

from analysis.cassette_flight import NOISE, TOLERANCE
from analysis.cassette_flight_history import adc
from analysis.cassette_rendezvous_challenge import motion
from analysis.cassette_rendezvous_return import MULTIPLIERS
from analysis.cassette_stencil_bin import certificate
from analysis.cassette_stencil_reference import KNOTS, MIDDLE, NAMES, PROBES, bounds, decisions, score
from analysis.cassette_stencil_refine import updated
from analysis.cassette_stencil_service import rail, service
from analysis.cassette_stencil_validation import COUNT, LIMIT, STEPS, cohort
from simulations.cassette_frame_transient import LOWPASS
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil_rail import returns


SEEDS = (20261268, 20261269, 20261270)
SUPPORT_SEED = 20261271
SIGNS = np.array(list(product((-1., 1.), repeat=4))).reshape(-1, 2, 2)


def fixtures(count=COUNT):
    return list(cohort(count, SEEDS, SUPPORT_SEED))


def sense(case, level, original, knots, steps=STEPS):
    errors = case.errors(False)
    hardware, ratio = rail(case, level, False, original.rail)
    wave = next(returns(hardware, ['ordinary'], LOWPASS * (1 + errors.cutoff), steps))
    isolated = motion(wave, np.r_[PROBES, SAMPLES], errors, ratio)[:, :, MIDDLE] / (2 * original.span)
    peak = abs(isolated).max() + NOISE
    if peak >= LIMIT:
        raise ValueError('reference pilot overload')
    signals = isolated[:, :2] * np.array([-1., 1.])[:, None]
    scores, samples = bounds(signals)
    chosen, possible = decisions(knots, scores)
    exact = score(adc(signals + NOISE * SIGNS))
    reachable = np.unique(np.searchsorted((knots[:-1] + knots[1:]) / 2, exact))
    if set(reachable) != set(possible) or not np.allclose([exact.min(), exact.max()], scores[::2], atol=1e-12):
        raise ValueError('reference decision interval is not tight')
    estimates = np.interp(scores, knots, KNOTS)
    live, _ = rail(case, level, True, original.rail)
    diagnostic = dict(fixture=case.index, level=level, score_low=scores[0], score=scores[1], score_high=scores[2],
                      estimate=estimates[1], installed=hardware.compliance_us, live=live.compliance_us,
                      install_error=abs(estimates[1] - hardware.compliance_us),
                      live_error=abs(estimates[1] - live.compliance_us),
                      install_bound=abs(estimates - hardware.compliance_us).max(),
                      live_bound=abs(estimates - live.compliance_us).max(), guard=peak,
                      preset=NAMES[chosen], possible=' '.join(NAMES[index] for index in possible), choices=len(possible))
    return diagnostic, signals, samples


def compare(cases, plans, knots, steps=STEPS):
    records, raw = service(cases, {}, plans, steps)
    decisions_log, examples, bins = [], defaultdict(list), []
    service_rows, resolved = {}, {}
    for row in records:
        if not row['pilots'] or not row['level']:
            continue
        name, level, fixture = row['plan'], row['level'], row['fixture']
        prefix = f'{name}_{level}_'
        result, witness = certificate(row, raw[prefix + 'matrix'][fixture], raw[prefix + 'install'][fixture],
                                      raw[prefix + 'inverse'][0])
        bins.append(result)
        for key, value in witness.items():
            examples['bin_' + key].append(value)
        service_rows[fixture, level, name] = row
        resolved[fixture, level, name] = result
    for case in cases:
        for level in MULTIPLIERS:
            setting, signals, samples = sense(case, level, plans['original'], knots, steps)
            examples['signed'].append(signals)
            examples['samples'].append(samples)
            nominal = service_rows[case.index, level, setting['preset']]
            permitted = setting['possible'].split()
            options = [service_rows[case.index, level, name] for name in permitted]
            codes = [resolved[case.index, level, name] for name in permitted]
            worst = max(options, key=lambda item: item['upper'])
            decisions_log.append(dict(**setting, nominal=nominal['upper'], nominal_pass=nominal['served'],
                                      correct=nominal['correct'], realized=nominal['realized'], worst=worst['plan'],
                                      upper=worst['upper'], served=int(all(row['served'] for row in options)),
                                      bin_upper=max(row['upper'] for row in codes),
                                      bin_lower=max(row['lower'] for row in codes),
                                      failed=int(any(row['failed'] for row in codes)),
                                      passed=int(all(row['passed'] for row in codes))))
    raw.update({name: np.stack(values) for name, values in examples.items()})
    return records, decisions_log, bins, raw


def compare_counts(log, entries):
    for level in MULTIPLIERS:
        selected = [row for row in log if row['level'] == level]
        baseline = {row['fixture']: row for row in entries if row['plan'] == 'original' and row['pilots']
                    and row['level'] == level}
        if len(selected) != len(baseline):
            raise ValueError('incomplete paired comparison')
        yield dict(level=level, fixtures=len(selected), served=sum(row['served'] for row in selected),
                   original=sum(row['served'] for row in baseline.values()),
                   better=sum(row['served'] > baseline[row['fixture']]['served'] for row in selected),
                   worse=sum(row['served'] < baseline[row['fixture']]['served'] for row in selected),
                   passed=sum(row['passed'] for row in selected), failed=sum(row['failed'] for row in selected),
                   ambiguous=sum(row['choices'] > 1 for row in selected),
                   worst=max(row['upper'] for row in selected), correct=sum(row['correct'] for row in selected),
                   install_rms=np.sqrt(np.mean([row['install_error'] ** 2 for row in selected])),
                   live_rms=np.sqrt(np.mean([row['live_error'] ** 2 for row in selected])),
                   install_bound=max(row['install_bound'] for row in selected),
                   live_bound=max(row['live_bound'] for row in selected),
                   **{name: sum(row['preset'] == name for row in selected) for name in NAMES})


def refine(cases, plans, knots, log):
    for level in MULTIPLIERS:
        group = [row for row in log if row['level'] == level]
        nearest = min(group, key=lambda row: abs(row['upper'] - TOLERANCE))
        worst = max(group, key=lambda row: row['upper'])
        for reason, row in (('nearest', nearest), ('worst', worst)):
            case = cases[row['fixture']]
            fine, _, _ = sense(case, level, plans['original'], knots, STEPS * 2)
            results = [updated(case, name, level, pins={}, segments={}, plans=plans, steps=STEPS * 2)
                       for name in fine['possible'].split()]
            upper = max(result['upper'] for result, _, _ in results)
            served = all(result['served'] and peak < LIMIT and end <= 1000. for result, peak, end in results)
            if (fine['possible'] != row['possible'] or fine['preset'] != row['preset']
                    or abs(upper - row['upper']) > 1e-6 or served != bool(row['served'])):
                raise ValueError('calibration decision changed at higher density')
            yield dict(reason=reason, fixture=case.index, level=level, preset=row['preset'], original=row['upper'],
                       refined=upper, change=abs(upper - row['upper']), same=1)