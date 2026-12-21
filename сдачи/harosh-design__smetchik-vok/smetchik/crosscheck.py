"""Сверка: спецификация ↔ ведомость объёмов работ, надписи чертежей ↔ таблицы.

Только отчёт. Строки ответа не меняются и не добавляются: в answer.json — то, что написано
в спецификации и ведомости. Сверка показывает, где документ сам себе противоречит.

Спецификация ↔ ВОР. Для позиции спецификации ищем строки ВОР с тем же изделием: сначала по марке
с числами («ОККТМ-…-8», «ПуГВ-6,0», «КРН-4»), затем по буквенному коду («ЗПТ»), затем по словам
наименования (главное существительное и ещё хотя бы одно слово). Количество позиции должно
равняться одной строке, сумме всех найденных строк или сумме части из них. Для штучных изделий
учитывается кратность из текста работы («в составе … 3 кольца»). Числа при одном и том же слове
(«на 4 волокна» и «на 8 волокон») сравниваются отдельно.

Чертежи ↔ таблицы, по шагам:
1. выноска, текст которой повторяет наименование строки, сравнивается с этой строкой;
2. длина с чертежа, равная строке с тем же изделием, — подтверждение;
3. для строки, которую так подтвердить не удалось, складываем все длины того же изделия на листе
   (план и схема показывают одну трассу, поэтому листы не складываются между собой);
4. длины, не нашедшие пары, перечисляются: на чертеже есть, в таблицах такой величины нет.
Штучные объекты считаются по выноскам с той же маркой («ККС-1 ППК (проект.)»). Марки из выносок
работ, которых нет ни в спецификации, ни в ВОР, тоже перечисляются (с похожей маркой из таблиц).
"""
from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from .drawings import Block, Length, display, strip_lengths
from .keys import (SHAPE, Code, Keys, Unit, Word, anagram, code_match, codes_in, fmt, is_noun,
                   lemma, lemmas, letter_class, shape, similarity, similarity_words, to_cyr, unit_of, word_match, words_in)

CABLE_ALLOWANCE = 0.05  # кабеля в таблице может быть больше длины по чертежу на столько (запас)
TOTAL_REPORT = 0.10  # сумму длин листа показываем, если она отличается от строки не больше чем на столько
SUBSET_MAX = 12  # сумму части строк ищем перебором, если строк не больше
STRONG_HIT, STRONG_WORDS, STRONG_SIM = 3, 2, 0.75  # выноска повторяет наименование строки (в том числе словами)
RELATED_HIT, RELATED_SIM = 2, 0.5  # выноска и строка — об одном изделии
HINT_RATIO = 50  # похожая марка из таблиц для марки, которой там нет
CABLE_NOUNS = {"кабель", "провод"}
PIPE_NOUNS = {"труба", "канализация", "трубопровод"}
STATUS_ORDER = {"differs": 0, "missing": 1, "close": 2, "ok": 3}
SOURCE = {"spec": "спецификация", "vor": "ВОР"}


# ---------- строки таблиц ----------

@dataclass
class Row:
    source: str  # spec | vor
    index: int  # номер в materials / works
    item: dict
    u: Unit | None
    keys: Keys
    head: str  # главное существительное наименования (лемма)
    cls: str  # cable | pipe | ''
    kind: str  # каб | тр | ''

    @property
    def page(self) -> int:
        return self.item["page"]

    @property
    def name(self) -> str:
        return self.item["name"]

    @property
    def qty(self) -> float:
        return float(self.item["qty"])

    @property
    def unit(self) -> str:
        return self.item["unit"]

    @property
    def base(self) -> float:
        return self.qty * (self.u.factor if self.u else 1)

    def ref(self) -> dict:
        return {"source": self.source, "index": self.index, "page": self.page, "rows": self.item.get("_rows"),
                "pos": self.item.get("pos", ""), "name": self.name, "unit": self.unit, "qty": self.item["qty"]}

    def label(self) -> str:
        return f"{SOURCE[self.source]}, лист {self.page}: «{self.name}» {fmt(self.qty)} {self.unit}"


def head_noun(words: list[Word]) -> str:
    for w in words:
        if is_noun(w.text):
            return lemma(w.text)
    return ""


TOKEN = re.compile(r"[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё0-9]*(?:[-.,]\d[\d.,]*)*|\d+")


