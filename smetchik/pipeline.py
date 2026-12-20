"""Конвейер разбора: PDF → листы → тип листа → (далее: таблицы, строки, ответ)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import cv2

from .assemble import Report, assemble_materials, assemble_works
from .classify import classify
from .pages import Page, prepare, render
from .tables import Table, find_table


def debug_dir() -> Path | None:
    d = os.environ.get("SMETCHIK_DEBUG")
    if not d:
        return None
    p = Path(d)
    p.mkdir(parents=True, exist_ok=True)
    return p


def dump_page(dbg: Path, page: Page) -> None:
    img = cv2.cvtColor(page.image, cv2.COLOR_GRAY2BGR)
    for ln in page.lines:
        cv2.polylines(img, [ln.box.astype(int)], True, (0, 0, 255), 2)
    cv2.imwrite(str(dbg / f"page{page.number:02d}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 70])
    with open(dbg / f"page{page.number:02d}.json", "w", encoding="utf-8") as f:
        json.dump({
            "page": page.number, "rotation": page.rotation, "skew": round(page.skew, 3),
            "kind": page.kind, "kind_scores": page.kind_scores,
            "lines": [{"box": [round(ln.x0), round(ln.y0), round(ln.x1), round(ln.y1)],
                       "text": ln.text, "score": round(ln.score, 3)} for ln in page.lines],
        }, f, ensure_ascii=False, indent=1)


def dump_table(dbg: Path, page: Page, table: Table) -> None:
    img = cv2.cvtColor(page.image, cv2.COLOR_GRAY2BGR)
    for x in table.xs:
        cv2.line(img, (x, table.ys[0]), (x, table.ys[-1]), (255, 0, 0), 3)
    for y in table.ys:
        cv2.line(img, (table.xs[0], y), (table.xs[-1], y), (0, 160, 0), 3)
    cv2.imwrite(str(dbg / f"table{page.number:02d}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 70])
    names = [table.role_of(c) or f"c{c}" for c in range(table.n_cols)]
    with open(dbg / f"table{page.number:02d}.tsv", "w", encoding="utf-8") as f:
        f.write("row\t" + "\t".join(names) + "\n")
        for r, row in enumerate(table.cells):
            mark = "H" if r < table.header_rows else str(r)
            f.write(mark + "\t" + "\t".join(
                f"{c.text.replace(chr(10), ' / ')}" + (f" ^{c.sup}" if c.sup else "") + (f" ({c.score:.2f}{'' if c.source != 'tesseract' else ' T'})" if c.text else "")
                for c in row) + "\n")


def run(pdf_path: str) -> dict:
    dbg = debug_dir()
    pages = []
    for i, raw in enumerate(render(pdf_path), 1):
        page = prepare(i, raw)
        classify(page)
        if dbg:
            dump_page(dbg, page)
        pages.append(page)
    tables = []
    for page in pages:
        if page.kind == "other":
            continue
        table = find_table(page)
        if table is None:
            continue
        if dbg:
            dump_table(dbg, page, table)
        tables.append(table)
    report = Report()
    materials = assemble_materials(tables, report)
    works = assemble_works(tables, report)
    if dbg:
        with open(dbg / "report.json", "w", encoding="utf-8") as f:
            json.dump(report.items, f, ensure_ascii=False, indent=1)
    return {"materials": materials, "works": works, "_report": report.items}
