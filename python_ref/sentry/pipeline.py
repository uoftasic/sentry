"""Extract 128-event windows and build causal classifier inputs."""

from export_ransmap import FEATURE_NAMES
from .event import Op
from .features.activity import WindowActivity
from .features.entropy import EntropyTracker
from .features.lba import RegionTracker
from .features.patterns import PatternTracker
from .features.request_size import RequestSizeTracker
from .features.rewrite import ReadHistory
from .features.temporal import TemporalTracker
from .history import SHIFT, History, approach  # Also exported here for older callers.
from .window import WindowController

WINDOW_SIZE = 128
NUM_LBA_REGIONS = 32
RAW = FEATURE_NAMES + ("time_concentration",)


def windows(events, max_lba=500_000_000, *, full=True, legacy=True):
    """Keep the original cache layout. CLI inference disables legacy statistics.

    Unused columns are zero-filled. Elapsed seconds and cumulative MiB
    are reporting outputs only. Incomplete final windows are discarded.
    """
    if legacy:
        from .archive.trackers import ActivityTracker, LBATracker, RewriteTracker

        trackers = [
            ActivityTracker(),
            LBATracker(max_lba, NUM_LBA_REGIONS),
            RewriteTracker(max_lba, NUM_LBA_REGIONS),
        ]
    else:
        trackers = [
            WindowActivity(),
            RegionTracker(max_lba, NUM_LBA_REGIONS),
            ReadHistory(max_lba, NUM_LBA_REGIONS),
        ]
    trackers.append(PatternTracker())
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
        row = [f.get(k, 0) for k in RAW]
        yield (event.timestamp_ns - start) / 1e9, written / 2**20, row


# Ordered measurements, before history. Request size needs a mean internally
# even though only its deviation reaches the Full classifier.
TINY_MEASUREMENTS = (
    "num_writes",
    "read_write_transition_count",
    "max_consecutive_writes",
    "regions_touched",
    "read_then_write_count",
    "log_window_duration",
)
TINY_DEVIATIONS = TINY_MEASUREMENTS[:3]  # Writes, transitions and longest run.
TINY_NAMES = tuple("recent_" + k for k in TINY_MEASUREMENTS) + tuple(
    "deviation_" + k for k in TINY_DEVIATIONS
)

FULL_CURRENT = (
    "num_writes",
    "entropy_mean",
    "entropy_std",
    "read_write_transition_count",
    "max_consecutive_writes",
    "regions_touched",
    "read_then_write_count",
    "log_window_duration",
)
CURRENT = FULL_CURRENT + ("log_request_size", "time_concentration")
FULL_DEVIATIONS = (
    "num_writes", "entropy_mean", "entropy_std",
    "read_write_transition_count", "max_consecutive_writes", "log_request_size",
)
FULL_HISTORY = tuple("recent_" + k for k in FULL_CURRENT) + tuple(
    "deviation_" + k for k in FULL_DEVIATIONS
)
FULL_NAMES = FULL_CURRENT + (
    "time_concentration", "deviation_time_concentration", "recent_time_concentration",
) + FULL_HISTORY
# Batch evaluation extracts the same nine signals from the Full vector.
TINY_COLUMNS = tuple(FULL_NAMES.index(name) for name in TINY_NAMES)


def vector(state, values):
    """Select current, rounded mean and rounded deviation by trained name."""
    history = state.update(values)
    signals = dict(zip(CURRENT, values, strict=True))
    for i, name in enumerate(CURRENT):
        signals["recent_" + name] = history[i]
        signals["deviation_" + name] = history[len(CURRENT) + i]
    return [signals[name] for name in FULL_NAMES]


# Offsets in the shared recording cache, independent of classifier order.
WRITE = RAW.index("num_writes")
MEAN = RAW.index("average_write_entropy")
VAR = RAW.index("write_entropy_variance")
TRANSITIONS = RAW.index("read_write_transition_count")
STREAK = RAW.index("max_consecutive_writes")
REGIONS = RAW.index("lba_regions_touched")
REWRITE = RAW.index("read_then_write_count")
DURATION = RAW.index("window_time_ns")
SIZE = RAW.index("avg_request_bytes")
CONCENTRATION = RAW.index("time_concentration")


def inputs(row, *, full=True):
    """Scale raw measurements once, before the fixed-point history update."""
    values = {
        "num_writes": int(row[WRITE]),
        "read_write_transition_count": int(row[TRANSITIONS]),
        "max_consecutive_writes": int(row[STREAK]),
        "regions_touched": 4 * int(row[REGIONS]),
        "read_then_write_count": int(row[REWRITE]),
        "log_window_duration": WindowActivity.log_duration(row[DURATION]),
    }
    if full:
        values.update(
            entropy_mean=round(128 * row[MEAN]),
            entropy_std=EntropyTracker.scaled_std(row[VAR]),
            log_request_size=RequestSizeTracker.log_size(row[SIZE]),
            time_concentration=int(row[CONCENTRATION]),
        )
    return [values[k] for k in (CURRENT if full else TINY_MEASUREMENTS)]


def tiny_vector(state, row):
    """Six rounded means followed by the first three rounded deviations."""
    return state.update(inputs(row, full=False))[:len(TINY_NAMES)]


def transform(rows, shift=SHIFT):
    history = History(shift)
    for row in rows:
        values = inputs(row)
        yield vector(history, values)
