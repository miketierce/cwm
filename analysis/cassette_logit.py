"""R225. Changes to the winning margin on the already invalidated R213 windows."""

from typing import NamedTuple

import numpy as np
import torch

from analysis.cassette_draft_target import Target
from analysis.cassette_exception import FROZEN, SIZE
from analysis.cassette_execution_report import rows
from analysis.cassette_expiry import passages, select_paths, span
from analysis.cassette_expiry_complete import read_image
from analysis.cassette_expiry_service import schedules
from analysis.cassette_invalidation import CENTER, CONTEXT, PRIOR as IMAGES, SPAN
from analysis.cassette_invalidation_study import OUTPUT as PRIOR


THRESHOLDS = (0., .5, 1., 2., 4., 8.)


class Site(NamedTuple):
    sample: str
    block: int
    baseline: np.ndarray
    answers: np.ndarray
    cursor: np.ndarray
    position: np.ndarray
    current: np.ndarray


def sites():
    locations = np.delete(np.arange(SPAN), CENTER)
    starts = np.arange(CONTEXT)
    edit, cursor = np.nonzero((locations[:, None] >= starts) & (locations[:, None] < starts + CONTEXT))
    position = locations[edit] - cursor
    for sample, windows, truth in passages():
        paths = select_paths(windows, truth)
        stored = {int(row['block']): bytes.fromhex(row['image'])
                  for row in rows(IMAGES / 'complete.csv', sample=sample, layout='dense')}
        for index, block in enumerate(paths.blocks):
            rank = int(schedules(block)['sweep'][0])
            original = np.frombuffer(span(paths.original[index]), np.uint8).astype(np.int64)
            original[CENTER] = paths.after[index, rank]
            baseline = np.lib.stride_tricks.sliding_window_view(original, CONTEXT).copy()
            answers = read_image(stored[block], paths.defaults[index], 'dense', rank)
            current = baseline[cursor].copy()
            current[np.arange(len(edit)), position] = (current[np.arange(len(edit)), position] + 1) % SIZE
            yield Site(sample, int(block), baseline, answers, cursor, position, current)


def frozen_model():
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    model = Target(SIZE)
    with np.load(FROZEN / 'target/weights.npz', allow_pickle=False) as weights:
        model.load_state_dict({name: torch.from_numpy(value) for name, value in weights.items()})
    return model.eval().requires_grad_(False)


@torch.inference_mode()
def logits(model, inputs, batch=256):
    values = [model(torch.from_numpy(inputs[start:start + batch]))[:, -1].numpy().copy()
              for start in range(0, len(inputs), batch)]
    return np.concatenate(values).astype(np.float64)


def margins(old, new):
    if old.shape != new.shape or old.ndim != 2 or old.shape[1] < 2:
        raise ValueError('expected paired logit vectors')
    index = np.arange(len(old))
    order = np.argsort(-old, axis=1, kind='stable')
    winner, runner = order[:, 0], order[:, 1]
    answer = new.argmax(axis=1)
    gap = old[index, winner] - old[index, runner]
    drift = new - old
    rivals = new.copy()
    rivals[index, winner] = -np.inf
    remaining = new[index, winner] - rivals.max(axis=1)
    return dict(winner=winner, runner=runner, answer=answer, gap=gap, remaining=remaining,
                absolute=2 * abs(drift).max(axis=1), spread=np.ptp(drift, axis=1),
                adverse=drift.max(axis=1) - drift[index, winner])


def diagnostics(site, old, new, reference):
    np.testing.assert_array_equal(old.argmax(axis=1), site.answers)
    scores = margins(old[site.cursor], new)
    gap = scores['gap']
    changed = scores['answer'] != scores['winner']
    locations = site.cursor + site.position
    if (len(changed) != int(reference['interval']) or changed.sum() != int(reference['wrong'])
            or len(np.unique(locations[changed])) != int(reference['affected'])):
        raise ValueError('different R213 population or answers')
    label = dict(sample=site.sample, block=site.block)
    tests = {name: gap > scores[name] for name in ('absolute', 'spread', 'adverse')}
    tests['pairwise'] = scores['remaining'] > 0
    if any((passed & changed).any() for passed in tests.values()):
        raise ValueError('unsafe retrospective comparison')
    counts = dict(**label, cases=len(changed), flips=changed.sum(), same=(~changed).sum(),
                  ties=(scores['remaining'] == 0).sum(), third=(changed & (scores['answer'] != scores['runner'])).sum(),
                  **{name: passed.sum() for name, passed in tests.items()})
    blind = []
    for threshold in THRESHOLDS:
        approved = gap > threshold
        blind.append(dict(**label, threshold=threshold, copied=approved.sum(), wrong=(approved & changed).sum()))
    witness = None
    if changed.any():
        index = np.where(changed, gap, -np.inf).argmax()
        witness = dict(**label, cursor=site.cursor[index], position=site.position[index], site=locations[index],
                       **{name: values[index] for name, values in scores.items()})
    return counts, blind, witness