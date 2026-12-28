"""Regression tests for pooling raw scores across program recordings."""

import csv
import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from training.dataset import FEATURE_NAMES
from training.evaluation import evaluate_scores, load_evaluation_dataset


class ProgramEvaluationTests(unittest.TestCase):
    def write_csv(self, path: Path, rows: list[tuple], *, program_metadata: bool = True) -> None:
        columns = ["run_label", *reversed(FEATURE_NAMES)]
        if program_metadata:
            columns.extend(("workload", "run_id"))
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(columns)
            for score, label, *metadata in rows:
                writer.writerow((label, *([0] * (len(FEATURE_NAMES) - 1)), score, *metadata))

    def test_mean_raw_scores_group_by_parent_folder(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.csv"
            self.write_csv(path, [
                (-1, 0, "Office, test", "setup-a/Office, test/run-1"),
                (-2, 0, "Office, test", "setup-b/Office, test/run-1"),
                (0, 1, "WannaCry", "setup-a/WannaCry/run-1"),
                (-1, 0, "Office, test", "setup-a/Office, test/run-1"),
                (6, 0, "Office, test", "setup-a/Office, test/run-2"),
            ])
            data = load_evaluation_dataset(path, "program")

        output = io.StringIO()
        with redirect_stdout(output):
            accuracy = evaluate_scores(data, data.features[:, 0], threshold=0)
        self.assertAlmostEqual(accuracy, 1 / 3)
        self.assertIn("33.33% (3 program folders)", output.getvalue())
        self.assertIn("setup-a/Office, test", output.getvalue())
        self.assertIn("setup-b/Office, test", output.getvalue())
        self.assertIn("1.3333333", output.getvalue())
        self.assertAlmostEqual(
            evaluate_scores(data, data.features[:, 0], 0, inclusive=True, report=False),
            2 / 3,
        )

    def test_reject_mixed_labels_in_a_folder(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.csv"
            self.write_csv(path, [
                (-1, 0, "Office", "setup/Office/run-1"),
                (1, 1, "Office", "setup/Office/run-2"),
            ])
            with self.assertRaisesRegex(ValueError, "inconsistent workload or run_label"):
                load_evaluation_dataset(path, "program")

    def test_recording_level_groups_by_full_run_id(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.csv"
            self.write_csv(path, [
                (-2, 0, "Office", "setup-a/Office/run-1"),
                (3, 0, "Office", "setup-b/Office/run-1"),
                (4, 0, "Office", "setup-a/Office/run-2"),
                (-1, 0, "Office", "setup-a/Office/run-1"),
                (-1, 1, "WannaCry", "setup-a/WannaCry/run-1"),
                (3, 1, "WannaCry", "setup-a/WannaCry/run-1"),
            ])
            data = load_evaluation_dataset(path, "recording")

        output = io.StringIO()
        with redirect_stdout(output):
            accuracy = evaluate_scores(data, data.features[:, 0], threshold=0)
        self.assertEqual(accuracy, 0.5)
        self.assertIn("50.00% (4 recordings)", output.getvalue())
        self.assertIn("setup-a/Office/run-1", output.getvalue())
        self.assertIn("setup-b/Office/run-1", output.getvalue())
        self.assertIn("setup-a/Office/run-2", output.getvalue())
        self.assertIn("-1.5", output.getvalue())

    def test_window_mode_accepts_csv_without_program_metadata(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.csv"
            self.write_csv(path, [(0, 0), (1, 1)], program_metadata=False)
            data = load_evaluation_dataset(path, "window")
            with self.assertRaisesRegex(ValueError, "workload, run_id"):
                load_evaluation_dataset(path, "program")

        np.testing.assert_array_equal(data.labels, [0, 1])
        self.assertEqual(evaluate_scores(data, data.features[:, 0], 0, report=False), 1.0)


if __name__ == "__main__":
    unittest.main()
