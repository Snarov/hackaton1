from __future__ import annotations

from .types import Layout, Token

VOR_COLUMNS = {"pos": 0, "name": 1, "unit": 2, "qty": 3, "remark": 4}
SPEC_COLUMNS = {"pos": 0, "name": 1, "mark": 2, "code": 3, "supplier": 4, "unit": 5, "qty": 6, "mass": 7, "note": 8}


def expected_line_count(page_type: str) -> int:
    return 6 if page_type == "vor" else 10


def column_map(page_type: str) -> dict[str, int]:
    return dict(VOR_COLUMNS if page_type == "vor" else SPEC_COLUMNS)


def token_column(token: Token, layout: Layout) -> int | None:
    return layout.column_index(token.cx)
