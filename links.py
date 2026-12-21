"""Small logistic regression for wrapping a name over consecutive ruled rows."""
import json
import math
from pathlib import Path
import re

MODEL = Path(__file__).with_name("link_model.json")


def features(fill, next_fill, line, following, has_mark):
    last = line.rstrip()[-1:]
    first = following.lstrip()[:1]
    return [1., fill, next_fill, float(first.islower()),
            float(last in {",", "-", "–", "/", "(", "х", "×"}),
            float(first.isdigit()), float(has_mark)]


def probability(weights, vector):
    z = sum(c*x for c, x in zip(weights, vector, strict=True))
    return 1 / (1 + math.exp(-z))


def continuations(rows, index, form, model):
    """Only attach adjacent text. A new field or an empty line is a hard boundary."""
    if form.mark is None:
        return []
    links = []
    for j in range(index+1, len(rows)):
        row = rows[j]
        cur, prev = row[form.name], rows[j-1][form.name]
        if any(row[k].crops for k in (form.pos, form.unit, form.qty) if k is not None):
            break
        mark = row[form.mark]
        if not cur.text:
            if mark.text and mark.confidence >= .6:
                links.append((j, None))
            break
        if not prev.fill or cur.confidence < .7 or prev.confidence < .7:
            break
        if re.match(r"^(?:\d+\.\d+\b|итого\b|всего\b|раздел\b)", cur.text, re.I):
            break
        x = features(prev.fill, cur.fill, prev.text, cur.text, bool(mark.text))
        score = probability(model["weights"], x)
        if score < model["threshold"]:
            break
        links.append((j, round(score, 4)))
    return links


def load_model():
    return json.loads(MODEL.read_text(encoding="utf8"))
