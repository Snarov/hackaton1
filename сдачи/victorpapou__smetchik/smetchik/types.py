from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Token:
    text: str
    score: float
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def cx(self) -> float:
        return (self.x1 + self.x2) / 2

    @property
    def cy(self) -> float:
        return (self.y1 + self.y2) / 2

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    def box(self, pad: int = 0) -> tuple[int, int, int, int]:
        return (int(self.x1) - pad, int(self.y1) - pad, int(self.x2) + pad, int(self.y2) + pad)


@dataclass
class VLine:
    x: float
    strength: float


@dataclass
class Layout:
    lines: list[float]
    strengths: list[float] = field(default_factory=list)

    def column_index(self, x: float) -> Optional[int]:
        for i in range(len(self.lines) - 1):
            if self.lines[i] <= x < self.lines[i + 1]:
                return i
        return None

    @property
    def left(self) -> float:
        return self.lines[0]

    @property
    def right(self) -> float:
        return self.lines[-1]

    def bounds(self, column: int) -> tuple[float, float]:
        return self.lines[column], self.lines[column + 1]


@dataclass
class VisualLine:
    y: float
    cells: dict[int, str]
    token_cells: dict[int, list[Token]]
    x1: float
    x2: float


@dataclass
class ParsedLine:
    y: float
    text: str
    pos: str
    mark: str
    unit_text: str
    qty_text: str
    units: list[str]
    qtys: list[float]
    row_start: bool
    centered: bool
    x1: float
    x2: float
    name_left_ratio: float = 0.0
