"""Прогон на выданном документе (если он есть локально; в репозиторий документ не входит).

Проверяет, что вывод совпадает с answer.json побайтно (повторный запуск — тот же результат)
и что локальная оценка против него — 1.0.
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PDFS = sorted((ROOT / "документы").glob("*.pdf")) if (ROOT / "документы").is_dir() else []

pytestmark = pytest.mark.skipif(not PDFS, reason="нет документа в ./документы")


@pytest.fixture(scope="module")
def answer():
    from smetchik.pipeline import run

    a = run(str(PDFS[0]))
    a.pop("_report", None)
    return a


def test_same_as_committed_answer(answer):
    committed = json.loads((ROOT / "answer.json").read_text(encoding="utf-8"))
    assert answer == committed


def test_local_score(answer):
    from local_score import score

    gold = json.loads((ROOT / "answer.json").read_text(encoding="utf-8"))
    assert score(answer, gold)["score"] == 1.0
