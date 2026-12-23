"""Extract 128-event windows and build causal classifier inputs."""

from math import log2, sqrt

from export_ransmap import FEATURE_NAMES
from .event import Op
from .features.activity import ActivityTracker
from .features.entropy import EntropyTracker
from .features.lba import LBATracker
from .features.patterns import PatternTracker
from .features.request_size import RequestSizeTracker
from .features.rewrite import RewriteTracker
from .features.temporal import TemporalTracker
from .window import WindowController

WINDOW_SIZE = 128
RAW = FEATURE_NAMES + ("time_concentration",)
SHIFT = 6


def windows(events, max_lba=500_000_000, *, full=True):
    """Use a common row layout for both profiles and skip full-only trackers in tiny mode."""
    trackers = [
        ActivityTracker(),
        LBATracker(max_lba, 32),
        RewriteTracker(max_lba, 32, 32),
        PatternTracker(),
    ]
    if full:
        trackers.extend([EntropyTracker(), RequestSizeTracker(), TemporalTracker()])
    controller = WindowController(trackers, window_size=WINDOW_SIZE)
    start = None
    written = 0
    for event in events:
        if start is None:
            start = event.timestamp_ns
        if full and event.op == Op.WRITE and event.data_sample is None:
            if event.entropy is None or not 0 <= event.entropy <= 1:
                raise ValueError(
                    "Writes require normalized entropy in [0, 1] or a data sample"
                )
        result = controller.update(event)
        if result is None:
            continue
        f = result.features
        written += f["bytes_written"]
        row = [f[k] for k in RAW] if full else [f.get(k, 0) for k in RAW]
        yield (event.timestamp_ns - start) / 1e9, written / 2**20, row


def approach(state, target, shift):
    """Take a power-of-two fraction of the difference, rounding toward the target."""
    delta = target - state
    step = (abs(delta) + (1 << shift) - 1) >> shift
    return state - step if delta < 0 else state + step


class History:
    """State belongs to one stream. Store eight fractional bits per input."""

    def __init__(self, shift=SHIFT, deviation_count=None):
        self.deviation_count = deviation_count
        self.shift = shift
        self.mean = None
        self.deviation = None

    def update(self, values):
        fixed = [int(x) << 8 for x in values]
        if self.mean is None:
            self.mean = fixed
            self.deviation = [0] * (len(fixed) if self.deviation_count is None else self.deviation_count)
        else:
            for i, value in enumerate(fixed):
                self.mean[i] = approach(self.mean[i], value, self.shift)
                if i >= len(self.deviation):
                    continue
                err = abs(value - self.mean[i])
                self.deviation[i] = approach(self.deviation[i], err, self.shift)
        return [(v + 128) >> 8 for v in self.mean + self.deviation]


CURRENT = (
    "num_writes",
    "entropy_mean",
    "entropy_std",
    "read_write_transition_count",
    "max_consecutive_writes",
    "regions_touched",
    "read_then_write_count",
    "log_window_duration",
    "log_request_size",
    "time_concentration",
)
FULL_HISTORY = tuple("recent_" + k for k in CURRENT[:8]) + tuple(
    "deviation_" + k for k in CURRENT[:5] + CURRENT[8:9]
)
FULL_NAMES = (
    CURRENT[:8]
    + (
        "time_concentration",
        "deviation_time_concentration",
        "recent_time_concentration",
    )
    + FULL_HISTORY
)
TINY_MEASUREMENTS = (CURRENT[0], *CURRENT[3:8])
TINY_NAMES = tuple("recent_" + k for k in TINY_MEASUREMENTS) + tuple(
    "deviation_" + k for k in TINY_MEASUREMENTS[:3]
)
TINY_COLUMNS = tuple(FULL_NAMES.index(name) for name in TINY_NAMES)


def vector(state, values):
    history = state.update(values)
    averages, deviations = history[:10], history[10:]
    selected = averages[:8] + deviations[:5] + [deviations[8]]
    return values[:8] + [values[9], deviations[9], averages[9]] + selected


WRITE, MEAN, VAR, TRANSITIONS, STREAK = (
    RAW.index(k)
    for k in (
        "num_writes",
        "average_write_entropy",
        "write_entropy_variance",
        "read_write_transition_count",
        "max_consecutive_writes",
    )
)


REGIONS = RAW.index("lba_regions_touched")
REWRITE = RAW.index("read_then_write_count")
DURATION = RAW.index("window_time_ns")
SIZE = RAW.index("avg_request_bytes")


def tiny_vector(state, row):
    """Use only the six metadata measurements during TinyTapeout replay."""
    values = [
        int(row[WRITE]), int(row[TRANSITIONS]), int(row[STREAK]),
        4 * int(row[REGIONS]), int(row[REWRITE]),
        round(4 * log2(1 + row[DURATION] / 1000)),
    ]
    return state.update(values)[:9]


def inputs(row):
    """Compress wide time and size ranges before updating the running statistics."""
    return [
        int(row[WRITE]),
        round(128 * row[MEAN]),
        round(256 * sqrt(row[VAR])),
        int(row[TRANSITIONS]),
        int(row[STREAK]),
        4 * int(row[REGIONS]),
        int(row[REWRITE]),
        round(4 * log2(1 + row[DURATION] / 1000)),
        round(8 * log2(1 + row[SIZE] / 512)),
        int(row[-1]),
    ]


def transform(rows, shift=SHIFT):
    history = History(shift)
    for row in rows:
        values = inputs(row)
        yield vector(history, values)
