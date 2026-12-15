"""R164-R175. Can a physical power measurement veto a simultaneous set of alternatives?"""

import argparse
import json
from pathlib import Path

import numpy as np

from analysis.cassette_chord import (
    CIRCUITS, LANES, PRIOR, QUALITIES, STRESSES, audit_screen, circuit_screen, combined_rows, lane_screen,
    limits, masks, matched_circuit, power_screen, projection_limits, screen, stress_lanes,
)
from analysis.cassette_chord_cost import (
    ADC_PRICES, bank, bill, circuit_bank, comparison, costs, crossings, fallback_costs, parity_bank, shared_banks,
)
from analysis.cassette_chord_replay import (
    PER_ROW, SEED, cancellation, domain, parity_trials, replay, sum_trials, switch_limits, switch_response, switch_trials,
)
from analysis.cassette_exception import ROOT, SIZE
from analysis.cassette_execution_report import rows
from analysis.cassette_history_study import write_table
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_run_gate import ROWS, WIDTH
from analysis.cassette_run_study import sources as prior_sources
from simulations.cassette_fixed_rom import ALLOWANCE


OUTPUT = PRIOR.parent / 'chord_20261215'
PROTOCOLS = ('', '_PICKUP', '_WORK', '_SPACING', '_LANES', '_REPLAY', '_SWITCH', '_LEDGER', '_CIRCUIT', '_SUM',
             '_FALLBACK', '_PARITY')


def sources():
    prior_sources()
    manifest = PRIOR / 'inventory.json'
    previous = json.loads(manifest.read_text())
    for root, section in ((ROOT, 'inputs'), (PRIOR, 'outputs')):
        for name, digest in previous[section].items():
            if file_hash(root / name) != digest:
                raise ValueError(f'changed R163 dependency: {name}')
    return [manifest, PRIOR / 'images.npz', PRIOR / 'layouts.csv', Path(__file__),
            ROOT / 'analysis/cassette_chord.py', ROOT / 'analysis/cassette_chord_replay.py',
            ROOT / 'analysis/cassette_chord_cost.py', ROOT / 'simulations/cassette_chord.py',
            ROOT / 'simulations/cassette_delay_compare.py', ROOT / 'simulations/cassette_magnitude.py',
            ROOT / 'simulations/cassette_joint_rom.py', ROOT / 'simulations/cassette_fixed_rom.py',
            ROOT / 'tests/test_cassette_chord.py',
            *(ROOT / f'docs/CASSETTE_CHORD{suffix}_PROTOCOL.md' for suffix in PROTOCOLS)]


def aggregate(selected, files, banks):
    velocity, summaries = [], []
    for quality in QUALITIES:
        records = list(screen(selected, quality))
        summaries.append(audit_screen(records, selected))
        velocity.extend(records)
    power, stress = [], []
    for record in power_screen(selected, velocity):
        if record['condition'] == 'nominal':
            if record['on'] - ALLOWANCE < record['present_lower'] or record['off'] + ALLOWANCE > record['absent_upper']:
                raise ValueError('nominal power witness outside envelope')
            power.append(record)
        else:
            stress.append(record)
    coverage = []
    for quality, copies in [(value, 1) for value in QUALITIES] + [(300, 2)]:
        group = [row for row in power if (row['quality'], row['copies']) == (quality, copies)]
        safe = [row for row in group if row['certified']]
        fitted = {row['group']: row['plates'] for row in safe}
        coverage.append(dict(quality=quality, copies=copies, qualified=len(safe),
                             noisy=sum(row['noisy_certified'] for row in group), plates=sum(fitted.values()),
                             ports=copies * len(fitted), max_width=max(row['width'] for row in safe),
                             min_margin=min(row['margin'] for row in safe)))
        if quality == 300:
            name = f'work{copies}'
            banks[name] = bank(selected, name, group)
    files.update(velocity=velocity, rms_summary=summaries, power=power, power_summary=coverage, stress=stress)


def multiport(selected, files, banks):
    files.update(lanes=[], routes=[], pickups=[])
    for count in LANES:
        summary, routes, pickups = lane_screen(selected, count)
        files['lanes'].append(summary)
        files['routes'].extend(routes)
        files['pickups'].extend(pickups)
        name = f'lane{count}'
        banks[name] = bank(selected, name, routes, {row['port']: row for row in pickups})
    four = [row for row in files['pickups'] if row['lanes'] == 4]
    files['lane_stress'] = [row for name in STRESSES for row in stress_lanes(selected, four, name)]
    circuits = []
    for count in CIRCUITS:
        records = list(circuit_screen(selected, count))
        circuits.extend(records)
        banks[f'rlc{count}'] = circuit_bank(selected, count, records)
    combined = list(combined_rows(selected, four, circuits))
    banks.update(shared_banks(banks, combined))
    files.update(circuits=circuits, combined=combined)
    return four


