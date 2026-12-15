"""R225-R237. Can a change be certified harmless before scoring the full model?"""

import argparse
import json
import platform
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np
import torch

from analysis.cassette_draft import CORPUS, ROOT
from analysis.cassette_exception import FROZEN, HOLDOUT, OUTPUT as TEXT
from analysis.cassette_execution_report import rows
from analysis.cassette_expiry_service import SEED as EDIT_SEED
from analysis.cassette_expiry_study import verify
from analysis.cassette_history_study import write_table
from analysis.cassette_invalidation_history import PARENT, git
from analysis.cassette_invalidation_study import sources as prior_sources
from analysis.cassette_logit import CENTER, CONTEXT, IMAGES, PRIOR, SIZE, diagnostics, frozen_model, logits, sites
from analysis.cassette_logit_cost import CACHED, FULL_PAIRS, ledger
from analysis.cassette_logit_host import benchmark, summary
from analysis.cassette_logit_literal import verify_image
from analysis.cassette_logit_meter import SEED, BoxStream, Stream, box_ledger, ledger as meter_ledger, screens
from analysis.cassette_logit_omission import BUDGETS, LIMITS, PRIMARY, Budgeted, Guarded, audit
from analysis.cassette_logit_radius import RESERVE, center, direct, radius_audit
from analysis.cassette_logit_revisions import revisions, score_revision
from analysis.cassette_logit_update import Reader, storage
from analysis.cassette_mixer_challenge import file_hash


OUTPUT = PRIOR.parent / 'logit_20261215'
TIMING = PRIOR.parent / 'logit_host_20261215'
PROTOCOLS = ('', '_RADIUS', '_UPDATE', '_OMISSION', '_BUDGET', '_REVISION', '_COST', '_HOST',
             '_METER', '_BOX', '_LITERAL')


def sources():
    prior_sources()
    verify(PRIOR)
    return [PRIOR / 'inventory.json', PRIOR / 'flanks.csv', PRIOR / 'versions.csv', PRIOR / 'revisions.csv',
            IMAGES / 'complete.csv', CORPUS, HOLDOUT, TEXT / 'service/greedy_pairs.npy',
            FROZEN / 'target/weights.npz', FROZEN / 'target/answers.npz', Path(__file__),
            ROOT / 'tests/test_cassette_logit.py',
            *(ROOT / f'analysis/cassette_{name}.py' for name in (
                'logit', 'logit_radius', 'logit_update', 'logit_omission', 'logit_revisions', 'logit_cost',
                'logit_host', 'logit_literal', 'logit_meter', 'draft', 'draft_target', 'exception', 'exception_holdout',
                'cursor_study', 'expiry', 'expiry_alarm', 'expiry_complete', 'expiry_service', 'expiry_host',
                'expiry_study', 'invalidation', 'invalidation_history', 'invalidation_study', 'chord', 'execution_report',
                'history_study', 'mixer_challenge')),
            *(ROOT / f'simulations/cassette_{name}.py' for name in (
                'logit_meter', 'chord', 'spatial', 'delay_compare', 'joint_rom', 'fixed_rom')),
            *(ROOT / f'docs/CASSETTE_LOGIT{suffix}_PROTOCOL.md' for suffix in PROTOCOLS)]


