"""R105. Compare a causal beating electrical filter with the frozen plate and pole paths."""

import argparse
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp

from analysis.cassette_return_programs_stress import program_sources, streams, summary as program_summary
from analysis.cassette_return_stress import BASE, ROOT, SEEDS, evaluate, parameters, save, setup, summary
from analysis.cassette_stagger import METHOD
from simulations.cassette_modal_control import APERTURE, BEAT, PERIOD, WIDTH, controls


PROTOCOL = ROOT / 'docs/CASSETTE_MODAL_CONTROL_PROTOCOL.md'


def confirm(model, seconds, frequency):
    """Integrate the driven ODE and its output independently of the closed form."""
    def propagate(start, stop, state, power):
        def derivative(time, values):
            return np.r_[model.poles * values[:-1] + power * model.residues, values[:-1].sum()]

        solved = solve_ivp(derivative, (start, stop), state, method='DOP853', dense_output=True,
                           rtol=1e-11, atol=1e-12)
        if not solved.success:
            raise ValueError(solved.message)
        return solved.sol

    driven = propagate(-WIDTH, 0., np.zeros(len(model.poles) + 1, complex), 1.)
    ages = np.unique(np.r_[seconds.ravel() * frequency, PERIOD + seconds.ravel() * frequency, 176.])
    coast = propagate(0., ages.max(), driven(0.), 0.)
    integral = np.r_[driven(0.)[-1] - driven(-APERTURE)[-1], coast(ages)[-1] - coast(ages - APERTURE)[-1]]
    direct = integral / APERTURE
    predicted = model.response(np.r_[0., ages])
    np.testing.assert_allclose(predicted, direct, rtol=0, atol=1e-7)
    return float(abs(direct - predicted).max())


def banks(bank, samples, methods, rate, groups):
    sample = next(item for item in samples if item.edge == 'filter' and item.tail == 1.)
    lifetime = -bank.timing['frame'] / np.log(abs(sample.lane.decay))
    level = sample.lane.cutoff
    seconds = parameters(bank, rate, level)[0]
    command = methods['plate'][METHOD].phasor[:, 2] * ((-1j) ** np.arange(4))[:, None]
    command = command / command[0, 1]
    models = {f'pole_{item.tail}': packet for item, packet in zip(samples, groups['later']) if item.edge == 'filter'}
    circuits = controls(lifetime, level)
    details = []
    for name, circuit in circuits.items():
        models[name] = circuit.packet(command, seconds, bank.frequency)
        peak, upper = circuit.peak()
        discrepancy = confirm(circuit, seconds, bank.frequency)
        details.append(dict(path=name, modes=len(circuit.poles), tau_cycles=-1 / circuit.poles[0].real,
                            level_mv=level, release_mv=circuit.response(0.).real, peak_mv=peak, peak_bound_mv=upper,
                            sum_abs_residues=abs(circuit.residues).sum(), integration_error_mv=discrepancy,
                            **{f'age_{age}_mv': circuit.response(age).real for age in (124, 168, 176, 184, 228)}))
    return models, circuits, details


def modal_sources():
    return program_sources() + [Path(__file__), PROTOCOL, ROOT / 'simulations/cassette_modal_control.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=BASE)
    base = parser.parse_args().base
    bank, samples, methods, hashes, rate, groups = setup()
    models, circuits, details = banks(bank, samples, methods, rate, groups)
    level = samples[0].lane.cutoff
    params = parameters(bank, rate, level)
    cases = [row for index, (name, model) in enumerate(models.items())
             for row in evaluate(model, params, level, dict(archive='electronic', path=name, index=index,
                                                           edge='filter', capture=0, tail=1.5 if name in ('stretched', 'pole_1.5') else 1.))]
    bounds = list(summary(cases))
    programs = list(streams(bank, rate, level, {name: [model] for name, model in models.items()}))
    trials = program_summary(programs)
    modes = [dict(path=name, mode=index, real=pole.real, imag=pole.imag,
                  residue_re=residue.real, residue_im=residue.imag)
             for name, circuit in circuits.items() for index, (pole, residue) in enumerate(zip(circuit.poles, circuit.residues))]
    curves = [dict(path=name, age=age, response_mv=circuit.response(age).real)
              for name, circuit in circuits.items() for age in range(0, 285)]
    files = {'circuits.csv': details, 'modes.csv': modes, 'curves.csv': curves, 'bounds.csv': cases,
             'summary.csv': bounds, 'programs.csv': programs, 'trials.csv': trials}
    save(base / 'electrical', files, hashes, modal_sources(), beat=BEAT, spacing_hz=bank.frequency / BEAT,
         width=WIDTH, aperture=APERTURE, seeds=SEEDS)
    for name in models:
        primary = [row for row in bounds if row['path'] == name and row['stress'] in ('frozen', 'joint') and not row['linked']]
        print(name, [(row['stress'], row['window'], round(row['minimum_mv'], 4)) for row in primary])
        print('stage / final', [(row['mode'], row['rms_us'], row['errors'], row['finals']) for row in trials
                                if row['archive'] == name and row['arm'] == 'scheduled' and row['regime'] == 'rms'
                                and row['mode'] in ('frozen', 'slow_shape')])


if __name__ == '__main__':
    main()