"""Load the feature columns and run labels shared by all classifiers."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from export_ransmap import FEATURE_NAMES


NUMERIC_COLUMNS = (*FEATURE_NAMES, "run_label")


def _read_columns(path: Path, names: tuple[str, ...], *, dtype, ndmin: int) -> np.ndarray:
    with path.open(newline="", encoding="utf-8-sig") as file:
        header = next(csv.reader(file), [])
        missing = [name for name in names if header.count(name) != 1]
        if missing:
            raise ValueError(f"{path}: expected one column for each of {', '.join(missing)}")
        # Use column names to keep features aligned if the CSV columns move.
        columns = [header.index(name) for name in names]
        return np.loadtxt(
            file, delimiter=",", usecols=columns, dtype=dtype, ndmin=ndmin,
            comments=None, quotechar='"', encoding="utf-8",
        )


def _split_features(path: Path, rows: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if not rows.size or not np.isfinite(rows).all():
        raise ValueError(f"{path}: expected at least one row with finite numeric values")
    labels = rows[:, -1]
    if not np.isin(labels, (0, 1)).all():
        raise ValueError(f"{path}: run_label must be 0 or 1")
    return rows[:, :-1], labels.astype(int)


def read_dataset(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Read the features in Sentry's order, followed by the run label."""
    rows = _read_columns(path, NUMERIC_COLUMNS, dtype=float, ndmin=2)
    return _split_features(path, rows)


def read_program_dataset(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Read window features and their program metadata in the same pass."""
    # Variable-length strings preserve full workload names and run paths.
    dtype = np.dtype([
        ("numeric", float, (len(NUMERIC_COLUMNS),)),
        ("workload", object),
        ("run_id", object),
    ])
    rows = _read_columns(path, (*NUMERIC_COLUMNS, "workload", "run_id"), dtype=dtype, ndmin=1)
    features, labels = _split_features(path, rows["numeric"])
    return features, labels, rows["workload"], rows["run_id"]