def stresses(files):
    for condition in STRESSES:
        for path in ('work1', 'work2', 'lane4'):
            if path == 'lane4':
                group = [row for row in files['lane_stress'] if row['condition'] == condition]
            else:
                group = [row for row in files['stress'] if row['copies'] == int(path[-1])
                         and row['qualified'] and row['condition'] == condition]
            if any(row['certified'] and (row['missed'] or row['false']) for row in group):
                raise ValueError('contradictory dimension result')
            yield dict(path=path, condition=condition, tested=len(group), retained=sum(row['certified'] for row in group),
                       missed=sum(row['missed'] for row in group), false=sum(row['false'] for row in group),
                       either=sum(row['missed'] or row['false'] for row in group))


def parity_audit(selected, files):
    matched, alternatives = [], []
    for copies, label in ((1, 'legal_rlc'), (2, 'paired_rlc')):
        records = list(matched_circuit(selected, copies))
        matched.extend(records)
        hardware = parity_bank(selected, copies, records)
        for adc in ADC_PRICES:
            for drive in (1., 0.):
                alternatives.append(bill(selected, label, adc, drive, hardware)[0])
                choice = dict(**hardware, fallback='direct')
                alternatives.append(bill(selected, label + '_choice', adc, drive, choice)[0])
    plates = [row for row in files['power'] if row['copies'] == 2]
    files['replay'].extend(parity_trials(selected, plates, [row for row in matched if row['copies'] == 2]))
    results = comparison(files['costs'], files['fallbacks'] + alternatives)
    files.update(parity=matched, parity_costs=alternatives, matched=[row for row in results if row['expanded']])


def reconcile(files, selected):
    veto, = rows(PRIOR / 'layouts.csv', layout='veto')
    if selected.shape != (ROWS, SIZE) or selected.sum() != int(veto['rejected']):
        raise ValueError('changed frozen veto family')
    if files['domain'][0]['sets'] != ROWS * WIDTH or files['domain'][0]['veto'] != selected.sum():
        raise ValueError('wrong physical rank expansion')
    live = selected.any(axis=1).sum()
    for row in files['rms_summary']:
        if row['certified'] + row['conflicts'] + row['unresolved'] != live:
            raise ValueError('missing pickup disposition')
    for record in files['replay']:
        if not record['offset_hz'] and (record['missed'] or record['false']):
            raise ValueError('on-grid service failure')
        if record['cases'] != record['veto'] + record['clear']:
            raise ValueError('unaccounted decision')
    for item in files['costs'] + files['fallbacks'] + files['parity_costs']:
        if item['frames'] != ROWS * PER_ROW or item['active'] != live * PER_ROW or item['late']:
            raise ValueError('unmatched service')
        if item['ports'] and item['resonant'] + item['fallback'] != item['active']:
            raise ValueError('unpaid active row')
        expected = 1000 + sum(item[key] for key in ('common_nj', 'routing_nj', 'sensing_nj', 'idle_nj'))
        np.testing.assert_allclose(item['total_nj'], expected, rtol=0, atol=1e-7)


def study():
    selected = masks()
    response = switch_response()
    files = dict(domain=list(domain(selected)), folded=[limits()], projection=[projection_limits(bits) for bits in (4, 5)],
                 commutator=[switch_limits(response)], cancellation=list(cancellation(selected)))
    banks = {}
    aggregate(selected, files, banks)
    primary = multiport(selected, files, banks)
    files['stress_summary'] = list(stresses(files))
    trials = list(replay(selected, primary))
    trials.extend(switch_trials(selected, response))
    trials.extend(sum_trials(selected, primary, files['circuits'], files['combined']))
    files.update(replay=trials, costs=list(costs(selected, banks)),
                 crossings=[item for drive in (1., 0.) for item in crossings(selected, banks, drive)])
    files['fallbacks'] = list(fallback_costs(selected, banks))
    files['comparison'] = list(comparison(files['costs'], files['fallbacks']))
    parity_audit(selected, files)
    reconcile(files, selected)
    return files


def best(files, price, drive=1.):
    choices = [row for row in files['matched'] if row['adc_pj'] == price and row['drive_uw'] == drive]
    return min(choices, key=lambda row: row['physical_nj'])