def pairs(site):
    return int((FULL_PAIRS - site.position * (site.position + 1) // 2).sum())


def identity(word):
    return sha256(word.astype(np.uint8).tobytes()).hexdigest()


def witness(site, result, actual, reference, previous):
    change = reference != previous
    for kind, selected in (('changed', result.proxy & change), ('retained', result.old & (result.omitted > 0)),
                           ('restored', result.retry)):
        if not selected.any():
            continue
        index = int(torch.where(selected)[0][0])
        cursor, pos = site.cursor[index], site.position[index]
        error = torch.linalg.vector_norm(center(result.attended[index] - actual[index]))
        yield dict(sample=site.sample, block=site.block, kind=kind, cursor=cursor, position=pos,
                   before=site.baseline[cursor, pos], after=site.current[index, pos], old_id=int(previous[index]),
                   answer=int(reference[index]), omitted=int(result.omitted[index]), bound=float(result.bound[index]),
                   error=float(error), original_sha=identity(site.baseline[cursor]), new_sha=identity(site.current[index]))


def check_logits(calculated, expected):
    values = calculated.numpy()
    difference = float(abs(values - expected).max())
    if not np.isfinite(difference) or difference >= RESERVE:
        raise ValueError('logit error outside the reserved allowance')
    np.testing.assert_array_equal(values.argmax(1), expected.argmax(1))
    return difference


def controlled(files, model, reader, planners):
    fast = Reader(model)
    references = {(row['sample'], int(row['block'])): row for row in rows(PRIOR / 'flanks.csv')}
    settings = list(screens())
    stream, box = Stream(settings), BoxStream(settings)
    files['meters'] = settings
    registered = defaultdict(set)
    for site in sites():
        label = dict(sample=site.sample, block=site.block)
        for index, inputs in enumerate(site.baseline):
            registered[inputs.tobytes()].add(CENTER - index)
        current = torch.from_numpy(site.current)
        prior = torch.from_numpy(site.baseline)
        cursor = torch.from_numpy(site.cursor)
        original = logits(model, site.baseline)
        scores = logits(model, site.current)
        reference = torch.from_numpy(scores.argmax(axis=1))
        counts, blind, failure = diagnostics(site, original, scores, references.pop((site.sample, site.block)))
        files['margins'].append(counts)
        files['blind'].extend(blind)
        if failure is not None:
            files['failures'].append(failure)
        files['literal'].append(dict(**label, **verify_image(site, reference.numpy())))

        cache = reader.cache(prior)
        old = direct(reader.model, prior)
        new = direct(reader.model, current)
        radius = reader.protection.radius(old)
        previous = radius.winner[cursor]
        torch.testing.assert_close(old.attended, cache.attended, rtol=0., atol=1e-10)
        if storage(cache.state) + storage(cache[1:-1]) + storage(cache.radius) != 8 * CACHED * CONTEXT:
            raise ValueError('state accounting changed')
        checks = dict(**label, fp32=check_logits(direct(model, current).logits, scores),
                      old32=check_logits(direct(model, prior).logits, original),
                      fp64=check_logits(new.logits, scores), old64=check_logits(old.logits, original))
        for name, control, state in (('fp32', fast, fast.prepare(prior)[0]), ('fp64', reader, cache.state)):
            table = control.table_answer(current)
            suffix = control.suffix(state.tokens, state.keys, state.values, cursor, current)
            incremental, patch = control.update(state, cursor, current)
            if patch.unstable.any():
                raise ValueError('unexpected cancellation: new ledger required')
            for key, prediction in (('table', table), ('suffix', suffix), ('update', incremental)):
                checks[key + '_' + name] = check_logits(prediction.logits, scores)
            if name == 'fp64':
                checks['update_delta'] = float(abs(new.logits - incremental.logits).max())
                torch.testing.assert_close(new.logits, incremental.logits, atol=1e-9, rtol=0.)
        files['numeric'].append(checks)

        late, keep = reader.late(cache, cursor, current)
        if not torch.equal(late, reference):
            raise ValueError('late winner changed')
        radii = radius_audit(old, new, radius, cursor, reference)
        if radii['attended'] != int(keep.sum()):
            raise ValueError('different late gate')
        files['radii'].append(dict(**label, misses=len(current), eligible=len(current), templates=len(prior),
                                   rows=int((CONTEXT - site.position).sum()), pairs=pairs(site), late=int(keep.sum()),
                                   minimum=float(radius.attended.min()), maximum=float(radius.attended.max()), **radii))
        for limit in LIMITS:
            result = reader.decide(cache, cursor, current, limit)
            files['routes'].append(dict(**label, reader='guard', level=limit,
                                        **audit(result, new.attended, reference, previous)))
        for level, planner in planners.items():
            result = planner.decide(cache, cursor, current, limit=1.)
            files['routes'].append(dict(**label, reader='budget', level=level,
                                        **audit(result, new.attended, reference, previous)))
            if level == PRIMARY:
                files['witnesses'].extend(witness(site, result, new.attended, reference, previous))
                fields = dict(flips=reference != previous, late=keep, old=result.old, proxy=result.proxy,
                              retry=result.retry, skipped=result.omitted * ~result.retry)
                for pos in range(CONTEXT):
                    active = site.position == pos
                    stats = {name: int(values[active].sum()) for name, values in fields.items()}
                    files['positions'].append(dict(**label, position=pos, cases=active.sum(), **stats))

        delta = center(new.attended - old.attended[cursor]).numpy()
        limit = radius.attended[cursor].numpy()
        same = (reference == previous).numpy()
        files['voltage'].extend(dict(**label, **row) for row in stream.replay(delta, limit, same))
        files['box'].extend(dict(**label, **row) for row in box.replay(delta, limit, same))
        if len(files['margins']) % 24 == 0:
            print('verified sites', len(files['margins']), flush=True)
    if references:
        raise ValueError('missing R213 inputs')
    return registered


def historical(files, model, planner, registered):
    for revision in revisions(model):
        case = revision.site
        result = score_revision(revision, model, planner)
        successor = installed = matched = 0
        for cursor, pos, current in zip(case.cursor, case.position, case.current):
            before = case.baseline[cursor]
            centers = registered.get(before.tobytes(), ())
            allowed = current[pos] == (int(before[pos]) + 1) % SIZE
            successor += int(allowed)
            installed += int(bool(centers))
            matched += int(allowed and any(pos != center_index for center_index in centers))
        files['revision'].append(dict(**result, pairs=pairs(case), successor=successor, installed=installed, matched=matched))
        if result['new_winner'] or result['retry']:
            cache = planner.cache(torch.from_numpy(case.baseline))
            cursor = torch.from_numpy(case.cursor)
            current = torch.from_numpy(case.current)
            decision = planner.decide(cache, cursor, current, limit=1.)
            actual = direct(planner.model, current)
            files['witnesses'].extend(witness(case, decision, actual.attended, torch.from_numpy(revision.truth),
                                               cache.radius.winner[cursor]))


def reconcile(files):
    total = sum(row['cases'] for row in files['margins'])
    changed = sum(row['flips'] for row in files['margins'])
    late = sum(row['late'] for row in files['radii'])
    for key, field in (('literal', 'flips'), ('positions', 'flips')):
        if sum(row[field] for row in files[key]) != changed:
            raise ValueError('inconsistent flip total')
    if sum(row['late'] for row in files['positions']) != late:
        raise ValueError('different protection counts')
    for row in files['routes']:
        if row['skipped'] > row['proposed'] or row['old'] + row['proxy'] + row['exact'] + row['retry'] != row['cases']:
            raise ValueError('incomplete gate accounting')
    for row in files['meter_prices']:
        if row['cases'] != total or row['copied'] > late or row['copied'] + row['refused'] != total:
            raise ValueError('unpaid fallback or unsupported copy')
    for row in files['box_prices']:
        if row['copied'] > late or row['copied'] > row['small'] + row['launches']:
            raise ValueError('unpaid source or meter decision')


@torch.inference_mode()
def study():
    files = defaultdict(list)
    model = frozen_model()
    reader = Guarded(frozen_model().double())
    planners = {level: Budgeted(reader.model, level) for level in BUDGETS}
    registered = controlled(files, model, reader, planners)
    print('verified R213 changed contexts', sum(row['cases'] for row in files['margins']), flush=True)
    historical(files, model, planners[PRIMARY], registered)
    files['costs'] = list(ledger(files['radii'], files['routes'], files['revision']))
    files['meter_prices'] = list(meter_ledger(files['meters'], files['voltage']))
    files['box_prices'] = list(box_ledger(files['box']))
    reconcile(files)
    return files


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(14, 8.6), layout='constrained')
    (reach, omissions), (cost, sensor) = axes
    teal, blue, rust, gray, ink = '#00756a', '#255f91', '#ad4421', '#d5e0e3', '#20313a'
    columns = []
    for position in range(CONTEXT):
        group = [row for row in files['positions'] if row['position'] == position]
        columns.append({key: sum(int(row[key]) for row in group) for key in ('cases', 'flips', 'old', 'proxy')})
    ages = np.arange(CONTEXT)
    same = [100 * (1 - row['flips'] / row['cases']) for row in columns[::-1]]
    accepted = [100 * row['old'] / row['cases'] for row in columns[::-1]]
    reach.plot(ages, same, lw=2.4, color=ink, label='Same winner after full evaluation')
    reach.fill_between(ages, accepted, color=teal, alpha=.85, label='Old winner protected before final block')
    reach.set(title='Agreement is not a decision rule', xlim=(0, 31), ylim=(0, 105), xticks=[0, 5, 10, 15, 20, 25, 31],
              ylabel='Percent of changed inputs', xlabel='Distance of substitution from last character')
    reach.legend(frameon=False, loc='lower right', fontsize=9, facecolor='white', framealpha=.95)

    options = [('guard', .25), ('budget', .05), ('budget', .25), ('budget', 1.)]
    values = [[sum(row[key] for row in files['routes'] if (row['reader'], row['level']) == option)
               for key in ('proposed', 'skipped')] for option in options]
    proposed, skipped = np.asarray(values).T
    omissions.barh(range(4), skipped, color=blue, label='Not evaluated')
    omissions.barh(range(4), proposed - skipped, left=skipped, color=rust, label='Restored on refusal')
    for index, count in enumerate(skipped):
        omissions.text(count / 2, index, f'{count:,}', color='white', va='center', ha='center', fontsize=10)
    omissions.set(yticks=range(4), yticklabels=['Score cap 0.25', 'Budget 0.05', 'Budget 0.25', 'Budget 1.0'],
                  ylim=(3.6, -1.35), xlabel='Intermediate rows out of 3,535,488 affected',
                  title='Which proposed savings survive fallback?')
    omissions.legend(frameon=False, loc='upper left', ncol=2, fontsize=9)

    bills = {row['reader']: row for row in files['costs'] if row['workload'] == 'revisions'}
    readers = ('table', 'suffix', 'update', 'late', 'budget')
    online = np.array([bills[key]['online'] / 1e9 for key in readers])
    extra = np.array([bills[key]['build'] / 1e9 for key in readers])
    baseline = bills['table']['online'] / 1e9
    for index, (work, build) in enumerate(zip(online, extra)):
        cost.plot([work, work + build], [index, index], color=gray, lw=4, zorder=1)
    cost.scatter(online, range(len(readers)), s=55, color=teal, label='Old states retained')
    cost.scatter(online + extra, range(len(readers)), s=50, marker='D', color=rust, label='Old states rebuilt')
    cost.axvline(baseline, color=ink, ls=':', lw=1.4, zorder=0)
    cost.set(yticks=range(len(readers)), yticklabels=['Table', 'Suffix', 'Update', 'Late gate', 'Budget 0.25'],
             ylim=(4.6, -1.55), xlabel='Billions of counted MACs, 65,027 real revision misses',
             title='Preparing the old states changes the comparison')
    cost.legend(frameon=False, loc='upper left', ncol=2, fontsize=9)

    complete = {row['design']: row['copied'] for row in files['meter_prices'] if row['finish_nj'] == 100.}
    partial = {row['design']: row for row in files['box_prices'] if row['finish_nj'] == 100. and row['cap'] == PRIMARY}
    names = ('terminal', 'wired', 'glass', 'capped')
    simple = np.array([partial[name]['small'] for name in names])
    additional = np.array([partial[name]['copied'] for name in names]) - simple
    ticks = np.arange(len(names))
    sensor.barh(ticks - .18, [complete[name] for name in names], height=.33, color=ink, label='Meter alone')
    sensor.barh(ticks + .18, simple, height=.33, color=teal, label='Source proof')
    sensor.barh(ticks + .18, additional, left=simple, height=.33, color=blue, label='Added by meter')
    sensor.set(yticks=ticks, yticklabels=['Terminal', 'Fixed RLC', 'Glass', 'Glass 65x'],
               xlabel='Final blocks skipped out of 214,272, adverse meter error',
               title='Separate simulated voltage: who earned the copy?', ylim=(3.6, -1.3))
    sensor.legend(frameon=False, loc='upper left', ncol=3, fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x', alpha=.16)
    fig.suptitle('Can a change overturn the winner?   |   Fixed greedy transformer, changed inputs only', fontsize=15)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--host-from', type=Path, help='measure CPU times using a verified logit study')
    args = parser.parse_args(argv)
    host = args.host_from is not None
    folder = args.output or (TIMING if host else OUTPUT)
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib
    import scipy

    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    parent = git('rev-parse', PARENT + '^{commit}').decode().strip()
    if host:
        saved = verify(args.host_from)
        if saved['inputs'] != inputs or saved['parent'] != parent or saved['measured_host']:
            raise ValueError('changed logit registry')
        trials, setup = benchmark(rows(args.host_from / 'revision.csv'))
        files = dict(trials=trials, setup=setup, summary=list(summary(trials, setup)))
    else:
        files = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    if not host:
        plot(folder / 'logit.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, parent=parent,
                    seeds=dict(edit=EDIT_SEED, voltage=SEED, box=SEED + 1), reserve=RESERVE,
                    python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                    matplotlib=matplotlib.__version__, torch=torch.__version__, torch_threads=torch.get_num_threads(),
                    system=platform.system(), machine=platform.machine(), measured_host=host)
    if host:
        manifest['study_sha256'] = file_hash(args.host_from / 'inventory.json')
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R224; input/output hashes', len(inputs), len(manifest['outputs']),
          'records', sum(manifest['counts'].values()))
    if host:
        for row in files['summary']:
            print(row['mode'], row['reader'], round(row['with_setup_ms'], 3), 'ms; errors', row['errors'])


if __name__ == '__main__':
    main()