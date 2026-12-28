"""Both models count writes and measure last minus first timestamp (ns).

Clear all state each window. Bytes written feed the MiB report only.
"""

from math import log2

from ..event import Event, Op
from ..tracker import FeatureTracker


class WindowActivity(FeatureTracker):
    def __init__(self):
        self.reset_window()

    @staticmethod
    def log_duration(duration_ns):
        """Use fractional microseconds and floating log2, then round ties to even."""
        return round(4 * log2(1 + duration_ns / 1000))

    def update(self, event: Event) -> None:
        if self._first_ts_ns is None:
            self._first_ts_ns = event.timestamp_ns
        self._last_ts_ns = event.timestamp_ns
        if event.op == Op.WRITE:
            self._n_writes += 1
            self._bytes_written += event.size_bytes

    def features(self) -> dict[str, int | float]:
        return {
            "num_writes": self._n_writes,
            "window_time_ns": self._last_ts_ns - self._first_ts_ns if self._first_ts_ns is not None else 0,
            "bytes_written": self._bytes_written,
        }

    def reset_window(self) -> None:
        self._first_ts_ns = None
        self._last_ts_ns = 0
        self._n_writes = self._bytes_written = 0


# Preserve the original tracker import for 16-column CSV users.
def __getattr__(name):
    if name == "ActivityTracker":
        from ..archive.trackers import ActivityTracker

        return ActivityTracker
    raise AttributeError(name)
