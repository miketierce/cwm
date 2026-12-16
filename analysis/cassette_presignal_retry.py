"""R297. Intervene at the gate with a second cycle on the actual moving plate."""

import numpy as np

from analysis.cassette_presignal import BOUND, PREFIX, PRIOR, prefix
from analysis.cassette_presignal_aperture import FIELDS, banks
from analysis.cassette_presignal_challenge import converted
from analysis.cassette_presignal_forecast import score
from analysis.cassette_presignal_veto import calibration, residual


def gates(installed, current, references):
    yield 'never', False, True
    yield 'always', True, True
    for name, axes, threshold in references:
        mismatch = residual(prefix(installed), axes, prefix(current))
        yield name, bool(mismatch >= threshold), bool(abs(mismatch - threshold) > BOUND)


def trial(data, active_blank, active_query, raw, bits, references):
    if data.query.shape[1] != 1:
        raise ValueError('expected one change condition')
    dual = data._replace(calibration=data.calibration + active_blank, query=data.query + active_query)
    branches = []
    predictors = {'static': np.zeros((9, len(PREFIX)))}
    combined = raw[0].sum(axis=0, keepdims=True), raw[1].sum(axis=1, keepdims=True)
    passive, early_clips, single_clips = converted(data, bits, PREFIX)
    driven, _, dual_clips = converted(dual, bits, PREFIX)
    for readings, models in ((passive, raw), (driven, combined)):
        branches.append(list(score(readings, banks(models, 1)[0], predictors, methods=('static',))))
    for fixture, installed in enumerate(passive.before):
        current = passive.current[fixture, 0]
        for method, added, stable in gates(installed, current, references):
            conditional = method not in ('never', 'always')
            clipped = (dual_clips if added else single_clips)[fixture]
            clipped += early_clips[fixture] if conditional else 0
            row = branches[int(added)][fixture]
            result = {key: row[key] for key in FIELDS}
            if not stable:
                result.update(certified=0, passed='0 0 0 0 0')
            yield dict(method=method, bits=bits, stable=int(stable), extra=int(added), cycles=1 + int(added),
                       samples=192 if conditional else 144, clipped=int(clipped),
                       peak=abs((dual if added else data).query[fixture]).max(), **result)


def sweep(previous, samples, raw):
    references = list(calibration())
    strong = previous._replace(current=previous.current[:, -1:], query=previous.query[:, -1:])
    with np.load(PRIOR / 'modal_drift.npz', allow_pickle=False) as archive:
        past = (strong, archive['calibration'][:, 1], archive['trials'][:, -1:, 1])
    for delay in (0, 1):
        present = (samples.select(delay, delay), samples.calibration[:, 1], samples.observed[:, delay:delay + 1, 1])
        for cohort, arguments in (('R288', past), ('R292', present)):
            if cohort == 'R288' and delay:
                continue
            for bits in (0, 12):
                for row in trial(*arguments, raw, bits, references):
                    yield dict(cohort=cohort, delay_us=delay, **row)