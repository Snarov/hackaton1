"""Offline PDF -> draft answer + local audit trail. No remote services."""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import re
from time import perf_counter

import numpy as np

from fields import DASHES, confirmed, pairs, unit_parts, quantities
from grid import deskew, pages
from ocr import Recognizer
from tables import read_table


@dataclass(frozen=True)
class Schema:
    kind: str
    name: int
    unit: int
    qty: int
    mark: int | None = None


def schema(rows):
    """Use the detected header and data types. Refuse unfamiliar templates."""
    headers = ["".join(c.text.lower().split()) for c in rows[0]]
    names = [i for i, h in enumerate(headers) if "наимен" in h]
    counts = [i for i, h in enumerate(headers) if "кол" in h]
    marks = [i for i, h in enumerate(headers) if "марк" in h or "тип" in h]
    if len(names) != 1 or len(counts) != 1:
        return
    name, qty = names[0], counts[0]
    if name + 1 >= qty:
        return
    unit = max(range(name+1, qty), key=lambda i: sum(bool(unit_parts(r[i].text)) for r in rows[1:]))
    if not any(unit_parts(r[unit].text) and quantities(r[qty].text) for r in rows[1:]):
        return
    if len(marks) == 1 and name < marks[0] < unit:
        return Schema("materials", name, unit, qty, marks[0])
    if "работ" in headers[name]:
        return Schema("works", name, unit, qty)


def raised_suffix(crop):
    """Test whether the ink at the right edge is above the baseline."""
    y, x = np.where(crop < 170)
    if len(y) == 0 or y.max() == y.min():
        return False
    height = y.max() - y.min()
    tail = y[x > x.max() - height * .22]
    return bool(len(tail) >= 4 and (tail.max() - y.min()) < height * .65)


def unit_choice(raw, second, retries=None):
    a, b = unit_parts(raw), unit_parts(second)
    if retries is not None:
        votes = Counter(unit_parts(s) for s in [raw, second, *(t for t, _ in retries)])
        powers = [u for u in votes if u and u[-1] in ("м2", "м3")]
        if len(powers) != 1 or votes[powers[0]] < 2:
            return ""
        return "/".join(powers[0])
    if a and b and a != b:
        return ""
    if a:
        return raw
    if b:
        return second
    return ""


def split_position(text):
    m = re.fullmatch(r"(\d+(?:\.\d+)+)\.?\s+([А-Яа-яЁёA-Za-z].*)", text)
    return m.groups() if m else ("", text)


def assemble(rows, page, form, checks, answer, audit, retries=None):
    parent = ""
    parent_index = None
    skip_consumables = False
    for i, row in enumerate(rows[1:], 1):
        raw_name = row[form.name].text.strip()
        raw_unit, raw_qty = row[form.unit].text, row[form.qty].text
        rec = {"row": i, "cells": [c.audit() for c in row], "status": "context"}
        audit.append(rec)
        if not any(c.crops for c in row):
            rec["status"] = "blank"
            continue
        if sum(bool(re.fullmatch(r"\d{1,2}", c.text)) for c in row) >= max(4, len(row)-2):
            rec["status"] = "column_numbers"
            continue
        name = raw_name.translate(DASHES)
        pos = row[form.name-1].text if form.name else ""
        if form.kind == "works":
            words = re.sub("[^а-я]", "", name.lower())
            if "потребн" in words and "кол" in words:
                skip_consumables, parent, parent_index = True, "", None
                rec["status"] = "consumables_title"
                continue
            if skip_consumables:
                if (not name.startswith("-") and quantities(pos)) or (name and not raw_qty and not raw_unit and not name.startswith("-")):
                    skip_consumables = False
                else:
                    rec["status"] = "consumables"
                    continue
            if name.startswith("-"):
                if not parent:
                    rec["status"] = "review_missing_parent"
                    continue
                name = parent + " " + name.lstrip("- ")
                rec["parent_row"] = parent_index
            elif name:
                parent, parent_index = name.rstrip(" :"), i
        else:
            embedded, name = split_position(name)
            pos = pos or embedded
        if not raw_qty and not raw_unit and not row[form.qty].crops:
            continue
        alt_unit, alt_qty = checks.get(i, (("", 0.), ("", 0.)))
        rec["second"] = {"unit": alt_unit, "qty": alt_qty}
        if not name or row[form.name].confidence < .5:
            rec["status"] = "review_name"
            continue
        if not confirmed([raw_qty, alt_qty[0]]):
            rec["status"] = "review_quantity"
            continue
        extra = (retries or {}).get(i)
        if extra is not None:
            rec["raised_suffix_readings"] = extra
        unit = unit_choice(raw_unit, alt_unit[0], extra)
        values = pairs(unit, raw_qty)
        if not values:
            rec["status"] = "empty_value" if all(not q for q in quantities(raw_qty)) else "review_unit"
            continue
        rec["status"] = "accepted"
        rec["indices"] = []
        for u, q in values:
            item = dict(page=page, name=name, unit=u, qty=q)
            if form.kind == "materials":
                mark = row[form.mark].text
                if i+1 < len(rows):
                    following = rows[i+1]
                    if following[form.mark].text and not any(c.crops for j,c in enumerate(following) if j != form.mark):
                        mark = (mark + " " + following[form.mark].text).strip()
                        rec["mark_continuation"] = i+1
                item.update(pos=pos, mark=mark)
            rec["indices"].append(len(answer))
            answer.append(item)


