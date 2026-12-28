"""Extra per-window counters and fractions for the original CSV and NPZ layout."""

from ..event import Op
from ..features.activity import WindowActivity
from ..features.rewrite import ReadHistory
from .lba import LBATracker


class ActivityTracker(WindowActivity):
    """Add read bytes and the fraction of events that are writes."""

    def update(self, event):
        super().update(event)
        self._n_events += 1
        if event.op == Op.READ:
            self._bytes_read += event.size_bytes

    def features(self):
        return {
            **super().features(),
            "bytes_read": self._bytes_read,
            "write_fraction": self._n_writes / self._n_events if self._n_events else 0.0,
        }

    def reset_window(self):
        super().reset_window()
        self._n_events = self._bytes_read = 0


class RewriteTracker(ReadHistory):
    """Add the fraction of writes that hit recent reads."""

    def update(self, event):
        super().update(event)
        if event.op == Op.WRITE:
            self._write_count += 1

    def features(self):
        return {
            **super().features(),
            "read_then_write_fraction": (
                self._recent_read_write_count / self._write_count if self._write_count else 0.0
            ),
        }

    def reset_window(self):
        super().reset_window()
        self._write_count = 0
