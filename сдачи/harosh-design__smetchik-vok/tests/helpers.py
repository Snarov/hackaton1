"""Синтетические таблицы для проверки сборки без OCR."""
from smetchik.tables import Cell, Table

VOR_COLS = ["num", "name", "unit", "qty"]
SPEC_COLS = ["pos", "name", "mark", "unit", "qty"]


def c(text: str = "", indent: float = 0.0, sup: str = "") -> Cell:
    return Cell(text=text, indent=indent, sup=sup, lines=[(text, 1.0)] if text else [])


def table(kind: str, rows: list[list], page: int = 1, cols: list[str] | None = None) -> Table:
    cols = cols or (VOR_COLS if kind == "vor" else SPEC_COLS)
    header = [c(name) for name in cols]
    body = [[x if isinstance(x, type(c())) else c(x) for x in r] for r in rows]
    return Table(page=page, kind=kind, xs=list(range(len(cols) + 1)), ys=list(range(len(rows) + 2)),
                 roles={name: i for i, name in enumerate(cols)}, header_rows=1, cells=[header] + body)
