from __future__ import annotations

from math import log2

from ..event import Event
from ..tracker import FeatureTracker


class RequestSizeTracker(FeatureTracker):
    """Full only. Sum bytes across all ops, then truncate the average (>> 7).

    Reset sum and count per window. Total bytes are an intermediate also
    exported for legacy use. Only log-size deviation reaches the trees.
    """

    def __init__(self) -> None:
        """Initialize request-size accumulators."""
        self.reset_window()

    @staticmethod
    def log_size(avg_bytes):
        """Keep fractional 512-byte units through log2, then round ties to even."""
        return round(8 * log2(1 + avg_bytes / 512))

    def update(self, event: Event) -> None:
        """Accumulate request sizes."""
        self._n_events += 1
        self._total_bytes += event.size_bytes

    def features(self) -> dict[str, int | float]:
        """Return total and average request size."""
        avg_bytes = self._total_bytes // self._n_events if self._n_events else 0

        return {
            "total_request_bytes": self._total_bytes,
            "avg_request_bytes": avg_bytes,
        }

    def reset_window(self) -> None:
        """Clear per-window request-size state."""
        self._n_events = 0
        self._total_bytes = 0