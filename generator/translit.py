"""Транслитерация кириллицы латиницей. Пока одна система (ОВ-12 открыт)."""

import re

TABLE = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "ie", "ы": "y", "ь": "", "э": "e",
    "ю": "iu", "я": "ia",
}


def translit(s: str) -> str:
    out = []
    for ch in s:
        low = ch.lower()
        t = TABLE.get(low, ch)
        out.append(t.capitalize() if low in TABLE and ch != low else t)
    return "".join(out)


def slug(s: str) -> str:
    """Кусок адреса: латиница, цифры и дефисы."""
    return re.sub(r"[^a-z0-9]+", "-", translit(s).lower()).strip("-")
