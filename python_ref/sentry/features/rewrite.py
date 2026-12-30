from __future__ import annotations

from ..event import Event, Op
from ..tracker import FeatureTracker


class ReadHistory(FeatureTracker):
    """Both profiles count writes hitting either 32-bit starting-LBA read mask.

    Process the op before rotating every 32 events (all ops). Hits never
    consume bits. Both masks and rotation phase persist across windows.
    Only the hit count resets.
    """

    def __init__(
        self,
        max_lba: int,
        num_regions: int = 32,
        rotation_events: int = 32,
    ) -> None:
        if max_lba <= 0:
            raise ValueError("max_lba must be positive")
        if num_regions <= 0:
            raise ValueError("num_regions must be positive")
        if rotation_events <= 0:
            raise ValueError("rotation_events must be positive")

        self.max_lba = max_lba
        self.num_regions = num_regions
        self.rotation_events = rotation_events
        self.current_bitmap = 0
        self.previous_bitmap = 0
        self.events_since_rotation = 0
        self.reset_window()

    def update(self, event: Event) -> None:
        """Record reads, detect matching writes, and rotate read history."""
        region = min(
            max(event.lba, 0) * self.num_regions // self.max_lba,
            self.num_regions - 1,
        )
        region_bit = 1 << region

        if event.op == Op.READ:
            self.current_bitmap |= region_bit
        elif event.op == Op.WRITE:
            if (self.current_bitmap | self.previous_bitmap) & region_bit:
                self._recent_read_write_count += 1

        self.events_since_rotation += 1
        if self.events_since_rotation == self.rotation_events:
            self.previous_bitmap = self.current_bitmap
            self.current_bitmap = 0
            self.events_since_rotation = 0

    def features(self) -> dict[str, int | float]:
        return {"read_then_write_count": self._recent_read_write_count}

    def reset_window(self) -> None:
        self._recent_read_write_count = 0
