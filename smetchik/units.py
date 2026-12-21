"""Единицы измерения: словарь, приведение написания и чтение графы единиц по вероятностям OCR.

Единиц немного, и все они известны заранее. Курсив и рукописные буквы распознаватель часто
читает латинскими или греческими двойниками: «шт» как «um» или «WT», «кол-во» как «KOΛ-B0».
Если жадное прочтение не приводится к единице из словаря, прямой проход CTC оценивает каждую
единицу словаря на тех же кадрах. Буква единицы считается вместе со своими двойниками.
Замена принимается, только если она близка к прочтению и заметно лучше второго варианта.
"""
from __future__ import annotations

import itertools
import math
import re
from functools import lru_cache

import numpy as np

from .context import AMBIGUITY
from .ctc import Lattice, ctc_path

# общий словарь единиц измерения в сметной и проектной документации
UNITS = {
    "м", "м2", "м3", "км", "мм", "см", "шт", "кг", "т", "л", "компл", "к-т", "кмпл", "уп", "пар",
    "км.каб", "км.тр", "км.трассы", "км.ленты", "км.кабеля", "м.п", "п.м", "пог.м", "м.каб",
    "участок", "уч", "стр.дл", "точка", "точ", "узел", "место", "пролет", "опора", "канал", "отв",
    "маш.ч", "чел.ч", "ч", "смена", "100м", "1000м", "100м3", "1000м3", "100м2", "10м",
}
# латинские и греческие двойники кириллицы в единицах (курсив и рукопись); у m/M два прочтения:
# «м» и курсивная «т», поэтому её здесь нет — она разбирается отдельно
UNIT_LATIN = {"a": "а", "b": "в", "c": "с", "e": "е", "k": "к", "o": "о", "p": "р", "x": "х", "y": "у",
              "h": "н", "t": "т", "u": "и", "n": "п", "r": "г", "w": "ш", "d": "д", "l": "л", "ё": "е",
              "g": "д", "z": "з",
              "α": "а", "δ": "б", "κ": "к", "ο": "о", "ρ": "р", "τ": "т", "μ": "м", "ε": "е", "λ": "л",
              "π": "п", "γ": "у", "χ": "х"}
# подмены распознавателя внутри единиц; применяются, только если без них единицы нет в словаре
UNIT_CONFUSIONS = {"2": "г", "6": "б", "0": "о", "3": "з", "п": "л", "и": "п"}
SUP_MARKERS = "$"
SUP_LETTERS = "рвз"  # так OCR передаёт верхний индекс после «м»: «Мр», «Mв», «Мз»

# чтение по словарю: допуск такой же, как для одной правки в словах (decode.MIN_COST_CAP)
UNIT_COST_CAP = 6.0


def unit_candidates(token: str) -> list[str]:
    t = token.lower().strip().strip(".,;: ")
    t = re.sub(r"[ ^{}\\]", "", t.replace("²", "2").replace("³", "3"))  # «м^2», «м{3}», «м\3}» — тот же индекс
    t = "".join(UNIT_LATIN.get(ch, ch) for ch in t if ch not in SUP_MARKERS)
    slots = [i for i, ch in enumerate(t) if ch == "m"]
    out = []
    for combo in itertools.product("мт", repeat=min(len(slots), 6)):
        chars = list(t)
        for i, ch in zip(slots, combo):
            chars[i] = ch
        out.append("".join(chars))
    return out or [t]


def in_units(u: str) -> bool:
    u = u.rstrip(".")
    return u in UNITS or re.sub(r"[23р]$", "", u) in UNITS


def confusion_variants(u: str) -> list[str]:
    """Варианты с одной заменой типичной ошибки OCR («к2» → «кг», «км.каδ» → «км.каб»)."""
    return [u[:i] + UNIT_CONFUSIONS[ch] + u[i + 1:] for i, ch in enumerate(u) if ch in UNIT_CONFUSIONS]


def known_unit(token: str) -> bool:
    """Приводится ли написание к единице словаря (с двойниками, подменами и индексом после «м»)."""
    cands = unit_candidates(token)
    return any(in_units(c) or any(in_units(v) for v in confusion_variants(c)) for c in cands) \
        or any(re.fullmatch(rf"м[23{SUP_LETTERS}]?", c.rstrip(".")) for c in cands)


def norm_unit_token(token: str, sup: str = "") -> str:
    """Одна единица: двойники → кириллица, словарь, верхний индекс для «м»."""
    cands = unit_candidates(token)
    known = [c for c in cands if in_units(c)]
    if not known:
        known = [v for c in cands for v in confusion_variants(c) if in_units(v)]
    u = (known or cands)[0].rstrip(".")
    # «мр», «м3$» и подобное: хвост после «м» — это верхний индекс, его цифру знаем отдельно
    m = re.fullmatch(rf"м([23{SUP_LETTERS}])?", u)
    if m:
        tail = m.group(1) or ""
        if tail in ("2", "3"):
            u = "м" + tail
        elif tail:
            # на месте индекса буква-двойник: индекс есть, цифра — из голосования, иначе не прочитано
            u = "м" + (sup or "?")
        else:
            u = "м" + sup
    return u


