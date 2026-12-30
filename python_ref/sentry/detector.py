"""Model loading, scoring and write-block recommendations."""

import json
from pathlib import Path

from .classifiers import ANNClassifier, DecisionTreeClassifier
from .decision import classify, decisions, evidence, update
from .history import SHIFT, History
from .pipeline import FULL_NAMES, TINY_DEVIATIONS, TINY_NAMES, WRITE, inputs, tiny_vector, vector

MODELS = Path(__file__).resolve().parents[1] / "models"


def network(params):
    # Config stores q[input][hidden]. Each scorer row drives one hidden neuron.
    weights = list(zip(*params["q"], strict=True))
    return ANNClassifier(weights, params["bias"], params["v"], params["b"])


def load_models(directory=MODELS, full=False):
    config = json.loads((directory / "config.json").read_text())
    if tuple(config["tiny_features"]) != TINY_NAMES:
        raise ValueError("Unexpected TinyTapeout feature order")
    if tuple(config["features"]) != FULL_NAMES or config["shift"] != SHIFT:
        raise ValueError("Model and tracker feature orders differ")
    tree = None
    if full:
        import lightgbm as lgb

        # Normalize Windows line endings before LightGBM uses the stored tree sizes.
        tree = lgb.Booster(model_str=(directory / "full.txt").read_text(encoding="utf-8"))
        if tree.feature_name() != list(FULL_NAMES):
            raise ValueError("Unexpected feature order in full.txt")
    return config, tree


def replay(rows, directory=MODELS, full=False):
    config, booster = load_models(directory, full)
    model = DecisionTreeClassifier.from_lightgbm(booster) if full else network(config["network"])
    policy = config["full" if full else "tiny"]
    count = 0

    state = History(SHIFT, deviation_count=None if full else len(TINY_DEVIATIONS))
    for seconds, mib, row in rows:
        features = vector(state, inputs(row)) if full else tiny_vector(state, row)
        score = model.score(features)
        if not full:
            score = int(score)
        flag, vote = classify(row[WRITE], score, policy)
        count = update(count, vote, policy["limit"])
        yield score, flag, count, count >= policy["limit"], seconds, mib
