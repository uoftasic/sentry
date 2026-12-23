"""Small regression checks for the two shipped parameter sets."""

import unittest

import numpy as np

from sentry.detector import MODELS, evidence, load_models, replay
from sentry.event import Event, Op
from sentry.pipeline import HISTORY, windows
from training.evaluate import evaluate
from training.pack import image


class ProfileTests(unittest.TestCase):
    def setUp(self):
        reads = [Event(Op.READ, i * 1000, 8 * i, 8) for i in range(128)]
        writes = [Event(Op.WRITE, (128 + i) * 1000, 8 * i, 8, i % 2) for i in range(128)]
        self.events = reads + writes + writes[:1]
        self.rows = list(windows(self.events))

    def test_windows(self):
        self.assertEqual(len(self.rows), 2)
        first, second = [r[2] for r in self.rows]
        self.assertEqual(first[:15], first[HISTORY])
        self.assertEqual(second[0], 128)
        self.assertEqual(second[HISTORY][0], 16)
        self.assertEqual(second[2], 127)
        self.assertEqual(second[30:], [0.5, 0.25, 1, 0, 0.0625, 0.03125])
        self.assertEqual(second[:30], list(windows(self.events, full=False))[1][2])

    def test_counter(self):
        self.assertEqual(list(evidence([0, 1, 0, 1, 1, 0], 2)), [0, 1, 0, 1, 2, 2])

    def test_export(self):
        config, _ = load_models()
        self.assertEqual(image(config), (MODELS / "tiny.hex").read_text())
        config["network"]["q"][0][0] = 32
        with self.assertRaises(ValueError):
            image(config)

    def test_replay_and_batch(self):
        seconds, mib, x = map(np.array, zip(*self.rows))
        data = {"0_0_Office": (x, seconds, mib)}
        for report in evaluate(data, *load_models(full=True)):
            rows = list(replay(self.rows, full=report["profile"] == "full"))
            self.assertEqual(sum(row[1] for row in rows), report["positive_windows"])
            self.assertEqual(any(row[3] for row in rows), report["first_block_window"] is not None)
