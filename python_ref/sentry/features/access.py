"""Address and timing measurements for adjacent events within a window."""

from math import log2

from ..event import Event, Op
from ..tracker import FeatureTracker


def log_code(value: int) -> int:
    """Use four steps per doubling, with zero and one both encoded as zero."""
    return min(255, int(4 * log2(max(1, value))))


class AccessTracker(FeatureTracker):
    def __init__(self) -> None:
        self.reset_window()

    def reset_window(self) -> None:
        self._previous: Event | None = None
        self._sequential = self._backward = self._nonseq_writes = 0
        self._run = self._longest = 0
        self._zero_gaps = self._duration = self._max_gap = self._max_step = 0
        self._gap_widths = self._step_widths = 0

    def update(self, event: Event) -> None:
        prev = self._previous
        self._previous = event
        if prev is None:
            return

        # RanSMAP addresses are in 512-byte sectors, even for partial requests.
        step = event.lba - prev.lba
        sequential = step == (prev.size_bytes + 511) // 512
        self._sequential += sequential
        self._backward += step < 0
        self._nonseq_writes += event.op == Op.WRITE and not sequential
        self._run = self._run + 1 if sequential else 0
        self._longest = max(self._longest, self._run)
        self._max_step = max(self._max_step, abs(step))
        self._step_widths += abs(step).bit_length()

        if event.timestamp_ns < prev.timestamp_ns:
            raise ValueError("Events must be in timestamp order")
        gap = min(65535, (event.timestamp_ns - prev.timestamp_ns) // 1000)
        self._zero_gaps += gap == 0
        self._duration += gap
        self._max_gap = max(self._max_gap, gap)
        self._gap_widths += gap.bit_length()

    def features(self) -> dict[str, int]:
        return {
            "sequential_pairs": self._sequential,
            "backward_steps": self._backward,
            "longest_sequential_run_in_pairs": self._longest,
            "zero_gaps": self._zero_gaps,
            "nonsequential_writes": self._nonseq_writes,
            "gap_width_sum_scaled": self._gap_widths // 32,
            "step_width_sum_scaled": self._step_widths // 32,
            "log_max_gap": log_code(self._max_gap),
            "log_duration": log_code(self._duration),
            "log_max_step": log_code(self._max_step),
        }
