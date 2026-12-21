"""Strict field interpretation. Never infer missing digits from prose."""
import re
from decimal import Decimal

DASHES = str.maketrans({"–": "-", "—": "-", "−": "-", "‑": "-"})
UNITS = set(("м м2 м3 км км2 см см2 см3 мм мм2 шт кг т г л мл дм дм2 дм3 компл к-т комплект пара пар ед рул уп "
             "м.п п.м пог.м га чел.ч маш.ч чел.-ч маш.-ч час ч смена сут точка "
             "место участок узел линия стык соединение набор секция стр.дл пролет опора "
             "точек узлов мест линий участков соединений опор стыков штук приборов изделий секций "
             "рулон упаковка пачка блок прибор изделие наборов лист листов комплектов "
             "квт вт квт.ч а в ква кн мпа м3/ч л/с т/ч м/с т.км т-км").split())
LENGTH_SUFFIX = re.compile(r"(?:к?м)\.(?:каб(?:еля)?|тр(?:уб[ы]?)?|лини[ия]|цеп[иь]|вол(?:окна)?|пров(?:ода)?|лент[аы]|трасс[аы])")


def unit_parts(raw):
    raw = "".join(raw.lower().split()).translate(str.maketrans("mk²³", "мк23"))
    raw = re.sub(r"\$?(м)\^?\{?([23])\}?\$?", r"\1\2", raw)
    if raw.strip(".") in UNITS:
        return (raw.strip("."),)
    scale = re.fullmatch(r"(10{1,4})([а-я].*)", raw.strip("."))
    if scale and scale[2] in UNITS:
        # Preserve the printed unit and its scale. Never multiply the quantity.
        return (scale[1]+" "+scale[2],)
    parts = tuple(x.strip(".") for x in raw.split("/"))
    if all(part in UNITS or LENGTH_SUFFIX.fullmatch(part) for part in parts):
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
    # A dash reserves an empty slot. One unit and one actual value are unambiguous.
    if len(us) == 1 and len(qs) == 2 and qs.count(None) == 1:
        qs = tuple(q for q in qs if q is not None)
    if not us or len(us) != len(qs):
        return []
    return [(u, int(q) if q == int(q) else float(q)) for u, q in zip(us, qs) if q]


def confirmed(readings):
    """Allow differences in notation, reject conflicting or illegible readings."""
    numbers = [quantities(s) for s in readings]
    return len(numbers) >= 2 and bool(numbers[0]) and len(set(numbers)) == 1
