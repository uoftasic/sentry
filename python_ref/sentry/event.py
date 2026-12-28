from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class Op(IntEnum):
    READ = 0
    WRITE = 1
    DEALLOCATE = 2
    OTHER = 3


@dataclass(frozen=True, slots=True)
class Event:
    """Decoded request in capture order. LBA is the starting block address.

    Both profiles use op, timestamp in ns and LBA. Full also needs request
    length in bytes and normalized write entropy [0, 1] or a byte sample.
    RanSMAP replay uses one-byte size units without rescaling addresses.
    """

    op: Op
    timestamp_ns: int
    lba: int
    block_count: int
    entropy: float | None = None
    data_sample: bytes | None = None
    logical_block_size_bytes: int = 512

    @property
    def size_bytes(self) -> int:
        return self.block_count * self.logical_block_size_bytes
