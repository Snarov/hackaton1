"""Локальная оценка ответа по правилам API: та же страница, та же единица (после приведения
написания), равное количество, похожее наименование; пары подбираются максимальным паросочетанием.

  python tools/local_score.py ответ.json эталон.json [--threshold 80] [-v]

Эталоном служит выверенный ответ (например, answer.json, получивший 1.0 в API): так проверяется,
не сломали ли что-то правки и как разбор переносит искажённые сканы. Порог похожести имён у API
неизвестен, поэтому он параметр.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from rapidfuzz import fuzz

UNIT_FORMS = str.maketrans({"²": "2", "³": "3"})


def norm_unit(u: str) -> str:
    return re.sub(r"[\s.]+", "", str(u).lower().translate(UNIT_FORMS)).replace("ё", "е")


def norm_name(s: str, sort: bool = True) -> str:
    t = str(s).lower().replace("ё", "е")
    t = re.sub(r"[^\w]+", " ", t)
    words = t.split()
    return " ".join(sorted(words) if sort else words)  # порядок слов не важен


def qty(v) -> float | None:
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def similar(a: str, b: str) -> float:
    # сортировка слов снимает порядок, но одна опечатка в начале слова переставляет его;
    # поэтому берём лучшее из сравнения с сортировкой и без
    return max(fuzz.ratio(norm_name(a), norm_name(b)),
               fuzz.ratio(norm_name(a, sort=False), norm_name(b, sort=False)))


def match(rows: list[dict], gold: list[dict], threshold: float) -> list[tuple[int, int]]:
    """Максимальное паросочетание (алгоритм Куна) между строками ответа и эталона."""
    def ok(a: dict, b: dict) -> bool:
        qa, qb = qty(a.get("qty")), qty(b.get("qty"))
        return (int(a.get("page", -1)) == int(b.get("page", -2))
                and norm_unit(a.get("unit", "")) == norm_unit(b.get("unit", ""))
                and qa is not None and qb is not None and abs(qa - qb) < 1e-9
                and similar(a.get("name", ""), b.get("name", "")) >= threshold)

    adj = [[j for j, g in enumerate(gold) if ok(r, g)] for r in rows]
    owner = [-1] * len(gold)

    def augment(i: int, seen: list[bool]) -> bool:
        for j in adj[i]:
            if not seen[j]:
                seen[j] = True
                if owner[j] == -1 or augment(owner[j], seen):
                    owner[j] = i
                    return True
        return False

    for i in range(len(rows)):
        augment(i, [False] * len(gold))
    return [(owner[j], j) for j in range(len(gold)) if owner[j] != -1]


def section(rows: list[dict], gold: list[dict], threshold: float) -> dict:
    pairs = match(rows, gold, threshold)
    m = len(pairs)
    p = m / len(rows) if rows else 0.0
    r = m / len(gold) if gold else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"f1": round(f1, 4), "precision": round(p, 4), "recall": round(r, 4),
            "rows": len(rows), "etalon_rows": len(gold), "pairs": pairs}


def score(answer: dict, gold: dict, threshold: float = 80) -> dict:
    res = {k: section(answer.get(k, []), gold.get(k, []), threshold) for k in ("materials", "works")}
    marks = [norm_name(answer["materials"][i].get("mark", "")) == norm_name(gold["materials"][j].get("mark", ""))
             for i, j in res["materials"]["pairs"]]
    res["mark_acc"] = round(sum(marks) / len(gold["materials"]), 4) if gold.get("materials") else 0.0
    res["score"] = round((res["materials"]["f1"] + res["works"]["f1"]) / 2, 4)
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("answer")
    ap.add_argument("gold")
    ap.add_argument("--threshold", type=float, default=80)
    ap.add_argument("-v", "--verbose", action="store_true", help="показать несовпавшие строки")
    a = ap.parse_args()
    answer = json.loads(Path(a.answer).read_text(encoding="utf-8"))
    gold = json.loads(Path(a.gold).read_text(encoding="utf-8"))
    res = score(answer, gold, a.threshold)
    for k in ("materials", "works"):
        s = res[k]
        print(f"{k:9}  f1 {s['f1']:.4f}  p {s['precision']:.4f}  r {s['recall']:.4f}  "
              f"rows {s['rows']}/{s['etalon_rows']}")
        if a.verbose:
            got = {i for i, _ in s["pairs"]}
            hit = {j for _, j in s["pairs"]}
            for i, row in enumerate(answer.get(k, [])):
                if i not in got:
                    print(f"   лишняя:     {row}")
            for j, row in enumerate(gold.get(k, [])):
                if j not in hit:
                    print(f"   пропущена:  {row}")
    print(f"mark_acc {res['mark_acc']:.4f}   score {res['score']:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
