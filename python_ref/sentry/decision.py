"""Both profiles predict on a strictly positive margin, even without writes.

Only a write-containing window strictly above its profile cutoff adds one
vote. Otherwise subtract one down to zero. At the limit the block request
stays asserted until stream reset. Calibration alone uses an uncapped count.
"""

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


def classify(writes, score, settings):
    """Return the window prediction and the independent evidence vote."""
    return score > 0, (score > settings["vote_cutoff"]) & (writes > 0)


def decisions(writes, ann, tree, settings):
    """Original interface for callers passing both sets of scores."""
    score = ann if tree is None else tree
    return score, *classify(writes, score, settings)
