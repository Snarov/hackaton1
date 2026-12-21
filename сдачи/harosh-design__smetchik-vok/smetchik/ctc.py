"""Вероятности OCR, прямой проход CTC и поиск кандидатов по префиксам словаря."""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from .lexicon import morph

LETTERS = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
LETTER_INDEX = {ch: i for i, ch in enumerate(LETTERS)}
BEAM = 40  # ширина луча
MIN_LETTER_P = 1e-3  # буквы с меньшей вероятностью в кадре не рассматриваем
# латинские двойники кириллических букв: в обозначениях модель читает «30c41H»
TWINS = {"а": "aA", "в": "B", "е": "eE", "к": "kK", "м": "M", "н": "H", "о": "oO", "р": "pP",
         "с": "cC", "т": "T", "у": "yY", "х": "xX"}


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
        self.index = index
        self.cols = [[index[c] for c in (ch, ch.upper()) if c in index] for ch in LETTERS]
        self.twin_cols = [[index[c] for c in (ch, ch.upper(), *TWINS.get(ch, "")) if c in index]
                          for ch in LETTERS]

    @staticmethod
    def _run_end(idx: np.ndarray, f: int) -> int:
        e = f
        while e + 1 < len(idx) and idx[e + 1] == idx[f]:
            e += 1
        return e

    def frames(self, a: int, b: int) -> np.ndarray:
        """Кадры символов text[a:b] вместе с пустыми кадрами вокруг."""
        s = self.last[a - 1] + 1 if a > 0 else 0
        e = self.first[b] if b < len(self.first) else len(self.probs)
        return self.probs[s:e]

    def span(self, a: int, b: int, twins: bool = False) -> tuple[np.ndarray, np.ndarray]:
        """Вероятность пустого символа и букв (строчная и прописная вместе, с twins — и латинский
        двойник) в кадрах text[a:b]."""
        frames = self.frames(a, b)
        letters = np.stack([frames[:, c].sum(1) for c in (self.twin_cols if twins else self.cols)], 1)
        return frames[:, 0], letters

    def wavers(self, a: int, b: int, margin: float) -> bool:
        """Есть кадр, где вторая буква почти так же вероятна, как первая."""
        _, letters = self.span(a, b)
        top = np.sort(letters, 1)[:, -2:]
        return bool(np.any((top[:, 1] > 0.05) & (top[:, 0] >= math.exp(-margin) * top[:, 1])))


def ctc_prob(blank: np.ndarray, letters: np.ndarray, word: str) -> float:
    """Вероятность слова по модели: сумма по всем раскладкам букв по кадрам (прямой проход CTC)."""
    return ctc_path(blank, letters, [LETTER_INDEX[ch] for ch in word])


def ctc_path(blank: np.ndarray, columns: np.ndarray, ids: list[int]) -> float:
    """Прямой проход CTC: вероятность последовательности символов ids (номера граф columns)."""
    if not len(blank):
        return float(not ids)
    ext = [-1]
    for i in ids:
        ext += [i, -1]
    ext = np.array(ext)
    emit = np.where(ext[None, :] < 0, blank[:, None], columns[:, np.maximum(ext, 0)])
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
