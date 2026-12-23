"""Fit both profiles, calibrate on held-out training setups and export parameters."""

import argparse
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np

from sentry.detector import evidence, network
from sentry.pipeline import FULL_NAMES, HISTORY
from .ann import quantized
from .ann.model import score_dataset
from .pack import image
from .recordings import label, load


def fit(data):
    # Sample across each entire recording, giving each run equal training weight.
    ann_rows, tree_rows, targets, weights = [], [], [], []
    for key in sorted(data):
        x = data[key][0]
        ann_rows.append(x[np.linspace(0, len(x) - 1, 384, dtype=int), HISTORY])
        n = min(4096, len(x))
        tree_rows.append(x[np.linspace(0, len(x) - 1, n, dtype=int)])
        targets.extend([label(key)] * n)
        weights.extend([1 / n] * n)
    params, scale = quantized.fit(
        np.vstack(ann_rows), np.repeat([label(k) for k in sorted(data)], 384)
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
        num_boost_round=140,
    )
    return params, scale, tree


def margins(data, params, scale, tree):
    ann = network(params)
    for key, (x, _, _) in data.items():
        a = score_dataset(ann, x[:, HISTORY]) / scale
        t = tree.predict(x, raw_score=True, num_threads=1)
        yield key, (a, t, x[:, 0] > 0)


def calibrate(data, scale):
    # Exclude every run from the held-out setup, including repeated captures.
    benign = []
    for group in sorted({key.split("_")[0] for key in data}):
        print(f"Calibrating on hardware group {group}", flush=True)
        train = {k: v for k, v in data.items() if k.split("_")[0] != group}
        valid = {k: v for k, v in data.items() if k.split("_")[0] == group and not label(k)}
        benign.extend(row for _, row in margins(valid, *fit(train)))
    ann = np.concatenate([a for a, _, _ in benign])
    tree = np.concatenate([t for _, t, _ in benign])
    # Percentiles are validation targets. Only the resulting settings enter hardware.
    window = round(float(np.quantile(ann, 0.95)) * scale)
    vote = round(float(np.quantile(ann, 0.961)) * scale)
    full_vote = float(np.quantile(np.minimum(ann, tree), 0.99))
    tiny_peak = full_peak = 0
    for a, t, writes in benign:
        tiny_peak = max(tiny_peak, max(evidence((a > vote / scale) & writes)))
        full_peak = max(full_peak, max(evidence((np.minimum(a, t) > full_vote) & writes)))
    return dict(
        ann_window=window / scale,
        ann_vote=vote / scale,
        tree_window=float(np.quantile(tree, 0.97)),
        joint_vote=full_vote,
        tiny_limit=tiny_peak + 1,
        full_limit=full_peak + 1,
    )


def configure(params, scale, policy):
    # Fold the window cutoff into the output bias so the decision compares against zero.
    offset = round(scale * policy["ann_window"])
    return dict(
        features=list(FULL_NAMES),
        calibration=policy,
        network={**params, "b": params["b"] - offset},
        tiny=dict(
            limit=policy["tiny_limit"], vote_cutoff=round(scale * policy["ann_vote"]) - offset
        ),
        full=dict(
            limit=policy["full_limit"],
            window_cutoff=policy["tree_window"],
            vote_cutoff=policy["joint_vote"],
            ann_confirmation=int(np.floor(scale * policy["joint_vote"])) - offset,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("build/windows"))
    parser.add_argument("--output", type=Path, default=Path("build/models"))
    args = parser.parse_args()
    train = load(args.cache, "train")
    params, scale, tree = fit(train)
    config = configure(params, scale, calibrate(train, scale))
    packed = image(config)
    args.output.mkdir(parents=True, exist_ok=True)
    tree.save_model(str(args.output / "full.txt"))
    (args.output / "config.json").write_text(json.dumps(config, indent=2) + "\n")
    (args.output / "tiny.hex").write_text(packed)
    print(f"Saved both profiles in {args.output}")


if __name__ == "__main__":
    main()
