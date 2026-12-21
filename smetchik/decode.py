"""Чтение строки по словарю: слово выбирается среди вариантов самого распознавателя.

Распознаватель (CTC) выдаёт по каждому кадру строки вероятности всех символов, RapidOCR
оставляет самый вероятный. На некоторых шрифтах он стабильно путает похожие буквы, но верная
буква обычно — второй его вариант в том же кадре («клинобая»: б 0,9, в 0,1). Поэтому:

1. Слово, которого нет в словаре, перечитываем лучевым поиском CTC по тем же вероятностям, но
   только по путям, которые остаются началом слова из словаря (общий словарь русского языка,
   pymorphy3). Получаем слова из словаря с их вероятностью по модели и берём самое вероятное,
   если оно не намного менее вероятно, чем прочитанное (порог растёт с длиной слова).
   Выпавшую букву модель тоже часто «видела» (констукция → конструкция). Букву, которую модель
   видела уверенно, одну не выбрасываем: «класссы» — опечатка самого документа, а не
   ошибка чтения, и остаётся как напечатано; выбросить букву можно только вместе с заменой.
2. Слово из словаря может оказаться не тем («дверь» → «зверь»). Его меняем на вариант модели,
   только если вариант согласован с соседним прилагательным или причастием, а прочитанное
   слово — ни с одним соседом («стальная зверь» → «стальная дверь»).

Таблиц подмен букв нет: какие буквы спутаны и насколько это вероятно, говорит сама модель.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from rapidfuzz.distance import Levenshtein

from .lexicon import agrees_with, fix_six, is_known, is_known_part, morph, with_case

LETTERS = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
LETTER_INDEX = {ch: i for i, ch in enumerate(LETTERS)}
BEAM = 40  # ширина луча
MIN_LETTER_P = 1e-3  # буквы с меньшей вероятностью в кадре не рассматриваем
# вариант по модели может быть менее вероятен, чем прочитанное, не больше чем в e^max(6, 0,75·длина)
# раз: у длинного слова соседей по словарю мало, случайно попасть в другое слово почти невозможно,
# а у короткого — легко. Пороги подобраны на искажённых копиях скана
# (tools/distort.py): верные исправления там стоят до −6 у слов из 5–6 букв и до −10 у длинных.
MIN_COST_CAP = 6.0
COST_PER_LETTER = 0.75
AMBIGUITY = 1.0  # два варианта ближе этого (в e раз по вероятности) модель не различает — не выбираем
MAX_EDITS = 4
MIN_LEN = 3  # слова короче не трогаем
MAX_ABBR_LEN = 4  # короткое слово с точкой после него — сокращение («ул.», «стр.»), его не трогаем
TOKEN = re.compile(r"[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)*")
ADJ_LIKE = {"ADJF", "PRTF"}


@lru_cache(maxsize=1)
def _dawg():
    return morph().dictionary.words.dct


def _follow(states: tuple, ch: str) -> tuple:
    """Состояния словаря после буквы; «е» в тексте может быть «ё» словаря."""
    d = _dawg()
    out = []
    for s in states:
        for c in ("её" if ch == "е" else ch):
            n = d.follow_bytes(c.encode(), s)
            if n is not None:
                out.append(n)
    return tuple(out)


class Lattice:
    """Вероятности символов строки по кадрам и её жадное прочтение (как у RapidOCR)."""

    def __init__(self, probs: np.ndarray, chars: list[str]):
        self.probs = probs.astype(np.float64)
        idx = probs.argmax(1)
        keep = np.r_[True, idx[1:] != idx[:-1]] & (idx != 0)
        self.first = np.flatnonzero(keep)  # первый кадр каждого символа текста
        self.last = np.array([self._run_end(idx, f) for f in self.first], dtype=int)
        self.text = "".join(chars[i] for i in idx[keep])
        conf = [round(float(c), 5) for c in probs.max(1)[keep]] or [0.0]
        self.score = round(float(np.mean(conf)), 5)
        index = {c: i for i, c in enumerate(chars)}
        self.cols = [[index[c] for c in (ch, ch.upper()) if c in index] for ch in LETTERS]

    @staticmethod
    def _run_end(idx: np.ndarray, f: int) -> int:
        e = f
        while e + 1 < len(idx) and idx[e + 1] == idx[f]:
            e += 1
        return e

    def span(self, a: int, b: int) -> tuple[np.ndarray, np.ndarray]:
        """Кадры символов text[a:b] вместе с пустыми кадрами вокруг: вероятность пустого символа
        и букв (строчная и прописная вместе)."""
        s = self.last[a - 1] + 1 if a > 0 else 0
        e = self.first[b] if b < len(self.first) else len(self.probs)
        frames = self.probs[s:e]
        letters = np.stack([frames[:, c].sum(1) for c in self.cols], 1)
        return frames[:, 0], letters


def ctc_prob(blank: np.ndarray, letters: np.ndarray, word: str) -> float:
    """Вероятность слова по модели: сумма по всем раскладкам букв по кадрам (прямой проход CTC)."""
    ext = [-1]
    for ch in word:
        ext += [LETTER_INDEX[ch], -1]
    ext = np.array(ext)
    emit = np.where(ext[None, :] < 0, blank[:, None], letters[:, np.maximum(ext, 0)])
    skip = np.zeros(len(ext), dtype=bool)
    skip[2:] = (ext[2:] >= 0) & (ext[2:] != ext[:-2])
    a = np.zeros(len(ext))
    a[:2] = emit[0, :2]
    for t in range(1, len(blank)):
        prev = a.copy()
        a[1:] += prev[:-1]
        a[2:] += np.where(skip[2:], prev[:-2], 0.0)
        a *= emit[t]
    return float(a[-1] + (a[-2] if len(ext) > 1 else 0.0))


def dictionary_beam(blank: np.ndarray, letters: np.ndarray, prefix_part: bool) -> list[tuple[str, float]]:
    """Лучевой поиск CTC только по началам слов из словаря: [(слово, вероятность)], лучшие первыми.
    Первая часть составного слова («асбестоцементно-») может кончаться на о/е после основы."""
    beams = {"": (1.0, 0.0, (_dawg().ROOT,), False)}  # префикс → (p_пусто, p_буква, состояния, хвост)
    for t in range(len(blank)):
        nxt: dict[str, list] = {}

        def add(key, pb, pnb, states, tail):
            if key in nxt:
                nxt[key][0] += pb
                nxt[key][1] += pnb
            else:
                nxt[key] = [pb, pnb, states, tail]

        cand = np.flatnonzero(letters[t] >= MIN_LETTER_P)
        for pre, (pb, pnb, states, tail) in beams.items():
            add(pre, (pb + pnb) * blank[t], 0.0, states, tail)
            if pre:
                add(pre, 0.0, pnb * letters[t, LETTER_INDEX[pre[-1]]], states, tail)
            if tail:
                continue
            for c in cand:
                ch = LETTERS[c]
                p = (pb if pre[-1:] == ch else pb + pnb) * letters[t, c]
                ns = _follow(states, ch)
                if ns:
                    add(pre + ch, 0.0, p, ns, False)
                elif prefix_part and ch in "оеё" and pre:
                    add(pre + ch, 0.0, p, (), True)
        beams = dict(sorted(nxt.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:BEAM])
    out = [(k, v[0] + v[1]) for k, v in beams.items() if k and v[0] + v[1] > 0]
    return sorted(out, key=lambda kv: -kv[1])


@dataclass
class Variant:
    word: str
    cost: float  # ln(p_варианта / p_прочитанного)
    replaces: int
    inserts: int
    deletes: int

    @property
    def edits(self) -> int:
        return self.replaces + self.inserts + self.deletes


def variants(lat: Lattice, a: int, b: int, prefix_part: bool) -> list[Variant]:
    """Слова из словаря, которые модель допускает на месте text[a:b]."""
    word = lat.text[a:b].lower()
    blank, letters = lat.span(a, b)
    if not len(blank):
        return []
    p0 = ctc_prob(blank, letters, word)
    if p0 <= 0:
        return []
    out = []
    for cand, p in dictionary_beam(blank, letters, prefix_part):
        if cand == word or not is_known_part(cand, prefix_part):
            continue
        ops = [op.tag for op in Levenshtein.editops(word, cand)]
        out.append(Variant(cand, math.log(p / p0), ops.count("replace"), ops.count("insert"), ops.count("delete")))
    return out


def plausible(v: Variant, length: int) -> bool:
    return (0 < v.edits <= MAX_EDITS and v.cost >= -max(MIN_COST_CAP, COST_PER_LETTER * length)
            and v.deletes <= 1 and (not v.deletes or v.replaces))


def best_unknown(cands: list[Variant], length: int) -> str | None:
    """Слово не из словаря: самый вероятный правдоподобный вариант (без выброшенной буквы, если
    такой есть); если два лучших модель почти не различает — ничего."""
    ok = [v for v in cands if plausible(v, length)]
    keep = [v for v in ok if not v.deletes] or ok
    keep.sort(key=lambda v: -v.cost)
    if not keep or (len(keep) > 1 and keep[0].cost - keep[1].cost < AMBIGUITY):
        return None
    return keep[0].word


def _is_word(text: str, a: int, b: int, lowercase_only: bool) -> bool:
    """Обычное слово, а не сокращение или часть обозначения: не короче MIN_LEN, без прописных
    внутри (марки кабелей и труб), не короткое с точкой («ул.»), не приклеено к цифрам и латинице."""
    w = text[a:b]
    if len(w) < MIN_LEN or any(ch.isupper() for ch in w[1:]) or (lowercase_only and w[0].isupper()):
        return False
    if len(w) <= MAX_ABBR_LEN and text[b:b + 1] == ".":
        return False
    around = text[a - 1:a] + text[b:b + 1]
    return not re.search(r"[\dA-Za-z]", around)


def _adjective_like(word: str) -> bool:
    return any(ADJ_LIKE & p.tag.grammemes for p in morph().parse(word))


def read_line(lat: Lattice, lowercase_only: bool = False, agreement: bool = True) -> str:
    """Текст строки с исправленными по словарю словами. lowercase_only — только слова строчными
    (марки: там почти всё — коды и обозначения)."""
    text = fix_six(lat.text)  # «б» → «6» перед единицей до словаря, иначе словарь сделает из «бмм» слово
    words = []  # [начало, конец, текст], слова через дефис — по частям
    for m in TOKEN.finditer(text):
        a = m.start()
        parts = m.group().split("-")
        for i, part in enumerate(parts):
            b = a + len(part)
            prefix_part = i < len(parts) - 1
            out = part
            if _is_word(text, a, b, lowercase_only) and not is_known_part(part, prefix_part):
                best = best_unknown(variants(lat, a, b, prefix_part), b - a)
                if best:
                    out = with_case(part, best)
            words.append([a, b, out, len(parts) == 1])
            a = b + 1
    if agreement:
        _fix_by_agreement(lat, text, words)
    pieces, last = [], 0
    for a, b, out, _ in words:
        pieces += [text[last:a], out]
        last = b
    return "".join(pieces) + text[last:]


def _fix_by_agreement(lat: Lattice, text: str, words: list) -> None:
    for k, (a, b, out, single) in enumerate(words):
        if not single or out != text[a:b] or not _is_word(text, a, b, False) or not is_known(out):
            continue
        neighbours = [words[j][2] for j in (k - 1, k + 1) if 0 <= j < len(words)]
        neighbours = [n for n in neighbours if _adjective_like(n)]
        if not neighbours or any(agrees_with(out, n) for n in neighbours):
            continue
        ok = [v for v in variants(lat, a, b, False)
              if plausible(v, b - a) and v.edits == v.replaces and any(agrees_with(v.word, n) for n in neighbours)]
        if ok:
            words[k][2] = with_case(out, max(ok, key=lambda v: v.cost).word)