def object_class(text: str) -> str:
    """Класс изделия по первому существительному или коду кабеля и трубы, перед которым нет
    предлога: «Прокладка ВОК-8 в трубе» — кабель, «Прокладка трубы» — труба."""
    prev = ""
    for tok in TOKEN.findall(to_cyr(text)):
        low = tok.lower()
        if prev not in ("в", "во", "по", "через", "из", "на", "под", "для", "с"):
            codes = codes_in(tok)
            cls = next((letter_class(c) for c in codes if letter_class(c)), "")
            if cls:
                return cls
            if low.isalpha() and len(low) >= 3:
                lem = lemma(low)
                if lem in CABLE_NOUNS:
                    return "cable"
                if lem in PIPE_NOUNS:
                    return "pipe"
        prev = low
    return ""


def make_rows(materials: list[dict], works: list[dict]) -> list[Row]:
    rows = []
    for source, items in (("spec", materials), ("vor", works)):
        for i, it in enumerate(items):
            text = f"{it['name']} {it.get('mark', '')}".strip()
            keys = Keys.of(text)
            u = unit_of(it["unit"])
            cls = object_class(it["name"]) or object_class(text)
            kind = (u.kind if u else "") or {"cable": "каб", "pipe": "тр"}.get(cls, "")
            rows.append(Row(source, i, it, u, keys, head_noun(keys.words), cls, kind))
    return rows


