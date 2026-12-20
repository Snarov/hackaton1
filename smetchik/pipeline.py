"""Конвейер разбора: PDF → листы → тип листа → (далее: таблицы, строки, ответ)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import cv2

from .classify import classify
from .pages import Page, prepare, render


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


def run(pdf_path: str) -> dict:
    dbg = debug_dir()
    pages = []
    for i, raw in enumerate(render(pdf_path), 1):
        page = prepare(i, raw)
        classify(page)
        if dbg:
            dump_page(dbg, page)
        pages.append(page)
    return {"materials": [], "works": []}
