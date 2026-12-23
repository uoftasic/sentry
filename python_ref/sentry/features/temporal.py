"""Measure how much elapsed time falls in one part of the trace within one window."""

from ..tracker import FeatureTracker


class TemporalTracker(FeatureTracker):
    def __init__(self):
        self.reset_window()

    def reset_window(self):
        self.first = self.last = None
        self.group_time = self.longest = self.index = 0

    def update(self, event):
        if self.first is None:
            self.first = event.timestamp_ns
        if self.index % 16 == 0:
            self.group_time = 0
        if self.last is not None:
            self.group_time += event.timestamp_ns - self.last
        self.last = event.timestamp_ns
        self.longest = max(self.longest, self.group_time)
        self.index += 1

    def features(self):
        duration = self.last - self.first if self.first is not None else 0
        return {
            "time_concentration": (
                round(128 * self.longest / duration) if duration else 0
            ),
        }
