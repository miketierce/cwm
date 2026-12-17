"""R346. Resource ledger for the change service, including a measurement lower bound."""

import numpy as np

from analysis.cassette_flight_history import adc
from analysis.cassette_rendezvous_phase import grid
from simulations.cassette_flight import END, RATE, WAKE
from simulations.cassette_rendezvous import DIFFERENCE, KEPT
from simulations.cassette_rendezvous_filament import DISTANCES


def missing(matrix):
    restricted = matrix @ (2 * DIFFERENCE.T)
    for omitted in range(4):
        retained = np.delete(matrix, omitted, axis=0)
        _, _, right = np.linalg.svd(np.delete(restricted, omitted, axis=0), full_matrices=True)
        direction = right[-1] / abs(right[-1]).max()
        history = 2 * DIFFERENCE.T @ direction
        values = retained @ history
        if adc(values).any() or adc(-values).any() or abs(history).max() > 1.:
            raise ValueError('invalid three-read witness')
        yield dict(omitted=omitted, residual=abs(values).max(), change=abs(DIFFERENCE @ history).max()), history


def physical_layout(name):
    if name == 'ring':
        return 0, 1, 0, 0, 0.
    if name.startswith('pin_'):
        return 1, 1, 1, 0, DISTANCES.mean() * 1000
    if name in ('electrical', 'pair8', 'pair_full'):
        return 1, 2, 1 if name == 'electrical' else 2, int(name == 'electrical'), DISTANCES.sum() * 1000
    return 2, 1, 1, 0, DISTANCES.sum() * 1000


def budget(study, entries, programs, pin_programs, baseline):
    schedules = dict(**programs, electrical=programs['balance'], pin_plain=pin_programs['ordinary'],
                     pin_shape=pin_programs['shared'])
    for row in entries:
        name = row['plan']
        launches, pickups, streams, combined, length = physical_layout(name)
        stored = name == 'ring'
        scalar = name in schedules
        if stored:
            reads, index_bytes, weights, last, bins = 8, 8, 1, 0., 0
        elif scalar:
            reads, index_bytes, weights = 4, 8, 1
            last = grid(schedules[name].phase)[-1]
            bins = int(np.ceil(last * RATE))
        else:
            picks = np.arange(KEPT) if name == 'pin_reference' else baseline[name].indices
            reads, index_bytes, weights = len(picks), len(picks), 4 * len(picks)
            bins = int((picks % KEPT).max()) + 1
            last = (bins - .5) / RATE
        launch_terms = dict(two36=10, two24=6, balance=2, pin_shape=5).get(name, int(not stored))
        select = 0. if stored else (WAKE - END + last) * 1e6
        calibration = row['pilots'] * reads
        yield dict(study=study, level=row['level'], plan=name, pilots=row['pilots'], fixtures=row['fixtures'],
                   served=row['served'], cold_service=0 if stored else row['served'],
                   launch_sites=launches, pickups=pickups, extent_mm=length, streams=streams, combiner=combined,
                   late=0 if stored else reads, pilot_values=calibration, late_bytes=0 if stored else (12 * reads + 7) // 8,
                   continuous_sps=12000 if stored else 0, retained=17 if stored else 0, ring_bytes=26 if stored else 0,
                   full_bins=streams * bins, cue_to_sample_us=select, slack_us=(.001 - END) * 1e6 - select,
                   products=4 if scalar or stored else weights, subtractions=4 if stored else 0,
                   receiver_bytes=8 * weights + index_bytes + 16 * combined,
                   waveform_terms=launch_terms, waveform_bytes=8 * launch_terms)