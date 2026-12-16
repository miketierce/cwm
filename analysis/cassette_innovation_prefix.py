"""R287. Cost and prefix ablations of the one-cycle experiment."""

import numpy as np

from analysis.cassette_frame_sampling import PHASES, RATE
from analysis.cassette_innovation import correction, evaluate
from analysis.cassette_innovation_challenge import TRUTH
from analysis.cassette_innovation_cone import split
from analysis.cassette_innovation_null import complement


PLANS = (('joint', 2), ('split', 3), ('null_joint', 4), ('null_split', 5), ('uncalibrated', 5))


def project_samples(archive, number, records):
    ticks = 16 * number
    samples = records[..., :ticks].reshape(*records.shape[:-1], number, 16)
    kernel = np.exp(-1j * PHASES[archive['ticks'][:ticks]]).reshape(number, 16) / 8
    return np.einsum('...ij,ij->...i', samples, kernel)


def ablation(archive, placement, method, number, observed, empty):
    reference = archive['nominal_' + placement][:, :number]
    derivatives = archive['derivatives_' + placement][:, :number]
    reject = method.startswith('null') or method == 'uncalibrated'
    encoder = complement(derivatives.T) if reject else np.eye(number)
    bank = reference @ encoder.T
    adjusted, gain = [], []
    split_rule = method not in ('joint', 'null_joint')
    for record, blank in zip(observed, empty):
        mapping = encoder if method == 'uncalibrated' else encoder @ correction(reference[0], blank)
        adjusted.append(record @ mapping.T)
        gain.append(np.sqrt(3.) * np.linalg.norm(mapping, ord=2))
    normalized = np.stack(adjusted) / np.asarray(gain)[:, None, None]
    result = (split(normalized, bank, 1., 'all', TRUTH) if split_rule else evaluate(normalized, bank, 1., TRUTH))
    return dict(dimension=bank.shape[1], signals=bank.nbytes, matrix=encoder.size * 16,
                extra=bank[1:].nbytes if split_rule else 0, calibration=int(method != 'uncalibrated'),
                max_gain=max(gain), **{key: result[key] for key in ('correct', 'cases', 'certified', 'false',
                                                                  'missed', 'wrong', 'ties', 'lower', 'answers', 'passed')})


def sweep(conditions, archive):
    fractions = np.array([row['fraction'] for row in conditions])[:, None, None]
    for delay in (0, 1):
        still, moving, post = np.moveaxis(archive['trials'][:, delay], 1, 0)
        mixed = still + fractions * (moving - still)
        for channel, (placement, records) in enumerate((('before', mixed), ('after', post))):
            for number in range(2, 10):
                observed = project_samples(archive, number, records)
                empty = project_samples(archive, number, archive['empty'][:, channel])
                deadline = (archive['ticks'][16 * number - 1] + 1) * 1000. / RATE
                for method, minimum in PLANS:
                    if number < minimum:
                        continue
                    result = ablation(archive, placement, method, number, observed, empty)
                    peak = abs(records[..., :16 * number]).max()
                    if result['calibration']:
                        peak = max(peak, abs(archive['empty'][:, channel, :16 * number]).max())
                    span = 2. ** np.ceil(np.log2(peak))
                    bits = None
                    if result['certified'] == result['cases']:
                        bound = 2 * span * np.sqrt(16 * number / 24) / result['lower']
                        bits = int(np.floor(np.log2(bound)) + 1)
                    yield dict(placement=placement, delay_us=delay, cycles=number, deadline_ms=deadline,
                               samples=16 * number, method=method, peak=peak, span=span, bits=bits, **result)