def plot(path, files):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(14, 8.8), layout='constrained')
    (witness, coverage), (tolerance, economics) = axes
    green, blue, red, grey = '#007969', '#295989', '#b84624', '#c8d4dc'
    example, = [row for row in files['rms_summary'] if row['quality'] == 300]
    index = example['witness']
    velocity, = [row for row in files['velocity'] if row['quality'] == 300 and row['row'] == index]
    power, = [row for row in files['power'] if row['quality'] == 300 and row['row'] == index and row['copies'] == 1]
    for shift, key, label, color in ((-.18, 'off', 'Four ordinary tones', blue), (.18, 'on', 'One veto tone', red)):
        values = [velocity[key], power[key]]
        bars = witness.barh(np.arange(2) + shift, values, .31, xerr=ALLOWANCE, color=color, capsize=3, label=label)
        witness.bar_label(bars, fmt='%.3f', padding=5, fontsize=9)
    witness.set(yticks=[0, 1], yticklabels=['Speed norm', 'In-phase work'], ylim=(1.95, -.6), xlim=(0, .85),
                title=f'Same row {index}, same inputs, different ordering',
                xlabel='From rest, separate normalized units; bars include meter allowance')
    witness.legend(loc='lower left', ncol=2, fontsize=9, frameon=False)

    powers = {row['copies']: row for row in files['power_summary'] if row['quality'] == 300}
    lanes = {row['lanes']: row for row in files['lanes']}
    qualified = [example['certified'], powers[1]['qualified'], powers[2]['qualified'],
                 lanes[2]['qualified'], lanes[4]['qualified'], lanes[8]['qualified']]
    bars = coverage.barh(np.arange(6), qualified, color=[grey, blue, blue, green, green, green])
    coverage.bar_label(bars, padding=5, fontsize=9)
    coverage.set(yticks=range(6), yticklabels=['Speed norm', 'Work', 'Work, rest slot', '2 lanes', '4 lanes', '8 lanes'],
                 title='Can every on-grid input be decided?', xlabel='Certified nonempty rows of 1,201 at Q300',
                 xlim=(0, 1375), xticks=[0, 300, 600, 900, 1201])
    coverage.invert_yaxis()

    stress = {row['condition']: row for row in files['stress_summary'] if row['path'] == 'lane4'}
    kept = np.array([1201] + [stress[key]['retained'] for key in STRESSES])
    failed = np.array([0] + [stress[key]['either'] for key in STRESSES])
    unknown = 1201 - kept - failed
    left = np.zeros(4, int)
    for values, name, color in ((kept, 'Certified', green), (unknown, 'Unresolved', grey), (failed, 'Witness failed', red)):
        bars = tolerance.barh(np.arange(4), values, left=left, color=color, label=name)
        tolerance.bar_label(bars, labels=[str(value) if value else '' for value in values], label_type='center',
                            color='black' if color == grey else 'white', fontsize=9)
        left += values
    tolerance.set(yticks=range(4), yticklabels=['Nominal', '+1 um side', '-1 um side', '+0.1% mass'],
                  ylim=(4.6, -.65), xlim=(0, 1201), xticks=[0, 300, 600, 900, 1201],
                  title='Fixed four-lane cutoffs under dimensional changes', xlabel='Nonempty rows')
    tolerance.legend(loc='lower center', ncol=3, frameon=False, fontsize=9)

    for shift, key, label, color in ((-.19, 'direct_nj', 'Electrical', blue), (.19, 'physical_nj', 'Plate-based', green)):
        values = [best(files, price)[key] for price in ADC_PRICES]
        bars = economics.bar(np.arange(4) + shift, values, .36, color=color, label=label)
        economics.bar_label(bars, fmt='%.2f', padding=4, fontsize=9)
    economics.set(xticks=range(4), xticklabels=[f'{price:g}' for price in ADC_PRICES], ylim=(0, 26),
                  title='Least costly tested implementation per family', xlabel='Converter price (pJ per sample)',
                  ylabel='Modeled nJ per correct on-time bit')
    economics.legend(loc='upper left', frameon=False, ncol=2, fontsize=9)
    for axis in axes.ravel():
        axis.spines[['top', 'right']].set_visible(False)
        axis.set_axisbelow(True)
        axis.grid(axis='y' if axis is economics else 'x', alpha=.17)
    fig.suptitle('One veto bit from up to four simultaneous tones   |   Simulated 4.568 ms service, 1 uW drive per load',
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
    plot(folder / 'chord.png', files)
    manifest = dict(inputs=inputs, outputs={path.name: file_hash(path) for path in sorted(folder.iterdir())},
                    counts={name: len(records) for name, records in files.items()}, seed=SEED,
                    numpy=np.__version__, scipy=scipy.__version__, matplotlib=matplotlib.__version__)
    (folder / 'inventory.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('verified R163; input/output hashes', len(inputs), len(manifest['outputs']))
    print('nominal lane coverage', [(row['lanes'], row['qualified']) for row in files['lanes']])
    for price in ADC_PRICES:
        row = best(files, price)
        print(f"{price:g} pJ: {row['design']} {row['physical_nj']:.5f} vs {row['control']} {row['direct_nj']:.5f} nJ/bit")


if __name__ == '__main__':
    main()