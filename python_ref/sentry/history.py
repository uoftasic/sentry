"""Per-stream history shared by TinyTapeout and Full.

First window seeds means exactly and deviations at zero. Later windows
move by ceil(abs(delta)/64) fixed-point LSBs, including for negative deltas.
Deviation targets the absolute residual AFTER updating the mean. Round
nonnegative outputs half up for inference only. Never feed rounding back.
"""

SHIFT = 6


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
