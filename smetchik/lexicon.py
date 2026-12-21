"""Словарь русского языка и согласование слов — для чтения строк по словарю (decode.py).

Словарь — общий словарь русского языка (OpenCorpora через pymorphy3), лежит локально
в пакете; к конкретному документу ничего не привязано.
"""
from __future__ import annotations

import re
from functools import lru_cache

ADJ_ENDINGS = ("ый", "ий", "ой")
# «б» на месте цифры 6 перед размером: «бмм2», «б,0 мм» — одиночная буква перед
# единицей длины, массы, площади словом быть не может
SIX = re.compile(r"(?<![А-Яа-яЁёA-Za-z\d])б(?=[\d.,]*\s?(?:мм|см|км|кг|м)[23²³]?(?![А-Яа-яЁёA-Za-z]))")


@lru_cache(maxsize=1)
def morph():
    import pymorphy3

    return pymorphy3.MorphAnalyzer()


@lru_cache(maxsize=None)
def is_known(word: str) -> bool:
    return morph().word_is_known(word.lower())


def is_known_part(part: str, prefix: bool) -> bool:
    """Часть составного слова. Первая часть прилагательного «асбестоцементно-напорный» отдельно
    в словаре не встречается: проверяем её по полной форме («асбестоцементный»)."""
    if is_known(part):
        return True
    low = part.lower()
    return prefix and low[-1:] in "оеё" and any(is_known(low[:-1] + e) for e in ADJ_ENDINGS)


def with_case(src: str, new: str) -> str:
    """Регистр исходного слова: всё прописью — так и оставляем, иначе по первой букве."""
    if len(src) == len(new):
        return "".join(n.upper() if s.isupper() else n for s, n in zip(src, new))
    return new.upper() if src.isupper() else (new[:1].upper() + new[1:] if src[:1].isupper() else new)


def _agrees(noun, adj) -> bool:
    if not ({"ADJF", "PRTF"} & adj.tag.grammemes) or "NOUN" not in noun.tag:
        return False
    if noun.tag.number != adj.tag.number or noun.tag.case != adj.tag.case:
        return False
    return noun.tag.number == "plur" or noun.tag.gender == adj.tag.gender


def agrees_with(word: str, neighbour: str | None) -> bool:
    """Существительное согласовано с соседним прилагательным или причастием в роде, числе
    и падеже («дверь стальная», «стальной двери») — при каком-нибудь из разборов обоих слов."""
    if not neighbour:
        return False
    m = morph()
    return any(_agrees(n, a) for n in m.parse(word) for a in m.parse(neighbour))


def fix_six(text: str) -> str:
    return SIX.sub("6", text)
