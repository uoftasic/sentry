"""Model loading, scoring and write-block recommendations."""

import json
from pathlib import Path

from .classifiers import ANNClassifier, DecisionTreeClassifier
from .pipeline import FULL_NAMES, TINY_NAMES, SHIFT, History, inputs, vector as make_vector, tiny_vector

MODELS = Path(__file__).resolve().parents[1] / "models"


def network(params):
    weights = list(zip(*params["q"], strict=True))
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
    margin = ann if tree is None else tree
    vote = (margin > settings["vote_cutoff"]) & (writes > 0)
    return margin, margin > 0, vote


def load_models(directory=MODELS, full=False):
    config = json.loads((directory / "config.json").read_text())
    if tuple(config["tiny_features"]) != TINY_NAMES:
        raise ValueError("Unexpected TinyTapeout feature order")
    if tuple(config["features"]) != FULL_NAMES or config["shift"] != SHIFT:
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

    state = History(SHIFT, deviation_count=None if full else 3)
    for seconds, mib, row in rows:
        if full:
            margin = tree.score(make_vector(state, inputs(row)))
            raw = None
        else:
            raw = int(ann.score(tiny_vector(state, row)))
            margin = None
        score, flag, vote = decisions(row[0], raw, margin, policy)
        count = update(count, vote, policy["limit"])
        yield score, flag, count, count >= policy["limit"], seconds, mib
