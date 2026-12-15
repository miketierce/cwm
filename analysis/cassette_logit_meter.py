"""R235. Replay a conditional voltage tolerance channel and price every refusal."""

import numpy as np

from analysis.cassette_chord import GRID, STRESSES
from simulations.cassette_delay_compare import HIGH, LOW
from simulations.cassette_fixed_rom import ALLOWANCE, DRIVE, SLOT, TONES, WINDOW
from simulations.cassette_logit_meter import DESIGNS, IDS, MAXIMUM, MINIMUM, Meter, encode, guard, model_for, threshold


SEED = 20261225
FINISH_NJ = (1., 10., 100.)
CAPS = (.25, .5, 1.)


def screens():
    for design in DESIGNS:
        conditions = dict(nominal={}, **STRESSES) if design in ('glass', 'capped') else dict(nominal={})
        for name, change in conditions.items():
            yield dict(design=design, geometry=name, **guard(model_for(design, **change)))


class Stream:
    def __init__(self, settings):
        self.settings = {row['design']: row for row in settings if row['geometry'] == 'nominal'}
        self.meters = {(label, stressed): Meter(model_for(label)) for label in DESIGNS for stressed in (False, True)}
        self.phasors = np.exp(2j * np.pi * TONES[IDS, None] * GRID)
        self.rng = np.random.default_rng(SEED)

    def replay(self, delta, radius, same):
        amplitudes = encode(delta, radius)
        safe = np.linalg.norm(delta, axis=1) < radius
        valid = radius > 0
        if (safe & ~same).any():
            raise ValueError('digital radius did not protect the stored winner')
        for stressed in (False, True):
            drives = amplitudes.astype(complex)
            if stressed:
                drives *= self.rng.uniform(LOW, HIGH, drives.shape)
                drives *= np.exp(1j * self.rng.uniform(-np.pi, np.pi, drives.shape))
            sizes = np.linalg.norm(drives, axis=1)
            unsafe = valid & ~safe
            if (sizes > MAXIMUM + 1e-10).any() or (sizes[unsafe] < MINIMUM - 1e-10).any():
                raise ValueError('source violates assumed norm bounds')
            samples = (drives @ self.phasors).real
            np.testing.assert_allclose(2 * (samples ** 2).mean(axis=1), sizes ** 2, atol=1e-10, rtol=0.)
            peak = np.max(np.abs(samples))
            worst = np.max(np.abs(drives).sum(axis=1))
            for design, settings in self.settings.items():
                measured = self.meters[design, stressed].signal(drives)
                lower = settings['minimum'] * sizes ** 2 - settings['penalty'] * sizes
                if (measured + 1e-10 < lower).any():
                    raise ValueError('violated full-band response bound')
                for offset in (-ALLOWANCE, ALLOWANCE):
                    accepted = valid & settings['enabled'] & (measured + offset < settings['threshold'])
                    if (accepted & (~safe | ~same)).any():
                        raise ValueError('unsafe analog copy')
                    yield dict(design=design, stressed=stressed, offset=offset, cases=len(valid), zero=(~valid).sum(),
                               eligible=safe.sum(), copied=accepted.sum(), fallback=(~accepted).sum(),
                               wrong=(accepted & ~same).sum(), clipped=(abs(amplitudes) >= .5).any(axis=1).sum(),
                               max_gain=(.5 / radius[valid]).max() if valid.any() else 0.,
                               peak=peak, peak_bound=worst, slack=(measured - lower).min())


def price(design, enabled, cases, copied, finish_nj):
    if not 0 <= copied <= cases or (not enabled and copied):
        raise ValueError('invalid copy count')
    frontend = 0.
    time = 0.
    if design == 'digital':
        frontend = .001 * (len(IDS) + 2)
    elif enabled:
        resonant = design != 'terminal'
        idle = 1000 / cases + SLOT * 1000 * (1 + 16e-6)
        common = 3 + DRIVE * 1000 + .001 * (16 + 1 + 5) + WINDOW * 1000
        frontend = idle + common + resonant * (1 + DRIVE * 1000 + .001 * len(IDS) + WINDOW * 1000)
        time = .001 + (DRIVE if resonant else WINDOW) * 1000
    if time > 1000 * SLOT:
        raise ValueError('missed tolerance decision deadline')
    fallback = finish_nj * (cases - copied) / cases
    return dict(design=design, enabled=enabled, cases=cases, copied=copied, refused=cases - copied,
                decision_ms=time if time else None, frontend_nj=frontend, finish_nj=finish_nj,
                fallback_nj=fallback, total_nj=frontend + fallback, tie_nj=cases * frontend / copied if copied else None)


