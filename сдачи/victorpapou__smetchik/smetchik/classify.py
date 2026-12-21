from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

from .types import Token


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().replace("ё", "е")
    text = re.sub(r"[^0-9a-zа-я]+", " ", text)
    return " ".join(text.split())


def _phrase_score(text: str, phrase: str) -> float:
    if not text:
        return 0.0
    return float(fuzz.partial_ratio(norm(phrase), text))


def classification_scores(tokens: list[Token]) -> tuple[float, float]:
    ordered = sorted(tokens, key=lambda token: (token.cy, token.cx))
    text = norm(" ".join(token.text for token in ordered))
    vor = (
        2.2 * _phrase_score(text, "наименование работ")
        + 1.2 * _phrase_score(text, "кол во")
        + 1.0 * _phrase_score(text, "ед изм")
        + 0.8 * _phrase_score(text, "ведомость объемов работ")
    )
    spec = (
        2.2 * _phrase_score(text, "наименование и техническая характеристика")
        + 1.4 * _phrase_score(text, "тип марка")
        + 1.2 * _phrase_score(text, "код продукции")
        + 0.9 * _phrase_score(text, "единица измерения")
        + 0.7 * _phrase_score(text, "спецификация оборудования изделий и материалов")
    )
    return spec, vor


def classify_page(tokens: list[Token], previous_type: str | None = None) -> tuple[str, float, float]:
    spec, vor = classification_scores(tokens)
    threshold = 245.0
    if spec >= threshold and spec > vor * 1.08:
        return "spec", spec, vor
    if vor >= threshold and vor > spec * 1.08:
        return "vor", spec, vor
    # Continuation sheets in the same document may omit the long document title,
    # but normally retain enough column headings for a weaker decision.
    weak = 175.0
    if spec >= weak and spec > vor * 1.2:
        return "spec", spec, vor
    if vor >= weak and vor > spec * 1.2:
        return "vor", spec, vor
    return "other", spec, vor
