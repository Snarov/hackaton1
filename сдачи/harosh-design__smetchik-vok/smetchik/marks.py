"""Осторожное чтение марки арматуры в графе «Тип, марка»."""
from __future__ import annotations

import math
import re

from .context import AMBIGUITY, Candidate, Correction, margin
from .ctc import TWINS, Lattice, ctc_path, ctc_prob

# Тип, материал корпуса, модель, материал уплотнения, необязательная цифра исполнения.
# Знаки препинания остаются за пределами кода. Звёздочка бывает на месте курсивной буквы.
VALVE = re.compile(r"(?<![\w.])\d{2}([А-Яа-яЁёA-Za-z]{1,2})\d{1,4}"
                   r"([А-Яа-яЁёA-Za-z*]{1,2})(?=\d?(?:[\s,;.:)\]]|$))")
BODY_CODES = {"с", "лс", "нж", "ч", "кч", "вч", "б", "бр", "а", "тн", "п"}
SEAL_CODES = ("бр", "л", "нж", "нт", "ст", "хт", "бт", "мн", "ср", "р", "п", "э", "вп", "к", "бк")
VALVE_COST_CAP = 4.0
CYRILLIC = str.maketrans({ch: letter for letter, twins in TWINS.items() for ch in twins})


def fix_valve_marks(lat: Lattice, text: str, corrections: list[Correction] | None = None) -> str:
    """Выбираем код той же длины с достаточной поддержкой OCR и отрывом от второго варианта."""
    for m in VALVE.finditer(text):
        body, tail = m.groups()
        a, b = m.span(2)
        if body.translate(CYRILLIC).lower() not in BODY_CODES or tail.translate(CYRILLIC).lower() in SEAL_CODES:
            continue
        if b > len(lat.first) or any(ch not in lat.index for ch in lat.text[a:b]):
            continue
        frames = lat.frames(a, b)
        p0 = ctc_path(frames[:, 0], frames, [lat.index[ch] for ch in lat.text[a:b]])
        if p0 <= 0:
            continue
        blank, letters = lat.span(a, b, twins=True)
        choices = []
        for code in SEAL_CODES:
            if len(code) == len(tail) and (p := ctc_prob(blank, letters, code)) > 0:
                choices.append(Candidate(code, math.log(p) - math.log(p0)))
        if not choices:
            continue
        best = max(choices, key=lambda v: v.log_ratio)
        gap = margin(best, choices)
        if best.log_ratio < -VALVE_COST_CAP or (gap is not None and gap < AMBIGUITY):
            continue
        code = best.word.upper() if body.isupper() else best.word
        text = text[:a] + code + text[b:]
        if corrections is not None:
            corrections.append(Correction(a, b, tail, code, best.log_ratio, gap, "valve"))
    return text
