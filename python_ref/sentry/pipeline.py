"""Shared feature order and history for model training and replay."""

from .features.access import AccessTracker
from .features.activity import ActivityTracker
from .features.entropy import EntropyTracker
from .features.patterns import PatternTracker
from .features.request_size import RequestSizeTracker
from .window import WindowController

WINDOW_SIZE = 128
CURRENT = (
    "num_writes",
    "read_write_transition_count",
    "sequential_pairs",
    "backward_steps",
    "longest_sequential_run_in_pairs",
    "zero_gaps",
    "nonsequential_writes",
    "max_consecutive_writes",
    "gap_width_sum_scaled",
    "step_width_sum_scaled",
    "size_width_sum_scaled",
    "log_max_gap",
    "log_duration",
    "log_max_step",
    "balance_count",
)
ENTROPY = (
    "average_write_entropy",
    "write_entropy_variance",
    "max_write_entropy",
    "min_write_entropy",
)
HISTORY = slice(len(CURRENT), 2 * len(CURRENT))
FULL_NAMES = (
    CURRENT
    + tuple("history_" + k for k in CURRENT)
    + ENTROPY
    + tuple("history_" + k for k in ENTROPY[:2])
)


def windows(events, full=True):
    """Yield elapsed seconds, cumulative written MiB and features per complete window."""
    trackers = [ActivityTracker(), PatternTracker(), RequestSizeTracker(), AccessTracker()]
    if full:
        trackers.append(EntropyTracker())
    controller = WindowController(trackers, window_size=WINDOW_SIZE)
    history = entropy_history = start = None
    written = 0
    for event in events:
        if start is None:
            start = event.timestamp_ns
        result = controller.update(event)
        if result is None:
            continue

        f = result.features
        written += f["bytes_written"]
        current = [f[name] for name in CURRENT]
        if history is None:
            history = current
        else:
            history = [(7 * h + x + 4) // 8 for h, x in zip(history, current)]
        values = current + history
        if full:
            # Match the precision of the 16-significant-digit training export.
            entropy = [float(format(f[name], ".16g")) for name in ENTROPY]
            if entropy_history is None:
                entropy_history = entropy[:2]
            else:
                entropy_history = [(7 * h + x) / 8 for h, x in zip(entropy_history, entropy[:2])]
            values += entropy + entropy_history
        yield (event.timestamp_ns - start) / 1e9, written / 2**20, values
