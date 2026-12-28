"""Export RanSMAP feature windows with one persistent checkpoint per recording."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory

import export_ransmap as exporter
from sentry.pipeline import NUM_LBA_REGIONS, WINDOW_SIZE


COLUMNS = (*exporter.FEATURE_NAMES, *exporter.METADATA)
RUN_COLUMN = COLUMNS.index("run_id")
WINDOW_COLUMN = COLUMNS.index("window_index")
WORKLOAD_COLUMN = COLUMNS.index("workload")
LABEL_COLUMN = COLUMNS.index("run_label")
COLLECTIONS = ("original", "extra", "mix", "variants")


@dataclass(frozen=True)
class Recording:
    directory: Path
    run_id: str
    setup: str
    label: int
    checkpoint: Path


def feature_signature(max_lba: int) -> str:
    """Identify the window settings and the code that computes the features."""
    source = Path(__file__).resolve().parent
    paths = [
        source / "export_ransmap.py",
        *(source / "sentry" / name for name in ("event.py", "ransmap.py", "tracker.py", "window.py")),
        *sorted((source / "sentry" / "features").glob("*.py")),
        *sorted((source / "sentry" / "archive").glob("*.py")),
    ]
    digest = hashlib.sha256(json.dumps([WINDOW_SIZE, NUM_LBA_REGIONS, max_lba]).encode())
    for path in paths:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def discover_recordings(dataset: Path, checkpoint_dir: Path, signature: str) -> list[Recording]:
    recordings = []
    for collection in COLLECTIONS:
        for run_dir in sorted((dataset / collection).glob("*/*/*/*")):
            if not run_dir.is_dir():
                continue
            sources = []
            for stream in ("ata_read", "ata_write"):
                for suffix in (".csv", ".zip"):
                    trace = run_dir / (stream + suffix)
                    if trace.is_file():
                        stat = trace.stat()
                        sources.append((trace.name, stat.st_size, stat.st_mtime_ns))
                        break
            if not sources:
                continue

            run_id = run_dir.relative_to(dataset).as_posix()
            if len(sources) != 2:
                raise ValueError(f"Incomplete ATA trace pair: {run_id}")

            workload = run_dir.parent.name
            label = 1 if collection in ("mix", "variants") else exporter.LABELS.get(workload)
            if label is None:
                raise ValueError(f"Unknown workload: {run_id}")
            key = hashlib.sha256(json.dumps([signature, label, sources]).encode()).hexdigest()
            checkpoint = checkpoint_dir / run_id / f"{key}.csv"
            recordings.append(Recording(run_dir, run_id, run_id.rsplit("/", 2)[0], label, checkpoint))
    return sorted(recordings, key=lambda recording: recording.run_id)


@contextmanager
def atomic_checkpoint(path: Path) -> Iterator:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".writing-", dir=path.parent) as scratch:
        partial = Path(scratch) / "windows.csv"
        with partial.open("w", encoding="utf-8", newline="") as file:
            yield csv.writer(file)
            file.flush()
            os.fsync(file.fileno())
        partial.replace(path)


def import_staged_recordings(source: Path, recordings: dict[str, Recording]) -> int:
    """Keep only groups followed by the first row of another recording."""
    imported = 0
    for split in ("train", "test"):
        with (source / f"{split}.csv").open(encoding="utf-8", newline="") as file:
            reader = csv.reader(file)
            header = next(reader, None)
            if header is None:
                continue
            if tuple(header) != COLUMNS:
                raise ValueError(f"Unexpected feature columns in {file.name}")

            previous = None
            for run_id, rows in groupby(
                reader, key=lambda row: row[RUN_COLUMN] if len(row) == len(COLUMNS) else None,
            ):
                if not run_id:
                    break  # A snapshot can end in the middle of a row.
                if previous is not None:
                    recording, complete_rows = previous
                    if not recording.checkpoint.is_file():
                        with atomic_checkpoint(recording.checkpoint) as writer:
                            writer.writerows(complete_rows)
                        imported += 1
                recording = recordings.get(run_id)
                if recording is None:
                    raise ValueError(f"Unknown recording in staging CSV: {run_id}")
                complete_rows = list(rows)
                for index, row in enumerate(complete_rows):
                    if (
                        row[WINDOW_COLUMN] != str(index)
                        or row[WORKLOAD_COLUMN] != recording.directory.parent.name
                        or row[LABEL_COLUMN] != str(recording.label)
                    ):
                        raise ValueError(f"Unexpected label or window index in staging CSV: {run_id}")
                previous = recording, complete_rows
            # The last group may still be receiving windows and is exported again.
    return imported


def assemble(recordings: list[Recording], test_setups: set[str], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".ransmap-assemble-", dir=output.parent) as scratch:
        deliverables = Path(scratch) / "csv"
        deliverables.mkdir()
        with (deliverables / "train.csv").open("wb") as train, (deliverables / "test.csv").open("wb") as test:
            header = (",".join(COLUMNS) + "\r\n").encode()
            for stream in (train, test):
                stream.write(header)
            for recording in recordings:
                destination = test if recording.setup in test_setups else train
                with recording.checkpoint.open("rb") as source:
                    copyfileobj(source, destination, length=1024 * 1024)
        deliverables.rename(output)


def export(args: argparse.Namespace) -> None:
    if args.max_lba < NUM_LBA_REGIONS or args.max_lba % NUM_LBA_REGIONS:
        raise ValueError(f"--max-lba must be a positive multiple of {NUM_LBA_REGIONS}")
    if args.output.exists():
        raise FileExistsError(f"Choose a new output folder: {args.output} already exists")

    recordings = discover_recordings(args.dataset, args.checkpoint_dir, feature_signature(args.max_lba))
    setups = {recording.setup for recording in recordings}
    test_setups = set(args.test_setup or ["extra/i7-gen12/ddr4-2133-16g"])
    if missing := test_setups - setups:
        raise ValueError(f"No recordings for test setup(s): {', '.join(sorted(missing))}")

    for is_test, name in ((False, "train"), (True, "test")):
        labels = {recording.label for recording in recordings if (recording.setup in test_setups) == is_test}
        if labels != {0, 1}:
            raise ValueError(f"The {name} split needs both benign and ransomware recordings")

    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    if args.import_staging:
        count = import_staged_recordings(args.import_staging, {r.run_id: r for r in recordings})
        print(f"Imported {count:,} complete recordings from the staging snapshot", flush=True)
    reused = sum(recording.checkpoint.is_file() for recording in recordings)
    print(f"Reusing {reused:,} of {len(recordings):,} recording checkpoints", flush=True)

    for index, recording in enumerate(recordings, start=1):
        if recording.checkpoint.is_file():
            continue
        with atomic_checkpoint(recording.checkpoint) as writer:
            windows, _, _ = exporter.write_recording(
                writer, recording.directory, recording.run_id, recording.label, args.checkpoint_dir,
                window_size=WINDOW_SIZE, num_lba_regions=NUM_LBA_REGIONS, max_lba=args.max_lba,
            )
        print(f"[{index:,}/{len(recordings):,}] {recording.run_id}: {windows:,} windows saved", flush=True)

    print("Assembling train.csv and test.csv", flush=True)
    assemble(recordings, test_setups, args.output)
    print(f"Export complete: {args.output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--checkpoint-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--test-setup", action="append", help="Hold out this hardware setup; repeatable")
    parser.add_argument("--max-lba", type=int, default=500_000_000)
    parser.add_argument(
        "--import-staging", type=Path,
        help="Snapshot of legacy train.csv and test.csv, generated from the same inputs and settings",
    )
    try:
        export(parser.parse_args())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
