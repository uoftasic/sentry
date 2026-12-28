"""Fit both profiles, calibrate on held-out training setups and export parameters."""

import argparse
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np

from sentry.decision import evidence
from sentry.detector import network
from sentry.pipeline import FULL_NAMES, TINY_COLUMNS, SHIFT, TINY_NAMES
from .ann import quantized
from .ann.model import score_dataset
from .pack import image
from .recordings import label, load


def fit(data):
    # Sample across each entire recording, giving each run equal training weight.
    ann_rows, tree_rows, targets, weights = [], [], [], []
    rng = np.random.default_rng(42)
    for key in sorted(data):
        x = data[key][0]
        ann_rows.append(x[np.linspace(0, len(x) - 1, 512, dtype=int)][:, TINY_COLUMNS])
        n = min(1024, len(x))
        tree_rows.append(x[np.linspace(0, len(x) - 1, n, dtype=int)])
        # Vary simulated device speed during training only. The same offset
        # applies to the current and smoothed log durations for each example.
        for rows, names in ((ann_rows[-1], TINY_NAMES), (tree_rows[-1], FULL_NAMES)):
            columns = [i for i, name in enumerate(names) if name.endswith("log_window_duration")]
            offset = rng.integers(-8, 9, size=(len(rows), 1))
            rows[:, columns] = np.maximum(0, rows[:, columns] + offset)
        targets.extend([label(key)] * n)
        weights.extend([1 / n] * n)
    params, scale = quantized.fit(
        np.vstack(ann_rows), np.repeat([label(k) for k in sorted(data)], 512)
    )
    dataset = lgb.Dataset(
        np.vstack(tree_rows),
        label=np.asarray(targets),
        weight=np.asarray(weights) / np.mean(weights),
        feature_name=list(FULL_NAMES),
    )
    tree = lgb.train(
        dict(
            objective="binary",
            learning_rate=0.12,
            max_depth=5,
            min_data_in_leaf=100,
            seed=42,
            num_threads=1,
            deterministic=True,
            force_col_wise=True,
            verbosity=-1,
        ),
        dataset,
        num_boost_round=100,
    )
    return params, scale, tree


def margins(data, params, scale, tree):
    ann = network(params)
    for key, (x, _, _) in data.items():
        a = score_dataset(ann, x[:, TINY_COLUMNS]) / scale
        t = tree.predict(x, raw_score=True, num_threads=1)
        yield key, (a, t, x[:, FULL_NAMES.index("num_writes")] > 0)


def calibrate(data, scale):
    # Exclude every run from the held-out setup, including repeated captures.
    benign = []
    for group in sorted({key.split("_")[0] for key in data}):
        print(f"Calibrating on hardware group {group}", flush=True)
        train = {k: v for k, v in data.items() if k.split("_")[0] != group}
        valid = {
            k: v for k, v in data.items() if k.split("_")[0] == group and not label(k)
        }
        benign.extend(row for _, row in margins(valid, *fit(train)))
    ann = np.concatenate([a for a, _, _ in benign])
    tree = np.concatenate([t for _, t, _ in benign])

    # Estimate the upper one percent of benign scores on held-out training hardware.
    # A counter must exceed every observed benign excursion before requesting a block.
    def policy(scores, index, scale):
        threshold = max(0, float(np.quantile(scores, 0.99)))
        if index == 0:
            threshold = round(threshold * scale) / scale
        peak = max(max(evidence((row[index] > threshold) & row[2])) for row in benign)
        return dict(
            vote_cutoff=round(threshold * scale) if index == 0 else threshold,
            limit=peak + 1,
        )

    return dict(tiny=policy(ann, 0, scale), full=policy(tree, 1, 1))


def configure(params, policy):
    return dict(features=list(FULL_NAMES), tiny_features=list(TINY_NAMES), shift=SHIFT, network=params, **policy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("build/windows"))
    parser.add_argument("--output", type=Path, default=Path("build/models"))
    args = parser.parse_args()
    train = load(args.cache, "train")
    params, scale, tree = fit(train)
    config = configure(params, calibrate(train, scale))
    packed = image(config)
    args.output.mkdir(parents=True, exist_ok=True)
    tree.save_model(str(args.output / "full.txt"))
    (args.output / "config.json").write_text(json.dumps(config, indent=2) + "\n")
    (args.output / "tiny.hex").write_text(packed)
    print(f"Saved both profiles in {args.output}")


if __name__ == "__main__":
    main()
