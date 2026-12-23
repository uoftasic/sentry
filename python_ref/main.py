"""Replay a RanSMAP recording using the TinyTapeout or full model."""

import argparse
import csv
import sys
from pathlib import Path

from sentry.detector import MODELS, replay
from sentry.pipeline import windows
from sentry.ransmap import load_ransmap


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reads", nargs="?", help="Path to ata_read.csv")
    parser.add_argument("writes", nargs="?", help="Path to ata_write.csv")
    parser.add_argument("--windows", type=Path, help="Replay an extracted recording (.npz)")
    parser.add_argument("--full", action="store_true", help="Use trees with ANN confirmation")
    parser.add_argument("--models", type=Path, default=MODELS)
    args = parser.parse_args()

    if args.windows:
        if args.reads or args.writes:
            parser.error("Choose either a recording or a pair of CSV files")
        from training.recordings import load_one

        x, seconds, mib = load_one(args.windows)
        rows = zip(seconds, mib, x, strict=True)
    else:
        if not args.reads or not args.writes:
            parser.error("Provide ata_read.csv and ata_write.csv or use --windows")
        events = load_ransmap(args.reads, args.writes, logical_block_size_bytes=1)
        rows = windows(events, full=args.full)

    output = csv.writer(sys.stdout)
    output.writerow(
        ["window", "score", "prediction", "evidence", "block_request", "elapsed_s", "written_mib"]
    )
    for index, result in enumerate(replay(rows, args.models, args.full)):
        score, flag, count, block, seconds, mib = result
        output.writerow([index, score, int(flag), count, int(block), round(float(seconds), 9), mib])


if __name__ == "__main__":
    main()
