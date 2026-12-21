"""Ключи для сверки: марки и коды изделий, слова наименований, единицы измерения.

Сверка ищет одно и то же изделие в спецификации, ведомости объёмов работ и надписях чертежей.
Общего номера у них нет, поэтому сравниваем то, что пишется одинаково: марки и коды («ВОК-8»,
«ЗПТ 40», «ККС-1», «ПуГВ-6,0»), диаметры и размеры («ф40», «50х50») и слова наименований
с учётом словоформ, сокращений («сущ.», «гофр.») и типичных ошибок OCR на курсиве.
Всё здесь — общие правила письма в проектной документации, к документу ничего не привязано.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache

from rapidfuzz import fuzz

from .lexicon import morph

# ---------- двойники букв ----------

# греческие буквы, которые OCR выдаёт на месте кириллицы курсивом
GREEK = str.maketrans({"Π": "П", "π": "п", "Γ": "Г", "Δ": "Д", "δ": "б", "α": "а", "ρ": "р", "κ": "к",
                       "μ": "м", "τ": "т", "ο": "о", "ε": "е", "Λ": "Л", "λ": "л", "Φ": "Ф", "φ": "ф",
                       "Ο": "О", "Ρ": "Р", "Κ": "К", "Μ": "М", "Τ": "Т", "Ε": "Е", "Α": "А", "Β": "В",
                       "Η": "Н", "Χ": "Х", "Υ": "У"})
# латинские двойники: заглавные — по начертанию; строчные — как их читает OCR на курсиве
# («т» курсивом похожа на «m», «п» — на «n», «и» — на «u»)
LATIN_TWINS = {**dict(zip("ABCEHKMOPTXY", "АВСЕНКМОРТХУ")),
               "a": "а", "c": "с", "e": "е", "k": "к", "m": "т", "n": "п", "o": "о", "p": "р", "u": "и",
               "x": "х", "y": "у"}
LETTER_RUN = re.compile(r"[A-Za-zА-Яа-яЁё]+")
CYR = re.compile(r"[А-Яа-яЁё]")
DIGIT_Z = re.compile(r"(?<![\dA-Za-zА-Яа-яЁё])3(?=[А-ЯЁа-яё])|(?<=[А-ЯЁ])3(?=[А-ЯЁ])")


def _run_to_cyr(m: re.Match) -> str:
    run = m.group()
    letters = [ch for ch in run if "a" <= ch.lower() <= "z"]
    if not letters:
        return run
    if CYR.search(run) or all(ch in LATIN_TWINS for ch in letters):
        return "".join(LATIN_TWINS.get(ch, ch) for ch in run)
    return run  # настоящая латиница: LC/UPC, SDR, L=


def to_cyr(text: str) -> str:
    """Двойники в кириллицу (по сплошным отрезкам букв), цифра 3 в начале или внутри
    кириллического слова — буква «З» («3ПТ» → «ЗПТ», «3апас» → «Запас», «КД3С» → «КДЗС»)."""
    t = text.translate(GREEK)
    t = LETTER_RUN.sub(_run_to_cyr, t)
    return DIGIT_Z.sub("З", t)


# ---------- коды и марки ----------

STOP_CODES = {"ТУ", "ГОСТ", "ОСТ", "СП", "СНИП", "ТКП", "СТБ", "РД", "ВСН", "BY", "РФ", "РБ", "ОВ",
              "ГИП", "ИЗМ", "ВУ"}  # «ВУ» — код страны BY в «ТУ BY …», прочитанный кириллицей
CODE = re.compile(
    r"(?<![\wА-Яа-яЁё])"
    r"(?P<letters>[A-ZА-ЯЁ][A-Za-zА-Яа-яЁё]*)"
    r"(?P<num>(?:\s?[-–]\s?|\s)?\d[\d.,]*(?:\s?[-–]\s?\d[\d.,]*)*(?:\s?[-–]?\s?\(\d[\d.,]*\))?)?")
DIAMETER = re.compile(r"(?:(?<![А-Яа-яЁёA-Za-z])[ØøФф]|диам\.?|Ду)\s?(\d+(?:[.,]\d+)?)")
DIMENSION = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s?[хxХX×]\s?(\d+(?:[.,]\d+)?)"
                       r"(?:\s?[хxХX×]\s?(\d+(?:[.,]\d+)?))?(?![\d.,]*\d)")
NUMBERS = re.compile(r"\d+(?:[.,]\d+)?")
CABLE_CODES = ("ВОК", "ОК")  # волоконно-оптический кабель и марки ОК…: ОКЛ, ОКК, ОККТМ, ОКСН
PIPE_CODES = ("ЗПТ", "ПНД", "ПЭТ", "ПВХ", "ПЭ", "ПП", "ПЭНД")


def _num(s: str) -> str:
    return s.replace(",", ".").rstrip(".")


@dataclass(frozen=True)
class Code:
    letters: str  # буквенная часть, заглавными: «ЗПТ»
    full: str  # с числами: «ЗПТ-40»; у кода без чисел совпадает с letters
    text: str  # как написано

    @property
    def has_digits(self) -> bool:
        return self.full != self.letters


def codes_in(text: str) -> list[Code]:
    """Коды и марки в тексте (уже в кириллице, см. to_cyr): буквенная часть с двумя и больше
    заглавными, за ней — числа через дефис или пробел. Диаметр после кода («ЗПТ ф40», «ПНД Ф25»,
    «ПЭТф110») даёт ещё и составной код «ЗПТ-40». Диаметры — «Ø40», размеры — «50x50»."""
    out: list[Code] = []
    for m in CODE.finditer(text):
        letters, num = m.group("letters"), m.group("num") or ""
        dia_tail = re.search(r"[фФ]$", letters)
        if dia_tail and sum(ch.isupper() for ch in letters[:-1]) >= 2 and num:
            # «ПЭТф110»: буква диаметра приклеена к коду
            core = letters[:-1].upper().replace("Ё", "Е")
            d = _num(NUMBERS.search(num).group())
            out += [Code(core, core, m.group()), Code(core, f"{core}-{d}", m.group()), Code("Ø", f"Ø{d}", m.group())]
            continue
        if sum(ch.isupper() for ch in letters) < 2:
            continue
        core = letters.upper().replace("Ё", "Е")
        if core in STOP_CODES:
            continue
        groups = [_num(g) for g in NUMBERS.findall(num)]
        full = "-".join([core] + groups)
        out.append(Code(core, full, m.group().strip()))
        if not groups:
            # диаметр сразу после буквенного кода: «(ЗПТ) ф40», «ПНД Ф25», «ПНД диам.25»
            j = m.end()
            while j < len(text) and text[j] in " )(":
                j += 1
            d = DIAMETER.match(text, j)
            if d:
                out.append(Code(core, f"{core}-{_num(d.group(1))}", m.group() + " " + d.group()))
    for m in DIAMETER.finditer(text):
        out.append(Code("Ø", f"Ø{_num(m.group(1))}", m.group()))
    for m in DIMENSION.finditer(text):
        dims = "x".join(_num(g) for g in m.groups() if g)
        out.append(Code("x", dims, m.group()))
    seen, uniq = set(), []
    for c in out:
        if c.full not in seen:
            seen.add(c.full)
            uniq.append(c)
    return uniq


# классы похожих знаков: сравниваем коды с чертежей с кодами таблиц с поправкой на ошибки OCR
SHAPE = str.maketrans({"З": "3", "з": "3", "О": "0", "O": "0", "о": "0", "o": "0", "Б": "6", "б": "6",
                       "7": "П", "Ё": "Е", **{k: v for k, v in LATIN_TWINS.items() if k.isupper()}})


def shape(code: str) -> str:
    """Начертание кода без разделителей: «ЗПТ-40» и прочитанное «37T 40» дают одно и то же."""
    return re.sub(r"[\s\-–()]", "", code.upper()).translate(SHAPE).replace(",", ".")


def letter_class(code: Code) -> str:
    """Класс изделия по буквенному коду: cable | pipe | ''."""
    if code.letters.startswith(CABLE_CODES):
        return "cable"
    if code.letters in PIPE_CODES:
        return "pipe"
    return ""


# ---------- слова ----------

STOP_WORDS = {"для", "без", "под", "над", "при", "или", "что", "как", "все", "это", "его", "так", "через",
              "между", "внимание", "диам", "отв"}
STOP_PREFIXES = ("проект",)  # «проект.», «проектируемый» — пометка состояния, а не изделие
PREPOSITIONS = {"в", "во", "на", "по", "из", "для", "под", "через", "с", "со", "от", "до", "у", "к", "о", "без"}
SOFT = str.maketrans({"б": "в", "д": "в", "и": "у", "щ": "ш", "ё": "е", "й": "и"})  # курсивные пары OCR
WORD = re.compile(r"[А-Яа-яЁё]+(\.)?")


@dataclass(frozen=True)
class Word:
    text: str
    abbr: bool = False  # сокращение с точкой: «сущ.», «гофр.»


def words_in(text: str) -> list[Word]:
    """Значимые слова (от трёх букв, без служебных) в нижнем регистре, по порядку."""
    out = []
    for m in WORD.finditer(to_cyr(text)):
        raw = m.group().rstrip(".")
        if sum(ch.isupper() for ch in raw) >= 2:
            continue  # код или аббревиатура («ВОК», «ПуГВ»): сравнивается как код
        w = raw.lower()
        if len(w) < 3 or w in STOP_WORDS or w.startswith(STOP_PREFIXES):
            continue
        out.append(Word(w, bool(m.group(1))))
    return out


@lru_cache(maxsize=None)
def lemma(word: str) -> str:
    return morph().parse(word)[0].normal_form


@lru_cache(maxsize=None)
def lemmas(word: str) -> frozenset[str]:
    """Начальные формы по всем разборам: «люков» — и «люк», и «люковый»."""
    return frozenset(p.normal_form for p in morph().parse(word))


@lru_cache(maxsize=None)
def is_noun(word: str) -> bool:
    p = morph().parse(word)
    return bool(p) and p[0].tag.POS == "NOUN"


def word_match(a: Word, b: Word) -> bool:
    x, y = a.text, b.text
    if x == y:
        return True
    sx, sy = x.translate(SOFT), y.translate(SOFT)
    if sx == sy or lemmas(x) & lemmas(y):
        return True
    short, long_, short_w = (sx, sy, a) if len(sx) <= len(sy) else (sy, sx, b)
    if long_.startswith(short) and (len(short) >= 4 or short_w.abbr):
        return True
    # одна основа, разные окончания (в том числе у слов, которых нет в словаре из-за OCR)
    common = len(os.path.commonprefix([sx, sy]))
    if len(short) >= 5 and common >= max(4, len(short) - 3):
        return True
    return len(short) >= 6 and sx[0] == sy[0] and fuzz.ratio(sx, sy) >= 85


def code_match(a: Code, b: Code) -> bool:
    """Одна марка: полное совпадение начертаний; код без чисел совпадает с кодом той же буквенной
    части с числами («ВОК» и «ВОК-8»)."""
    if a.full == b.full or shape(a.full) == shape(b.full):
        return True
    if a.letters in ("Ø", "x") or b.letters in ("Ø", "x"):
        return False
    if not a.has_digits or not b.has_digits:
        return shape(a.letters) == shape(b.letters)
    return False


def anagram(a: Code, b: Code) -> bool:
    """Переставленные буквы в коде из четырёх и больше букв («КДЗС» и «КЗДС»)."""
    return (len(a.letters) >= 4 and a.letters != b.letters and sorted(a.letters) == sorted(b.letters)
            and (not a.has_digits or not b.has_digits or a.full[len(a.letters):] == b.full[len(b.letters):]))


@dataclass
class Keys:
    """Ключи текста: слова и коды."""
    words: list[Word]
    codes: list[Code]

    @classmethod
    def of(cls, text: str) -> "Keys":
        t = to_cyr(text)
        return cls(words_in(t), codes_in(t))

    def tokens(self) -> list[Word | Code]:
        return [*self.words, *self.codes]


def _token_match(a, b) -> bool:
    if isinstance(a, Word) and isinstance(b, Word):
        return word_match(a, b)
    if isinstance(a, Code) and isinstance(b, Code):
        return code_match(a, b)
    return False


def similarity(a: Keys, b: Keys) -> tuple[int, float]:
    """Сколько слов и кодов меньшего набора нашлось в большем и какая это доля."""
    hit, _, sim = similarity_words(a, b)
    return hit, sim


def similarity_words(a: Keys, b: Keys) -> tuple[int, int, float]:
    """То же, что similarity, и отдельно — сколько из совпавших слова (а не коды)."""
    ta, tb = a.tokens(), b.tokens()
    if not ta or not tb:
        return 0, 0, 0.0
    small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    hits = [s for s in small if any(_token_match(s, t) for t in big)]
    return len(hits), sum(isinstance(s, Word) for s in hits), len(hits) / len(small)


def shared_codes(a: Keys, b: Keys, digits: bool = True) -> list[tuple[Code, Code]]:
    """Пары совпавших кодов; digits — только коды с числами, диаметры и размеры."""
    out = []
    for x in a.codes:
        for y in b.codes:
            if digits and not (x.has_digits and y.has_digits):
                continue
            if code_match(x, y):
                out.append((x, y))
    return out


# ---------- единицы ----------

@dataclass(frozen=True)
class Unit:
    family: str  # length | count | area | volume | mass
    factor: float  # множитель к базовой единице семейства (м, шт, м2, м3, кг)
    kind: str = ""  # каб — длина кабеля, тр — длина трубы или трассы


UNITS = {
    "м": Unit("length", 1), "км": Unit("length", 1000), "п.м": Unit("length", 1), "пог.м": Unit("length", 1),
    "м.п": Unit("length", 1), "10м": Unit("length", 10), "100м": Unit("length", 100), "1000м": Unit("length", 1000),
    "км.каб": Unit("length", 1000, "каб"), "км.кабеля": Unit("length", 1000, "каб"), "м.каб": Unit("length", 1, "каб"),
    "км.тр": Unit("length", 1000, "тр"), "км.трассы": Unit("length", 1000, "тр"), "км.ленты": Unit("length", 1000),
    "шт": Unit("count", 1), "компл": Unit("count", 1), "кмпл": Unit("count", 1), "к-т": Unit("count", 1),
    "м2": Unit("area", 1), "100м2": Unit("area", 100), "м3": Unit("volume", 1), "100м3": Unit("volume", 100),
    "1000м3": Unit("volume", 1000), "кг": Unit("mass", 1), "т": Unit("mass", 1000),
}
BASE = {"length": "м", "count": "шт", "area": "м2", "volume": "м3", "mass": "кг"}


def unit_of(unit: str) -> Unit | None:
    return UNITS.get(unit.lower().replace(" ", "").rstrip("."))


def fmt(v: float) -> str:
    """Число как в документе: запятая, без лишних нулей."""
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return s.replace(".", ",") if s != "-0" else "0"
