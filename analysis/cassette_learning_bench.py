"""Future R429 sign-swap audit. Offline only; consumes already frozen captures."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


COUNT = 1024
SEED = 20261416
ROWS = np.array([[1., -.65, .30], [.5, 1., .5]])
ARMS = ('rule0', 'rule1', 'broken', 'dummy', 'random', 'silent')


def challenge():
    return np.random.default_rng(SEED).integers(-127, 128, (COUNT, 3), dtype=np.int16)


def score(commands, readings, valid, zero, polarity):
    if not np.array_equal(commands, challenge()):
        raise ValueError('wrong input ordering or missing drive')
    if readings.shape != (len(ARMS), COUNT) or not np.all(np.isfinite(readings)):
        raise ValueError('wrong number of readings or invalid voltage')
    if valid.shape != readings.shape or valid.dtype != bool or not valid.all():
        raise ValueError('incomplete or rejected trial: report a failed block')
    if not np.isfinite(zero) or polarity not in (-1, 1):
        raise ValueError('invalid frozen front-end calibration')
    expected = commands.astype(np.int64) @ np.rint(20 * ROWS).astype(np.int64).T >= 0
    signed = polarity * (readings - zero)
    answers = signed >= 0
    accuracy = np.mean(answers[:, :, None] == expected, axis=1)
    results = []
    for task in range(2):
        own = accuracy[task, task]
        crossed = accuracy[1 - task, task]
        worst_control = accuracy[2:, task].max()
        margin = signed[task] * np.where(expected[:, task], 1, -1)
        results.append(dict(task=task, own=float(own), crossed=float(crossed), control=float(worst_control),
                            minimum_mv=float(margin.min()), worst=int(margin.argmin()),
                            passed=bool(own >= .93 and crossed <= .65 and own - worst_control >= .15)))
    return dict(scope='decision block only, not proof of mechanical attribution', arms=ARMS,
                accuracy=accuracy.tolist(), tasks=results, seed=SEED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('block', type=Path)
    parser.add_argument('calibration', type=Path)
    args = parser.parse_args()
    fixed = json.loads(args.calibration.read_text())
    with np.load(args.block, allow_pickle=False) as capture:
        if capture['arms'].tolist() != list(ARMS):
            raise ValueError('arm ordering changed')
        results = score(capture['commands'], capture['readings_mv'], capture['valid'],
                        fixed['zero_mv'], fixed['polarity'])
    results['input_hashes'] = {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                               for path in (args.block, args.calibration)}
    print(json.dumps(results, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()