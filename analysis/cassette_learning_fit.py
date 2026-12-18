"""R422-R424. Differentiate the real hub response, not an unconstrained matrix."""

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logsumexp, softmax

from simulations import cassette_learning as model


TEMPERATURE = .025
BOUNDS = {'p': (.28, .72), 'm': (-.2, .2), 'g': (.1, .6), 'l': (.002, .09), 'b': (-.1, .1)}
VARIANTS = dict(A='p', B='pm', C='pg', D='pgl', E='pb')


def unpack(vector, size, variant):
    parts = {name: vector[index * size:(index + 1) * size]
             for index, name in enumerate(VARIANTS[variant])}
    settings = dict(stiffness=parts.get('g', .30), loss=parts.get('l', .012),
                    detune=np.r_[parts.get('m', np.zeros(size)), 0.])
    return parts['p'], settings, vector[-1] if variant == 'E' else 0.


def differential(vector, devices, variant):
    """Output [device,input] and Jacobian [device,input,program]."""
    size = devices.shape[1] - 1
    positions, settings, bias = unpack(vector, size, variant)
    stiffness, damping, transmit, receive = model.parameters(positions, devices, **settings)
    inverse = np.linalg.inv((stiffness - np.eye(size + 1) + 1j * damping) * model.QUALITY)
    left = receive[:, None] * inverse[:, -1]
    right = inverse[:, :, :-1] * (transmit * np.exp(1j * model.PHASE))[:, None, :]
    angles = 2 * np.pi * (positions + .0025 * devices[:, :-1, 9])
    overlap = np.sin(angles)
    left_diff = overlap * left[:, :-1] - left[:, -1:]
    right_diff = overlap[..., None] * right[:, :-1] - right[:, -1:]
    area = np.maximum(.1, 1 + .025 * devices[:, :-1, 5])
    spring_factor = area * np.maximum(.1, 1 + .025 * devices[:, :-1, 6]) * np.maximum(.1, 1 + .015 * devices[:, -1:, 7])
    loss_factor = np.maximum(.1, 1 + .1 * devices[:, :-1, 8])
    link = settings['stiffness'] * spring_factor + 1j * settings['loss'] * loss_factor
    motion = left[:, :-1, None] * right_diff + left_diff[..., None] * right[:, :-1]
    derivatives = [-motion * (link * (2 * np.pi * np.cos(angles)))[..., None]]
    if variant == 'B':
        bare_square = np.diagonal(stiffness, axis1=1, axis2=2)[:, :-1] - link.real * overlap ** 2 / model.QUALITY
        derivatives.append(-2 * (np.sqrt(bare_square) * left[:, :-1])[..., None] * right[:, :-1])
    if variant in ('C', 'D'):
        projection = -left_diff[..., None] * right_diff
        derivatives.append(projection * spring_factor[..., None])
        if variant == 'D':
            derivatives.append(projection * (1j * loss_factor[..., None]))
    jacobian = np.concatenate(derivatives, axis=1).real.swapaxes(1, 2)
    return receive[:, None] * right[:, -1].real, jacobian, bias


def solve(name, objective, start, bounds, trace, history):
    calls = []

    def evaluate(vector):
        value, gradient = objective(vector)
        calls.append(vector.copy())
        trace.append(dict(name=name, step=len(calls) - 1, loss=value, gradient_norm=np.linalg.norm(gradient)))
        return value, gradient

    result = minimize(evaluate, start, jac=True, method='L-BFGS-B', bounds=bounds,
                      options=dict(ftol=1e-11, maxiter=200, maxls=40))
    if not np.isfinite(result.fun):
        raise ValueError(result.message)
    history[name + '_steps'] = np.asarray(calls)
    history[name + '_design'] = result.x
    return result.x, dict(calls=len(calls), loss=result.fun, converged=int(result.success))


def binary(name, variant, devices, features, labels, trace, history, worst=False, target=None):
    size = features.shape[1]
    bounds = [BOUNDS[key] for key in VARIANTS[variant] for _ in range(1 if key == 'b' else size)]
    start = np.array([.5 * (low + high) for low, high in bounds])
    start[:size] = .5

    def objective(vector):
        rows, jacobian, bias = differential(vector, devices, variant)
        if target is not None:
            residual = (rows[0] - target) / np.linalg.norm(target)
            return residual @ residual, 2 * residual @ jacobian[0] / np.linalg.norm(target)
        logits = (rows @ features.T + bias) / TEMPERATURE
        loss = np.logaddexp(0., -logits * labels).mean(axis=1)
        weights = softmax(40 * loss) if worst else np.full(len(devices), 1. / len(devices))
        value = logsumexp(40 * loss) / 40 if worst else loss.mean()
        derivative = -labels * expit(-labels * logits) * weights[:, None] / (len(labels) * TEMPERATURE)
        gradient = np.einsum('bi,bij->j', derivative @ features, jacobian)
        if variant == 'E':
            gradient = np.r_[gradient, derivative.sum()]
        return value, gradient

    return solve(name, objective, start, bounds, trace, history)


def multiple(name, devices, features, labels, trace, history, target=None):
    outputs, count, regions, _ = devices.shape
    size = regions - 1

    def objective(vector):
        models = [differential(positions, draws, 'A')
                  for positions, draws in zip(vector.reshape(outputs, size), devices)]
        rows = np.stack([item[0] for item in models], axis=1)
        jacobian = np.stack([item[1] for item in models], axis=1)
        if target is not None:
            diff = rows - target
            value = np.sum(diff ** 2)
            delta = 2 * diff
        else:
            logits = rows @ features.T / TEMPERATURE
            correct = logits[:, labels, np.arange(len(labels))]
            value = np.mean(logsumexp(logits, axis=1) - correct)
            gradient = softmax(logits, axis=1)
            gradient[:, labels, np.arange(len(labels))] -= 1
            delta = (gradient @ features) / (count * len(labels) * TEMPERATURE)
        return value, np.einsum('bci,bcij->cj', delta, jacobian).ravel()

    return solve(name, objective, np.full(outputs * size, .5), [BOUNDS['p']] * (outputs * size), trace, history)