def verify(rows, form, rec):
    crops, keys = [], []
    for i, row in enumerate(rows[1:], 1):
        for j in (form.unit, form.qty):
            if len(row[j].crops) == 1:
                keys.append((i, j))
                crops.append(row[j].crops[0])
    readings = dict(zip(keys, rec(crops)))
    return {i: tuple(readings.get((i, j), ("", 0.)) for j in (form.unit, form.qty))
            for i in range(1, len(rows))}


def verify_powers(rows, form, checks, primary, second):
    pending, images = [], []
    for i, row in enumerate(rows[1:], 1):
        c = row[form.unit]
        other = checks[i][0][0]
        if len(c.crops) != 1 or not row[form.qty].text:
            continue
        if not any(u and u[-1] in ("м", "м2", "м3") for u in map(unit_parts, (c.text, other))):
            continue
        if raised_suffix(c.crops[0]):
            pending.append(i)
            for y, x in ((2, 10), (7, 20)):
                images.append(np.pad(c.crops[0], ((y, y), (x, x)), constant_values=255))
    a, b = primary(images), second(images)
    return {i: a[2*k:2*k+2] + b[2*k:2*k+2] for k,i in enumerate(pending)}


def solve(path, output):
    start = perf_counter()
    primary, second = Recognizer("small"), Recognizer("eslav")
    answer = {"materials": [], "works": []}
    output.mkdir(parents=True, exist_ok=True)
    summary = []
    with (output / "audit.jsonl").open("w", encoding="utf8") as trace:
        for number, gray in pages(path):
            t = perf_counter()
            im, angle = deskew(gray)
            detected = read_table(im, primary)
            log = {"page": number, "angle": angle, "type": "no_grid"}
            if detected:
                rows, turns = detected
                form = schema(rows)
                log.update(turns_ccw=turns, type="unknown_grid", header=[c.audit() for c in rows[0]])
                if form:
                    audit = []
                    checks = verify(rows, form, second)
                    retries = verify_powers(rows, form, checks, primary, second)
                    assemble(rows, number, form, checks, answer[form.kind], audit, retries)
                    log.update(type=form.kind, columns=vars(form), rows=audit)
            trace.write(json.dumps(log, ensure_ascii=False) + "\n")
            counts = Counter(r["status"] for r in log.get("rows", []))
            stats = dict(page=number, kind=log["type"], counts=counts, seconds=round(perf_counter()-t, 2))
            summary.append(stats)
            print(number, stats["kind"], dict(counts), stats["seconds"], flush=True)
    metrics = dict(pages=summary, rows={k: len(v) for k,v in answer.items()}, seconds=round(perf_counter()-start,2))
    for name, data in [("answer", answer), ("metrics", metrics)]:
        (output / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    print("rows", metrics["rows"], "seconds", metrics["seconds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--out", type=Path, default=Path("out/run"))
    args = parser.parse_args()
    solve(args.pdf, args.out)
