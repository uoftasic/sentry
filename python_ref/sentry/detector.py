"""Model loading, scoring and write-block recommendations."""

import json
from pathlib import Path

from .classifiers import ANNClassifier, DecisionTreeClassifier
from .pipeline import FULL_NAMES, HISTORY

MODELS = Path(__file__).resolve().parents[1] / "models"
MULTIPLIERS = (1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 4, 1, 1, 1, 8)


def network(params):
    weights = [
        [w * factor for w, factor in zip(column, MULTIPLIERS, strict=True)]
        for column in zip(*params["q"], strict=True)
    ]
    if tuple(params["shift"]) != MULTIPLIERS:
        raise ValueError("Unexpected ANN input scaling")
    return ANNClassifier(weights, params["bias"], params["v"], params["b"])


def update(count, vote, limit):
    if limit is not None and count >= limit:
        return count
    return max(0, count + (1 if vote else -1))


def evidence(votes, limit=None):
    """Count qualifying windows, decaying by one and latching at the configured limit."""
    count = 0
    for vote in votes:
        count = update(count, vote, limit)
        yield count


def decisions(writes, ann, tree, settings):
    """Apply the same policy to scalar replay and batched evaluation scores."""
    if tree is None:
        return ann, ann > 0, (ann > settings["vote_cutoff"]) & (writes > 0)
    vote = (tree > settings["vote_cutoff"]) & (ann > settings["ann_confirmation"])
    return tree, tree > settings["window_cutoff"], vote & (writes > 0)


def load_models(directory=MODELS, full=False):
    config = json.loads((directory / "config.json").read_text())
    if tuple(config["features"]) != FULL_NAMES:
        raise ValueError("Model and tracker feature orders differ")
    tree = None
    if full:
        import lightgbm as lgb

        tree = lgb.Booster(model_file=str(directory / "full.txt"))
        if tree.feature_name() != list(FULL_NAMES):
            raise ValueError("Unexpected feature order in full.txt")
    return config, tree


def replay(rows, directory=MODELS, full=False):
    config, booster = load_models(directory, full)
    ann = network(config["network"])
    tree = DecisionTreeClassifier.from_lightgbm(booster) if full else None
    policy = config["full" if full else "tiny"]
    count = 0
    for seconds, mib, vector in rows:
        raw = int(ann.score(vector[HISTORY]))
        margin = tree.score(vector) if full else None
        score, flag, vote = decisions(vector[0], raw, margin, policy)
        count = update(count, vote, policy["limit"])
        yield score, flag, count, count >= policy["limit"], seconds, mib
