"""R232. Matrix and weighted-update work, separate from host timing."""

from analysis.cassette_logit import CONTEXT, SIZE


HIDDEN = 64
INNER = 128
HEADS = 4
SQUARE = HIDDEN ** 2
FEED = 2 * HIDDEN * INNER
TAIL = FEED + 2 * SQUARE
ATTENTION = 2 * CONTEXT * HIDDEN
SECOND = 2 * SQUARE + ATTENTION
FINISH = FEED + SIZE * HIDDEN
FULL_PAIRS = CONTEXT * (CONTEXT + 1) // 2
TABLE_MAC = CONTEXT * (SQUARE + TAIL) + 2 * HIDDEN * FULL_PAIRS + SECOND + FINISH
PRECOMPUTE = CONTEXT * SIZE * 3 * SQUARE
TABLE_VALUES = CONTEXT * SIZE * 4 * HIDDEN
STATIC = SIZE ** 2 + 1
BOUNDS = STATIC + SQUARE + HEADS + 2
SUFFIX = CONTEXT * (2 * HIDDEN + 1)
UPDATE = SUFFIX + CONTEXT * (HIDDEN + HEADS * (1 + CONTEXT))
LATE = UPDATE + HIDDEN + 2
CACHED = UPDATE + CONTEXT * (HIDDEN + 2) + HIDDEN + 4


def cost(name, total, cases, templates, peak, affected, pairs, old=0, skipped=0, retry=0, level=0.):
    if not (0 <= skipped <= affected - cases and 0 <= old + retry <= cases <= total and peak <= templates):
        raise ValueError('invalid gate accounting')
    if skipped and name not in ('guard', 'budget'):
        raise ValueError('only a certified omission can save row work')
    shared, local = TABLE_VALUES, 0
    planning = replay = 0
    if name == 'last':
        shared = 0
        base = total * (TABLE_MAC + 3 * CONTEXT * SQUARE)
    elif name == 'table':
        base = total * TABLE_MAC
    elif name in ('suffix', 'update', 'late', 'guard', 'budget'):
        local = dict(suffix=SUFFIX, update=UPDATE, late=LATE, guard=CACHED, budget=CACHED)[name]
        prefix = cases * (CONTEXT + 1) - affected
        first = 2 * HIDDEN * pairs if name == 'suffix' else HIDDEN * (2 * prefix + 3 * (affected - cases))
        base = (total - cases) * TABLE_MAC + first + affected * (SQUARE + TAIL) + cases * (SECOND + FINISH)
        if name == 'late':
            shared += STATIC
        if name in ('guard', 'budget'):
            shared += BOUNDS
            planning = cases * (SQUARE + (ATTENTION if name == 'budget' else 0))
            replay = retry * (ATTENTION + SQUARE + FINISH)
    else:
        raise ValueError('unknown calculation')
    saved = old * FINISH + skipped * TAIL
    online = base + planning + replay - saved
    setup = PRECOMPUTE if shared else 0
    build = templates * TABLE_MAC if local else 0
    return dict(reader=name, level=level, total=total, eligible=cases, templates=templates, peak=peak, affected=affected,
                old=old, skipped=skipped, retry=retry, base=base, planning=planning, replay=replay, saved=saved,
                online=online, setup=setup, build=build, installed=online + setup, charged=online + setup + build,
                per_window=online / total, shared_bytes=8 * shared, local_bytes=8 * local, peak_bytes=8 * (shared + local * peak))


def ledger(sites, routes, revisions):
    for workload, records in (('edits', sites), ('revisions', revisions)):
        total = sum(row['misses'] for row in records)
        eligible = sum(row['eligible'] for row in records)
        build = sum(row['templates'] for row in records)
        peak = max(row['templates'] for row in records)
        affected = sum(row['rows'] for row in records)
        pairs = sum(row['pairs'] for row in records)
        common = total, eligible, build, peak, affected, pairs
        for reader in ('last', 'table', 'suffix', 'update', 'late'):
            old = sum(row['late'] for row in records) if reader == 'late' else 0
            yield dict(workload=workload, **cost(reader, *common, old=old))
        if workload == 'edits':
            options = dict.fromkeys((row['reader'], row['level']) for row in routes)
        else:
            options = [('budget', .25)]
        for reader, level in options:
            group = ([row for row in routes if (row['reader'], row['level']) == (reader, level)]
                     if workload == 'edits' else records)
            counts = {name: sum(row[name] for row in group) for name in ('old', 'skipped', 'retry')}
            yield dict(workload=workload, **cost(reader, *common, **counts, level=level))