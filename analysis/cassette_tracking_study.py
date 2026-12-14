"""R22-R23 offline reference and selective verification sweep."""

import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
from itertools import product
import json
from pathlib import Path
import platform

import numpy as np

from analysis.cassette_history_study import write_table
from analysis.cassette_word_carriers import design, grounded_templates
from analysis.cassette_word_replay import perturbed
from simulations.cassette_history import REPEATS
from simulations.cassette_preflight import ROOT, native
from simulations.cassette_similarity import BASE_US, BLOCK, frames, taps
from simulations.cassette_tracking import REFRESH, SEED, STRESSES, channels, levels, refresh_traffic, screen


OUTPUT = ROOT / 'data/results/coupled_cassette/tracking_20261213'
PROTOCOL = ROOT / 'docs/CASSETTE_TRACKING_PROTOCOL.md'
GAPS = (2500, 0)


def traffic_set(template, uniform):
    blocks = 512 if uniform else 128
    for repeat in range(REPEATS):
        seed = SEED + repeat + 100 * uniform
        traffic = frames(template['frequency'], template['test_noise'], seed, blocks=blocks, uniform=uniform)
        fast = refresh_traffic(traffic, template['frequency'], template['test_noise'], seed + 1000)
        yield seed, traffic, fast


def sweep(template, config):
    command, poles = config['command'], config['poles']
    captures = template['test_captures']
    for uniform in (False, True):
        streams = list(traffic_set(template, uniform))
        for gap in GAPS:
            print('Uniform' if uniform else 'Balanced', 'extra gap (us)', gap, flush=True)
            nominal = taps(dict(template, test=template['train']), command, poles[0], gap, 1.)[0]
            for index, condition, scale in product(range(len(captures)), ('captured', 'drift'), (1., 1.5)):
                primary = perturbed(template, captures[index], condition, poles)
                main = taps(primary, command, poles[0], gap, scale)[0]
                other = taps(dict(template, test=captures[(index + 1) % len(captures)]), command, poles[0],
                             gap, 2.5 - scale)[0] * (1.05 * np.exp(1j * np.deg2rad(5)))
                for seed, traffic, fast in streams:
                    fields = channels(traffic, fast, main, other, nominal, seed + 2000)
                    for stress in STRESSES:
                        responses = levels(traffic, fast, fields, stress)
                        for name, policy, result in screen(traffic, responses):
                            stride = REFRESH if name == 'refresh' else BLOCK
                            hz = 1e6 / (BASE_US + gap) * stride / (stride + 1)
                            yield dict(uniform=uniform, gap_us=gap, capture=index, condition=condition,
                                       scale=scale, seed=seed, stress=stress, reference=name, policy=policy,
                                       frames=len(traffic.signs), effective_hz=hz, **result)


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        key = tuple(row[name] for name in ('uniform', 'gap_us', 'stress', 'reference', 'policy'))
        groups[key].append(row)
    for (uniform, gap, stress, name, policy), subset in groups.items():
        count = len(subset)
        if count != 8 * 2 * 2 * REPEATS:
            raise ValueError('missing paired detector trial')
        verify = policy != 'direct'
        yield dict(uniform=uniform, gap_us=gap, stress=stress, reference=name, policy=policy, cases=count,
                   exact=sum(row['exact_ok'] for row in subset), near=sum(row['near_ok'] for row in subset),
                   joint=sum(row['joint'] for row in subset),
                   cascade=sum(row['cascade_ok'] for row in subset) if verify else None,
                   survival=min(row['min_survival'] for row in subset) if verify else None,
                   worst_recall=min(min(row['near0'], row['near1']) for row in subset),
                   worst_precision=min(row['near_precision'] for row in subset),
                   max_misses=max(row['near_misses'] for row in subset),
                   max_false=max(row['near_false'] for row in subset),
                   median_load=np.median([row['forwarded'] for row in subset]) if verify else None,
                   worst_load=max(row['forwarded'] for row in subset) if verify else None,
                   worst_block95=max(row['p95_per_block'] for row in subset) if verify else None,
                   worst_block=max(row['max_per_block'] for row in subset) if verify else None,
                   hz=subset[0]['effective_hz'])


def run(output):
    templates, hashes = grounded_templates(ROOT)
    config = design(templates)[0]
    if config['window'] != 'F2:73500':
        raise ValueError('training carrier selection changed')
    template = templates[config['window']]
    paths = [Path(__file__), PROTOCOL]
    paths.extend(ROOT / 'analysis' / f'{name}.py' for name in ('cassette_word_carriers', 'cassette_word_replay',
                                                            'cassette_word_challenge', 'cassette_similarity_challenge'))
    paths.extend(ROOT / 'simulations' / f'{name}.py' for name in ('cassette_similarity', 'cassette_tracking'))
    for path in paths:
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    output.mkdir(parents=True, exist_ok=False)
    metadata = dict(hashes=hashes, protocol=PROTOCOL.read_text(), python=platform.python_version(),
                    numpy=np.__version__, window=config['window'], frequency_hz=template['frequency'],
                    noise_mv=template['test_noise'], seed=SEED, repeats=REPEATS, gaps_us=GAPS, stresses=STRESSES)
    (output / 'manifest.json').write_text(json.dumps(metadata, allow_nan=False, indent=2, default=native) + '\n')
    rows = list(sweep(template, config))
    summary = list(summarize(rows))
    write_table(output / 'bridge.csv', summary)
    fields = list(dict.fromkeys(name for row in rows for name in row))
    with gzip.open(output / 'bridge_cases.csv.gz', 'wt', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), 'rows. Random traffic, direct joint or cascade passes / 96:', STRESSES)
    lookup = {(row['gap_us'], row['reference'], row['policy'], row['stress']): row for row in summary if row['uniform']}
    for gap, name, policy in dict.fromkeys(item[:3] for item in lookup):
        cases = [lookup[gap, name, policy, stress] for stress in STRESSES]
        print(gap, name, policy, [row['joint' if policy == 'direct' else 'cascade'] for row in cases],
              'stable median load', cases[0]['median_load'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    run(parser.parse_args().output)