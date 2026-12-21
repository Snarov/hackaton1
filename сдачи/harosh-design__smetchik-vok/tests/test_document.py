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
def document():
    from smetchik.pipeline import public, run

    trace = []
    return public(run(str(PDFS[0]), trace=trace)), trace


@pytest.fixture(scope="module")
def answer(document):
    return document[0]


def test_same_as_committed_answer(answer):
    assert json.dumps(answer, ensure_ascii=False, indent=1).encode() == (ROOT / "answer.json").read_bytes()


def test_trace_reproduces_accepted_lines(document):
    _, trace = document
    assert any(line["corrections"] for line in trace)
    for line in trace:
        raw = line["raw"]
        end = len(raw)
        for change in reversed(line["corrections"]):
            a, b = change["start"], change["end"]
            assert 0 <= a < b <= end and raw[a:b] == change["original"]
            raw = raw[:a] + change["replacement"] + raw[b:]
            end = a
        assert raw == line["text"]


def test_local_score(answer):
    from local_score import score

    gold = json.loads((ROOT / "answer.json").read_text(encoding="utf-8"))
    assert score(answer, gold)["score"] == 1.0
