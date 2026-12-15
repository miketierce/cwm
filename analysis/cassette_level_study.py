"""R183-R193. Can multilevel observations replace binary exception readers?"""

import argparse
import json
from pathlib import Path

import networkx as nx
import numpy as np

from analysis.cassette_chord import PRIOR as ROM
from analysis.cassette_exception import ROOT, SIZE
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_level import (
    ENDING, WEIGHTS, anchored_levels, combined, converter, delay_screen, example, integrate_witnesses,
    joint_screen, power_ratio, precision, probes, sample_points, scalar_objections, scalar_screen,
    signed_screen, ternary,
)
from analysis.cassette_level_bank import DESIGNS, PRIOR, compile_bank
from analysis.cassette_level_cost import floors, ledger, restricted_costs
from analysis.cassette_level_decoder import DEPTH, SEED as DECODER_SEED, STATES, TICKS, audit, boundaries
from analysis.cassette_level_service import MODES, code_gates, replay, tile_trials
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_spatial import LENGTHS, columns, truth_columns
from analysis.cassette_spatial_replay import SEED, schedule
from analysis.cassette_spatial_study import sources as prior_sources
from simulations.cassette_chord import power_terms
from simulations.cassette_fixed_rom import ALLOWANCE
from simulations.cassette_level import lag_terms
from simulations.cassette_lifetimes import TAP
from simulations.cassette_spatial import hub


OUTPUT = PRIOR.parent / 'level_20261215'
PROTOCOLS = ('', '_BOUND', '_SIGN', '_TERNARY', '_PHASE', '_JOINT', '_BANK', '_SERVICE', '_AUDIT', '_DECODER')


