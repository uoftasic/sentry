"""Print the 46 configuration words for the 9-4-1 hardware prototype."""

import argparse
import json
from pathlib import Path

from sentry.detector import MODELS


def signed(value, bits):
    if type(value) is not int or not -(1 << (bits - 1)) <= value < (1 << (bits - 1)):
        raise ValueError(f"{value} does not fit in {bits} signed bits")
    return value & ((1 << bits) - 1)


def pack(model):

    weights = model["q"]
    if len(weights) != 9 or any(len(row) != 4 for row in weights):
        raise ValueError("Expected a 9 by 4 weight matrix")
    if len(model["v"]) != 4 or len(model["bias"]) != 4:
        raise ValueError("Expected 4 hidden biases and 4 output weights")
    if type(model["limit"]) is not int or not 1 <= model["limit"] <= 255:
        raise ValueError("Evidence limit must fit in a nonzero unsigned byte")

    words = [signed(row[j], 6) for j in range(4) for row in weights]
    params = 0
    for j in range(4):
        hidden = signed(model["bias"][j], 16) | (signed(model["v"][j], 8) << 16)
        params |= hidden << (24 * j)
    params |= signed(model["b"], 24) << 96
    params |= signed(model["vote_cutoff"], 24) << 120
    params |= model["limit"] << 144
    return words + [(params >> (16 * i)) & 65535 for i in range(10)]


def image(config):
    words = pack({**config["network"], **config["tiny"]})
    return "".join(f"{word:04x}\n" for word in words)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, default=MODELS)
    args = parser.parse_args()
    print(image(json.loads((args.models / "config.json").read_text())), end="")
