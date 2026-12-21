from __future__ import annotations

import re
import unicodedata
from statistics import median

from rapidfuzz import fuzz

from .columns import column_map
from .types import Layout, ParsedLine, Token, VisualLine
from .units import parse_quantities, split_units


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip()


def strip_leading_pos(text: str) -> tuple[str, str]:
    match = re.match(r"^\s*(\d+(?:\.\d+)+)[\s,.;-]*(.*)$", text)
    if match:
        return match.group(1), clean_text(match.group(2))
    return "", clean_text(text)


def group_visual_lines(tokens: list[Token], layout: Layout, body_end: float, horizontal_lines: list[float] | None = None) -> list[VisualLine]:
    inner = [token for token in tokens if layout.left - 3 <= token.cx <= layout.right + 3 and token.cy < body_end]
    inner.sort(key=lambda token: (token.cy, token.cx))
    if not inner:
        return []

    # Text-center clustering is deliberately used instead of hard assignment
    # to horizontal bands.  Scan distortion sometimes makes a border locally
    # invisible to morphology; one missing border must not merge several
    # logical rows.  Continuations split by this clustering are glued back by
    # the row assembler.
    heights = [token.height for token in inner if token.height > 5]
    threshold = max(18.0, (median(heights) if heights else 45.0) * 0.46)
    groups: list[list[Token]] = []
    centers: list[float] = []
    for token in inner:
        if not groups or abs(token.cy - centers[-1]) > threshold:
            groups.append([token])
            centers.append(token.cy)
        else:
            groups[-1].append(token)
            centers[-1] = sum(item.cy for item in groups[-1]) / len(groups[-1])

    result: list[VisualLine] = []
    for group in groups:
        cells: dict[int, list[Token]] = {}
        for token in sorted(group, key=lambda item: item.cx):
            column = layout.column_index(token.cx)
            if column is not None:
                cells.setdefault(column, []).append(token)
        text_cells = {column: clean_text(" ".join(item.text for item in items)) for column, items in cells.items()}
        result.append(
            VisualLine(
                y=sum(item.cy for item in group) / len(group),
                cells=text_cells,
                token_cells=cells,
                x1=min(item.x1 for item in group),
                x2=max(item.x2 for item in group),
            )
        )
    return result


def parse_lines(visual_lines: list[VisualLine], layout: Layout, page_type: str, mapping: dict[str, int] | None = None) -> list[ParsedLine]:
    mapping = mapping or column_map(page_type)
    result: list[ParsedLine] = []
    name_col = mapping["name"]
    name_left, name_right = layout.bounds(name_col)
    name_width = max(1.0, name_right - name_left)
    for line in visual_lines:
        raw_name = line.cells.get(name_col, "")
        pos, name = strip_leading_pos(raw_name)
        pos_cell = clean_text(line.cells.get(mapping.get("pos", -1), ""))
        if pos_cell and re.fullmatch(r"\d+(?:\.\d+)?", pos_cell):
            pos = pos_cell
        mark = clean_text(line.cells.get(mapping.get("mark", -1), "")) if "mark" in mapping else ""
        unit_text = clean_text(line.cells.get(mapping["unit"], ""))
        qty_text = clean_text(line.cells.get(mapping["qty"], ""))
        units = split_units(unit_text)
        quantities = parse_quantities(qty_text)
        name_tokens = line.token_cells.get(name_col, [])
        if name_tokens:
            center = sum(token.cx for token in name_tokens) / len(name_tokens)
            centered = abs(center - (name_left + name_right) / 2) < name_width * 0.20
            name_left_ratio = (min(token.x1 for token in name_tokens) - name_left) / name_width
        else:
            centered = False
            name_left_ratio = 0.0
        row_start = bool(pos or re.fullmatch(r"\d{1,2}", pos_cell or ""))
        result.append(
            ParsedLine(
                y=line.y,
                text=name,
                pos=pos,
                mark=mark,
                unit_text=unit_text,
                qty_text=qty_text,
                units=units,
                qtys=quantities,
                row_start=row_start,
                centered=centered,
                x1=line.x1,
                x2=line.x2,
                name_left_ratio=name_left_ratio,
            )
        )
    return result


