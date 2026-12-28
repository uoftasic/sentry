"""Train Sentry's 16-feature weighted-sum classifier from exported CSVs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import SGDClassifier
from sklearn.preprocessing import StandardScaler

from ..dataset import FEATURE_NAMES, read_dataset
from ..evaluation import add_evaluation_argument, evaluate_csv


def train_model(features: np.ndarray, labels: np.ndarray, epochs: int) -> dict:
    classes = np.array([0, 1])
    if not np.array_equal(np.unique(labels), classes):
        raise ValueError("The training CSV must contain both run labels, 0 and 1")

    # Put small ratios and large measurements on a similar scale for training.
    scaler = StandardScaler()
    scaled_features = np.ascontiguousarray(scaler.fit_transform(features))
    model = SGDClassifier(
        loss="log_loss",
        average=True,
        random_state=np.random.RandomState(42),
    )

    training_accuracy = []
    for epoch in range(1, epochs + 1):
        # Each pass continues from the previous epoch's weights.
        model.partial_fit(scaled_features, labels, classes=classes)
        accuracy = float(model.score(scaled_features, labels))
        training_accuracy.append(accuracy)
        print(f"Epoch {epoch:2}/{epochs}  training accuracy {accuracy:.2%}", flush=True)

    # Fold scaling into the weights and bias so Sentry can score raw features.
    weights = model.coef_[0] / scaler.scale_
    bias = float(model.intercept_[0] - weights @ scaler.mean_)
    return {
        "feature_names": list(FEATURE_NAMES),
        "weights": weights.tolist(),
        "bias": bias,
        # A score strictly above this cutoff predicts label 1.
        "threshold": 0.0,
        "training_accuracy_by_epoch": training_accuracy,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("train", type=Path, help="Training feature CSV")
    parser.add_argument("--test", type=Path, help="Optional held-out feature CSV")
    parser.add_argument("--epochs", type=int, default=10, help="Passes over the training data (default: 10)")
    parser.add_argument("--output", type=Path, default=Path("weights.json"), help="New JSON file for the learned weights")
    add_evaluation_argument(parser)
    args = parser.parse_args()

    if args.epochs < 1:
        parser.error("--epochs must be at least 1")
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")
    if args.test and args.test.resolve() == args.train.resolve():
        parser.error("Use a separate file for --test")

    try:
        train_features, train_labels = read_dataset(args.train)
        result = train_model(train_features, train_labels, args.epochs)

        if args.test:
            weights = np.asarray(result["weights"])
            result["test_accuracy"] = evaluate_csv(
                args.test, lambda features: features @ weights + result["bias"],
                result["threshold"], level=args.level,
            )
            result["test_accuracy_level"] = args.level

        output = json.dumps(result, indent=2, allow_nan=False)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as file:
            file.write(output + "\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")

    print(f"Saved {len(FEATURE_NAMES)} weights and bias to {args.output}")


if __name__ == "__main__":
    main()
