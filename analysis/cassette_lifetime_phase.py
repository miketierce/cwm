"""R153. Score a short-lived reference without using its symbol in the readout."""

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import SIZE
from simulations.cassette_delay_compare import ALLOWANCE, HIGH, LEVEL, LOW
from simulations.cassette_fixed_rom import DRIVE, SLOT, TONES, WINDOW
from simulations.cassette_lifetimes import CALL, FAST, LAG, SLOW, compare_phase, phase_bounds, strength_gate, writer


OTHER = ~np.eye(SIZE, dtype=bool)


def isolated_phase(regions):
    for source, fast in (('fast', regions[FAST]), ('electrical', None)):
        for lag in (1, LAG):
            for pause in (0., CALL):
                span = lag * (SLOT + pause)
                scores = compare_phase(regions[SLOW], fast, span)
                for taps, values in enumerate(scores, 1):
                    equal = values.diagonal()
                    changed = values[OTHER]
                    yield dict(source=source, lag=lag, separation_ms=1000 * span, taps=taps,
                               abstain=np.isnan(values).sum(), missed_equal=(equal <= LEVEL).sum(),
                               false_equal=(changed > LEVEL).sum(),
                               equal_min=np.nanmin(equal) if np.isfinite(equal).any() else None,
                               different_max=np.nanmax(changed) if np.isfinite(changed).any() else None)


def guards(regions):
    for source, fast in (('fast', regions[FAST]), ('electrical', None)):
        for pause in (0., CALL):
            for history in (False, True):
                span = SLOT + pause
                lower, upper, readable, old, new = phase_bounds(regions[SLOW], fast, span, history)
                yield dict(source=source, separation_ms=1000 * span, history=history,
                           old_floor=old.min(), basis_floor=new.min(), readable=readable.sum(),
                           safe_equal=((lower.diagonal() > LEVEL) & readable.diagonal()).sum(),
                           safe_change=((upper <= LEVEL) & OTHER & readable).sum(),
                           equal_lower=lower.diagonal().min(), different_upper=upper[OTHER].max())


def audit_writer(symbols, answers, scores, decisions):
    equal = symbols[:, :-1] == symbols[:, 1:]
    exact = np.zeros_like(decisions)
    exact[:, 1:] = np.lib.stride_tricks.sliding_window_view(equal, CONTEXT, axis=1).all(axis=2)
    if decisions[:, 0].any():
        raise ValueError('cold cursor cannot hit')
    emitted = answers.copy()
    for position in range(1, decisions.shape[1]):
        hits = decisions[:, position]
        emitted[hits, position] = emitted[hits, position - 1]
    for block, (same, values, hits) in enumerate(zip(equal, scores, decisions)):
        yield dict(block=block, requests=len(hits), checks=len(values), equal=same.sum(),
                   abstain=np.isnan(values).sum(), wrong_symbol=(np.isfinite(values) & ((values > LEVEL) != same)).sum(),
                   min_equal=np.nanmin(values[same]) if np.isfinite(values[same]).any() else None,
                   max_change=np.nanmax(values[~same]) if np.isfinite(values[~same]).any() else None,
                   expected=exact[block].sum(), would_reuse=hits.sum(), unsafe=(hits & ~exact[block]).sum(),
                   lost=(~hits & exact[block]).sum(), wrong_if_reused=(emitted[block] != answers[block]).sum())


def writer_trials(regions, contexts, answers):
    symbols = np.column_stack((contexts[:, 0], contexts[:, 1:, -1]))
    adjacent = (contexts[:, 1:] == contexts[:, :-1]).all(axis=2)
    unit = np.ones(SIZE)
    phase = np.exp(2j * np.pi * TONES * .25e-6)
    trials, gate_rows, coverage = [], [], []
    for source, fast in (('fast', regions[FAST]), ('electrical', None)):
        level, safe, bounds = strength_gate(regions[SLOW], fast)
        gate_rows.extend(dict(source=source, **item) for item in bounds)
        for symbol in range(SIZE):
            opportunities = adjacent & (contexts[:, 1:, -1] == symbol)
            coverage.append(dict(source=source, symbol=symbol, guaranteed=safe[symbol],
                                 requests=opportunities.sum(), blocks=opportunities.any(axis=1).sum()))
        guaranteed = adjacent & safe[contexts[:, 1:, -1]]
        for gate in (None, level):
            for case, old, current, error in (('nominal', unit, unit, 0.),
                                              ('opposed', LOW * phase, HIGH * phase.conjugate(), ALLOWANCE)):
                scores, hits = writer(regions[SLOW], fast, symbols, CONTEXT, old, current, error, gate)
                if gate is not None and ((hits[:, 1:] & ~adjacent).any() or (guaranteed & ~hits[:, 1:]).any()):
                    raise ValueError('writer trace contradicts the read-enable bounds')
                for item in audit_writer(symbols, answers, scores, hits):
                    trials.append(dict(source=source, case=case, gated=gate is not None,
                                       guaranteed=guaranteed[item['block']].sum() if gate is not None else None, **item))
    return dict(writer=trials, thresholds=gate_rows, coverage=coverage)


def writer_costs(trials):
    group = [row for row in trials if row['source'] == 'fast' and row['case'] == 'nominal' and not row['gated']]
    blocks = len(group)
    count = sum(int(row['requests']) for row in group)
    checks = sum(int(row['checks']) for row in group)
    hits = sum(int(row['expected']) for row in group)
    slots = checks + blocks
    if (count, checks, hits) != (34632, 36792, 360):
        raise ValueError('changed R149 adjacent writer job')
    for design, gated in (('digital', False), ('electrical', False), ('fast', False), ('electrical', True), ('fast', True)):
        mechanical = design != 'digital'
        reused = hits
        if gated:
            reused = sum(int(row['guaranteed']) for row in trials
                         if row['source'] == design and row['case'] == 'nominal' and row['gated'])
        rounds = count - reused
        drives = 2 if design == 'fast' else int(mechanical)
        paid = slots if mechanical else 0
        operations = 2 * count + blocks * (1 + int(gated)) + count + reused
        operations += (2 + drives) * paid + 3 * checks if mechanical else 2 * checks
        duration = CALL * rounds * 1000 + paid * SLOT * 1000 + operations * 1e-6
        storage = 3 + 2 * int(gated)
        idle = duration * (1 + 8e-6 * storage)
        drive = drives * 1000 * DRIVE * paid
        receive = (drives + 1) * WINDOW * 1000 * checks if mechanical else 0.
        logic = .001 * (SIZE * drives * paid + (drives + 1 + 12 + 16 + int(gated)) * checks) if mechanical else .007 * checks
        total = 1000 + 1000 * rounds + operations + idle + drive + receive + logic
        yield dict(design=design, gated=gated, conditional=mechanical, plates=SIZE * (drives + 1) if mechanical else 0,
               slots=paid, checks=checks, rounds=rounds, requests=count, operations=operations, storage_bytes=storage,
                   total_ms=duration, idle_nj=idle, drive_nj=drive, receive_nj=receive, logic_nj=logic,
                   ms_per_id=duration / count, per_id_nj=total / count)