# ---------- чтение графы единиц по вероятностям ----------

# прописные двойники: у прописных своё сходство («Δ» — это «Д», а строчная «δ» — курсивная «б»)
UPPER_TWINS = {"A": "а", "B": "в", "C": "с", "E": "е", "H": "н", "K": "к", "M": "м", "O": "о", "P": "р",
               "T": "т", "X": "х", "Y": "у", "W": "ш", "Z": "з", "Δ": "д", "Λ": "л", "Π": "п", "Γ": "г",
               "Μ": "м"}


@lru_cache(maxsize=1)
def _twins() -> dict[str, str]:
    """Буква единицы → её двойники в алфавите модели (сама буква и её прописная — всегда)."""
    out: dict[str, set[str]] = {}
    for twin, cyr in [*UNIT_LATIN.items(), *UPPER_TWINS.items(), ("m", "т"), ("m", "м"), ("²", "2"), ("³", "3")]:
        out.setdefault(cyr, set()).add(twin)
    return {k: "".join(sorted(v)) for k, v in out.items()}


@lru_cache(maxsize=1)
def unit_forms() -> tuple[str, ...]:
    """Как единицу пишут в графе: как в словаре и с точкой на конце («шт.», «уч.»)."""
    return tuple(sorted({f for u in UNITS for f in (u, u + ".")}))


def _columns(lat: Lattice, frames: np.ndarray, text: str) -> tuple[np.ndarray, np.ndarray] | None:
    """Пустой символ (пробел тоже: «км. каб» = «км.каб») и графы букв text по кадрам."""
    blank = frames[:, 0] + (frames[:, lat.index[" "]] if " " in lat.index else 0.0)
    twins = _twins()
    cols = []
    for ch in text:
        ids = {lat.index[c] for c in {ch, ch.upper(), *twins.get(ch, "")} if c in lat.index}
        if not ids:
            return None
        cols.append(frames[:, sorted(ids)].sum(1))
    return blank, (np.stack(cols, 1) if cols else np.zeros((len(frames), 0)))


def _greedy_prob(lat: Lattice, frames: np.ndarray, text: str) -> float:
    """Вероятность самого прочтения (точные знаки, без двойников) — точка отсчёта."""
    chars = [ch for ch in text if ch != " "]
    if any(ch not in lat.index for ch in chars):
        return 0.0
    blank = frames[:, 0] + (frames[:, lat.index[" "]] if " " in lat.index else 0.0)
    cols = np.stack([frames[:, lat.index[ch]] for ch in chars], 1) if chars else np.zeros((len(frames), 0))
    return ctc_path(blank, cols, list(range(len(chars))))


def unit_options(lat: Lattice, a: int, b: int) -> list[tuple[float, str]]:
    """Единицы словаря на кадрах text[a:b]: [(логарифм отношения к прочтению, форма)], лучшие первыми."""
    frames = lat.frames(a, b)
    p0 = _greedy_prob(lat, frames, lat.text[a:b])
    if p0 <= 0:
        return []
    best: dict[str, tuple[float, str]] = {}  # «шт» и «шт.» — одна единица: берём лучшую форму
    for form in unit_forms():
        cols = _columns(lat, frames, form)
        if cols is None:
            continue
        p = ctc_path(cols[0], cols[1], list(range(len(form))))
        if p > 0:
            score = (math.log(p) - math.log(p0), form)
            base = form.rstrip(".")
            best[base] = max(best.get(base, score), score)
    return sorted(best.values(), reverse=True)


def read_unit(lat: Lattice) -> str:
    """Графа единиц: каждая часть («шт./м²» — две) остаётся как прочитана, если она уже единица
    словаря; иначе берётся единица словаря с лучшей вероятностью, если она не дальше допуска от
    прочтения и опережает следующую не меньше чем на AMBIGUITY. Иначе — как прочитано."""
    text = lat.text
    out, start = [], 0
    for m in re.finditer(r"[^/]+", text):
        a, b = m.span()
        part = m[0]
        while a < b and text[a] == " ":
            a += 1
        while b > a and text[b - 1] == " ":
            b -= 1
        out.append(text[start:a])
        start = b
        if a == b or known_unit(text[a:b]):
            out.append(text[a:b])
            continue
        options = unit_options(lat, a, b)
        best = options[0] if options else None
        ok = (best is not None and best[0] >= -UNIT_COST_CAP
              and (len(options) == 1 or best[0] - options[1][0] >= AMBIGUITY))
        out.append(best[1] if ok else part.strip())
    out.append(text[start:])
    return "".join(out)