def equal(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


# ---------- спецификация ↔ ВОР ----------

def _relation(m: Row, w: Row) -> tuple[int, list[str]]:
    """Насколько надёжно строка ВОР — о той же позиции спецификации: 3 — общая марка с числами,
    2 — общий буквенный код, 1 — общее главное слово и ещё одно; 0 — не о ней."""
    notes = []
    head_hit = bool(m.head) and any(m.head in lemmas(x.text) or word_match(Word(m.head), x) for x in w.keys.words)
    for a in m.keys.codes:
        for b in w.keys.codes:
            if not (a.has_digits and b.has_digits) or not code_match(a, b):
                continue
            if a.letters in ("Ø", "x") and not head_hit:
                continue
            return 3, notes
    for a in m.keys.codes:
        for b in w.keys.codes:
            if a.letters in ("Ø", "x") or b.letters in ("Ø", "x") or len(a.letters) < 2:
                continue
            if shape(a.letters) == shape(b.letters):
                return 2, notes
            if anagram(a, b):
                return 2, [f"марка написана по-разному: «{a.text}» и «{b.text}»"]
    if head_hit:
        hit, _ = similarity(Keys(m.keys.words, []), Keys(w.keys.words, []))
        if hit >= 2:
            return 1, notes
    return 0, notes


def multiplier(w: Row, head: str) -> int:
    """Кратность из текста работы: «в составе … 3 кольца» — 3 на каждую единицу работы.
    Одиночная «З» перед словом — это цифра 3 курсивом."""
    toks = re.findall(r"[А-Яа-яЁёA-Za-z]+|\d+", to_cyr(w.name))
    for prev, tok in zip(toks, toks[1:]):
        if len(tok) >= 3 and (head in lemmas(tok.lower()) or word_match(Word(head), Word(tok.lower()))):
            if prev.isdigit() and 1 < int(prev) < 100:
                return int(prev)
            if prev in ("З", "з"):
                return 3
    return 1


COUNTED = re.compile(r"(?<![\w.,\-])(\d{1,4})\s+([А-Яа-яЁё]{3,})")


def attributes(text: str) -> dict[str, set[int]]:
    """Числа при словах: «на 4 волокна» → {волокно: {4}}."""
    out: dict[str, set[int]] = {}
    for n, word in COUNTED.findall(to_cyr(text)):
        out.setdefault(lemma(word.lower()), set()).add(int(n))
    return out


def attribute_conflicts(a: str, b: str) -> list[str]:
    x, y = attributes(a), attributes(b)
    return [f"{lemma_}: {', '.join(map(str, sorted(x[lemma_])))} и {', '.join(map(str, sorted(y[lemma_])))}"
            for lemma_ in sorted(set(x) & set(y)) if not (x[lemma_] & y[lemma_])]


def _explain(target: float, pool: list[tuple[Row, float]], family: str):
    """Чем объясняется количество: одна строка, все строки или часть строк (их сумма)."""
    for w, v in pool:
        if equal(v, target):
            return [(w, v)]
    if len(pool) >= 2 and equal(sum(v for _, v in pool), target):
        return pool
    if family != "count" and 2 < len(pool) <= SUBSET_MAX:
        for size in range(2, len(pool)):
            for combo in itertools.combinations(pool, size):
                if equal(sum(v for _, v in combo), target):
                    return list(combo)
    return None


def _expr(parts: list[tuple[Row, float]], mult: dict[int, int] | None = None) -> str:
    out = []
    for w, _ in parts:
        k = (mult or {}).get(id(w), 1)
        out.append(f"{fmt(w.qty)} {w.unit}" + (f" × {k}" if k > 1 else ""))
    return " + ".join(out)


def _without_lead(w: Row) -> Row:
    """Строка ВОР без первого слова — обычно это действие («Прокладка труб…»), которое не должно
    совпадать с изделием («Прокладка герметизирующая»)."""
    return Row(w.source, w.index, w.item, w.u, Keys(w.keys.words[1:], w.keys.codes), w.head, w.cls, w.kind)


def check_tables(rows: list[Row]) -> list[dict]:
    spec = [r for r in rows if r.source == "spec" and r.u]
    vor = [r for r in rows if r.source == "vor" and r.u]
    checks = []
    for m in spec:
        tiers: dict[int, list[Row]] = {3: [], 2: [], 1: []}
        notes: list[str] = []
        for w in vor:
            if w.u.family != m.u.family:
                continue
            if (m.cls == "pipe" and w.kind == "каб") or (m.cls == "cable" and w.kind == "тр"):
                continue  # кабель в трубе — не количество трубы, и наоборот
            tier, n = _relation(m, w)
            if tier:
                tiers[tier].append(w)
                notes += [x for x in n if x not in notes]
        mult = {id(w): multiplier(w, m.head) if m.u.family == "count" and m.head else 1 for w in vor}
        found, pool = None, []
        for t in (3, 2, 1):
            pool = tiers[3] + (tiers[2] if t <= 2 else []) + (tiers[1] if t <= 1 else [])
            if not pool:
                continue
            found = _explain(m.base, [(w, w.base * mult[id(w)]) for w in pool], m.u.family)
            if found:
                break
        title = m.name
        if not any(tiers.values()):
            # Строка о том же изделии, но в несравнимых единицах (шт против м2, нечитаемая
            # единица): называем её, а не пишем, что строки нет. Только по марке с числами или
            # главному слову — общий буквенный код («ВОК») слишком слаб без общей единицы.
            alien = [w for w in rows if w.source == "vor" and (not w.u or w.u.family != m.u.family)
                     and (_relation(m, w)[0] == 3
                          or _relation(m, w)[0] == 1 and _relation(m, _without_lead(w))[0] == 1)]
            detail = f"«{m.name}» {fmt(m.qty)} {m.unit}: в ВОР нет строки с этим изделием"
            if alien:
                detail = (f"«{m.name}» {fmt(m.qty)} {m.unit}: в ВОР "
                          + "; ".join(f"«{w.name}» {fmt(w.qty)} {w.unit}" for w in alien)
                          + " — единицы не сравнить")
            checks.append(_check("spec-vor", "missing", title, detail, [m, *alien], []))
            continue
        if found:
            status = "ok"
            used = found
            detail = (f"спецификация {fmt(m.qty)} {m.unit} = ВОР {_expr(used, mult)}"
                      + (f" (строк: {len(used)})" if len(used) > 1 else ""))
        else:
            best = next(tiers[t] for t in (3, 2, 1) if tiers[t])
            vals = [(w, w.base * mult[id(w)]) for w in best]
            single = min(vals, key=lambda wv: (abs(wv[1] - m.base), wv[0].index))
            total = sum(v for _, v in vals)
            used = vals if len(vals) > 1 and abs(total - m.base) < abs(single[1] - m.base) else [single]
            got = sum(v for _, v in used)
            status = "differs"
            detail = (f"спецификация {fmt(m.qty)} {m.unit}, в ВОР {_expr(used, mult)}"
                      f" — разница {fmt((got - m.base) / m.u.factor)} {m.unit}")
        conflicts = sorted({c for w, _ in used for c in attribute_conflicts(m.name, w.name)})
        if conflicts:
            status = "differs"
            detail += "; расходятся числа при словах — " + "; ".join(conflicts)
        if notes:
            detail += "; " + "; ".join(notes)
        checks.append(_check("spec-vor", status, title, detail, [m, *[w for w, _ in used]], []))
    return checks


# ---------- чертежи ----------

def vocabulary(rows: list[Row]) -> dict[str, Code]:
    """Марки и коды из таблиц, по начертанию (см. keys.shape)."""
    vocab: dict[str, Code] = {}
    for r in rows:
        for c in r.keys.codes:
            if c.letters in ("Ø", "x"):
                continue
            s = shape(c.full)
            if len(s) >= 3 and s not in vocab:
                vocab[s] = c
    return dict(sorted(vocab.items()))


def scan(text: str, vocab: dict[str, Code]) -> list[Code]:
    """Марки таблиц в надписи чертежа с поправкой на ошибки OCR: «37T 40» — это «ЗПТ 40»,
    «Вок-8» — «ВОК-8». Границы проверяются по исходному тексту."""
    t = to_cyr(text).upper()
    chars, idx = [], []
    for i, ch in enumerate(t):
        if ch in " -–()":
            continue
        chars.append(ch.translate(SHAPE))
        idx.append(i)
    sh = "".join(chars)
    found = []
    for s, code in vocab.items():
        start = 0
        while (k := sh.find(s, start)) >= 0:
            start = k + 1
            a, b = idx[k], idx[k + len(s) - 1]
            before = t[a - 1] if a else " "
            after = t[b + 1] if b + 1 < len(t) else " "
            if before.isalnum():
                continue
            if code.full[-1].isdigit() and after.isdigit():
                continue
            if not code.full[-1].isdigit() and after.isalpha():
                continue
            found.append(code)
            break
    return found


@dataclass
class Fact:
    """Выноска чертежа с ключами для сравнения."""
    block: Block
    keys: Keys
    line_codes: list[list[Code]] = field(default_factory=list)

    @property
    def page(self) -> int:
        return self.block.page


def make_fact(b: Block, vocab: dict[str, Code]) -> Fact:
    line_codes = []
    for line in b.lines:
        codes = codes_in(line.norm) + scan(line.text, vocab)
        line_codes.append(_uniq(codes))
    near_codes = _uniq([c for t in b.near for c in codes_in(t.norm) + scan(t.text, vocab)])
    codes = _uniq([c for cs in line_codes for c in cs] + near_codes)
    full = {c.letters for c in codes if c.has_digits}
    codes = [c for c in codes if c.has_digits or c.letters not in full]  # «ВОК» при «ВОК-8» — лишний
    text = " ".join(to_cyr(strip_lengths(line.text)) for line in b.lines)
    letters = {c.letters.lower() for c in codes}
    words = [w for w in words_in(text) if w.text not in letters]
    return Fact(b, Keys(words, codes), line_codes)


def _uniq(codes: list[Code]) -> list[Code]:
    seen, out = set(), []
    for c in codes:
        if c.full not in seen:
            seen.add(c.full)
            out.append(c)
    return out


def length_kind(f: Fact, L: Length) -> str:
    """«L=» без пометки: по марке в той же строке — труба (тр) или кабель (каб)."""
    if L.kind != "L":
        return L.kind
    classes = {letter_class(c) for c in (f.line_codes[L.line] or f.keys.codes)} - {""}
    if classes == {"pipe"}:
        return "тр"
    if classes == {"cable"}:
        return "каб"
    return "L"


PREFER = {"каб": ("каб", "L", "отрезок", "запас"), "тр": ("тр", "L", "отрезок"),
          "": ("L", "отрезок", "тр", "каб", "запас")}


def pick(f: Fact, r: Row) -> Length | None:
    """Длина выноски, которую сравниваем со строкой: вид длины — как у строки
    (кабель — Lкаб, труба и трасса — Lтр), иначе L без пометки."""
    for kind in PREFER[r.kind]:
        for L in f.block.lengths:
            if length_kind(f, L) == kind:
                return L
    return None


def strong(hit: int, words: int, sim: float) -> bool:
    return hit >= STRONG_HIT and words >= STRONG_WORDS and sim >= STRONG_SIM


def related(f: Fact, r: Row) -> tuple[bool, int, float]:
    hit, sim = similarity(f.keys, r.keys)
    shared = any(code_match(a, b) for a in f.keys.codes for b in r.keys.codes
                 if a.letters not in ("Ø", "x") and b.letters not in ("Ø", "x") and len(a.letters) >= 2)
    return shared or (hit >= RELATED_HIT and sim >= RELATED_SIM), hit, sim


def _box(f: Fact) -> list[int]:
    return [round(v) for v in f.block.box]


def _where(f: Fact, L: Length | None = None) -> dict:
    return {"page": f.page, "box": _box(f), "text": " / ".join(display(t.text) for t in f.block.lines),
            "raw": " / ".join(t.text for t in f.block.lines), "value": L.value if L else None}


def _status(v: float, r: Row) -> str:
    t = r.base
    if equal(v, t):
        return "ok"
    if r.kind == "каб" and t > v and (t - v) <= CABLE_ALLOWANCE * v:
        return "close"
    return "differs"


def _diff(v: float, r: Row) -> str:
    d = r.base - v
    if equal(v, r.base):
        return ""
    note = f" — разница {fmt(d)} м" if r.u.family == "length" else f" — разница {fmt(d)}"
    if _status(v, r) == "close":
        note += f" (запас кабеля {fmt(round(100 * d / v, 1))} %)"
    return note


def check_drawings(rows: list[Row], blocks: list[Block]) -> list[dict]:
    vocab = vocabulary(rows)
    facts = [make_fact(b, vocab) for b in blocks if not (b.legend or b.notes)]
    lens = [f for f in facts if f.block.lengths and not f.block.existing]
    length_rows = [r for r in rows if r.u and r.u.family == "length"]
    checks: list[dict] = []
    used: set[tuple[int, int]] = set()  # (лист, строка) уже в паре
    explained: set[int] = set()
    confirmed: set[int] = set()

    # 1. выноска повторяет наименование строки
    pairs = []
    for f in lens:
        for r in length_rows:
            hit, words, sim = similarity_words(f.keys, r.keys)
            L = pick(f, r)
            if strong(hit, words, sim) and L:
                pairs.append((-sim, -hit, f.page, f.block.box[1], r.source, r.index, id(f), f, r, L))
    pairs.sort(key=lambda p: p[:6])
    best_kind: set[tuple[int, str, str]] = set()
    for *_, f, r, L in pairs:
        if (f.page, id(r)) in used or (id(f), r.kind, r.source) in best_kind:
            continue
        used.add((f.page, id(r)))
        best_kind.add((id(f), r.kind, r.source))
        explained.add(id(f))
        st = _status(L.value, r)
        if st == "ok":
            confirmed.add(id(r))
        checks.append(_check("drawing-length", st, r.name,
                             f"лист {f.page}: «{display(L.text)}» — {fmt(L.value)} м; {r.label()}{_diff(L.value, r)}",
                             [r], [_where(f, L)]))

    # 2. длина равна строке с тем же изделием
    for f in sorted(lens, key=lambda f: (f.page, f.block.box[1], f.block.box[0])):
        if id(f) in explained:
            continue
        cands = []
        for r in length_rows:
            if (f.page, id(r)) in used:
                continue
            rel, hit, sim = related(f, r)
            L = pick(f, r)
            if rel and L and equal(L.value, r.base):
                cands.append((-sim, -hit, r.source, r.index, r, L))
        if cands:
            *_, r, L = min(cands, key=lambda c: c[:4])
            used.add((f.page, id(r)))
            explained.add(id(f))
            confirmed.add(id(r))
            checks.append(_check("drawing-length", "ok", r.name,
                                 f"лист {f.page}: «{display(L.text)}» — {fmt(L.value)} м; {r.label()}", [r], [_where(f, L)]))

    # 3. сумма длин того же изделия на листе
    pages = sorted({f.page for f in lens})
    for r in length_rows:
        if id(r) in confirmed:
            continue
        for p in pages:
            group = [(f, pick(f, r)) for f in lens if f.page == p and related(f, r)[0] and pick(f, r)]
            if len(group) < 2:
                continue
            total = sum(L.value for _, L in group)
            st = _status(total, r)
            if st == "differs" and abs(total - r.base) > TOTAL_REPORT * r.base:
                continue
            explained.update(id(f) for f, _ in group)
            expr = " + ".join(fmt(L.value) for _, L in group)
            checks.append(_check("drawing-total", st, r.name,
                                 f"лист {p}: {expr} = {fmt(total)} м; {r.label()}{_diff(total, r)}",
                                 [r], [_where(f, L) for f, L in group]))

    # 4. длины без пары: по листу и ближайшей строке о том же изделии — одной записью
    left: dict[tuple[int, int], list[tuple[Fact, Length]]] = {}
    hint: dict[tuple[int, int], Row | None] = {}
    for f in lens:
        if id(f) in explained:
            continue
        rel = [(related(f, r), r) for r in length_rows]
        rel = [(hit, sim, r) for (ok, hit, sim), r in rel if ok and pick(f, r)]
        r = max(rel, key=lambda x: (x[1], x[0], -abs(pick(f, x[2]).value - x[2].base), -x[2].index))[2] if rel else None
        key = (f.page, id(r) if r else 0)
        left.setdefault(key, []).append((f, pick(f, r) if r else f.block.lengths[0]))
        hint[key] = r
    for key, items in left.items():
        r = hint[key]
        what = ", ".join(f"«{display(L.text)}» {fmt(L.value)} м" for _, L in items)
        many = len(items) > 1
        detail = f"лист {key[0]}: {what} — в таблицах {'таких величин' if many else 'такой величины'} нет"
        if r:
            detail += f" (ближайшая строка о том же: {r.label()})"
        title = ", ".join(display(L.text) for _, L in items)
        checks.append(_check("drawing-only", "missing", title, detail, [r] if r else [],
                             [_where(f, L) for f, L in items]))

    checks += check_counts(rows, facts)
    checks += check_marks(rows, facts, vocab)
    return checks


def check_counts(rows: list[Row], facts: list[Fact]) -> list[dict]:
    """Штучные объекты: сколько выносок с той же маркой на каждом листе."""
    labels = [f for f in facts if not f.block.existing]
    out = []
    for r in rows:
        if not r.u or r.u.family != "count":
            continue
        per_page: dict[int, list[Fact]] = {}
        for f in labels:
            shared = [1 for a in f.keys.codes for b in r.keys.codes
                      if a.has_digits and b.has_digits and a.letters not in ("Ø", "x") and code_match(a, b)]
            if shared or strong(*similarity_words(f.keys, r.keys)):
                per_page.setdefault(f.page, []).append(f)
        if not per_page:
            continue
        counts = {p: len(fs) for p, fs in sorted(per_page.items())}
        st = "ok" if any(equal(n, r.base) for n in counts.values()) else "differs"
        where = ", ".join(f"лист {p} — {n}" for p, n in counts.items())
        out.append(_check("drawing-count", st, r.name, f"{r.label()}; надписей на чертежах: {where}",
                          [r], [_where(f) for fs in per_page.values() for f in fs]))
    return out


def check_marks(rows: list[Row], facts: list[Fact], vocab: dict[str, Code]) -> list[dict]:
    """Марка в выноске работы или проектируемого объекта, которой нет в таблицах."""
    known = list(vocab.values())
    out, seen = [], set()
    for f in facts:
        b = f.block
        if b.existing or not (b.action or "проект" in b.soft):
            continue
        for line, codes in zip(b.lines, f.line_codes):
            if line.norm.lower().startswith(("сущ", "суш")):
                continue
            for c in codes:
                if not c.has_digits or c.letters in ("Ø", "x") or (f.page, c.full) in seen:
                    continue
                if any(code_match(c, k) for k in known):
                    continue
                seen.add((f.page, c.full))
                near = max(((fuzz.ratio(shape(c.full), shape(k.full)), k.full) for k in known if k.has_digits),
                           default=(0, ""))
                detail = f"лист {f.page}: марка «{c.text}» в надписи «{display(b.text)}» — в спецификации и ВОР её нет"
                if near[0] >= HINT_RATIO:
                    detail += f"; похожая в таблицах: «{near[1]}»"
                refs = [r for r in rows if near[0] >= HINT_RATIO and any(k.full == near[1] for k in r.keys.codes)]
                out.append(_check("drawing-mark", "missing", c.full, detail, refs[:3], [_where(f)]))
    return out


# ---------- отчёт ----------

def _check(kind: str, status: str, title: str, detail: str, refs: list[Row], drawing: list[dict]) -> dict:
    return {"type": kind, "status": status, "title": title, "detail": detail,
            "table": [r.ref() for r in refs], "drawing": drawing}


TYPE_ORDER = {"spec-vor": 0, "drawing-length": 1, "drawing-total": 2, "drawing-count": 3, "drawing-mark": 4,
              "drawing-only": 5}


def crosscheck(materials: list[dict], works: list[dict], blocks: list[Block]) -> dict:
    rows = make_rows(materials, works)
    checks = check_tables(rows) + check_drawings(rows, blocks)
    checks.sort(key=lambda c: (TYPE_ORDER[c["type"]], STATUS_ORDER[c["status"]]))
    summary = {s: sum(c["status"] == s for c in checks) for s in STATUS_ORDER}
    return {"summary": summary, "checks": checks}
