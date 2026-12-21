"""Исправление типичных подмен букв распознавателем по словарю русского языка.

Распознаватель на некоторых шрифтах путает похожие буквы: «в» читает как «б» («пробод»,
«полиэтиленобая»), «б» — как «д» («столдика»), цифру «6» перед единицей — как «б» («бмм»).
Слово, которого нет в словаре, пробуем исправить заменами из CONFUSIONS, а в длинных словах —
заменами вместе с удалением одной лишней буквы («полибинилхлориданого»); исправление принимается, только
если ровно один вариант (с наименьшим числом замен) есть в словаре.
Слова из словаря не трогаем, неоднозначные случаи оставляем как прочитаны.

Словарь — общий словарь русского языка (OpenCorpora через pymorphy3), лежит локально
в пакете; к конкретному документу ничего не привязано.
"""
from __future__ import annotations

import itertools
import re
from functools import lru_cache

# прочитанная буква → какой она могла быть на самом деле
CONFUSIONS = {"б": "в", "д": "б", "з": "э"}
MAX_SLOTS = 6  # больше подозрительных букв в одном слове — не перебираем
MIN_LEN = 3  # короткие слова и сокращения («каб», «уч») не трогаем без нужды
# лишняя буква («полибинилхлориданого»): удаление одной буквы пробуем только в длинных словах,
# где случайно попасть в другое слово почти невозможно
MIN_LEN_DELETE = 10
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
    """Регистр исходного слова: всё прописью — так и оставляем, иначе по первой букве."""
    if len(src) == len(new):
        return "".join(n.upper() if s.isupper() else n for s, n in zip(src, new))
    return new.upper() if src.isupper() else (new[:1].upper() + new[1:] if src[:1].isupper() else new)


def fix_part(part: str, prefix: bool = False) -> str:
    if len(part) < MIN_LEN or (part.isupper() and len(part) > 1) or is_known_part(part, prefix):
        return part
    low = part.lower()
    slots = [i for i, ch in enumerate(low) if ch in CONFUSIONS]
    if len(slots) > MAX_SLOTS:
        return part
    variants = []  # (число замен, вариант)
    for mask in itertools.product((False, True), repeat=len(slots)):
        chars = list(low)
        for i, swap in zip(slots, mask):
            if swap:
                chars[i] = CONFUSIONS[chars[i]]
        variants.append((sum(mask), "".join(chars)))
    best = _best([(n, v) for n, v in variants if n], prefix)
    if best is None and len(low) >= MIN_LEN_DELETE:
        # лишняя буква — только вместе с подменой: тогда ошибка точно от распознавателя, а
        # опечатку самого документа («песчанного») оставляем как в документе
        best = _best([(n, v[:i] + v[i + 1:]) for n, v in variants if n for i in range(len(v))], prefix)
    return part if best is None else _with_case(part, best)


RU_LETTERS = "абвгдежзийклмнопрстуфхцчшщъыьэюя"
MIN_LEN_INSERT = 4


# слова обозначений документов: при нескольких вариантах вставки («альтом», «альбом», «альфом»)
# предпочитаем их
DOC_WORDS = {"альбом", "выпуск", "серия", "лист", "часть", "том", "чертёж", "чертеж", "раздел", "книга"}


def fix_missing_letter(word: str) -> str:
    """Пропущенная буква («альом» → «альбом»): если вставка ровно одной буквы даёт
    единственное слово из словаря. Для коротких служебных слов в марках («альбом», «выпуск»),
    в наименованиях не применяем — там пропуск неотличим от опечатки самого документа."""
    if len(word) < MIN_LEN_INSERT or is_known(word):
        return word
    low = word.lower()
    found = {low[:i] + ch + low[i:] for i in range(1, len(low) + 1) for ch in RU_LETTERS}
    found = {w for w in found if is_known(w)}
    if len(found) > 1:
        m = _morph()
        found = {w for w in found if any(p.normal_form in DOC_WORDS for p in m.parse(w))}
    return _with_case(word, found.pop()) if len(found) == 1 else word


def _best(cands: list[tuple[int, str]], prefix: bool) -> str | None:
    """Единственное известное слово с наименьшим числом замен; при равенстве — ничего."""
    found: dict[int, set[str]] = {}
    for cost, cand in cands:
        if is_known_part(cand, prefix):
            found.setdefault(cost, set()).add(cand)
    if not found:
        return None
    best = found[min(found)]
    return next(iter(best)) if len(best) == 1 else None


def fix_word(token: str) -> str:
    """Слово или составное через дефис («болоконно-оптический»)."""
    if "-" in token and is_known(token):
        return token
    parts = token.split("-")
    return "-".join(fix_part(p, prefix=i < len(parts) - 1) for i, p in enumerate(parts))


# Подмена может дать другое настоящее слово: «труба» → «труда», «трубы» → «труды». Словарь такое
# не ловит. Если у подмены есть вариант из технического словаря (а у прочитанного слова — нет),
# берём его, когда слово стоит первым в наименовании (это главное существительное: «Трубы
# напорные…») или согласовано с соседним прилагательным («Труба стальная»). «Затраты труда» не трогаем.
DOMAIN_LEMMAS = {"труба", "трубка", "трубный", "вал", "ввод"}


def _agrees(noun, adj) -> bool:
    if "ADJF" not in adj.tag or "NOUN" not in noun.tag:
        return False
    if noun.tag.number != adj.tag.number or noun.tag.case != adj.tag.case:
        return False
    return noun.tag.number == "plur" or noun.tag.gender == adj.tag.gender


def _agrees_with(word: str, neighbour: str | None) -> bool:
    if not neighbour:
        return False
    m = _morph()
    return any(_agrees(n, a) for n in m.parse(word) for a in m.parse(neighbour))


def _domain_variant(word: str) -> str | None:
    low = word.lower()
    m = _morph()
    if any(p.normal_form in DOMAIN_LEMMAS for p in m.parse(low)):
        return None
    slots = [i for i, ch in enumerate(low) if ch in CONFUSIONS]
    if not slots or len(slots) > MAX_SLOTS:
        return None
    found = set()
    for mask in itertools.product((False, True), repeat=len(slots)):
        if not any(mask):
            continue
        chars = list(low)
        for i, swap in zip(slots, mask):
            if swap:
                chars[i] = CONFUSIONS[chars[i]]
        cand = "".join(chars)
        if is_known(cand) and any(p.normal_form in DOMAIN_LEMMAS for p in m.parse(cand)):
            found.add(cand)
    return next(iter(found)) if len(found) == 1 else None


def fix_domain_words(text: str) -> str:
    words = list(WORD.finditer(text))
    out, last = [], 0
    for k, mt in enumerate(words):
        w = mt.group()
        cand = _domain_variant(w) if len(w) >= MIN_LEN and "-" not in w else None
        if cand is not None:
            prev = words[k - 1].group() if k else None
            nxt = words[k + 1].group() if k + 1 < len(words) else None
            first = k == 0 and not re.search(r"[A-Za-zА-Яа-яЁё]", text[:mt.start()])
            if first or _agrees_with(cand, prev) or _agrees_with(cand, nxt):
                out += [text[last:mt.start()], _with_case(w, cand)]
                last = mt.end()
    return "".join(out) + text[last:]


def fix_confusions(text: str) -> str:
    text = SIX.sub("6", text)
    text = WORD.sub(lambda m: fix_word(m.group()), text)
    return fix_domain_words(text)
