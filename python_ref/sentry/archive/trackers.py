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


if __name__ == "__main__":
    from ..event import Event

    tracker = RewriteTracker(max_lba=100, num_regions=4, rotation_events=3)
    test_events = (
        Event(Op.READ, 0, 10, 1),
        Event(Op.WRITE, 1, 10, 1),  # Current-bitmap hit.
        Event(Op.OTHER, 2, 90, 1),  # Rotates current into previous.
        Event(Op.WRITE, 3, 10, 1),  # Previous-bitmap hit.
        Event(Op.WRITE, 4, 60, 1),  # Different-region miss.
        Event(Op.OTHER, 5, 0, 1),   # Second rotation expires the read.
        Event(Op.WRITE, 6, 10, 1),  # Expired-region miss.
    )

    for event in test_events:
        tracker.update(event)
        print(
            f"op={event.op.name}, lba={event.lba}, "
            f"current={tracker.current_bitmap:04b}, "
            f"previous={tracker.previous_bitmap:04b}, "
            f"features={tracker.features()}"
        )

    assert tracker.features() == {
        "read_then_write_count": 2,
        "read_then_write_fraction": 0.5,
    }
    tracker.reset_window()
    assert tracker.features() == {
        "read_then_write_count": 0,
        "read_then_write_fraction": 0.0,
    }
    print("RewriteTracker tests passed")
