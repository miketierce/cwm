"""R15: reconstruct time-local, TX2-referenced pulse templates from archived stops."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from simulations.coupled_cassette import NULL_DIRECTORY, _offline_module, run_entries


RUN_ID = 'null_20261029_141642'
TARGETS = ('58510', '90615')
WIDTH_US = 200
READ_US = 350


def burst_response(template, split, ages, width=WIDTH_US):
    """Subtract two long-drive releases in the same rotating reference frame."""
    times = template['times']
    ages = np.asarray(ages)
    if width <= 0 or np.any(ages < times[0]) or np.any(ages + width > times[-1]):
        raise ValueError('burst exceeds measured support')
    samples = np.concatenate([ages, ages + width])
    indices = np.searchsorted(times, samples)
    if not np.array_equal(times[indices], samples):
        raise ValueError('age must be on the measured grid')
    end, start = np.split(template[split][indices], 2)
    return end - start


def load_archive(root: Path):
    folder = root / NULL_DIRECTORY
    entry, = [run for run in run_entries(root, NULL_DIRECTORY) if run['run_id'] == RUN_ID]
    for key in ('raw', 'meta'):
        if hashlib.sha256((root / entry[key + '_file']).read_bytes()).hexdigest() != entry[key + '_sha256']:
            raise ValueError(f'{key} capture hash mismatch')
    archived = json.loads((folder / 'null_result.json').read_text())
    for key, script in [('scoring', 'score_null.py'), ('capture', 'null_capture.py')]:
        if hashlib.sha256((folder / script).read_bytes()).hexdigest() != archived[key + '_sha256']:
            raise ValueError(f'changed historical script: {script}')
    scorer = _offline_module(folder / 'score_null.py', 'history_null_scorer')
    settings = entry['settings']
    fs = settings['sample_rate_hz']
    threshold = round(settings['trigger_mV'] / settings['range_B_mV'] * 32767)
    with np.load(root / entry['raw_file'], allow_pickle=False) as raw, \
            np.load(root / entry['meta_file'], allow_pickle=False) as archive:
        def counts(key):
            values = raw[key]
            return values.astype(np.int32) * (256 if values.dtype == np.int8 else 1)

        receiver = counts('ring_A') * float(raw['mv_per_count_A'])
        wire_counts = counts('ring_B')
        wire = wire_counts * float(raw['mv_per_count_B'])
        quiet = counts('quiet_A') * float(raw['mv_per_count_A'])
        meta = {key: archive[key] for key in archive.files}
    if np.any(meta['quiet_ovf']):
        raise ValueError('quiet trace overflow')
    templates, audit = {}, {}
    for target in TARGETS:
        rows = []
        old = archived['runs'][RUN_ID]['targets'][target]
        frequency = old['f_act_hz']
        for index in np.flatnonzero((meta['target'] == target) & np.isin(meta['cond'], ['S2', 'N'])):
            if any(meta[flag][index] for flag in ('ovf', 'clipA', 'clipB')):
                continue
            status, edge = scorer.rc.classify_down(wire_counts[index], threshold, fs, frequency)
            if status != 'ok':
                continue
            capture = dict(a_mv=receiver[index], b_mv=wire[index], edge_s=edge)
            received, tap, envelope = scorer.capture_metrics(capture, fs, frequency)
            if abs(tap) < 1 or edge + scorer.T_GRID[-1] + .5 * scorer.sr.ENV_WIN_S >= receiver.shape[1] / fs:
                raise ValueError('invalid reference or insufficient tail')
            rows.append((str(meta['cond'][index]), int(meta['cycle'][index]), received / tap,
                         envelope * np.exp(-1j * np.angle(tap))))
        halves = []
        counts_by_half = []
        for late in (False, True):
            split = {cond: [trace for name, cycle, _, trace in rows if name == cond and (cycle >= 5) == late]
                     for cond in ('S2', 'N')}
            counts_by_half.append({key: len(values) for key, values in split.items()})
            if min(counts_by_half[-1].values()) >= 3:
                second, combined = [np.mean(split[key], axis=0) for key in ('S2', 'N')]
                halves.append(np.column_stack([combined - second, second]))
        transfer, response = {}, {}
        band = (scorer.T_GRID >= .0003 - 1e-9) & (scorer.T_GRID <= .0015 + 1e-9)
        for cond in ('S2', 'N'):
            subset = [row for row in rows if row[0] == cond]
            transfer[cond] = np.mean([row[2] for row in subset])
            response[cond] = np.mean([row[3] for row in subset], axis=0)
        drive_ratio = abs(transfer['N'] / transfer['S2'])
        free_ratio = np.linalg.norm(response['N'][band]) / np.linalg.norm(response['S2'][band])
        np.testing.assert_allclose([drive_ratio, free_ratio], [old['rho_drive'], old['rho_free']], rtol=1e-6)
        times = np.rint(scorer.T_GRID * 1e6).astype(int)
        quiet_rms = scorer.sr.noise_sigma(quiet, frequency, fs)
        audit[target] = dict(frequency_hz=frequency, kept=counts_by_half, excluded=20 - len(rows),
                             quiet_rms_mv=quiet_rms, quiet_captures=len(quiet),
                             drive_ratio=drive_ratio, free_ratio=free_ratio,
                             history_begin_us=int(times[0]), history_end_us=int(times[-1]),
                             tx2_free_rms_mv=old['S2_free_rms_mV'], eligible=len(halves) == 2)
        if len(halves) == 2:
            templates[target] = dict(frequency=frequency, noise=quiet_rms, times=times,
                                     train=halves[0], test=halves[1])
    return templates, audit, entry