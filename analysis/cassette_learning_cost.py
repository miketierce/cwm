"""R438. Illustrative complete service prices. No instrument or vendor measurements."""

import csv
from dataclasses import asdict, dataclass

import numpy as np
from scipy.constants import Boltzmann

from analysis.cassette_learning_run import RESULTS, ROOT, run, verify
from simulations.cassette_learning import HZ, QUALITY


CONTROL = RESULTS / 'learning_control_20261217'
CALLS = 1e9
SETUP_J = .01
ENCODE = 3
ACTIVE = 195
SLOT = 480
LATE = 102
RECEIVER_RMS = .002


@dataclass(frozen=True)
class Regime:
    name: str
    hz: float
    capacitance: float
    ohm: float
    peak_v: float
    efficiency: float
    driver_uw: float
    receiver_uw: float
    standby_uw: float
    clock_uw: float
    dac_pj: float
    decision_pj: float
    switch_pj: float
    pilot_count: int
    refresh: int


PRICES = [Regime('macro', HZ, 4.1e-9, 220., .5, .001, 300, 150, 10, 30, 200., 10., 30., 32, 10000),
          Regime('optimistic', 10e6, 1e-12, 50., .1, .1, 3., 2., .05, .2, 2., 1., .5, 8, 1000000),
          Regime('limit', 100e6, 0., 0., 0., 1., 0., 0., 0., 0., 0., .01, .01, 0, 1000000000)]
DIRECT = [('shift_add', 5., 20., 14, 'integer'), ('sram_mac', 18., 30., 14, 'integer'),
          ('mcu', 3000., 1000., 16, 'integer'), ('lut', 40., 30., 16, 'integer'),
          ('digital_cim', 12., 25., 14, 'integer'), ('analog_cim', 25., 50., 14, 'ideal arithmetic'),
          ('analog_sum', 30., 100., 1, 'ideal arithmetic'), ('switched_cap', 15., 100., 1, 'ideal arithmetic'),
          ('RC_hold', 25., 100., 1, 'ideal compensated hold'), ('RLC_filter', 100., 0., 1, 'matched'),
          ('digital_filter', 300., 500., 1, 'matched')]


def source_pj(regime, square_sum):
    angular = 2 * np.pi * regime.hz
    admittance = angular * regime.capacitance
    power = .5 * regime.peak_v ** 2 * regime.ohm * admittance ** 2 / (1 + (admittance * regime.ohm) ** 2)
    return power * 93 / regime.hz * square_sum * 1e12


def duty(uw, cycles, hz):
    return uw * 1e6 * cycles / hz


def price(regime, square_sum, accuracy, direct_accuracy, native=False):
    thermal = .5 * Boltzmann * 300 / RECEIVER_RMS ** 2 * 1e12
    branch = 0. if native else source_pj(regime, square_sum)
    drive = 0. if native else duty(regime.driver_uw, 3 * 93, regime.hz)
    encoding = 0. if native else ENCODE * regime.dac_pj
    transduction = 0. if native else thermal / regime.efficiency
    receiver = duty(regime.receiver_uw, ACTIVE, regime.hz)
    clock = duty(regime.clock_uw, SLOT, regime.hz)
    standby = duty(regime.standby_uw, SLOT - ACTIVE, regime.hz)
    switching = regime.switch_pj * (1 if native else 7)
    activation = 3 * regime.decision_pj
    control = 2 * regime.switch_pj
    overhead = regime.pilot_count / regime.refresh
    fixed = branch + drive + encoding + clock + switching
    marginal = transduction + receiver + standby + activation + control
    calibration = (fixed + marginal) * overhead
    investment = SETUP_J * 1e12 / CALLS
    total = fixed + marginal + calibration + investment
    base = 5. + (3 * regime.dac_pj if native else 0.)
    ceiling = base * accuracy / direct_accuracy
    extra = ceiling - marginal * (1 + overhead)
    need = (fixed * (1 + overhead) + investment) / extra if extra > 0 else np.inf
    remainder = ceiling - (fixed + marginal - transduction) * (1 + overhead)
    lifetime = ceiling - total + investment
    return dict(regime=regime.name, native=int(native), source=branch, driver=drive, conversion=encoding,
                thermal=thermal, transduction=transduction, receiver=receiver, clock=clock, standby=standby,
                switching=switching, activation=activation, latch=control, calibration=calibration,
                investment=investment, total=total, accuracy=accuracy, per_correct=total / accuracy,
                direct_correct=base / direct_accuracy, slot_us=SLOT * 1e6 / regime.hz,
                decision_us=ACTIVE * 1e6 / regime.hz, available_s=1 / (SLOT / regime.hz * (1 + overhead)),
                quality=QUALITY, required_fm_ppm=60, phase_ns=50 * HZ / regime.hz,
                min_receiver_hz=2 * regime.hz, full_scale_bits=np.ceil(np.log2(2 / (np.sqrt(12) * RECEIVER_RMS))),
                fixed=fixed, marginal=marginal, ceiling=ceiling, remaining_per_receiver=extra,
                outputs=int(np.floor(need)) + 1 if np.isfinite(need) else 'none',
                equivalent_2pj_macs=int(np.floor(total * direct_accuracy / accuracy / 2)) + 1,
                efficiency_needed=thermal * (1 + overhead) / remainder if remainder > 0 and not native else 'none',
                minimum_calls=SETUP_J * 1e12 / lifetime if lifetime > 0 else 'none',
                max_pilot_fraction=ceiling / (fixed + marginal) - 1, retries=0)


