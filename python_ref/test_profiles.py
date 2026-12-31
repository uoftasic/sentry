"""Regression tests for streaming history, input isolation and model export."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from sentry.decision import classify, evidence
from sentry.detector import MODELS, load_models, network, replay
from sentry.event import Event, Op
from sentry.ransmap import interlace_reads_and_writes, ransmap_row
from sentry.pipeline import (
    FULL_NAMES,
    TINY_COLUMNS,
    RAW,
    History,
    inputs,
    tiny_vector,
    transform,
    windows,
)
from training.ann.model import score_dataset
from training.pack import image
from training.recordings import load_one


class StreamingTests(unittest.TestCase):
    def test_cache_measurements_by_name(self):
        from export_ransmap import FEATURE_NAMES

        original = FEATURE_NAMES + ("time_concentration",)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "recording.npz"
            for names in (original, RAW):
                values = [[original.index(name) for name in names]]
                np.savez(path, names=names, x=values, seconds=[1], mib=[2])
                x, seconds, mib = load_one(path)
                self.assertEqual(x.tolist(), [[original.index(name) for name in RAW]])
                self.assertEqual((seconds[0], mib[0]), (1, 2))

    def test_capture_ties_and_partial_sectors(self):
        reads = [ransmap_row(1, 7, 0, 511)]
        writes = [ransmap_row(1, 7, i, 513, 0.5) for i in (2, 1)]
        events = interlace_reads_and_writes(writes, reads, 1)
        self.assertEqual([e.lba for e in events], [2, 1, 0])
        self.assertEqual(events[0].timestamp_ns, 1_000_000_007)
        row = next(windows(events + [events[-1]] * 125))[2]
        self.assertEqual(row[RAW.index("avg_request_bytes")], 511)

    def test_fixed_point_feedback(self):
        state = History()
        self.assertEqual(state.update([0]), [0, 0])
        self.assertEqual(state.update([128]), [2, 2])
        # Updated mean is 2. The residual is 126, so deviation is 504/256.
        self.assertEqual((state.mean, state.deviation), ([512], [504]))
        state.update([0])
        state.update([1])
        self.assertEqual((state.mean, state.deviation), ([500], [499]))
        state = History()
        state.update([0])
        self.assertEqual(state.update([32]), [1, 0])  # Mean exactly 0.5.

    def test_window_vectors_and_scores(self):
        events = [
            Event(Op.READ, 0, 0, 1),
            Event(Op.WRITE, 0, 0, 1, data_sample=bytes(256)),
            Event(Op.WRITE, 0, 0, 1, data_sample=bytes(range(256))),
        ]
        events += [Event(Op.OTHER, 3000, 32, 1)] * 125
        events += [Event(Op.WRITE, 5000, 32, 8, entropy=0.75)] * 128
        events += [Event(Op.READ, 6000, 0, 1)] * 127
        rows = list(windows(events, 1024))
        self.assertEqual(len(rows), 2)
        self.assertEqual(inputs(rows[0][2]), [2, 64, 128, 1, 2, 8, 2, 8, 8, 128])
        expected = [
            [2, 64, 128, 1, 2, 8, 2, 8, 128, 0, 128, 2, 64, 128, 1, 2, 8, 2, 8, 0, 0, 0, 0, 0, 0],
            [128, 96, 0, 0, 128, 4, 0, 0, 0, 2, 126, 4, 65, 126, 1, 4, 8, 2, 8, 2, 0, 2, 0, 2, 0],
        ]
        self.assertEqual(list(transform(r for _, _, r in rows)), expected)
        tiny = list(windows(events, 1024, full=False))
        state = History(deviation_count=3)
        self.assertEqual([tiny_vector(state, r) for _, _, r in tiny], [
            [2, 1, 2, 8, 2, 8, 0, 0, 0], [4, 1, 4, 8, 2, 8, 2, 0, 2],
        ])
        self.assertEqual([v[:4] for v in replay(tiny)],
                         [(7526, True, 1, False), (9830, True, 2, False)])
        _, tree = load_models(full=True)
        margins = tree.predict(np.array(expected), raw_score=True, num_threads=1)
        np.testing.assert_array_equal([v[0] for v in replay(rows, full=True)], margins)

    def test_read_rotation_and_window_reset(self):
        read = Event(Op.READ, 0, 31, 2)  # Crosses into region one, starts in zero.
        write = Event(Op.WRITE, 0, 0, 1, entropy=0)
        events = [read] * 128 + [write] * 256
        for full in (False, True):
            rows = [r for _, _, r in windows(events, 1024, full=full)]
            for key, expected in (
                ("read_then_write_count", [0, 32, 0]),
                ("read_write_transition_count", [0, 0, 0]),
                ("lba_regions_touched", [1, 1, 1]),
                ("max_consecutive_writes", [0, 128, 128]),
            ):
                self.assertEqual([row[RAW.index(key)] for row in rows], expected)

    def test_policy_boundaries(self):
        config, _ = load_models()
        for profile in ("tiny", "full"):
            settings = config[profile]
            cutoff, limit = settings["vote_cutoff"], settings["limit"]
            self.assertEqual(classify(1, 0, settings), (False, False))
            self.assertEqual(classify(1, cutoff, settings), (True, False))
            self.assertEqual(classify(0, cutoff + 1, settings), (True, False))
            self.assertEqual(classify(1, cutoff + 1, settings), (True, True))
            votes = [False, True, True, False] + [True] * limit + [False] * 2
            counts = list(evidence(votes, limit))
            self.assertEqual(counts[:4], [0, 1, 2, 1])
            self.assertEqual(counts[-5:], [limit - 1, limit, limit, limit, limit])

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
