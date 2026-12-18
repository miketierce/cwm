"""Fresh-directory, hash-checked output for the physical learning studies."""

import argparse
import json
from pathlib import Path
import platform

import numpy as np
import scipy

from analysis.cassette_history_study import write_table
from analysis.cassette_innovation_study import packed
from analysis.cassette_mixer_challenge import file_hash
from simulations import cassette_learning as model
from simulations import coupled_cassette as archive


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / 'data/results/coupled_cassette'
PROTOCOL = 'docs/CWM_PHYSICAL_LEARNING_'
COMMON = ['analysis/cassette_learning_run.py', 'analysis/cassette_history_study.py',
          'analysis/cassette_innovation_study.py', 'analysis/cassette_mixer_challenge.py',
          'simulations/cassette_learning.py', 'simulations/coupled_cassette.py',
          'tests/test_cassette_learning.py', PROTOCOL + 'ARCHITECTURE.md',
          *archive.HISTORICAL_Q.values(), archive.E3_SOURCE, archive.RING_DIRECTORY + '/ring_result.json',
          archive.TERM_DIRECTORY + '/confirm_result.json', archive.TERM_DIRECTORY + '/term_result.json']


def hashes(files):
    return {name: file_hash(ROOT / name) for name in sorted(set(files))}


def verify(folder):
    inventory = json.loads((folder / 'inventory.json').read_text())
    if hashes(inventory['inputs']) != inventory['inputs']:
        raise ValueError('input changed: ' + str(folder))
    found = {path.name: file_hash(path) for path in folder.iterdir() if path.name != 'inventory.json'}
    if found != inventory['outputs']:
        raise ValueError('output changed: ' + str(folder))
    return inventory


def run(description, study, sources, protocols, seeds, argv=None):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--output', type=Path, required=True)
    folder = parser.parse_args(argv).output
    if folder.exists():
        parser.error('use a fresh output directory')
    inputs = hashes([*COMMON, *sources, *(PROTOCOL + name + '_PROTOCOL.md' for name in protocols)])
    anchor = archive.load_evidence(ROOT)['termination']['gates'][0]
    np.testing.assert_allclose([anchor['frequency_hz'], anchor['quality']], [model.HZ, model.QUALITY],
                               rtol=1e-12, atol=0.)
    tables, data, details = study()
    for name, array in data.items():
        if not np.isfinite(array).all():
            raise ValueError('nonfinite array ' + name)
    if inputs != hashes(inputs):
        raise ValueError('input changed during evaluation')
    folder.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        if not rows:
            raise ValueError('empty table ' + name)
        write_table(folder / (name + '.csv'), rows)
    (folder / 'records.npz').write_bytes(packed(**data))
    outputs = {path.name: file_hash(path) for path in sorted(folder.iterdir())}
    inventory = dict(inputs=inputs, outputs=outputs, counts={key: len(value) for key, value in tables.items()},
                     simulated_only=True, anchor=anchor, seeds=list(seeds), details=details,
                     python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                     machine=platform.machine(), system=platform.system())
    (folder / 'inventory.json').write_text(json.dumps(inventory, indent=2, allow_nan=False) + '\n')
    verify(folder)
    print(folder, inventory['counts'], file_hash(folder / 'inventory.json'))