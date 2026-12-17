"""R403. Keep the accounting tied to the requested answer, not merely the device."""

from collections import defaultdict

import numpy as np

from analysis.cassette_cyclefold import DEVICE
from analysis.cassette_cyclefold_control import ADDRESS
from analysis.cassette_flight_history import BITS
from analysis.cassette_thirdlook_register import QUIET, SCHEDULE
from analysis.cassette_thirdlook_symbol import summary as words
from simulations.cassette_cyclefold import PERIOD
from simulations.cassette_flight import END, WAKE
from simulations.cassette_rendezvous_shape import SAMPLES


def controls(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row['scale'], row['tau_ms']].append(row)
    for (scale, tau), group in grouped.items():
        if len({row['fixture'] for row in group}) != len(group):
            raise ValueError('duplicate direct trial')
        yield dict(scale=scale, tau_ms=tau, fixtures=len(group), passed=sum(row['passed'] for row in group),
                   latest_us=max(row['latest_us'] for row in group), peak=max(row['peak'] for row in group),
                   minimum=min((row['margin'] for row in group if 'margin' in row), default=None),
                   upper=max((row['upper'] for row in group if 'upper' in row), default=None))


def bill(study, task, row, designs, banks, recovery):
    name = row.get('plan', 'direct')
    guide = row.get('guide', name)
    direct = name == 'direct'
    holds = direct and bool(row['tau_ms'])
    electrical = name in ('poles1', 'poles2')
    markers = direct and not holds
    gain_pilot = name == 'pilot'
    voltage_states = 4 if holds or electrical else 0
    products, tests, bits, streams = 0, 0, 0, 1
    indices = np.arange(4)
    device = None
    if markers:
        bits = dict(promise=5, symbols=8, strengths=48)[task]
        tests = int(task != 'strengths')
        products = 4 if task == 'strengths' else 0
        indices = np.array([], int)
    elif holds:
        products = 4 if task == 'strengths' else 0
        tests = 0 if products else 4
    elif name in banks:
        bank = banks[name]
        tests = len(bank.directions)
        products = tests * len(bank.picks)
        if electrical:
            streams = 4
            indices = np.full(4, ADDRESS)
        else:
            device = DEVICE
            indices = bank.picks
    else:
        design = designs[guide]
        device = design.device
        if task == 'strengths':
            indices = SCHEDULE if guide == 'register' else recovery[guide][row['reads']].picks
            products = len(indices) * 4
        else:
            indices = design.program.picks
            tests = 4
    reads = len(indices)
    if 'reads' in row and reads != row['reads']:
        raise ValueError('unbilled observations')
    last = (WAKE + SAMPLES[indices.max()] - END) * 1e6 if reads else 0.
    return dict(study=study, task=task, plan=name, guide=guide, phase=row.get('phase', 'live'),
                level=row.get('level', 0), scale=row['scale'], tau_ms=row.get('tau_ms'),
                minimum=row.get('minimum') if task == 'symbols' else None, fixtures=row['fixtures'],
                passed=row['passed'], cold_pass=0 if markers else row['passed'],
                source=int(device is not None), contacts=2 if device else 0, supports=2 if device else 0,
                length_mm=device.length * 1e3 if device else 0., loss=device.line.damping if device else None,
                voltage_states=voltage_states, register_bits=bits, streams=streams,
                early_samples_s=1. / PERIOD if direct else 0., early_adc_s=1. / PERIOD if markers else 0.,
                pilot_turns=QUIET + 4 if gain_pilot else 0, pilot_conversions=16 if gain_pilot else 0,
                live=reads, live_bytes=(reads * BITS + 7) // 8,
                full_bins=(indices.max() + 1) * streams if reads else 0,
                nominal_us=last, slack_us=(.001 - END) * 1e6 - last, products=products,
                tests=tests, at_ten=1. / PERIOD if markers else 10 * reads)


def ledger(files, designs, banks, recovery):
    sources = (('R392', 'promise', 'services'), ('R392', 'promise', 'direct_summary'),
               ('R398', 'strengths', 'strength_summary'), ('R398', 'strengths', 'peak_summary'),
               ('R398', 'promise', 'register_binary_summary'), ('R399', 'symbols', 'word_summary'),
               ('R402', 'symbols', 'paired'), ('R402', 'promise', 'moved_binary_summary'))
    for study, task, table in sources:
        for entry in files[table]:
            row = dict(entry)
            if table == 'paired':
                row['minimum'] = .25
            yield bill(study, task, row, designs, banks, recovery)
    for row in words(files['moved_direct']):
        yield bill('R402', 'symbols', row, designs, banks, recovery)