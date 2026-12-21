"""Infer the role of each column from its caption and contents in arbitrary order."""
from dataclasses import dataclass
import re

import numpy as np

from fields import quantities, unit_parts


@dataclass(frozen=True)
class Schema:
    kind: str
    name: int
    unit: int
    qty: int
    mark: int | None = None
    pos: int | None = None
    header_count: int = 1


def clean(value):
    s = value.lower().replace("ё", "е").translate(str.maketrans("abcehkmoptxy", "авсенкмортху"))
    return re.sub("[^а-я0-9№]", "", s)


def role(text):
    h = clean(text)
    if re.search(r"наимен|назван|описани|перечень|составработ|виды?работ|содержаниеработ", h):
        return "name"
    if re.search(r"^(?:колич|колво|колва|колв$|кол$|объем|обь[её]м|всего$|потребность)", h):
        return "qty"
    if re.search(r"^(?:масса|вес|стоимость|цена|расход)", h):
        return "other"
    if re.search(r"единиц|едизм|^ед$|^изм$|измерител|^едиз|измерения$", h):
        return "unit"
    if re.search(r"марка|марки|^тип|^модель|^обозначениедок", h):
        return "mark"
    if re.search(r"^№|^поз|^пп$|^номер", h):
        return "pos"
    return None


def header_hint(rows):
    for row in rows:
        roles = {role(c.text) for c in row} - {None}
        if len(roles) >= 2 or "name" in roles:
            return True
    return False


def schema(rows):
    """Reject ambiguous mappings instead of silently taking the next number."""
    if len(rows) < 2:
        return None
    for start in range(min(2, len(rows)-1)):
        headers = [c.text for c in rows[start]]
        kinds = list(map(role, headers))
        if not ({"name", "qty", "unit"} & set(kinds)):
            continue
        # Only combine split headers if the second line contains labels and no data.
        end = start+1
        if end+1 < len(rows) and not {"qty", "unit"}.issubset(kinds):
            extra = [c.text for c in rows[end]]
            if any(role(s) in ("name", "qty", "unit") for s in extra) and not any(quantities(s) for s in extra):
                headers = [(a+" "+b).strip() for a,b in zip(headers,extra)]
                kinds = [role(s) or role(t) for s,t in zip(headers,extra)]
                end += 1
        data = rows[end:]
        def candidates(label):
            return [i for i,k in enumerate(kinds) if k == label]
        units = [sum(bool(unit_parts(c.text)) for c in col) for col in zip(*data)]
        nums = [sum(bool(quantities(c.text)) for c in col) for col in zip(*data)]
        names = candidates("name")
        if len(names) != 1:
            continue
        name = names[0]
        def choose(label, evidence):
            choices = candidates(label)
            if len(choices) == 1:
                return choices[0]
            if not choices:
                choices = [i for i, k in enumerate(kinds) if k is None and evidence[i]]
            order = sorted(choices, key=evidence.__getitem__, reverse=True)
            if not order or not evidence[order[0]]:
                return None
            if len(order)>1 and evidence[order[0]] == evidence[order[1]]:
                return None
            return order[0]
        unit, qty = choose("unit", units), choose("qty", nums)
        if unit is None or qty is None or unit == qty:
            continue
        marks, positions = candidates("mark"), candidates("pos")
        mark = marks[0] if marks else None
        pos = positions[0] if positions else None
        title = clean(headers[name])
        material = mark is not None or any("поз" in clean(s) for s in headers)
        work = "работ" in title or "затрат" in title or "услуг" in title
        if work and mark is None:
            kind = "works"
        elif material or re.search("оборуд|издел|материал|характеристик", title):
            kind = "materials"
        elif "объем" in clean(headers[qty]) and candidates("unit"):
            kind = "works"
        else:
            continue
        return Schema(kind, name, unit, qty, mark, pos, end)
    return None


def proportions(row):
    widths = np.array([max(1, c.box[2]-c.box[0]) for c in row], dtype=float)
    return widths / widths.sum()


def compatible(template, xs, preview):
    """A continuation must have the same geometry and a plausible data row."""
    if template is None or header_hint(preview):
        return False
    form, widths = template
    if len(widths) != len(xs)-1 or np.max(abs(np.diff(xs)/(xs[-1]-xs[0])-widths)) > .025:
        return False
    return any(unit_parts(r[form.unit].text) and quantities(r[form.qty].text)
               and r[form.name].text for r in preview)