def ledger(settings, traces):
    for row in settings:
        if row['geometry'] != 'nominal':
            continue
        records = [item for item in traces if item['design'] == row['design'] and item['stressed'] and item['offset'] > 0]
        cases = int(sum(item['cases'] for item in records))
        copied = int(sum(item['copied'] for item in records))
        for finish in FINISH_NJ:
            yield price(row['design'], bool(row['enabled']), cases, copied, finish)
            if row['design'] == 'terminal':
                exact = int(sum(item['eligible'] for item in records))
                yield price('digital', True, cases, exact, finish)
                yield price('always', False, cases, 0, finish)


class BoxStream:
    def __init__(self, settings):
        self.rng = np.random.default_rng(SEED + 1)
        self.settings = {}
        self.meters = {}
        for row in settings:
            if row['geometry'] != 'nominal':
                continue
            for cap in CAPS:
                key = row['design'], cap
                gate = threshold(row['minimum'], row['maximum'], row['first'], row['tail'], MAXIMUM * cap)
                self.settings[key] = gate
                if gate['enabled']:
                    self.meters[key] = Meter(model_for(row['design']))

    def replay(self, delta, radius, same):
        maximum = abs(delta).max(axis=1)
        small = maximum < radius / np.sqrt(len(IDS))
        safe = np.linalg.norm(delta, axis=1) < radius
        if (small & ~safe).any() or (safe & ~same).any():
            raise ValueError('invalid source-side copy')
        gains = self.rng.uniform(LOW, HIGH, delta.shape)
        phase = self.rng.uniform(-np.pi, np.pi, delta.shape)
        drives = encode(delta, radius) * gains * np.exp(1j * phase)
        for (design, cap), setting in self.settings.items():
            launch = ~small & (maximum < cap * radius) & setting['enabled']
            if setting['enabled']:
                transmitted = drives * launch[:, None]
                sizes = np.linalg.norm(transmitted, axis=1)
                if (sizes > MAXIMUM * cap + 1e-10).any() or (sizes[launch & ~safe] < MINIMUM - 1e-10).any():
                    raise ValueError('invalid conditional launch')
                signal = self.meters[design, cap].signal(transmitted)
                if (signal + 1e-10 < setting['minimum'] * sizes ** 2 - setting['penalty'] * sizes).any():
                    raise ValueError('conditional history limit violated')
            else:
                signal = np.zeros(len(delta))
            for offset in (-ALLOWANCE, ALLOWANCE):
                authorized = launch & (signal + offset < setting['threshold'])
                if (authorized & ~safe).any():
                    raise ValueError('unsafe meter decision')
                yield dict(design=design, cap=cap, offset=offset, threshold=setting['threshold'],
                           enabled=setting['enabled'], cases=len(delta), small=small.sum(), launches=launch.sum(),
                           large=(maximum >= cap * radius).sum(), measured=authorized.sum(),
                           copied=(small | authorized).sum(), refused=(~small & ~authorized).sum())


def box_ledger(traces):
    for design in ('box', *DESIGNS):
        for cap in (CAPS[:1] if design == 'box' else CAPS):
            label = 'terminal' if design == 'box' else design
            group = [row for row in traces if row['design'] == label and row['cap'] == cap and row['offset'] > 0]
            enabled = design != 'box' and group[0]['enabled']
            cases = int(sum(row['cases'] for row in group))
            small = int(sum(row['small'] for row in group))
            copies = int(sum(row['copied'] for row in group)) if enabled else small
            launches = int(sum(row['launches'] for row in group)) if enabled else 0
            source = 1 + .001 * (2 * len(IDS) - 1) * (2 if enabled else 1)
            standby = (1000 / cases + SLOT * 1000 * (1 + 16e-6)) if enabled else 0.
            active = price(label, enabled, cases, 0, 0.)['frontend_nj'] - standby
            frontend = source + standby + active * launches / cases
            for finish in FINISH_NJ:
                yield dict(design=design, cap=cap, enabled=enabled, cases=cases, small=small, launches=launches,
                           copied=copies, refused=cases - copies, source_nj=source, idle_nj=standby,
                           active_nj=active, frontend_nj=frontend, finish_nj=finish,
                           total_nj=frontend + (cases - copies) * finish / cases,
                           tie_nj=frontend * cases / copies if copies else None)