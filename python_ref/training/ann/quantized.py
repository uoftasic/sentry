"""Train the programmable 15-input, 3-hidden-unit Sentry network."""

import numpy as np

from sentry.detector import MULTIPLIERS


def fit(x, targets):
    """Train in normalized units and fold normalization into the exported integers."""
    rng = np.random.default_rng(42)
    mean, std = x.mean(0), x.std(0).clip(1)
    normalized = (x - mean) / std
    weights = rng.normal(size=(15, 3)) * 0.25
    biases = np.zeros(3)
    output = np.array([-1.0, 1.0, -1.0])
    intercept = np.zeros(1)
    params = [weights, biases, output, intercept]
    first = [0] * 4
    second = [0] * 4
    multipliers = np.asarray(MULTIPLIERS)

    def quantize():
        # Use the available six signed bits separately for each hidden neuron.
        w = weights / std[:, None] / multipliers[:, None]
        scales = 31 / np.max(abs(w), axis=0)
        q = np.rint(w * scales)
        bias = np.rint(biases * scales - mean @ (q * multipliers[:, None]))
        v = output / scales
        scale = 127 / max(abs(v))
        return q.astype(int), bias.astype(int), np.rint(v * scale).astype(int), scales, scale

    for step in range(1800):
        ids = rng.integers(0, len(x), 384)
        batch = normalized[ids]
        # The last updates see rounded weights while gradients update the floats.
        if step > 1000:
            q, bias, v, scales, scale = quantize()
            hidden = np.maximum((x[ids] * multipliers @ q + bias) / scales, 0)
            out_weights = v * scales / scale
        else:
            hidden = np.maximum(batch @ weights + biases, 0)
            out_weights = output
        logits = (hidden @ out_weights + intercept[0]).clip(-50, 50)
        error = (1 / (1 + np.exp(-logits)) - targets[ids]) / len(ids)
        grad = (error[:, None] * out_weights) * (hidden > 0)
        grads = [batch.T @ grad, grad.sum(0), hidden.T @ error, np.array([error.sum()])]
        for i, g in enumerate(grads):
            first[i] = 0.9 * first[i] + 0.1 * g
            second[i] = 0.999 * second[i] + 0.001 * g**2
            rate = 0.009 if step < 1000 else 0.001
            params[i] -= rate * first[i] / (np.sqrt(second[i]) + 1e-8)

    q, bias, v, _, scale = quantize()
    return dict(
        q=q.tolist(),
        bias=bias.tolist(),
        v=v.tolist(),
        b=round(intercept[0] * scale),
        shift=list(MULTIPLIERS),
    ), float(scale)
