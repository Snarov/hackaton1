from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

CANONICAL_UNITS = [
    "м", "км", "шт", "м2", "м3", "кг", "т", "компл", "пог.м", "мм", "см", "л",
    "км.каб", "км.тр", "км.ленты", "участок", "стр.дл", "шт/м2",
]

_HOMOGLYPHS = str.maketrans({
    "A": "А", "B": "В", "E": "Е", "K": "К", "M": "М", "H": "Н", "O": "О", "P": "Р", "C": "С", "T": "Т", "X": "Х",
    "a": "а", "e": "е", "k": "к", "m": "м", "o": "о", "p": "р", "c": "с", "x": "х", "y": "у", "w": "ш", "W": "Ш",
    "δ": "б", "б": "б",
})


def _key(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_HOMOGLYPHS).lower().replace("ё", "е")
    text = text.replace("²", "2").replace("³", "3").replace("^2", "2").replace("^3", "3")
    return re.sub(r"[^0-9a-zа-я]+", "", text)

_UNIT_KEYS = {_key(unit): unit for unit in CANONICAL_UNITS}


def ambiguous_meter_power(text: str) -> bool:
    """Whether OCR probably saw м²/м³ but lost the small superscript."""
    if not text or "/" in text or re.search(r"[23²³]", text):
        return False
    compact = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))
    return bool(re.search(r"[mм]", compact, re.IGNORECASE) and re.search(r"[$pPрР]", compact))


def normalize_unit(text: str) -> str | None:
    if not text:
        return None
    key = _key(text)
    if not key or key in {"ед", "изм", "едизм", "единицаизмерения"}:
        return None
    if key in _UNIT_KEYS and not ambiguous_meter_power(text):
        return _UNIT_KEYS[key]
    # A tiny superscript may be embedded in surrounding scan noise (`$m^2f$`,
    # `M3$` and similar).  The digit is decisive even when decorative letters
    # or symbols were hallucinated around it.
    if key.startswith("м"):
        if "2" in key[:4]:
            return "м2"
        if "3" in key[:4]:
            return "м3"
    # OCR often turns the Russian ш/т into w/m-like Latin sequences.
    if key in {"шм", "uм", "um", "wм", "wm", "шmе", "uт", "wт"}:
        return "шт"
    if key in {"к2", "к9"}:
        return "кг"
    best_key = None
    best_score = 0.0
    for candidate_key in _UNIT_KEYS:
        score = float(fuzz.ratio(key, candidate_key))
        if score > best_score:
            best_key, best_score = candidate_key, score
    if best_key is None:
        return None
    threshold = 86.0 if len(best_key) <= 2 else 72.0
    if best_score >= threshold:
        return _UNIT_KEYS[best_key]
    return None


def split_units(text: str) -> list[str]:
    if not text:
        return []
    pieces = [piece for piece in re.split(r"/", text) if piece.strip()]
    units: list[str] = []
    if len(pieces) > 1:
        for piece in pieces:
            unit = normalize_unit(piece)
            if unit:
                units.append(unit)
        if units:
            return units
    unit = normalize_unit(text)
    return [unit] if unit else []


_NUMERIC_TRANSLATE = str.maketrans({
    "О": "0", "о": "0", "O": "0", "o": "0", "З": "3", "з": "3", "б": "6",
    "l": "1", "I": "1", "|": "1", "І": "1", "і": "1", "S": "5", "s": "5",
})


def parse_quantities(text: str) -> list[float]:
    if not text:
        return []
    cleaned = unicodedata.normalize("NFKC", text).translate(_NUMERIC_TRANSLATE)
    cleaned = cleaned.replace("−", "-").replace("–", "-").replace("—", "-")
    cleaned = re.sub(r"\s+", "", cleaned).replace(",", ".")
    if not re.search(r"\d", cleaned):
        return []
    if re.sub(r"[\d./-]", "", cleaned):
        return []
    cleaned = cleaned.strip(".")
    if not cleaned or not re.search(r"\d", cleaned):
        return []
    result: list[float] = []
    for piece in cleaned.split("/"):
        piece = piece.strip(".")
        if not piece or set(piece) <= {"-"}:
            continue
        piece = piece.strip("-")
        if not piece:
            continue
        if not re.fullmatch(r"\d+(?:\.\d+)?", piece):
            continue
        try:
            value = float(piece)
        except ValueError:
            continue
        if value != 0:
            result.append(value)
    return result
