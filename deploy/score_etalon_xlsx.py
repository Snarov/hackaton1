"""Эталон автора (XLSX, листы «Материалы» и «Работы») → <задание>.json для калибровочного оценщика.

  python3 deploy/score_etalon_xlsx.py Эталон_1_СКУД.xlsx ЭТАЛОНЫ/1.json --title "Задание 1. СКУД"

В таблицах автора нет страниц, поэтому эталон пишется с match_page: false. Таблицы автора собраны
из DOCX, а не из PDF, и могут расходиться с документом (см. для-организаторов/задание-2-тендеры.md).
Только stdlib: XLSX читается как zip с XML.
"""

import argparse
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def sheets(path: Path) -> dict:
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = {}
    for sh in ET.fromstring(z.read("xl/workbook.xml")).find("m:sheets", NS):
        target = rels[sh.get(f"{{{NS['r']}}}id")].lstrip("/")
        root = ET.fromstring(z.read(target if target.startswith("xl/") else "xl/" + target))
        rows = []
        for row in root.iter(f"{{{NS['m']}}}row"):
            cells = {}
            for c in row.findall("m:c", NS):
                col = re.match(r"[A-Z]+", c.get("r")).group()
                v = c.find("m:v", NS)
                if c.get("t") == "s":
                    val = shared[int(v.text)]
                elif c.get("t") == "inlineStr":
                    val = "".join(t.text or "" for t in c.iter(f"{{{NS['m']}}}t"))
                else:
                    val = v.text if v is not None else ""
                cells[col] = val
            rows.append(cells)
        out[sh.get("name")] = rows
    return out


def table(rows: list) -> list:
    """Строки листа как словари по шапке (первая строка), шапка — в нижнем регистре."""
    head = {col: (v or "").strip().lower() for col, v in rows[0].items()}
    return [{head[c]: (v or "").strip() for c, v in r.items() if c in head} for r in rows[1:] if any(r.values())]


def pick(row: dict, *names: str) -> str:
    for n in names:
        for k, v in row.items():
            if k.startswith(n):
                return v
    return ""


def to_qty(s: str):
    try:
        return float(str(s).replace(",", ".").replace(" ", ""))
    except ValueError:
        return None


def convert(path: Path) -> dict:
    sh = sheets(path)
    et = {"match_page": False, "materials": [], "works": []}
    for cat, sheet in (("materials", "Материалы"), ("works", "Работы")):
        for r in table(sh.get(sheet, [{}])):
            name, qty = pick(r, "наименование"), to_qty(pick(r, "кол"))
            if not name or qty is None:
                continue
            row = {"name": name, "unit": pick(r, "ед"), "qty": qty}
            if cat == "materials":
                row["pos"], row["mark"] = pick(r, "позиц"), pick(r, "марка")
            et[cat].append(row)
    return et


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("xlsx")
    p.add_argument("out")
    p.add_argument("--title", default="")
    a = p.parse_args()
    et = convert(Path(a.xlsx))
    if a.title:
        et = {"title": a.title, **et}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(et, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{a.out}: материалов {len(et['materials'])}, работ {len(et['works'])}")


if __name__ == "__main__":
    main()
