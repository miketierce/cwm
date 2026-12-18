"""Render R417-R439 from frozen data and verify the numerical package."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np

from analysis.cassette_learning_run import RESULTS, ROOT, hashes, verify
from analysis.cassette_mixer_challenge import file_hash


STUDIES = ('neuron', 'class', 'digits', 'capacity', 'pack', 'replay', 'retrain', 'temporal', 'covariance',
           'shared', 'stream', 'control', 'motion', 'cost', 'resolution')
INK, GREEN, ORANGE, BLUE, PALE = '#203238', '#087264', '#bd502f', '#306aa5', '#e5efec'


def folder(name):
    return RESULTS / f'learning_{name}_20261217'


def rows(study, table, **choices):
    with (folder(study) / (table + '.csv')).open() as source:
        return [row for row in csv.DictReader(source) if all(row[key] == str(value) for key, value in choices.items())]


def mean(items, key):
    return float(np.mean([float(item[key]) for item in items]))


def sheet(title, titles):
    figure, axes = plt.subplots(2, 2, figsize=(12, 8.2))
    figure.subplots_adjust(left=.115, right=.97, top=.855, bottom=.105, hspace=.56, wspace=.4)
    figure.text(.035, .954, title, fontsize=19, color=INK, fontweight='bold')
    figure.text(.035, .912, 'CWM     /     17 DEC 2026     /     OFFLINE MODELS     /     NO CARTRIDGE MEASUREMENTS',
                color=GREEN, fontsize=10)
    for axis, text, label in zip(axes.flat, titles, 'ABCD'):
        axis.set_title(label + '    ' + text, fontweight='bold', color=INK, fontsize=12, loc='left', pad=12)
        axis.spines[['top', 'right']].set_visible(False)
        axis.tick_params(colors=INK, labelsize=9)
        axis.set_axisbelow(True)
    return figure, axes.flat


def bars(axis, labels, values, colors):
    axis.barh(labels, np.array(values) * 100, color=colors, height=.65)
    axis.invert_yaxis()
    axis.set_xlim(0, 114)
    axis.set_xticks([0, 25, 50, 75, 100])
    axis.grid(axis='x', color=PALE)
    for index, value in enumerate(values):
        axis.text(100 * value + 1, index, f'{100 * value:.1f}', va='center', fontsize=9)


def geometry():
    figure, (scheme, drawings, transfer, swap) = sheet('01   /   Where is the rule?', [
        'Three passive contacts, one pickup', 'Re-trained plate drawings (R429)',
        'Prescribed real sum (R417)', 'Change the drawing, keep the reader (R418)'])
    scheme.set(xlim=(0, 1), ylim=(0, 1))
    scheme.axis('off')
    design = rows('retrain', 'designs', plan='trained', task=0)[0]
    for index, key in enumerate(('first', 'second', 'third')):
        height = .82 - .285 * index
        scheme.add_patch(Rectangle((.1, height - .07), .55, .14, fc=PALE, ec=INK))
        scheme.text(.01, height, f'x{index}', va='center')
        scheme.plot(.2375, height, 's', color=INK, markersize=9)
        point = .1 + .55 * float(design[key])
        scheme.plot([point, point, .78], [height, height - .105, height - .105], lw=2, color=GREEN)
        scheme.plot(point, height, 'o', color=ORANGE, markersize=6)
    scheme.add_patch(Rectangle((.78, .1), .085, .77, fc=PALE, ec=INK))
    scheme.plot(.8225, .51, 's', color=INK, markersize=10)
    scheme.annotate('z', (.85, .51), (.97, .51), va='center', arrowprops=dict(arrowstyle='<-', color=INK))
    scheme.text(.1, .012, 'Square: fixed port     Circle: learned contact', fontsize=9)
    for task, color in enumerate((GREEN, ORANGE)):
        design = rows('retrain', 'designs', plan='trained', task=task)[0]
        xvals = [75 * float(design[key]) for key in ('first', 'second', 'third')]
        drawings.scatter(xvals, np.arange(3) + .12 * (2 * task - 1), color=color, s=72, label=f'Rule {task}')
        for index, location in enumerate(xvals):
            drawings.text(location + 1, index + .12 * (2 * task - 1), f'{location:.1f}', fontsize=9, va='center')
    drawings.axvline(37.5, ls=':', color=INK)
    drawings.set(xlim=(0, 75), ylim=(2.55, -.6), yticks=[0, 1, 2], yticklabels=['x0', 'x1', 'x2'],
                 xlabel='Contact center along 75 mm length (mm)')
    drawings.legend(loc='lower right', frameon=False, fontsize=9)
    with np.load(folder('neuron') / 'records.npz') as archive:
        inputs = archive['test'][:450]
        ideal = .16 * (inputs @ [1., -.65, .3])
        for arm, color in [('broad', ORANGE), ('trim', GREEN)]:
            samples = (inputs * archive['phase'][:len(inputs)] * archive['sum0_' + arm][0, archive['thermal'][:len(inputs)]]).sum(axis=1).real
            transfer.scatter(ideal, samples + archive['noise'][:len(inputs)], s=6, alpha=.55, color=color, label=arm + ' #0')
    transfer.plot([-.3, .3], [-.3, .3], lw=1, ls=':', color=INK)
    transfer.set(xlabel='Requested displacement', ylabel='Received (isolated units)')
    transfer.legend(frameon=False, fontsize=9)
    arms = ('trim', 'cross', 'shuffle', 'wire')
    for index, color in enumerate((GREEN, ORANGE)):
        values = [mean(rows('neuron', 'scores', task='line' + str(index), arm=key), 'score') for key in arms]
        swap.bar(np.arange(4) + index * .36, 100 * np.array(values), width=.34, color=color, label=f'Rule {index}')
    swap.set(xticks=np.arange(4) + .18, xticklabels=['Own', 'Exchanged', 'Rolled*', 'Wire*'], ylabel='Accuracy (%)', ylim=(0, 118))
    swap.legend(frameon=False, ncol=2, loc='upper right', fontsize=8)
    swap.set_xlabel('Own and exchanged: 64 pairs.  * Nominal control')
    return figure


def learning():
    figure, (image, training, ladder, frequency) = sheet('02   /   One signed handwriting decision', [
        'Block inputs and learned displacement', 'Program objective (R423)',
        'Frozen readers on trimmed builds', 'Resonance spread at fixed other errors'])
    with np.load(folder('digits') / 'records.npz') as archive:
        picture = archive['images'][~archive['train']][0]
        reduced = picture.reshape(4, 2, 4, 2).mean(axis=(1, 3))
        coefficients = np.r_[0., archive['average_ideal'].real].reshape(4, 4)
        image.axis('off')
        for index, (values, name) in enumerate([(picture, 'Input'), (reduced, '2 x 2 means'), (coefficients, 'Signed row')]):
            inset = image.inset_axes([index * .34, .18, .30, .7])
            extent = abs(values).max()
            inset.imshow(values, cmap='RdBu' if index == 2 else 'Greys', interpolation='nearest',
                         vmin=-extent if index == 2 else 0., vmax=extent)
            inset.set_axis_off()
            inset.set_title(name, fontsize=10)
        image.text(.01, .04, 'Top-left block omitted.  Blue positive, red negative.', fontsize=9)
    for name, color in [('nominal', BLUE), ('average', GREEN), ('D', ORANGE)]:
        trace = rows('digits', 'training', name=name)
        training.semilogy([float(row['loss']) for row in trace], label=name, color=color)
    training.set(xlabel='Objective evaluations', ylabel='Training loss')
    training.legend(frameon=False, fontsize=9)
    summary = rows('digits', 'summary', family='trim')
    random = np.median([float(row['balanced']) for row in summary if row['plan'].startswith('random')])
    names = ('phase', 'F', 'G', 'inverse', 'average')
    values = [random] + [mean([item for item in summary if item['plan'] == name], 'balanced') for name in names]
    bars(ladder, ['Random 0', 'Phase 1', 'Two + bias 3', 'All + bias 17', 'Inverse 0', 'Task 0'], values,
         [BLUE, BLUE, BLUE, BLUE, ORANGE, GREEN])
    ladder.set_xlabel('Balanced accuracy (%)  /  learned electronic settings')
    factors = [1, 2, 4, 8, 16, 30]
    for name, color in [('nominal', BLUE), ('average', GREEN), ('stress', ORANGE)]:
        values = [mean(rows('digits', 'summary', family=('trim' if number == 1 else 'freq' + str(number)),
                            plan=name), 'balanced') for number in factors]
        frequency.plot(factors, 100 * np.array(values), 'o-', color=color, label=name)
    frequency.axhline(80, ls=':', color=INK)
    frequency.set(xlabel='Frequency-error multiplier', ylabel='Balanced accuracy (%)', ylim=(65, 100))
    frequency.legend(frameon=False, fontsize=9)
    return figure


def dimension():
    figure, (sensitivity, rank, scaling, codes) = sheet('03   /   Transmission is not programmability', [
        'Contact sensitivity (R425)', 'Release of one signed vector',
        'Interleaved ports at loaded carrier', 'Whole signs after one probe per input'])
    sizes = [2, 3, 4, 8, 16]
    with np.load(folder('capacity') / 'records.npz') as data:
        for name, color in [('n4', ORANGE), ('n16', GREEN), ('image_D', BLUE)]:
            values = data[name + '_jacobian_sigma']
            sensitivity.semilogy(np.arange(1, len(values) + 1), values, '.-', label=name, color=color)
    sensitivity.set(xlabel='Singular index', ylabel='Local row Jacobian singular value')
    sensitivity.legend(frameon=False, fontsize=9)
    for key, label, color in [('all', 'All pickups', BLUE), ('looks32', '32 hub looks', GREEN), ('one', '1 hub look', ORANGE)]:
        values = [mean(rows('capacity', 'spectra', name='n' + str(size), channel=key), 'usable') for size in sizes]
        rank.plot(sizes, values, 'o-', label=label, color=color)
    for name, color in [('aligned', GREEN), ('soft', BLUE), ('hub', ORANGE)]:
        records = rows('pack', 'layouts', layout=name, carrier='loaded', kind='real')
        scaling.plot(sizes, [int(row['usable']) for row in records], 'o-', color=color, label=name)
    for axis in (rank, scaling):
        axis.set(xlabel='Regions', ylabel='Directions above 6 x RMS', xticks=sizes)
        axis.legend(frameon=False, fontsize=9)
    for family, color in [('trim', GREEN), ('broad', ORANGE)]:
        records = rows('capacity', 'codes', family=family)
        codes.plot(np.array(sizes) - 1, [int(item['correct']) for item in records], 'o-', color=color, label=family)
    codes.set(xticks=np.array(sizes) - 1, xlabel='Binary positions and separate probes', ylabel='Recovered / 128 trials', ylim=(0, 135))
    codes.legend(frameon=False, fontsize=9)
    return figure


def cartridge():
    figure, (clock, control, comparison, price) = sheet('04   /   What survives the next operation?', [
        'R435 moving cartridge: repeat every 480 cycles', 'Local decisions with matched state changes',
        'Feedback, not just isolated decisions', 'Assumed energy per correct bit (R438)'])
    clock.set(xlim=(0, 480), ylim=(-.55, 3.4), yticks=[], xticks=[0, 93, 195, 480], xlabel='Carrier cycles')
    clock.spines['left'].set_visible(False)
    for start, width, level, color, text in [(0, 93, 2.3, GREEN, 'x0, x1'), (102, 93, 2.3, ORANGE, 'signed b'),
                                             (0, 195, 1.38, BLUE, 'Motion'), (195, 285, 1.38, INK, 'Paid coast')]:
        clock.add_patch(Rectangle((start, level), width, .62, color=color))
        clock.text(start + width / 2, level + .31, text, color='white', va='center', ha='center', fontsize=9)
    clock.vlines(195, .86, 3.04, color=INK, lw=1.5, ls=':')
    clock.text(206, 2.58, 'Sign / band decision', fontsize=10)
    clock.annotate('Actual bit sets next polarity', (195, 1.), (65, .15), fontsize=10,
                   arrowprops=dict(arrowstyle='<-', connectionstyle='arc3,rad=.18'))
    names = ('intact', 'erase', 'reverse', 'exchange', 'replace')
    groups = [rows('stream', 'scores', plan='primary', arm=key) for key in names]
    bars(control, ['Intact', 'Deleted', 'Reversed', 'Exchanged', 'Replaced', 'Donor truth'],
         [mean(group, 'local') for group in groups] + [mean(groups[3], 'donor')], [GREEN] + [ORANGE] * 4 + [BLUE])
    control.set_xlabel('Conditional accuracy (%)')
    groups = [rows('stream', 'scores', plan=key, arm='intact') for key in ('primary', 'broad', 'no_idle', 'no_feedback')]
    values = [mean(group, 'stream') for group in groups]
    values += [mean(rows('resolution', 'scores', order=12), 'stream'),
               mean(rows('control', 'scores', path='direct', bits=8), 'continuous')]
    bars(comparison, ['R435 trim', 'Broad', 'No idle', 'No feedback', 'R439 plate*', 'Direct 8b*'], values,
         [GREEN, ORANGE, ORANGE, ORANGE, BLUE, INK])
    comparison.set_xlabel('Stream accuracy (%)  /  * separate trials')
    bills = rows('cost', 'prices', native=0)
    prices = [float(row['per_correct']) for row in bills] + [float(bills[0]['direct_correct'])]
    price.barh(['Macro', 'Optimistic', 'Ideal limit', 'Direct 8b'], prices, color=[ORANGE, BLUE, GREEN, INK])
    price.invert_yaxis()
    price.set_xscale('log')
    price.set(xlim=(1, 1e8), xlabel='pJ per correct bit, logarithmic scale')
    for index, value in enumerate(prices):
        price.text(value * 1.2, index, f'{value:.3g}', va='center', fontsize=9)
    return figure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    output = parser.parse_args().output
    if output.exists():
        parser.error('use a fresh output directory')
    inputs = [str(Path(__file__).relative_to(ROOT))]
    counts = {}
    for name in STUDIES:
        manifest = verify(folder(name))
        for table, count in manifest['counts'].items():
            if len(rows(name, table)) != count:
                raise ValueError(name + '/' + table)
        counts[name] = sum(manifest['counts'].values())
        inputs.extend(manifest['inputs'])
        inputs.extend(str(path.relative_to(ROOT)) for path in folder(name).iterdir())
    output.mkdir(parents=True, exist_ok=False)
    for draw in (geometry, learning, dimension, cartridge):
        figure = draw()
        figure.savefig(output / (draw.__name__ + '.png'), dpi=150, facecolor='white')
        plt.close(figure)
    metadata = dict(inputs=hashes(inputs), counts=counts, matplotlib=matplotlib.__version__,
                    outputs={path.name: file_hash(path) for path in sorted(output.iterdir())})
    (output / 'inventory.json').write_text(json.dumps(metadata, indent=2) + '\n')
    verify(output)
    print(len(metadata['inputs']), 'inputs', sum(counts.values()), 'rows', len(metadata['outputs']), 'sheets',
          file_hash(output / 'inventory.json'))


if __name__ == '__main__':
    main()