"""Both models count distinct starting LBA regions across all operations.

Use one bit per region. Clear all bits after each window. Scale by four
before updating history. Request length never expands the mask.
"""

from ..tracker import FeatureTracker


class RegionTracker(FeatureTracker):
    def __init__(self, max_lba, num_regions=32):
        if max_lba <= 0 or num_regions <= 0 or max_lba % num_regions:
            raise ValueError("max_lba must divide into equal, nonempty regions")
        self.max_lba = max_lba
        self.region_width = max_lba // num_regions
        self.reset_window()

    def update(self, event):
        if not 0 <= event.lba < self.max_lba:
            raise ValueError("Starting LBA outside device range")
        self.mask |= 1 << (event.lba // self.region_width)

    def features(self):
        return {"lba_regions_touched": self.mask.bit_count()}

    def reset_window(self):
        self.mask = 0


def __getattr__(name):
    if name == "LBATracker":
        from ..archive.lba import LBATracker

        return LBATracker
    raise AttributeError(name)


if __name__ == "__main__":
    from runpy import run_module

    run_module("sentry.archive.lba", run_name="__main__")
