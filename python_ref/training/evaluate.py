"""Evaluate both profiles by window and by recording without resetting between windows."""

import argparse
import csv
from pathlib import Path

import numpy as np

from sentry.decision import classify, evidence
from sentry.detector import MODELS, load_models, network
from sentry.pipeline import FULL_NAMES, TINY_COLUMNS
from .ann.model import score_dataset
from .recordings import label, load


def evaluate(data, config, tree):
    ann = network(config["network"])
    for key, (x, seconds, mib) in data.items():
        scores = score_dataset(ann, x[:, TINY_COLUMNS])
        margins = tree.predict(x, raw_score=True, num_threads=1)
        for name, score in (("tiny", scores), ("full", margins)):
            settings = config[name]
            flags, votes = classify(x[:, FULL_NAMES.index("num_writes")], score, settings)
            limit = settings["limit"]
            first = next(
                (i for i, count in enumerate(evidence(votes, limit)) if count >= limit),
                None,
            )
            yield dict(
                profile=name,
                recording=key,
                attack=label(key),
                windows=len(x),
                positive_windows=int(flags.sum()),
                first_block_window=None if first is None else first + 1,
                elapsed_s=None if first is None else seconds[first],
                written_mib=None if first is None else mib[first],
            )


def unseen(cache, test, paired=False):
    """Retrain without each workload group, including re-fitting the enforcement policy."""
    from .train import fit, configure, calibrate

    train = load(cache, "train")
    groups = (
        {"AESCrypt", "Firefox", "Conti", "Darkside"},
        {"Idle", "Office", "LockBit", "REvil"},
        {"SDelete", "Zip", "Ryuk", "WannaCry"},
    )
    if paired:
        groups = (
            {"AESCrypt", "WannaCry"},
            {"Firefox", "Ryuk"},
            {"SDelete", "Darkside"},
            {"Idle", "REvil"},
            {"Office", "Conti"},
            {"Zip", "LockBit"},
        )
    for group in groups:
        subset = {k: v for k, v in train.items() if k.split("_", 2)[2] not in group}
        held = {k: v for k, v in test.items() if k.split("_", 2)[2] in group}
        params, scale, tree = fit(subset)
        yield from evaluate(held, configure(params, calibrate(subset, scale)), tree)


def report(rows, name, classification_only=False):
    selected = [r for r in rows if r["profile"] == name]
    attacks = [r for r in selected if r["attack"]]
    benign = [r for r in selected if not r["attack"]]
    hits = [r for r in attacks if r["elapsed_s"] is not None]
    false_blocks = sum(r["elapsed_s"] is not None for r in benign)
    print(name.upper())
    if benign and attacks:
        pos = sum(r["windows"] for r in attacks)
        neg = sum(r["windows"] for r in benign)
        tp = sum(r["positive_windows"] for r in attacks)
        fp = sum(r["positive_windows"] for r in benign)
        print(
            f"{pos+neg:,} windows, accuracy {(tp+neg-fp)/(pos+neg):.2%}, "
            f"FPR {fp/neg:.2%}, recall {tp/pos:.2%}"
        )
        if classification_only:
            return
        print(f"Benign runs with a block request {false_blocks}/{len(benign)}")
    print(f"Attack runs with a block request {len(hits)}/{len(attacks)}")
    if hits:
        elapsed = np.median([r["elapsed_s"] for r in hits])
        written = np.median([r["written_mib"] for r in hits])
        print(
            f"Median to first request among detected runs {elapsed:.2f} s, {written:.2f} MiB"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, default=MODELS)
    parser.add_argument("--cache", type=Path, default=Path("build/windows"))
    parser.add_argument(
        "--split", choices=["test", "mixed", "unseen", "paired"], default="test"
    )
    parser.add_argument("--csv", type=Path, help="Save results per recording")
    args = parser.parse_args()
    config, tree = load_models(args.models, full=True)
    data = load(args.cache, "mixed" if args.split == "mixed" else "test")
    if args.split in ("unseen", "paired"):
        rows = list(unseen(args.cache, data, paired=args.split == "paired"))
    else:
        rows = list(evaluate(data, config, tree))
    for name in ("tiny", "full"):
        report(rows, name)
    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("w", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
