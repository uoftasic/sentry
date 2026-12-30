"""Extract each recording once and keep the original hardware splits intact."""

import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from export_ransmap import LABELS, trace_csv
from sentry.pipeline import RAW, windows, transform
from sentry.ransmap import load_ransmap


def recordings(split):
    with Path(__file__).with_suffix(".csv").open(newline="") as file:
        for row in csv.DictReader(file):
            if row["split"] == split:
                yield row["key"], Path(row["run_id"])


def label(key):
    workloads = key.split("_")[2:]
    return max(LABELS[name] for name in workloads)


def load_one(path):
    with np.load(path, allow_pickle=False) as rows:
        names = tuple(rows["names"])
        x = rows["x"]
        if names != RAW:
            # Older caches include extra baseline statistics. Select by name.
            if any(names.count(name) != 1 for name in RAW):
                raise ValueError(f"{path} has missing or duplicate measurements")
            x = x[:, [names.index(name) for name in RAW]]
        return x, rows["seconds"], rows["mib"]


def load(cache, split):
    data = {}
    for key, _ in recordings(split):
        x, seconds, mib = load_one(cache / f"{key}.npz")
        data[key] = np.asarray(list(transform(x.tolist()))), seconds, mib
    return data


def extract(directory, destination):
    with TemporaryDirectory() as tmp:
        streams = [
            trace_csv(directory, name, Path(tmp)) for name in ("ata_read", "ata_write")
        ]
        events = load_ransmap(*streams, logical_block_size_bytes=1)
    if not events:
        raise ValueError(f"Empty recording in {directory}")
    rows = list(windows(events))
    if not rows:
        raise ValueError(f"No complete windows in {directory}")
    seconds, mib, x = zip(*rows)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        part = Path(tmp) / "data.npz"
        np.savez(part, x=x, seconds=seconds, mib=mib, names=RAW)
        part.replace(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--cache", type=Path, default=Path("build/windows"))
    parser.add_argument(
        "--split", choices=["train", "test", "mixed", "all"], default="all"
    )
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    for split in (["train", "test", "mixed"] if args.split == "all" else [args.split]):
        for key, directory in recordings(split):
            path = args.cache / f"{key}.npz"
            if args.refresh or not path.exists():
                print(key, flush=True)
                extract(args.dataset / directory, path)
