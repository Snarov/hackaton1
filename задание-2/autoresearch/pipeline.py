"""Разборщик тендерного PDF. Этот файл правит агент в цикле autoresearch.

Запуск: python pipeline.py <doc.pdf> <out.json>
Вывод: {"materials": [...], "works": [...], "needed": [...]}
  materials: pos, name, mark, unit, qty, page
  works:     section, num, name, unit, qty, page
  needed:    section, name, unit, qty, page   (раздел «Потребное кол-во» ВОР)
page — номер страницы PDF, с 1.
"""

import json
import os
import re
import sys

import pymupdf
import tesserocr
from PIL import Image

TESSDATA = os.environ.get("TESSDATA_PREFIX", "")
DPI = 200

UNIT_RE = r"(км\.?\s?каб|км\.?\s?тр|км\.?\s?ленты|км|м2|м3|м²|м³|м|шт\.?|кг|участок|стр\.?\s?дл|компл\.?)"
LINE_RE = re.compile(r"^(?P<name>.*?\S)\s+" + UNIT_RE + r"\s+(?P<qty>\d+(?:[.,]\d+)?)\s*\S{0,3}$", re.I)


def render(page):
    pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def orient(img):
    with tesserocr.PyTessBaseAPI(path=TESSDATA, lang="osd", psm=tesserocr.PSM.OSD_ONLY) as api:
        api.SetImage(img)
        info = api.DetectOrientationScript()
    deg = (info or {}).get("orient_deg", 0) or 0
    return img.rotate(deg, expand=True) if deg else img


def ocr(img):
    with tesserocr.PyTessBaseAPI(path=TESSDATA, lang="rus+eng", psm=tesserocr.PSM.SINGLE_BLOCK) as api:
        api.SetImage(img)
        return api.GetUTF8Text()


def parse_lines(text):
    rows = []
    for line in text.splitlines():
        line = line.strip()
        m = LINE_RE.match(line)
        if not m:
            continue
        rows.append({"name": m.group("name").strip(" -–|"), "unit": m.group(2), "qty": float(m.group("qty").replace(",", "."))})
    return rows


def main(pdf_path, out_path):
    doc = pymupdf.open(pdf_path)
    result = {"materials": [], "works": [], "needed": []}
    for i, page in enumerate(doc, start=1):
        text = ocr(orient(render(page)))
        low = text.lower()
        rows = parse_lines(text)
        if "наименование работ" in low:
            for r in rows:
                result["works"].append({"section": "", "num": "", **r, "page": i})
        elif "техническая характеристика" in low or "спецификация" in low:
            for r in rows:
                m = re.match(r"^(\d+\.\d+)\s+(.*)$", r["name"])
                pos, name = (m.group(1), m.group(2)) if m else ("", r["name"])
                result["materials"].append({"pos": pos, "name": name, "mark": "", "unit": r["unit"], "qty": r["qty"], "page": i})
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
