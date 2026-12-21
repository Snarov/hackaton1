"""Offline PDF -> draft answer + local audit trail. No remote services."""
import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import re
from time import perf_counter

import cv2
import numpy as np

from fields import DASHES, confirmed, pairs, unit_parts, quantities
from grid import deskew, pages
from ocr import Recognizer
from tables import make_crops, read_tables
from layout import compatible, header_hint, proportions, schema
from links import continuations, load_model

LINKER = load_model()


def raised_suffix(crop):
    """Test whether the ink at the right edge is above the baseline."""
    y, x = np.where(crop < 170)
    if len(y) == 0 or y.max() == y.min():
        return False
    height = y.max() - y.min()
    tail = y[x > x.max() - height * .22]
    return bool(len(tail) >= 4 and (tail.max() - y.min()) < height * .65)


def unit_choice(raw, second, retries=None, *, raised=False):
    a, b = unit_parts(raw), unit_parts(second)
    if retries is not None:
        votes = Counter(unit_parts(s) for s in [raw, second, *(t for t, _ in retries)])
        powers = [u for u in votes if u and u[-1] in ("м2", "м3")]
        if len(powers) != 1 or votes[powers[0]] < 2:
            return ""
        choice = powers[0]
        half = (len(retries)+1)//2
        readers = [{u, *(unit_parts(t) for t,_ in batch)} for u,batch in
                   ((a, retries[:half]), (b, retries[half:]))]
        if not raised and not all(choice in reader for reader in readers):
            return ""
        if any(u and u != choice and u != (*choice[:-1], "м") for u in (a,b)):
            return ""
        return "/".join(choice)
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
    for i, row in enumerate(rows[form.header_count:], form.header_count):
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
        pos = row[form.pos].text if form.pos is not None else ""
        if re.match(r"^(?:итого|всего|в\s*т\.?\s*ч\.?|в том числе)(?:\s|:|$)", name, re.I):
            rec["status"] = "subtotal"
            parent, parent_index = "", None
            continue
        if form.kind == "works":
            words = re.sub("[^а-я]", "", name.lower())
            if "потребн" in words and "кол" in words:
                skip_consumables, parent, parent_index = True, "", None
                rec["status"] = "consumables_title"
                continue
            if skip_consumables:
                if name and not name.startswith("-") and (quantities(pos) or (not raw_qty and not raw_unit)
                                                          or (not pos and unit_parts(raw_unit) and quantities(raw_qty))):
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
        unit = unit_choice(raw_unit, alt_unit[0], extra, raised=extra is not None)
        values = pairs(unit, raw_qty)
        if not values:
            rec["status"] = "empty_value" if all(not q for q in quantities(raw_qty)) else "review_unit"
            continue
        rec["status"] = "accepted"
        rec["indices"] = []
        if form.kind == "materials":
            mark = row[form.mark].text if form.mark is not None else ""
            for j, score in continuations(rows, i, form, LINKER):
                following = rows[j]
                if score is not None:
                    name += " " + following[form.name].text
                mark = (mark + " " + following[form.mark].text).strip()
                rec.setdefault("continuations", []).append({"row": j, "probability": score})
        for u, q in values:
            item = dict(page=page, name=name, unit=u, qty=q)
            if form.kind == "materials":
                item.update(pos=pos, mark=mark)
            rec["indices"].append(len(answer))
            answer.append(item)


def value_crop(image, parsed):
    """Isolate digits only if a single dash and slash visibly occupy the empty slot."""
    if len(parsed) != 2 or parsed.count(None) != 1:
        return
    _, labels, stats, _ = cv2.connectedComponentsWithStats((image < 170).astype(np.uint8))
    leading = parsed[0] is None
    parts = sorted((x, y, w, h, i) for i, (x, y, w, h, area) in enumerate(stats.tolist())
                   if i and area >= 5)
    if len(parts) < 3:
        return
    if not leading:
        parts.reverse()
    _, _, w, h, dash = parts[0]
    _, _, sw, sh, slash = parts[1]
    if w < 2*h or sh < 3*h or sh <= sw:
        return
    y, x = np.where(labels == slash)
    if not np.ptp(x) or np.corrcoef(x, y)[0, 1] > -.8:
        return
    cleaned = image.copy()
    cleaned[(labels == dash) | (labels == slash)] = 255
    pieces = make_crops(cleaned)
    if len(pieces) == 1:
        return pieces[0]


