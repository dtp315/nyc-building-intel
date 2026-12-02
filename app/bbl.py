"""BBL (Borough-Block-Lot) helpers.

A BBL is NYC's unique ID for a tax lot: 1 digit borough + 5 digit block + 4 digit lot.
Example: 1008600001 -> Manhattan, block 860, lot 1.
It's the join key that ties every city dataset in this app together.
"""

from __future__ import annotations

from dataclasses import dataclass

BOROUGHS = {
    1: ("Manhattan", "MN"),
    2: ("Bronx", "BX"),
    3: ("Brooklyn", "BK"),
    4: ("Queens", "QN"),
    5: ("Staten Island", "SI"),
}


class InvalidBBL(ValueError):
    pass


@dataclass(frozen=True)
class BBL:
    borough: int
    block: int
    lot: int

    @classmethod
    def parse(cls, raw: str | int) -> "BBL":
        text = str(raw).strip().split(".")[0]  # some datasets store "1008600001.00000000"
        text = text.replace("-", "").replace(" ", "")
        if not text.isdigit() or len(text) != 10:
            raise InvalidBBL(f"BBL must be 10 digits, got {raw!r}")
        borough, block, lot = int(text[0]), int(text[1:6]), int(text[6:])
        if borough not in BOROUGHS:
            raise InvalidBBL(f"Borough digit must be 1-5, got {borough}")
        if block == 0:
            raise InvalidBBL("Block cannot be 0")
        return cls(borough, block, lot)

    def __str__(self) -> str:
        return f"{self.borough}{self.block:05d}{self.lot:04d}"

    @property
    def borough_name(self) -> str:
        return BOROUGHS[self.borough][0]

    @property
    def borough_code(self) -> str:
        return BOROUGHS[self.borough][1]