def sources():
    prior_sources()
    manifest = PRIOR / 'inventory.json'
    previous = json.loads(manifest.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R182 dependency: {name}')
    inputs = [manifest, ROM / 'images.npz', *(PRIOR / f'{name}.csv' for name in
              ('example', 'divided', 'domain', 'costs', 'replay')), Path(__file__),
              ROOT / 'analysis/cassette_level.py', ROOT / 'analysis/cassette_level_bank.py',
              ROOT / 'analysis/cassette_level_service.py', ROOT / 'analysis/cassette_level_cost.py',
              ROOT / 'analysis/cassette_level_decoder.py',
              ROOT / 'simulations/cassette_level.py', ROOT / 'tests/test_cassette_level.py']
    return inputs + [ROOT / f'docs/CASSETTE_LEVEL{suffix}_PROTOCOL.md' for suffix in PROTOCOLS]


def depth_screen(levels):
    for weight in (-3., 3.):
        for condition in dict.fromkeys(row['condition'] for row in levels):
            group = [row for row in levels if row['weight'] == weight and row['condition'] == condition]
            bounds = np.array([[row['low'], row['high']] for row in group])
            for trial in converter(bounds, [row['answer'] for row in group]):
                yield dict(weight=weight, condition=condition, **trial)


def stress_summary(records):
    for design in DESIGNS:
        for mode in MODES:
            trials = [row for row in records if row['design'] == design and row['mode'] == mode]
            for condition in dict.fromkeys(row['condition'] for row in trials):
                group = [row for row in trials if row['condition'] == condition]
                yield dict(design=design, mode=mode, condition=condition, cases=sum(row['cases'] for row in group),
                           affected=sum(row['wrong'] > 0 for row in group), wrong=sum(row['wrong'] for row in group),
                           plain=sum(row['plain'] for row in group))


def reconcile(files):
    prior = rows(PRIOR / 'example.csv', case='anchored', stressed=False, pickup=0)
    if len(prior) != 8 or {int(row['word']) for row in prior} != {int(row['word']) for row in files['scalar']}:
        raise ValueError('different anchored alphabet')
    for rectangular, joint in zip(files['delays'], files['joint']):
        if rectangular['ticks'] != joint['ticks'] or not rectangular['joint'] <= joint['lower'] <= joint['upper']:
            raise ValueError('contradictory two-axis bounds')
        if joint['collision'] and joint['offset'] > ALLOWANCE:
            raise ValueError('invalid joint collision')
    if len(files['delays']) != 400 or len(files['joint']) != 400:
        raise ValueError('incomplete delay screen')
    earliest = max(files['joint'], key=lambda row: row['lower'])
    if earliest['ticks'] != TICKS or earliest['subset'] != ' '.join(map(str, range(STATES))):
        raise ValueError('changed restricted alphabet')
    selected, = [row for row in files['precision'] if row['bits'] == DEPTH and row['ticks'] == TICKS]
    if not selected['certified'] or not files['decoder'][0]['certified']:
        raise ValueError('restricted decoding failed')
    prior = rows(PRIOR / 'replay.csv', reader='adaptive', offset_hz=0.)
    expected = {(row['stressed'], row['stage']): int(row['words']) for row in prior}
    if len(expected) != 6:
        raise ValueError('missing R179 replay schedule')
    for design, mode in [('adaptive', 'sampled')] + [(name, kind) for name in DESIGNS for kind in MODES]:
        group = [row for row in files['replay'] if (row['design'], row['mode']) == (design, mode)]
        if {(str(row['stressed']), row['stage']): row['words'] for row in group} != expected or any(
                row['errors'] for row in group):
            raise ValueError('wrong service or incorrect output word')
    for row in files['costs']:
        total = sum(row[key] for key in ('fixed_nj', 'sensor_nj', 'precision_nj', 'local_nj', 'idle_nj'))
        np.testing.assert_allclose(row['total_nj'], total, rtol=0, atol=1e-7)
        if row['worst_ms'] > 4.568 or row['installed'] + row['ternary'] != row['original']:
            raise ValueError('unmatched deadline or unaccounted pickup')


def study():
    tables, oracle = columns(), truth_columns()
    np.testing.assert_array_equal(tables, oracle)
    scalar, collisions = scalar_screen()
    levels = list(ternary())
    delays, joint = list(delay_screen()), list(joint_screen())
    integrate_witnesses(joint)
    files = dict(scalar=scalar, collisions=collisions, ratio=[power_ratio()], anchors=list(anchored_levels()),
                 signs=list(scalar_objections(oracle)), squares=list(signed_screen(oracle)),
                 ternary=levels, depths=list(depth_screen(levels)), delays=delays, joint=joint,
                 precision=list(precision(joint, delays)))
    tiles, channels = compile_bank(tables)
    for row in channels:
        gates = code_gates(row) if row['sign'] else None
        row.update(adc8_low=gates[0] if gates is not None else None,
                   adc8_high=gates[1] if gates is not None else None)
    queries = schedule(oracle)
    installs, trials, stress = replay(queries, tables, channels)
    reference = rows(PRIOR / 'costs.csv', length=LENGTHS, name='adaptive', adc_pj=1.)
    if len(reference) != 1 or len(installs) != SIZE * len(DESIGNS) * len(MODES):
        raise ValueError('missing reference or installation')
    bounds = list(floors(reference[0]))
    np.testing.assert_allclose(bounds[0]['per_word_nj'], float(reference[0]['floor_nj']), rtol=0, atol=1e-10)
    files.update(tiles=tiles, channels=channels, installed=installs, replay=trials, stress=stress,
                 stress_summary=list(stress_summary(stress)), example=list(tile_trials(queries, oracle[ENDING], levels)),
                 floors=bounds, costs=list(ledger(installs)))
    rules = list(boundaries(combined(hub(example()[0]), WEIGHTS)))
    files.update(boundaries=rules, decoder=list(audit(rules)), restricted=list(restricted_costs(reference[0])))
    reconcile(files)
    return files


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(14, 9), layout='constrained')
    (scalar, nested), (joint, cost) = axes
    teal, red, blue, amber, ink = '#00756a', '#b74124', '#225e91', '#bb7005', '#22313a'
    for row in files['scalar']:
        color = red if row['code'] in (2, 3) else blue
        scalar.plot([row['lower'], row['upper']], [row['code']] * 2, lw=7, color=color, alpha=.67)
        scalar.scatter(row['center'], row['code'], color=ink, s=22, zorder=3)
    witness, = [row for row in files['collisions'] if (row['first'], row['second']) == (2, 3)]
    scalar.axvline(witness['common'], ls=':', color=red, lw=1.6)
    scalar.annotate('Same reading, different answers', (witness['common'], 2.5), (.84, 1.1), fontsize=10,
                    color=red, arrowprops=dict(arrowstyle='->', color=red))
    scalar.set(yticks=range(8), yticklabels=[f'{value:03b}' for value in range(8)], ylim=(7.7, -.7),
               title='Eight nominal levels overlap as gain varies', ylabel='Pattern (72, 91, 101 kHz)',
               xlabel='Weighted work, common-gain sweep plus meter error')

    levels = [row for row in files['ternary'] if row['condition'] == 'nominal' and row['weight'] == 3.]
    for row, color in zip(levels, (ink, blue, teal, teal)):
        nested.plot([row['low'], row['high']], [row['pattern']] * 2, color=color, lw=10, solid_capstyle='butt')
    for gate in ('left', 'right'):
        nested.axvline(levels[0][gate], color=amber, ls='--', lw=1.5)
    nested.text(.85, 2.5, 'Same required output', ha='center', va='center', color=teal, weight='bold')
    nested.set(yticks=range(4), yticklabels=['Neither', 'A only', 'G only', 'A + G'], ylim=(3.6, -.6),
               title='Three answers survive on the same nine-leaf tile',
               xlabel='1:3 pickup, independent gains, phases and prior motion')

    model = combined(hub(example()[0]), WEIGHTS)
    samples = probes()
    horizontal = sample_points(power_terms(model), samples)
    vertical = sample_points(lag_terms(model, TICKS * TAP), samples)
    colors = (ink, blue, teal, '#ad6739', '#523c72', '#2199a7', amber, red)
    for code, (first, second) in enumerate(zip(horizontal, vertical)):
        joint.scatter(first, second, s=24 if code < 6 else 12, color=colors[code], alpha=.76, label=str(code))
    collision = files['joint'][TICKS - 1]
    joint.scatter(collision['common_x'], collision['common_y'], s=150, facecolors='none', edgecolors=ink,
                  linewidths=1.6, zorder=5)
    joint.annotate('6 and 7 can coincide', (collision['common_x'], collision['common_y']),
                   (.06, .44), color=ink, arrowprops=dict(arrowstyle='->', color=ink, shrinkB=8))
    joint.set(title='Two readings: seven patterns, not eight', xlabel='Immediate work',
              ylabel='Delayed work (27.5 us)')
    joint.legend(ncol=4, fontsize=8, frameon=False, loc='upper left', columnspacing=.9, handletextpad=.25)

    reference = {(row['design'], row['mode']): row for row in files['costs'] if row['adc_pj'] == row['drive_uw'] == 1.}
    first = reference['glass65', 'threshold']
    values = [first['binary_nj'], first['per_word_nj'], reference['glass260', 'adc8']['per_word_nj'],
              reference['electrical', 'threshold']['per_word_nj'], first['direct_nj']]
    names = ['Glass, binary split', 'Glass, 65x cap', 'Glass, 260x + ADC', 'Current sum', 'Shared samples']
    bars = cost.barh(range(5), values, color=['#a5b7c0', teal, teal, blue, blue])
    cost.bar_label(bars, fmt='%.2f', padding=4, fontsize=10)
    cost.set(yticks=range(5), yticklabels=names, xlim=(0, 80), ylim=(4.6, -.6),
             title='Complete 31-bit service at reference prices', xlabel='Modeled nJ per correct on-time word')
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='x', alpha=.18)
    fig.suptitle('When can two inputs share a reading?   |   Simulated frequency mixtures and frozen veto masks',
                 fontsize=15)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    folder = parser.parse_args(argv).output
    if folder.exists():
        parser.error('use a fresh output directory')

    import matplotlib
    import scipy

    inputs = {str(path.relative_to(ROOT)): file_hash(path) for path in sources()}
    files = study()
    folder.mkdir(parents=True, exist_ok=False)
    for name, records in files.items():
        write_table(folder / f'{name}.csv', records)
    plot(folder / 'level.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, seed=SEED, decoder_seed=DECODER_SEED,
                    numpy=np.__version__, scipy=scipy.__version__, networkx=nx.__version__,
                    matplotlib=matplotlib.__version__)
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R182; input/output hashes', len(inputs), len(manifest['outputs']))
    print('quadratic obstructions', sum(row['square'] for row in files['squares']))
    print('two-axis collisions', sum(row['collision'] for row in files['joint']))
    for row in files['costs']:
        if row['adc_pj'] == row['drive_uw'] == 1.:
            print(row['design'], row['mode'], 'pairs / readers / nJ per word', row['ternary'],
                  row['installed'], round(row['per_word_nj'], 5))


if __name__ == '__main__':
    main()