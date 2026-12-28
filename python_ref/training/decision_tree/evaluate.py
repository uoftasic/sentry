"""Evaluate saved Sentry decision trees on a labelled feature CSV."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..evaluation import add_evaluation_argument, evaluate_csv
from .model import load_model, score_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test", type=Path, help="Held-out feature CSV")
    parser.add_argument("--model", type=Path, default=Path("build/decision-tree.json"),
                        help="Saved model JSON (default: build/decision-tree.json)")
    add_evaluation_argument(parser)
    args = parser.parse_args()

    try:
        model = load_model(args.model)
        evaluate_csv(
            args.test, lambda features: score_dataset(model, features), model.threshold,
            level=args.level, inclusive=True,
        )
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
