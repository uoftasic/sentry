"""Check sensitivity to recording boundaries, entropy precision and capture conventions."""

import argparse
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from export_ransmap import trace_csv
from sentry.detector import load_models
from sentry.pipeline import DURATION, MEAN, SIZE, VAR, transform, windows
from sentry.ransmap import load_ransmap
from .evaluate import evaluate, report
from .recordings import load_one, recordings


def raw_rows(directory, test):
    with TemporaryDirectory() as tmp:
        paths = [
            trace_csv(directory, name, Path(tmp)) for name in ("ata_read", "ata_write")
        ]
        events = load_ransmap(*paths, logical_block_size_bytes=1)
    if test == "reverse":
        events.sort(key=lambda event: (event.timestamp_ns, event.op.value))
    elif test == "duplicate":
        # Duplicate operation and entropy observations to isolate the effect of event granularity.
        events = chain.from_iterable((event, event) for event in events)
    return np.array(
        [
            row
            for _, _, row in windows(
                events, max_lba=1_000_000_000 if test == "span" else 500_000_000
            )
        ]
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "test",
        choices=[
            "warm",
            "coarse",
            "bias",
            "reverse",
            "duplicate",
            "slow",
            "fast",
            "size",
            "span",
        ],
    )
    cli.add_argument("--dataset", type=Path)
    cli.add_argument("--cache", type=Path, default=Path("build/windows"))
    args = cli.parse_args()
    config, tree = load_models(full=True)
    results = []
    for key, directory in recordings("test"):
        x, _, _ = load_one(args.cache / f"{key}.npz")
        skip = 0
        if args.test == "warm":
            prefix, _, _ = load_one(args.cache / f"{key[:4]}Office.npz")
            skip = len(prefix)
            x = np.vstack((prefix, x))
        elif args.test in ("slow", "fast"):
            x[:, DURATION] *= 2 if args.test == "slow" else 0.5
        elif args.test == "size":
            x[:, SIZE] *= 2
        elif args.test == "coarse":
            x[:, MEAN] = np.rint(x[:, MEAN] * 32) / 32
            x[:, VAR] = (np.rint(np.sqrt(x[:, VAR]) * 32) / 32) ** 2
        elif args.test == "bias":
            x[:, MEAN] *= 0.95
            x[:, VAR] *= 0.95**2
        else:
            if not args.dataset:
                cli.error("Supply --dataset for event-level tests")
            x = raw_rows(args.dataset / directory, args.test)
        z = np.array(list(transform(x.tolist())))[skip:]
        # Only classification metrics are meaningful on the perturbed streams.
        zeros = np.zeros(len(z))
        results.extend(evaluate({key: (z, zeros, zeros)}, config, tree))
    for name in ("tiny", "full"):
        report(results, name, classification_only=True)


if __name__ == "__main__":
    main()
