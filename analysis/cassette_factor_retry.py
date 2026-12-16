"""R244. Empirical candidate-gap retries against the original, not a numerical bound."""

import numpy as np
import torch

from analysis.cassette_factor_precision import RECORDS, WIDTH
from analysis.cassette_factor_service import BATCH


LIMITS = dict(last32=2. ** -13, packed32=2. ** -13, fused=2. ** -13, live16=2. ** -8, live20=2. ** -11)


def resident(reader):
    parts = reader.inventory()
    extra = 0 if reader.name == 'last32' else parts['first_bytes']
    retained = parts['original'] + extra
    alias = RECORDS * WIDTH * 4 if reader.name in ('live16', 'live20', 'fused') else 0
    return dict(reader=reader.name, limit=LIMITS[reader.name], bare=parts['deployed'],
                retained=retained, shared_floor=retained - alias)


def decide(model, tokens, scores, limit):
    answers = scores.argmax(-1)
    pair = scores.topk(2, dim=-1).values
    indices = torch.nonzero(pair[:, 0] - pair[:, 1] <= limit).flatten()
    if len(indices):
        answers[indices] = model(tokens[indices])[:, -1].argmax(-1)
    return answers, len(indices)


def retry_counts(model, job, scores, name):
    before = scores.argmax(-1).numpy() != job.truth
    after = np.empty_like(before)
    retries = 0
    for start in range(0, len(job.tokens), BATCH):
        group = slice(start, start + BATCH)
        answers, count = decide(model, job.tokens[group], scores[group], LIMITS[name])
        after[group] = answers.numpy() != job.truth[group]
        retries += count
    return dict(suite=job.suite, source=job.source, block=job.block, reader=name, cases=len(before),
                raw=int(before.sum()), retries=retries, repaired=int((before & ~after).sum()),
                broken=int((~before & after).sum()), errors=int(after.sum()))