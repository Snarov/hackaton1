"""Strict field interpretation. Never infer missing digits from prose."""
import re
from decimal import Decimal

DASHES = str.maketrans({"–": "-", "—": "-", "−": "-", "‑": "-"})
UNITS = set(("м м2 м3 км км2 см см2 см3 мм мм2 шт кг т г л компл к-т комплект пара ед рул уп "
             "м.п пог.м км.каб км.тр км.труб км.линии км.цепи км.вол га чел.ч маш.ч точка "
             "место участок узел линия стык соединение набор секция стр.дл пролет опора").split())


def unit_parts(raw):
    raw = "".join(raw.lower().split()).translate(str.maketrans("mk²³", "мк23"))
    raw = re.sub(r"^\$?(м)\^([23])\$?$", r"\1\2", raw)
    parts = tuple(x.strip(".") for x in raw.split("/"))
    if all(part in UNITS or re.fullmatch(r"км\.[а-яё]{2,12}", part) for part in parts):
        return parts
    return ()


def quantities(raw):
    # A space between digits could separate alternative readings. Do not join them.
    raw = re.sub(r"\s*/\s*", "/", raw.strip().translate(DASHES)).replace(",", ".")
    parts = raw.split("/")
    if not 1 <= len(parts) <= 2 or not all(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?|-", p) for p in parts):
        return ()
    return tuple(None if p == "-" else Decimal(p) for p in parts)


def pairs(unit, qty):
    us, qs = unit_parts(unit), quantities(qty)
    if not us or len(us) != len(qs):
        return []
    return [(u, int(q) if q == int(q) else float(q)) for u, q in zip(us, qs) if q]


def confirmed(readings):
    """Allow differences in notation, reject conflicting or illegible readings."""
    numbers = [quantities(s) for s in readings]
    return len(numbers) >= 2 and bool(numbers[0]) and len(set(numbers)) == 1
