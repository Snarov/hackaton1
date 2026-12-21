"""Исправление типичных подмен букв распознавателем по словарю русского языка.

Распознаватель на некоторых шрифтах путает похожие буквы: «в» читает как «б» («пробод»,
«полиэтиленобая»), «б» — как «д» («столдика»), цифру «6» перед единицей — как «б» («бмм»).
Слово, которого нет в словаре, пробуем исправить заменами из CONFUSIONS; исправление
принимается, только если ровно один вариант (с наименьшим числом замен) есть в словаре.
Слова из словаря не трогаем, неоднозначные случаи оставляем как прочитаны.

Словарь — общий словарь русского языка (OpenCorpora через pymorphy3), лежит локально
в пакете; к конкретному документу ничего не привязано.
"""
from __future__ import annotations

import itertools
import re
from functools import lru_cache

# прочитанная буква → какой она могла быть на самом деле
CONFUSIONS = {"б": "в", "д": "б"}
MAX_SLOTS = 6  # больше подозрительных букв в одном слове — не перебираем
MIN_LEN = 3  # короткие слова и сокращения («каб», «уч») не трогаем без нужды
ADJ_ENDINGS = ("ый", "ий", "ой")

WORD = re.compile(r"[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)*")
# «б» на месте цифры 6 перед размером: «сечением бмм2», «б,0 мм»
SIX = re.compile(r"(?<![А-Яа-яЁёA-Za-z\d])б(?=[\d.,]*\s?(?:мм|см|км|кг|м)[23²³]?(?![А-Яа-яЁёA-Za-z]))")


@lru_cache(maxsize=1)
def _morph():
    import pymorphy3

    return pymorphy3.MorphAnalyzer()


@lru_cache(maxsize=None)
def is_known(word: str) -> bool:
    return _morph().word_is_known(word.lower())


def is_known_part(part: str, prefix: bool) -> bool:
    """Часть составного слова. Первая часть прилагательного «волоконно-оптический» отдельно
    в словаре не встречается: проверяем её по полной форме («волоконный»)."""
    if is_known(part):
        return True
    low = part.lower()
    return prefix and low[-1:] in "оеё" and any(is_known(low[:-1] + e) for e in ADJ_ENDINGS)


def _with_case(src: str, new: str) -> str:
    return "".join(n.upper() if s.isupper() else n for s, n in zip(src, new))


def fix_part(part: str, prefix: bool = False) -> str:
    if len(part) < MIN_LEN or (part.isupper() and len(part) > 1) or is_known_part(part, prefix):
        return part
    low = part.lower()
    slots = [i for i, ch in enumerate(low) if ch in CONFUSIONS]
    if not slots or len(slots) > MAX_SLOTS:
        return part
    found: dict[int, set[str]] = {}
    for mask in itertools.product((False, True), repeat=len(slots)):
        n = sum(mask)
        if not n:
            continue
        chars = list(low)
        for i, swap in zip(slots, mask):
            if swap:
                chars[i] = CONFUSIONS[chars[i]]
        cand = "".join(chars)
        if is_known_part(cand, prefix):
            found.setdefault(n, set()).add(cand)
    if not found:
        return part
    best = found[min(found)]
    return _with_case(part, best.pop()) if len(best) == 1 else part


def fix_word(token: str) -> str:
    """Слово или составное через дефис («болоконно-оптический»)."""
    if "-" in token and is_known(token):
        return token
    parts = token.split("-")
    return "-".join(fix_part(p, prefix=i < len(parts) - 1) for i, p in enumerate(parts))


def fix_confusions(text: str) -> str:
    text = SIX.sub("6", text)
    return WORD.sub(lambda m: fix_word(m.group()), text)