def _norm_words(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().replace("ё", "е")
    text = re.sub(r"[^0-9a-zа-я]+", " ", text)
    return " ".join(text.split())


def _similar(text: str, phrase: str) -> float:
    return float(fuzz.partial_ratio(_norm_words(phrase), _norm_words(text)))


def _is_requirements_heading(text: str) -> bool:
    return _similar(text, "потребное количество") >= 78 or _similar(text, "потребное кол во") >= 78


def _is_column_number_line(line: ParsedLine) -> bool:
    combined = " ".join([line.text, line.mark, line.unit_text, line.qty_text])
    return bool(re.search(r"\d", combined)) and not re.search(r"[A-Za-zА-Яа-я]", combined)


def _is_section(line: ParsedLine) -> bool:
    text = clean_text(line.text)
    if not text or text.startswith(("-", "–", "—")):
        return False
    # A numbered grid row is an item start even when its short text happens to
    # be optically centered; section headers never have an item number.
    if line.row_start:
        return False
    words = text.split()
    letters = re.sub(r"[^A-Za-zА-Яа-я]", "", text)
    upper_ratio = (sum(1 for char in letters if char.isupper()) / len(letters)) if letters else 0.0
    if upper_ratio > 0.65 and len(words) <= 12:
        return True
    # OCR sometimes duplicates a neighboring quantity into the band of a
    # section header.  Such noise must not make the header a data row, but a
    # lowercase continuation with an accidental quantity is still a continuation.
    if line.units or line.qtys:
        return False
    # Centered GOST section titles start far from the left edge of the name
    # column.  Long left-aligned continuations may optically end near the
    # center, so the left edge is a much safer geometric cue than text center.
    if len(words) <= 9 and line.name_left_ratio > 0.12:
        return True
    return False


def _append_text(base: str, addition: str) -> str:
    addition = clean_text(addition)
    if not addition:
        return clean_text(base)
    if not base:
        return addition
    return clean_text(base + " " + addition.lstrip("-–— "))


def _strip_dash(text: str) -> str:
    return clean_text(re.sub(r"^[-–—]+\s*", "", text))


def assemble_rows(lines: list[ParsedLine], page_type: str, page_number: int) -> list[dict]:
    output: list[dict] = []
    pending_prefix: list[str] = []
    pending_pos = ""
    pending_mark = ""
    last_parent = ""
    in_requirements = False
    current_indices: list[int] = []

    def reset_context() -> None:
        nonlocal pending_prefix, pending_pos, pending_mark, last_parent, current_indices
        pending_prefix = []
        pending_pos = ""
        pending_mark = ""
        last_parent = ""
        current_indices = []

    for line in lines:
        text = clean_text(line.text)
        if not text and not line.qtys:
            continue
        if _is_column_number_line(line):
            continue
        if _is_requirements_heading(text):
            in_requirements = True
            reset_context()
            continue
        if _is_section(line):
            in_requirements = False
            reset_context()
            continue

        valid = bool(line.units and line.qtys and text)
        starts_dash = text.startswith(("-", "–", "—"))

        if valid:
            name = text
            pos = line.pos
            mark = line.mark or ""
            if page_type == "vor" and not line.row_start and last_parent:
                name = _append_text(last_parent, _strip_dash(name))
            elif pending_prefix and (page_type == "spec" or not starts_dash):
                name = _append_text(" ".join(pending_prefix), name)
                if not pos:
                    pos = pending_pos
                if pending_mark:
                    mark = clean_text((pending_mark + " " + mark).strip())

            current_indices = []
            if not in_requirements:
                units = line.units
                quantities = line.qtys
                if len(units) == 1 and len(quantities) > 1:
                    units = units * len(quantities)
                for unit, qty in zip(units, quantities):
                    row = {"page": page_number, "name": clean_text(name), "unit": unit, "qty": qty}
                    if page_type == "spec":
                        row["pos"] = pos
                        row["mark"] = mark
                    output.append(row)
                    current_indices.append(len(output) - 1)
            if page_type == "vor" and line.row_start:
                last_parent = clean_text(name)
            pending_prefix = []
            pending_pos = ""
            pending_mark = ""
            continue

        # Rows without both unit and quantity are either starts of logical
        # items or continuations.  A numbered start is kept as a prefix: in
        # specifications the unit/quantity often appears on the next grid row.
        if line.row_start:
            if text:
                if page_type == "vor":
                    last_parent = clean_text(text)
                pending_prefix = [text]
                pending_pos = line.pos
                pending_mark = line.mark or ""
            current_indices = []
        elif current_indices and text:
            # Long names continue on the next ruled row.  Only the rows created
            # for the current logical item are extended; for a split double
            # unit this deliberately means all of its copies and nothing else.
            for index in current_indices:
                output[index]["name"] = _append_text(output[index]["name"], text)
        elif text and len(text.split()) > 1:
            pending_prefix.append(text)
            current_indices = []
        else:
            current_indices = []

    if page_type == "spec":
        # Stable output shape: positional number first, even when absent.
        for row in output:
            row.setdefault("pos", "")
            row.setdefault("mark", "")
    return output