def study():
    verify(CONTROL)
    with (CONTROL / 'scores.csv').open() as stream:
        scored = [row for row in csv.DictReader(stream) if row['bits'] == '8']
    with np.load(CONTROL / 'records.npz') as records:
        square_sum = np.mean(np.sum((np.rint(records['inputs'] * 127) / 127) ** 2, axis=1))
    accuracy = {name: np.mean([float(row['continuous']) for row in scored if row['path'] == name])
                for name in ('matched', 'direct')}
    prices, competitors, sensitivity = [], [], []
    for regime in PRICES:
        for native in (False, True):
            quote = price(regime, square_sum, accuracy['matched'], accuracy['direct'], native)
            prices.append(quote)
            print(regime.name, 'native', native, 'pJ/correct %.5g direct %.5g' % (quote['per_correct'], quote['direct_correct']),
                  'output threshold', quote['outputs'], 'remaining pJ/read', quote['remaining_per_receiver'])
            for name, price_pj, time_ns, state, method in DIRECT:
                converted = ENCODE * regime.dac_pj if native and name not in ('analog_sum', 'RC_hold', 'RLC_filter') else 0.
                service = (ACTIVE if method == 'matched' else LATE) / regime.hz + time_ns * 1e-9
                correct = accuracy['matched' if method == 'matched' else 'direct']
                competitors.append(dict(regime=regime.name, native=int(native), name=name, method=method,
                                        state_bits=state, electronics_pj=price_pj, acquisition_pj=converted,
                                        per_correct=(price_pj + converted) / correct, accuracy=correct,
                                        decision_us=service * 1e6, on_time=int(service <= SLOT / regime.hz)))
            for parallel in (1, 2, 4, 8, 16, 64, 256, 1024):
                for calls in (1e6, 1e9, 1e12):
                    estimate = ((quote['fixed'] / parallel + quote['marginal'])
                                * (1 + regime.pilot_count / regime.refresh) + SETUP_J * 1e12 / (parallel * calls))
                    sensitivity.append(dict(regime=regime.name, native=int(native), independent=parallel, calls=int(calls),
                                            hybrid=estimate / accuracy['matched'], direct=quote['direct_correct'],
                                            crossover=int(estimate / accuracy['matched'] < quote['direct_correct'])))
    return dict(regimes=[asdict(item) for item in PRICES], prices=prices, alternatives=competitors,
                sensitivity=sensitivity), dict(square_sum=square_sum), dict(
        assumed_only=True, units='pJ except named units', setup_j=SETUP_J, uses=CALLS, operation='R435 8 bit input',
        normalized_noise=RECEIVER_RMS, temperature_K=300, scenario_accuracy='inherited from R436, not established at new prices')


if __name__ == '__main__':
    run(__doc__, study, ['analysis/cassette_learning_cost.py', *(str((CONTROL / key).relative_to(ROOT))
        for key in ('inventory.json', 'records.npz', 'scores.csv'))], ['CONTROL', 'COST'], [])