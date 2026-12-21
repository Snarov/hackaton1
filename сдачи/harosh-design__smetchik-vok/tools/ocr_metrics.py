"""Оценка строк до и после декодирования по ручной разметке.

В копии файла solve.py --trace добавьте поле expected с печатным текстом
к проверенным строкам. Строки без разметки пропускаются.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from rapidfuzz.distance import Levenshtein


def _rate(n: int, total: int) -> float | None:
    return round(n / total, 5) if total else None


def _aligned(raw: list[str], gold: list[str]) -> list[str | None]:
    """Сопоставление слов на исходных позициях, даже если OCR пропустил слово."""
    aligned = [None] * len(raw)
    for tag, a, b, x, y in Levenshtein.opcodes(raw, gold):
        if tag in {"equal", "replace"}:
            aligned[a:b] = gold[x:y]
    return aligned


def measure(rows: list[dict]) -> dict:
    counts = Counter()
    marks = defaultdict(list)
    for row in rows:
        if row["role"] == "mark":
            marks[row["page"], row["row"]].append(row)
        if "expected" not in row:
            continue
        raw, text, gold = (row[key].strip() for key in ("raw", "text", "expected"))
        expected = gold.split()
        counts["lines"] += 1
        counts["chars"] += len(gold)
        counts["words"] += len(expected)
        for stage, value in (("raw", raw), ("decoded", text)):
            counts[stage, "chars"] += Levenshtein.distance(value, gold)
            counts[stage, "words"] += Levenshtein.distance(value.split(), expected)

        # Декодер меняет только буквы внутри слов. Привязка к эталону общая для обеих версий.
        before, after = raw.split(), text.split()
        for old, new, ref in zip(before, after, _aligned(before, expected), strict=True):
            counts["initially_correct"] += old == ref
            if old != new:
                counts["changed"] += 1
                counts["fixed"] += new == ref
                counts["damaged"] += old == ref

    if not counts["lines"]:
        raise ValueError("Добавьте поле expected хотя бы к одной проверенной строке")
    for cell in marks.values():
        if all("expected" in row for row in cell):
            counts["marks"] += 1
            for stage, key in (("raw", "raw"), ("decoded", "text")):
                counts[stage, "marks"] += all(row[key].strip() == row["expected"].strip() for row in cell)

    result = {key: counts[key] for key in ("lines", "chars", "words", "marks", "changed",
                                           "fixed", "initially_correct", "damaged")}
    for stage in ("raw", "decoded"):
        result[stage] = {
            "cer": _rate(counts[stage, "chars"], counts["chars"]),
            "wer": _rate(counts[stage, "words"], counts["words"]),
            "exact_mark_accuracy": _rate(counts[stage, "marks"], counts["marks"]),
        }
    result["correction_precision"] = _rate(counts["fixed"], counts["changed"])
    result["regression_rate"] = _rate(counts["damaged"], counts["initially_correct"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    try:
        metrics = measure(json.loads(args.trace.read_text(encoding="utf-8")))
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(metrics, indent=2))
