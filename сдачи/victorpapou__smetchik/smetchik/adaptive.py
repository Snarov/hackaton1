"""Adaptive table understanding for unfamiliar GOST forms.

The primary pipeline recognizes the two exact frame shapes of the reference
documentation.  Other project documentation keeps the same idea — a ruled
table with a header row — but varies the number of columns, their widths and
the exact wording of the headings.  This module reads the header row itself
and assigns column roles from what is written there instead of relying on
fixed proportions, so any similarly ruled form can be parsed.
"""

from __future__ import annotations

from rapidfuzz import fuzz

from .types import Layout, VLine, VisualLine


def _norm(text: str) -> str:
    import re
    import unicodedata

    text = unicodedata.normalize("NFKC", text).lower().replace("ё", "е")
    text = re.sub(r"[^0-9a-zа-я]+", " ", text)
    return " ".join(text.split())


# Role keyword phrases, ordered from most to least specific.  Matching is
# fuzzy because scan OCR mangles short header words particularly badly.
ROLE_PHRASES: dict[str, list[str]] = {
    "qty": ["кол во", "количество", "кол", "количество шт"],
    "unit": ["единица измерения", "ед изм", "единица", "изм", "ед"],
    "name": ["наименование"],
    "mark": ["тип марка", "марка", "гост", "обозначение", "тип"],
    "pos": ["поз", "пп", "номер позиции"],
}

# Short words need an exact-ish hit, long ones tolerate OCR noise.
def _phrase_hit(text: str, phrase: str) -> float:
    if not text or not phrase:
        return 0.0
    if len(phrase) <= 3:
        # short tokens («ед», «кол», «пп») only match as whole words
        words = text.split()
        return 100.0 if phrase in words else 0.0
    return float(fuzz.partial_ratio(phrase, text))


def adaptive_layout(lines: list[VLine], min_lines: int = 4) -> Layout | None:
    """Build a layout from whatever long vertical rulings the page has.

    Table frames are the longest lines on the page; stamp and caption rulings
    are shorter, so weak lines are dropped relative to the strongest one.
    """
    if len(lines) < min_lines:
        return None
    strongest = max(line.strength for line in lines) or 1.0
    kept = [line for line in lines if line.strength >= strongest * 0.35]
    if len(kept) < min_lines:
        kept = sorted(lines, key=lambda line: line.strength, reverse=True)[:max(min_lines, 4)]
        kept.sort(key=lambda line: line.x)
    kept.sort(key=lambda line: line.x)
    xs = [float(line.x) for line in kept]
    # discard implausibly narrow slivers: real columns are at least a few
    # percent of the table width, slivers come from doubled line detection
    total = xs[-1] - xs[0]
    if total <= 0:
        return None
    filtered_lines = [kept[0]]
    for line, prev_x in zip(kept[1:], xs):
        if (float(line.x) - prev_x) / total >= 0.02:
            filtered_lines.append(line)
    if len(filtered_lines) < min_lines:
        return None
    return Layout(lines=[float(line.x) for line in filtered_lines],
                  strengths=[line.strength for line in filtered_lines])


def detect_roles(visual_lines: list[VisualLine], layout: Layout, head_rows: int = 5) -> dict[str, int] | None:
    """Assign column roles by reading the table header cells.

    The header of a ruled form may span several visual lines, so the first few
    lines are aggregated per column.  Data rows below rarely contain header
    vocabulary, so aggregation does not mislead the matcher.  Every role is
    given to at most one column, and a column takes at most one role.
    """
    ncols = len(layout.lines) - 1
    if ncols < 3 or not visual_lines:
        return None
    column_text: dict[int, str] = {}
    for line in visual_lines[:head_rows]:
        for col, text in line.cells.items():
            if 0 <= col < ncols and text:
                column_text[col] = (column_text.get(col, "") + " " + text).strip()

    # score every (role, column) pair
    candidates: list[tuple[float, str, int]] = []
    for col, raw in column_text.items():
        text = _norm(raw)
        if not text:
            continue
        for role, phrases in ROLE_PHRASES.items():
            best = max((_phrase_hit(text, phrase) for phrase in phrases), default=0.0)
            if best >= 70.0:
                candidates.append((best, role, col))

    candidates.sort(reverse=True)
    roles: dict[str, int] = {}
    used_cols: set[int] = set()
    for score, role, col in candidates:
        if role in roles or col in used_cols:
            continue
        roles[role] = col
        used_cols.add(col)

    if not {"name", "unit", "qty"} <= set(roles):
        return None
    # sanity: the name column must sit left of unit and quantity on a normal form
    if not (roles["name"] < roles["unit"] <= roles["qty"] or roles["name"] < roles["qty"]):
        return None
    return roles


def infer_page_type(roles: dict[str, int]) -> str:
    """Specification frames carry a mark/designation column; work volume
    frames do not.  When the header was read successfully this is reliable."""
    return "spec" if "mark" in roles else "vor"


def layout_signature(layout: Layout) -> tuple[float, ...]:
    """Normalized column-width proportions.  Continuation pages of the same
    form share the ruling geometry, so this fingerprint identifies the form
    across a document independent of scan scale."""
    xs = layout.lines
    total = xs[-1] - xs[0]
    if total <= 0:
        return ()
    return tuple(round((b - a) / total, 3) for a, b in zip(xs, xs[1:]))


def match_signature(sig: tuple[float, ...], other: tuple[float, ...], tolerance: float = 0.03) -> bool:
    if not sig or len(sig) != len(other):
        return False
    return all(abs(a - b) <= tolerance for a, b in zip(sig, other))
