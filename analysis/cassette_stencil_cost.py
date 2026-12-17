"""R365. Pay for conversion, calibration, the physical topology and the direct delay."""

import numpy as np
from scipy.stats import binomtest

from analysis.cassette_flight_history import BITS
from analysis.cassette_rendezvous_phase import grid
from analysis.cassette_stencil import SHIFTS, program
from analysis.cassette_stencil_pilot import OPTIONS
from analysis.cassette_stencil_remote import TEST
from simulations.cassette_flight import END, RATE, SLOT, WAKE
from simulations.cassette_rendezvous_filament import DISTANCES
from simulations.cassette_rendezvous_shape import SAMPLES
from simulations.cassette_stencil import TICK


def timing_summary(rows):
    for level in (1, 8):
        for name in OPTIONS:
            group = [row for row in rows if row['level'] == level and row['plan'] == name]
            if not group or len({row['fixture'] for row in group}) != len(group):
                raise ValueError('incomplete phase comparison')
            yield dict(plan=name, level=level, fixtures=len(group), served=sum(row['served'] for row in group),
                       nominal=sum(row['nominal_pass'] for row in group), pilots=group[0]['pilots'],
                       conversions=group[0]['conversions'], ambiguous=sum(row['choices'] > 1 for row in group),
                       correct=sum(row['correct'] for row in group), worst=max(row['worst'] for row in group))


def adoption(comparison, fixed):
    wins = sum(row['better'] for row in comparison)
    losses = sum(row['worse'] for row in comparison)
    selected = sum(row['served'] for row in comparison)
    names = {row['plan'] for row in fixed if row['level'] and row['pilots']}
    benchmark = max(sum(row['served'] for row in fixed if row['pilots'] and row['plan'] == name) for name in names)
    return dict(better=wins, worse=losses, selected=selected, fixed_best=benchmark,
                rule=int(selected > benchmark and all(row['served'] >= row['original'] for row in comparison)),
                sign_p=binomtest(wins, wins + losses).pvalue if wins + losses else 1.)


def ledger(study, record, plans, presets, segments):
    name, level = record['plan'], record['level']
    lag = study == 'R358'
    stored = name in ('ring', 'peak')
    matched = not stored
    supports = 0
    bridge = name in ('electrical', 'bridge')
    pickups = 2 if bridge or name == 'separate' else 1
    streams = 2 if name == 'separate' else 1
    sites = 0 if stored else (1 if pickups == 2 else 2)
    pilots = record['pilots']
    terms, extras = 1, 0
    extent, elapsed = 0., 0.
    if stored:
        reads, history, terms = (8, 17, 0) if lag else (12, 30, 0)
    elif lag:
        reads, history = (29 if name == 'full' else 4), 0
        if level:
            sites, supports, extent = 1, 1, 138.24
            terms = 1 if name in ('full', 'plain') else 5
            phase = program('moved_ordinary' if name == 'plain' else 'moved_shared').phase
            elapsed = SAMPLES[-1] if reads == 29 else grid(phase)[-1]
            if name in OPTIONS:
                extras = len(OPTIONS[name])
                elapsed += SHIFTS[list(OPTIONS[name])].max() * 1e-6
        else:
            extent = 1000 * DISTANCES.sum()
            terms = dict(two36=10, balance=2, electrical=1)[name]
            key = 'balance' if bridge else name
            elapsed = grid(program('opposed_' + key).phase)[-1]
    elif name in segments:
        reads, history, sites, supports, matched = 29, 0, 1, 2, False
        extent, elapsed = 1000 * segments[name][0].length, SAMPLES[-1]
    else:
        history, supports = 0, 1
        if study == 'R363':
            selected = list(presets.values()) if name == 'adaptive' else [presets[name]]
            terms = 6 if name == 'adaptive' else 2
            extras = 4 if name == 'adaptive' else 0
        else:
            key = 'balance' if study == 'R364' or name == 'electrical' else name
            selected = [plans[key]]
            terms = 1 if bridge else dict(balance=2, shared=5, independent=10).get(key, 1)
        extent = 1000 * selected[0].rail.sites[-1]
        if study == 'R364' and TEST[name]:
            extent += 1000 * TICK * TEST[name]
            matched, supports = False, 2
        reads = selected[0].inverse.shape[1]
        elapsed = max(item.times()[-1] for item in selected)
    scalar = reads == 4 or stored
    products = 4 if scalar else 4 * reads
    additions = (4 if lag else 8) if stored else (0 if scalar else 4 * (reads - 1))
    decoder = 1 if scalar else products
    settings = terms + decoder + int(reads == 4) + 2 * int(bridge) + extras
    late = 0 if stored else reads
    conversions = 8 if name == 'adaptive' else pilots * reads
    bins = int(np.ceil(elapsed * RATE - 1e-9)) * streams
    select = 0. if stored else (WAKE + elapsed - END) * 1e6
    return dict(study=study, request='lag' if lag else 'curvature', plan=name, level=level, pilots=pilots,
                fixtures=record['fixtures'], served=record['served'], cold=0 if stored else record['served'],
                launch_sites=sites, pickups=pickups, streams=streams, combiner=int(bridge), supports=supports,
                matched=int(matched), extent_mm=extent, pilot_values=conversions,
                pilot_buffer=history * pilots, switch=int(name == 'adaptive'), late=late,
                late_bytes=(BITS * late + 7) // 8, full_bins=bins, continuous_sps=1 / SLOT if stored else 0.,
                retained=history, ring_bytes=(BITS * history + 7) // 8, read_words=reads if stored else 0,
                cue_to_sample_us=select, slack_us=(.001 - END) * 1e6 - select, products=products,
                adds_or_subtracts=additions, doubles=4 if stored and not lag else 0,
                waveform_terms=terms, decoder_terms=decoder, parameter_bytes=settings * 8)


def budget(files, plans, presets, segments):
    for study, name in (('R358', 'lag_summary'), ('R358', 'timing_summary'), ('R359', 'services'),
                        ('R363', 'fixed_summary'), ('R363', 'trim_summary'), ('R364', 'remote_summary')):
        for item in files[name]:
            if name == 'timing_summary' and item['plan'] == 'fixed':
                continue
            if name == 'trim_summary':
                item = dict(item, plan='adaptive', pilots=3)
            if name == 'remote_summary':
                item = dict(item, level=int(item['plan'] != 'peak'), pilots=1)
            yield ledger(study, item, plans, presets, segments)