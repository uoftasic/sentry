"""Evaluate raw scores by window, recording, or program folder."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .dataset import read_dataset, read_program_dataset
from .metrics import print_evaluation


@dataclass(frozen=True)
class EvaluationGroups:
    name: str
    keys: tuple[str, ...]
    workloads: tuple[str, ...]
    labels: np.ndarray
    window_groups: np.ndarray
    window_counts: np.ndarray


@dataclass(frozen=True)
class EvaluationDataset:
    features: np.ndarray
    labels: np.ndarray
    groups: EvaluationGroups | None = None


def add_evaluation_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--level", choices=("program", "recording", "window"), default="program",
        help="Score each program folder, recording, or window (default: program)",
    )


def load_evaluation_dataset(path: Path, level: str) -> EvaluationDataset:
    if level == "window":
        features, labels = read_dataset(path)
        return EvaluationDataset(features, labels)

    features, labels, workloads, run_ids = read_program_dataset(path)
    by_recording = level == "recording"
    group_name = "recording" if by_recording else "program folder"
    groups: dict[str, tuple[int, str, int]] = {}
    window_groups = np.empty(len(labels), dtype=np.intp)
    for row, (workload, run_id, label) in enumerate(zip(workloads, run_ids, labels)):
        if not workload.strip() or not run_id.strip():
            raise ValueError(f"{path}: expected a workload and run_id for every window")

        key = run_id
        if not by_recording:
            key, _, run_name = run_id.rpartition("/")
            if not key or not run_name:
                raise ValueError(f"{path}: expected a program folder in run_id {run_id!r}")

        index, saved_workload, saved_label = groups.setdefault(
            key, (len(groups), workload, int(label)),
        )
        if workload != saved_workload or label != saved_label:
            raise ValueError(f"{path}: inconsistent workload or run_label in {group_name} {key!r}")
        window_groups[row] = index

    grouped_windows = EvaluationGroups(
        name=group_name,
        keys=tuple(groups),
        workloads=tuple(workload for _, workload, _ in groups.values()),
        labels=np.array([label for _, _, label in groups.values()]),
        window_groups=window_groups,
        window_counts=np.bincount(window_groups),
    )
    return EvaluationDataset(features, labels, grouped_windows)


def evaluate_scores(
    data: EvaluationDataset,
    scores: np.ndarray,
    threshold: float,
    *,
    inclusive: bool = False,
    report: bool = True,
) -> float:
    """Apply the model's decision rule once per evaluation item."""
    if scores.shape != data.labels.shape or not np.isfinite(scores).all():
        raise ValueError("Expected one finite raw score per window")

    labels = data.labels
    groups = data.groups
    if groups is not None:
        # Pool the raw scores before thresholding. Each window gets equal weight.
        totals = np.bincount(groups.window_groups, weights=scores)
        scores = totals / groups.window_counts
        labels = groups.labels

    predictions = scores >= threshold if inclusive else scores > threshold
    if not report:
        return float(np.mean(predictions == labels))

    if groups is None:
        return print_evaluation(labels, predictions)

    print(f"{groups.name.capitalize()} predictions")
    key_heading = "Run ID" if groups.name == "recording" else "Program folder"
    print(f"{'Workload':<14} {'Windows':>9} {'Mean score':>13} {'Actual':>6} {'Predicted':>9}  {key_heading}")
    for index, key in sorted(enumerate(groups.keys), key=lambda item: item[1]):
        print(
            f"{groups.workloads[index]:<14} {groups.window_counts[index]:>9,} "
            f"{scores[index]:>13.8g} {labels[index]:>6} {int(predictions[index]):>9}  {key}"
        )
    print()
    return print_evaluation(labels, predictions, unit=f"{groups.name}s")


def evaluate_csv(
    path: Path,
    score_dataset: Callable[[np.ndarray], np.ndarray],
    threshold: float,
    *,
    level: str,
    inclusive: bool = False,
) -> float:
    data = load_evaluation_dataset(path, level)
    return evaluate_scores(data, score_dataset(data.features), threshold, inclusive=inclusive)
