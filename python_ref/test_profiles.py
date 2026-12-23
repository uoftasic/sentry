"""Regression tests for streaming history, input isolation and model export."""

import unittest
from pathlib import Path

import numpy as np

from sentry.detector import MODELS, load_models, network, replay
from sentry.event import Event, Op
from sentry.pipeline import (
    FULL_NAMES,
    TINY_COLUMNS,
    RAW,
    History,
    inputs,
    transform,
    windows,
)
from training.ann.model import score_dataset
from training.pack import image
from training.recordings import load_one


class StreamingTests(unittest.TestCase):
    def test_history_clears(self):
        state = History()
        self.assertEqual(state.update([128]), [128, 0])
        for _ in range(1024):
            state.update([0])
        self.assertEqual((state.mean, state.deviation), ([0], [0]))
        self.assertEqual(state.update([0]), [0, 0])

    def test_causal(self):
        a = [0] * len(RAW)
        b = a.copy()
        b[0] = 128
        self.assertEqual(list(transform([a, b])), list(transform([a, b, a]))[:2])
        self.assertEqual(list(transform([a]))[0], [0] * len(FULL_NAMES))

    def test_clock_origin_and_address_translation(self):
        def events(offset, spacing, size):
            for i in range(2 * 128):
                op = Op.READ if i % 3 else Op.WRITE
                yield Event(op, offset + i * spacing, offset + i, size, entropy=0.75)

        x = [r for _, _, r in windows(events(0, 1, 8))]
        z = [r for _, _, r in windows(events(125_000_000, 1, 8))]
        self.assertEqual(len(z), 2)
        self.assertEqual(list(transform(x)), list(transform(z)))
        self.assertEqual(inputs(x[0])[:7], [43, 96, 0, 85, 1, 4, 42])

    def test_history_uses_size_variation(self):
        rows = [[0] * len(RAW) for _ in range(64)]
        for i, row in enumerate(rows):
            row[RAW.index("avg_request_bytes")] = 512 if i % 2 else 8192
        self.assertGreater(list(transform(rows))[-1][-1], 0)

    def test_time_concentration(self):
        # One gap lies between groups. Count it exactly once, with the later event.
        events = [Event(Op.READ, 0 if i < 16 else 100, 0, 1) for i in range(128)]
        row = next(windows(events))[2]
        self.assertEqual(row[RAW.index("time_concentration")], 128)
        equally_spaced = [Event(Op.READ, i, 0, 1) for i in range(128)]
        row = next(windows(equally_spaced))[2]
        self.assertEqual(row[RAW.index("time_concentration")], 16)
        self.assertEqual(next(windows([events[0]] * 128))[2][-1], 0)

    def test_missing_entropy(self):
        with self.assertRaises(ValueError):
            list(windows([Event(Op.WRITE, 0, 0, 8)]))

    def test_tiny_metadata_only(self):
        def events(size, entropy):
            return [Event(Op.READ if i % 3 else Op.WRITE, i * 1000, i, size,
                          entropy=entropy) for i in range(384)]

        metadata = list(windows(events(0, None), full=False))
        reference = list(windows(events(8, 0.97)))
        self.assertEqual(len(metadata), 3)
        self.assertEqual([r[:4] for r in replay(metadata)],
                         [r[:4] for r in replay(reference)])
        for _, _, row in reference:
            for key in ("average_write_entropy", "write_entropy_variance",
                        "avg_request_bytes", "time_concentration"):
                row[RAW.index(key)] = None
        self.assertEqual([r[:4] for r in replay(metadata)],
                         [r[:4] for r in replay(reference)])

    def test_packed_parameters_and_predictions(self):
        config, trees = load_models(full=True)
        self.assertEqual(len(image(config).splitlines()), 46)
        self.assertEqual(image(config), (MODELS / "tiny.hex").read_text())
        path = Path("build/windows/2_0_Office.npz")
        if path.exists():
            x, seconds, mib = load_one(path)
        else:
            x = [[0] * len(RAW)] * 4
            seconds = mib = range(4)
        z = np.array(list(transform(x)))
        scores = score_dataset(network(config["network"]), z[:, TINY_COLUMNS])
        margins = trees.predict(z, raw_score=True, num_threads=1)
        for full, expected in [(False, scores), (True, margins)]:
            rows = list(replay(zip(seconds, mib, x), full=full))
            np.testing.assert_allclose([row[0] for row in rows], expected, atol=1e-10)
            np.testing.assert_array_equal([row[1] for row in rows], expected > 0)


if __name__ == "__main__":
    unittest.main()
