"""R439. Fresh 6/9/12-order paired streams, with no change to the R437 drawings."""

import numpy as np

from analysis.cassette_learning_motion import evaluate
from analysis.cassette_learning_run import RESULTS, ROOT, run, verify
from analysis.cassette_learning_stream import read, truth


PRIOR = RESULTS / 'learning_motion_20261217'


def study():
    verify(PRIOR)
    with np.load(PRIOR / 'records.npz') as previous:
        points = previous['refitted']
    inputs = np.random.default_rng(20261412).uniform(-1., 1., (2048, 3))
    modes = np.random.default_rng(20261413).integers(2, size=len(inputs)).astype(bool)
    draws = np.random.default_rng(20261414).normal(size=(8, 14))
    noise = np.random.default_rng(20261415).normal(0., np.hypot(.002, .001), len(inputs))
    data = dict(inputs=inputs, modes=modes, draws=draws, noise=noise, positions=points, truth=truth(inputs, modes))
    scores, comparisons = [], []
    for order in (6, 9, 12):
        evaluate(points, order, (60e-6, .0025, .025, .002), data, 'trim', scores)
    for coarse, fine in [(6, 9), (9, 12), (6, 12)]:
        for task, device in np.ndindex(2, len(draws)):
            first = data[f'trim_{coarse}_{task}_{device}_reading'][:, 0]
            second = data[f'trim_{fine}_{task}_{device}_reading'][:, 0]
            different = np.flatnonzero(read(first, modes) != read(second, modes))
            fraction = len(different) / len(inputs)
            comparisons.append(dict(coarse=coarse, fine=fine, task=task, device=device,
                                    fraction=fraction, wrong=len(different), passed=int(fraction <= .01),
                                    first=different[0] if len(different) else -1, rms=np.sqrt(np.mean((first - second) ** 2))))
        last = comparisons[-16:]
        print(coarse, fine, 'disagreement mean/max', np.mean([row['fraction'] for row in last]),
              max(row['fraction'] for row in last), 'passes', sum(row['passed'] for row in last))
    return dict(scores=scores, comparison=comparisons), data, dict(
        orders=[6, 9, 12], frames=len(inputs), launches=len(draws), decision_limit=.01,
        matched_draws=True, repeats_are_not_new_devices=True)


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_resolution.py', 'analysis/cassette_learning_motion.py',
                         'simulations/cassette_learning_motion.py', 'analysis/cassette_learning_stream.py',
                         'simulations/cassette_learning_pack.py', 'simulations/chladni_plates.py',
                         'tests/test_cassette_learning_motion.py',
                         *(str((PRIOR / key).relative_to(ROOT)) for key in ('inventory.json', 'records.npz'))],
        ['STREAM', 'MOTION', 'RESOLUTION'], range(20261412, 20261416))