def recheck_quantity(cell, other, primary, secondary):
    """A recognizer that failed to parse must independently read the same value."""
    initial = cell.readings[0], other
    raw, alt = (item[0] for item in initial)
    a, b = quantities(raw), quantities(alt)
    if bool(a) == bool(b) or cell.native:
        return other
    bad = int(bool(a))
    good = b or a
    value = initial[1-bad][0]
    crop = cell.crops[0]
    smaller = value_crop(crop, good)
    if smaller is not None:
        expected = tuple(v for v in good if v is not None)
        method = "isolated_value"
        images = [smaller]
    elif re.fullmatch(r"\d+[.,]", initial[bad][0]) and quantities(initial[bad][0][:-1]) == good:
        expected = good
        method = "trailing_punctuation"
        images = [np.pad(crop, ((y, y), (x, x)), constant_values=255) for y,x in ((5,4),(3,10))]
    else:
        return other
    tries = (primary, secondary)[bad](images)
    cell.verification = dict(original=initial, method=method, attempts=tries, confirmed=False)
    valid = [(quantities(t), p) for t,p in tries if quantities(t)]
    if not valid or any(numbers != expected for numbers,_ in valid):
        return other
    confidence = max(score for _,score in valid)
    if confidence < .70:
        return other
    cell.verification["confirmed"] = True
    if bad == 0:
        cell.readings = [(value, confidence)]
        return other
    return value, confidence


def verify(rows, form, rec, primary):
    crops, keys = [], []
    for i, row in enumerate(rows[form.header_count:], form.header_count):
        for j in (form.unit, form.qty):
            for image in row[j].crops:
                keys.append((i,j))
                crops.append(image)
    readings = {}
    for key,(text,prob) in zip(keys,rec(crops)):
        old, score = readings.get(key, ("",1.))
        readings[key] = ((old+" "+text).strip(), min(prob,score))
    for i in range(form.header_count, len(rows)):
        cell = rows[i][form.qty]
        if len(cell.crops) == 1 and cell.readings:
            key = i,form.qty
            readings[key] = recheck_quantity(cell, readings[key], primary, rec)
    return {i: tuple(readings.get((i, j), ("", 0.)) for j in (form.unit, form.qty))
            for i in range(form.header_count, len(rows))}


def verify_powers(rows, form, checks, primary, second):
    pending, images = [], []
    for i, row in enumerate(rows[form.header_count:], form.header_count):
        c = row[form.unit]
        other = checks[i][0][0]
        if len(c.crops) != 1 or not row[form.qty].text:
            continue
        if not any(u and u[-1] in ("м", "м2", "м3") for u in map(unit_parts, (c.text, other))):
            continue
        if raised_suffix(c.crops[0]):
            pending.append(i)
            for y, x in ((2, 10), (7, 20), (5, 4)):
                images.append(np.pad(c.crops[0], ((y, y), (x, x)), constant_values=255))
    a, b = primary(images), second(images)
    return {i: a[3*k:3*k+3] + b[3*k:3*k+3] for k,i in enumerate(pending)}


def load_readers(fast=False):
    return Recognizer("small"), Recognizer("eslav"), Recognizer("tiny") if fast else None


def solve(path, output, *, fast=False, native_text=False, readers=None):
    start = perf_counter()
    primary, second, quick = readers if readers is not None else load_readers(fast)
    answer = {"materials": [], "works": []}
    output.mkdir(parents=True, exist_ok=True)
    summary = []
    previous = None
    with (output / "audit.jsonl").open("w", encoding="utf8") as trace:
        for page in pages(path, with_text=native_text):
            number, gray = page[:2]
            lookup = page[2] if native_text else None
            t = perf_counter()
            im, angle = deskew(gray)
            tables = []
            template = None
            def matches(xs, preview):
                return compatible(previous, xs, preview)
            for rows, turns in read_tables(im, primary, header_hint, matches,
                                           lookup if not angle else None, quick):
                form = schema(rows)
                if not form and previous:
                    xs = [c.box[0] for c in rows[0]] + [rows[0][-1].box[2]]
                    if matches(xs, rows[:2]):
                        form = replace(previous[0], header_count=0)
                info = dict(turns_ccw=turns, type="unknown_grid", header=[c.audit() for c in rows[0]])
                if form:
                    template = form, proportions(rows[0])
                    audit = []
                    checks = verify(rows, form, second, primary)
                    retries = verify_powers(rows, form, checks, primary, second)
                    assemble(rows, number, form, checks, answer[form.kind], audit, retries)
                    headers = [[c.audit() for c in row] for row in rows[:form.header_count]]
                    info.update(type=form.kind, columns=vars(form), rows=audit, headers=headers)
                tables.append(info)
            previous = template
            log = {"page": number, "angle": angle, "type": "no_grid"}
            if len(tables) == 1:
                log.update(tables[0])
            elif tables:
                log.update(type="multiple", tables=tables)
            trace.write(json.dumps(log, ensure_ascii=False) + "\n")
            trace.flush()
            counts = Counter(r["status"] for table in tables for r in table.get("rows", []))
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
    parser.add_argument("--fast", action="store_true", help="Try Tiny for long text before Small")
    parser.add_argument("--native-text", action="store_true",
                        help="Allow embedded text on trusted digital pages without bitmap overlays")
    args = parser.parse_args()
    solve(args.pdf, args.out, fast=args.fast, native_text=args.native_text)
