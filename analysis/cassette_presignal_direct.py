"""R298. Single-pickup controls without extra records or a second excitation."""

import numpy as np

from analysis.cassette_frame_sampling import RATE, WINDOWS
from analysis.cassette_innovation import SENSORS
from analysis.cassette_innovation_drift import quantized
from analysis.cassette_innovation_prefix import ablation
from analysis.cassette_innovation_window import before_after
from analysis.cassette_presignal_aperture import STRIDES
from analysis.cassette_presignal_forecast import cycles
from simulations.cassette_frame_null import basis


PLANS = (('joint', 4), ('joint', 9), ('split', 9), ('null_joint', 9), ('null_split', 9),
         ('time_joint', 9), ('time_split', 9))


def time_secant():
    nominal = dict(mass=.001, lead=0., ppm=0., quality=300., gain=1.)
    values = before_after(basis(sources=SENSORS), nominal)[:, (0, 2), 0][:, :, WINDOWS.ravel()]
    return values[1] - values[0]


def direct(samples, raw, secant, bits_list=(0, 12), strides=STRIDES, plans=PLANS):
    for stride in strides:
        nominal, axes, shift = (cycles(values[..., ::stride], stride=stride) for values in (*raw, secant))
        for placement, name in enumerate(('before', 'after')):
            for method, count in plans:
                timed = method.startswith('time')
                derivatives = axes[:, placement]
                if timed:
                    derivatives = np.vstack((derivatives, shift[placement]))
                templates = dict(nominal_control=nominal[placement], derivatives_control=derivatives)
                indices = slice(0, 16 * count, stride)
                deadline = (WINDOWS.ravel()[16 * count - stride] + 1) * 1000. / RATE
                for bits in bits_list:
                    empty, clips = quantized(samples.calibration[:, placement, indices], bits)
                    calibration = cycles(empty, slice(0, count), stride)
                    for delay in (0, 1):
                        readings, clipped = quantized(samples.observed[:, delay, placement, :, indices], bits)
                        observed = cycles(readings, slice(0, count), stride) / np.sqrt(stride)
                        result = ablation(templates, 'control', method.replace('time_', 'null_'), count,
                                          observed, calibration)
                        result['max_gain'] *= np.sqrt(stride)
                        yield dict(placement=name, method=method, cycles=count, stride=stride, samples=16 * count // stride,
                                   deadline_ms=deadline, delay_us=delay, bits=bits, clipped=clips + clipped, **result)