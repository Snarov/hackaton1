"""Заготовки текста: пропуски, падежи имён, проверка, что фактов вне пропусков нет.

Пропуск — {имя} или {имя:падеж}, падеж задаётся вопросом: у кого, кому, кого, кем, о ком.
Род глагола — [мужской|женский], выбирается по первому персонажу среди пропусков.
"""

import re

CASES = {"кто": 0, "у кого": 1, "кому": 2, "кого": 3, "кем": 4, "о ком": 5}
SLOT = re.compile(r"\{([^{}:]+)(?::([^{}]+))?\}")
GENDER = re.compile(r"\[([^\[\]|]*)\|([^\[\]|]*)\]")

HUSH = set("жшчщц")
FLEETING = {"Павел": "Павл"}
FEMALE_FIRST_EXTRA = {"Эмили", "Грейс", "Emily", "Grace", "Laura", "Hannah", "Любовь", "Alice", "Элис",
                      "Sophie", "Софи", "Lucy", "Люси", "Rachel", "Рэйчел", "Megan", "Меган", "Helen", "Хелен",
                      "Ruth", "Рут", "Florence", "Флоренс", "Harriet", "Харриет", "Isabel", "Изабел",
                      "Margaret", "Маргарет", "Phoebe", "Фиби", "Rosalind", "Розалинд", "Beatrice", "Беатрис",
                      "Eleanor", "Charlotte"}
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря"]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December"]


class TemplateError(Exception):
    pass


def is_person(value: str) -> bool:
    return bool(re.fullmatch(r"[А-ЯЁA-Z][а-яёa-z]+ [А-ЯЁA-Z][а-яёa-z-]+", value))


def is_female(name: str) -> bool:
    first = name.split()[0]
    if first in FEMALE_FIRST_EXTRA:
        return True
    return first[-1] in "аяa"


def _masc_first(n: str, c: int) -> str:
    if n in FLEETING:
        s = FLEETING[n]
        return [n, s + "а", s + "у", s + "а", s + "ом", s + "е"][c]
    if n.endswith("ий"):
        s = n[:-2]
        return [n, s + "ия", s + "ию", s + "ия", s + "ием", s + "ии"][c]
    if n[-1] in "ьй":
        s = n[:-1]
        return [n, s + "я", s + "ю", s + "я", s + "ем", s + "е"][c]
    if n[-1] in "аеёиоуыэюя":
        return n
    return [n, n + "а", n + "у", n + "а", n + ("ем" if n[-1] in HUSH else "ом"), n + "е"][c]


def _fem_first(n: str, c: int) -> str:
    if n.endswith("ия"):
        s = n[:-2]
        return [n, s + "ии", s + "ии", s + "ию", s + "ией", s + "ии"][c]
    if n.endswith("я"):
        s = n[:-1]
        return [n, s + "и", s + "е", s + "ю", s + "ей", s + "е"][c]
    if n.endswith("а"):
        s = n[:-1]
        gen = "и" if s[-1] in "гкхжшчщ" else "ы"
        return [n, s + gen, s + "е", s + "у", s + ("ей" if s[-1] in HUSH else "ой"), s + "е"][c]
    return n


def _masc_sur(n: str, c: int) -> str:
    if re.search(r"(ск|цк)ий$", n):
        s = n[:-2]
        return [n, s + "ого", s + "ому", s + "ого", s + "им", s + "ом"][c]
    if re.search(r"(ов|ев|ёв|ин|ын)$", n):
        return [n, n + "а", n + "у", n + "а", n + "ым", n + "е"][c]
    if n[-1] in "аеёиоуыэюя":
        return n
    return [n, n + "а", n + "у", n + "а", n + ("ем" if n[-1] in HUSH else "ом"), n + "е"][c]


def _fem_sur(n: str, c: int) -> str:
    if re.search(r"(ск|цк)ая$", n):
        s = n[:-2]
        return [n, s + "ой", s + "ой", s + "ую", s + "ой", s + "ой"][c]
    if re.search(r"(ова|ева|ёва|ина|ына)$", n):
        s = n[:-1]
        return [n, s + "ой", s + "ой", s + "у", s + "ой", s + "ой"][c]
    return n


def decline(name: str, case: str) -> str:
    """Имя персонажа в падеже. Латиница, ники и прочее не склоняются."""
    if case not in CASES:
        raise TemplateError(f"неизвестный падеж «{case}»")
    c = CASES[case]
    if c == 0 or not re.fullmatch(r"[А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё-]+", name):
        return name
    first, sur = name.split()
    if is_female(name):
        return f"{_fem_first(first, c)} {_fem_sur(sur, c)}"
    return f"{_masc_first(first, c)} {_masc_sur(sur, c)}"


def fill(title: str, template: str, values: dict[str, str]) -> str:
    """Подставить факты в пропуски заготовки."""
    for name, _ in SLOT.findall(template):
        if name not in values:
            raise TemplateError(f"заготовка «{title}»: нечем заполнить пропуск «{name}»")
    person = next((values[n] for n, _ in SLOT.findall(template) if is_person(values[n])), None)
    female = bool(person) and is_female(person)
    text = GENDER.sub(lambda m: m.group(2) if female else m.group(1), template)
    return SLOT.sub(lambda m: decline(values[m.group(1)], m.group(2) or "кто"), text)


DATE = re.compile(r"\d{1,2} (?:" + "|".join(MONTHS + MONTHS_EN) + r") \d{4}")
OUTSIDE = [
    re.compile(r"«([^»]+)»"),
    DATE,
    re.compile(r"\b[A-Z]{2} \d{3,4}\b"),
    re.compile(r"\+\d[\d ()-]{7,}\d"),
    re.compile(r"\b\d{4} [A-Z]{2}-\d\b"),
    re.compile(r"(?<=[^.!?:\s—] )[А-ЯЁ][а-яё]+ [А-ЯЁ][а-яё]+"),
    re.compile(r"(?<=[^.!?:\s—] )[A-Z][a-z]+ [A-Z][a-z]+"),
]


def facts_outside_slots(template: str) -> list[str]:
    """Что в заготовке похоже на факт, но стоит вне пропуска: имена, названия,
    даты, номера рейсов, телефоны, номера машин."""
    text = GENDER.sub(lambda m: m.group(1), SLOT.sub("◊", template))
    found = []
    for rx in OUTSIDE:
        for m in rx.finditer(text):
            value = m.group(1) if rx.groups else m.group(0)
            if value.strip("◊ ") and value not in found:
                found.append(value)
    return found


def check_template(title: str, template: str) -> None:
    found = facts_outside_slots(template)
    if found:
        raise TemplateError(f"заготовка «{title}»: факт вне пропуска: {', '.join(found)}")


def date_text(iso: str, lang: str) -> str:
    y, m, d = (int(x) for x in iso.split("-"))
    if lang == "ru":
        return f"{d} {MONTHS[m - 1]} {y} года"
    return f"{d} {MONTHS_EN[m - 1]} {y}"
