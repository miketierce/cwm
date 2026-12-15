"""R123. Verify the same drafts and count a single pickup per mechanical junction."""

import numpy as np

from analysis.cassette_exception import SIZE
from analysis.cassette_exception_cost import events, price
from analysis.cassette_rom_service import bill
from simulations.cassette_fixed_rom import DRIVE, SLOT, WINDOW, recognition
from simulations.cassette_joint_rom import APERTURE


class JointReader:
    """Uniform tone inputs to one analog value per row, then one threshold and a veto."""

    def __init__(self, solution, thresholds, straps, base):
        self.coefficients = solution[0].real
        self.thresholds = thresholds
        self.straps = straps
        self.base = base

    def query(self, triples):
        score = sum(self.coefficients[:, port, symbols] for port, symbols in enumerate(triples.T))
        passed = score > self.thresholds[:, None]
        default = self.base[triples[:, 1] * SIZE + triples[:, 2]]
        return recognition(passed.sum(axis=0), self.straps[passed.argmax(axis=0)], default)


def junction_bill(row, hardware, path, monitored, qualify=False):
    if path not in ('wired', 'aperture', 'awake') or (path == 'wired' and (monitored or qualify)):
        raise ValueError('invalid service case')
    counts = events(dict(row, path='joint', stage=-1))
    attempts = row['attempts']
    slots = attempts + (SIZE if qualify else 0)
    rows = hardware['pickups']
    references = hardware['references'] if monitored else 0
    counts['helper_bytes'] += (hardware['straps'] + 7) // 8
    counts['operations'] += 3 * slots + attempts + (4 + references if monitored else 0) * slots
    contacts = hardware['contacts'] + hardware['plates'] + rows
    drive = acquisition = comparison = 0.
    if path == 'wired':
        contacts += hardware['keys']
    else:
        counts['setup_ms'] += 1000 * SLOT * slots
        drive = slots * 3 * DRIVE * 1000
        acquisition = slots * rows * (APERTURE if path == 'aperture' else WINDOW) * 1000
        comparison = .001 * rows * slots
    routing = .001 * slots * contacts
    budget = price(row, counts)
    overhead = budget['other_nj'] + drive + acquisition + comparison + routing
    singles = row['singles'] * 1000
    return dict(method=row['method'], path=path, monitored=monitored, qualify=qualify,
                slots=slots, pickups=0 if path == 'wired' else rows, reference_updates=references * slots,
                control_ops=counts['operations'], standby_nj=budget['standing_nj'], routing_nj=routing, drive_nj=drive,
                acquisition_nj=acquisition, decision_nj=comparison, support_nj=overhead,
                per_id_1_5_nj=(singles + 1500 * attempts + overhead) / row['tokens'],
                per_id_2_nj=(singles + 2000 * attempts + overhead) / row['tokens'])


def cost_tables(verified, resources):
    hardware = {item['bank']: item for item in resources}
    calls = {row['method']: row for row in verified}
    count = calls['base']['tokens']
    serial = dict(method='serial', tokens=count, singles=count, attempts=0, wrong=0, windows=count, discarded=0)
    controls = [bill(serial, 'serial')]
    for name in ('base', 'dense', 'indexed', 'sparse'):
        controls.append(bill(calls[name], name, dict(rows=hardware['single']['keys'])))
    estimates, limits = [], []
    for name in hardware:
        row = calls[name]
        parts = hardware[name]
        estimates.append(junction_bill(row, parts, 'wired', False))
        for monitored in ((False, True) if name == 'single' else (name != 'omit',)):
            for path in ('aperture', 'awake'):
                for cold in (False, True):
                    estimates.append(junction_bill(row, parts, path, monitored, cold))
    direct = controls + [item for item in estimates if item['path'] == 'wired']
    for item in estimates:
        if item['path'] != 'aperture' or item['qualify']:
            continue
        row = calls[item['method']]
        floor = bill(row, 'floor')
        for multiple, field in ((1.5, 'per_id_1_5_nj'), (2., 'per_id_2_nj')):
            best = min(direct, key=lambda case: case[field])
            unit = count / row['attempts']
            ceiling = (best[field] - floor[field]) * unit
            remaining = (best[field] - item[field]) * unit + (item['acquisition_nj'] + item['decision_nj']) / item['slots']
            limits.append(dict(method=item['method'], monitored=item['monitored'], pair_multiple=multiple,
                               best=best['method'], bank_nj_per_request=ceiling,
                               before_support_pj_per_pickup=1000 * ceiling / item['pickups'],
                               after_support_pj_per_pickup=1000 * remaining / item['pickups']))
    return controls, estimates, limits