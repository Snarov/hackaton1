"""Надписи на чертежах: длины, объекты и марки — для сверки с таблицами (crosscheck.py).

В ответ (answer.json) с чертежей ничего не идёт: формат ответа — строки спецификации и ведомости.
Надписи только сверяются с таблицами, расхождения попадают в отчёт сверки.

Как читаем. Детектор строк на целом листе пропускает часть надписей, особенно вертикальные
(длины участков вдоль трассы). Поэтому к обычному проходу добавлены ещё два: лист, повёрнутый
на 90°, и лист в уменьшенном масштабе. Прочтения одного места объединяются, остаётся самое
полное и уверенное.

Что извлекаем (общие правила оформления схем и планов):
- длины в выносках: «L=18м», «Lтр=16м» (труба, трасса), «Lкаб=29м» (кабель), «Запас ВОК-8 L=15м»;
- длины участков на схеме: число в тире вдоль линии, «-327,0-»; к нему — коды соседних надписей;
- выноски с объектами и марками: «ККС-1 ППК (проект.)», «Монтаж КРС-8 LC/UPC», «Врезка в муфту».
Не считаются: условные обозначения (легенда), общие указания (нумерованные абзацы), надписи
о существующих объектах («Сущ. колодец»).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import cv2
import numpy as np
from rapidfuzz import fuzz

from .keys import SOFT, to_cyr
from .ocr import rapid
from .pages import Page

PASSES = ((3, 1.0), (0, 0.6))  # (поворот np.rot90, масштаб) — сверх обычного прохода по листу
MIN_SCORE = 0.6  # прочтения ниже — мусор (штриховка, линии)
SAME_PLACE = 0.5  # пересечение рамок (доля меньшей) — одно и то же место листа
SIMILAR_SIZE = 0.7  # рамки близкого размера: из двух прочтений берём более уверенное
STACK_GAP = 0.45  # строки выноски: зазор по вертикали до стольких высот строки (абзац ниже — дальше)
STACK_OVERLAP = 0.6  # рамки соседних строк из разных проходов перекрываются до стольких высот
STACK_SHIFT = 1.5  # ... и левый край сдвинут не больше чем на столько высот (или перекрытие ≥ 50%)
NEAR = 2.5  # соседи числа-длины участка: в пределах стольких толщин надписи
LEGEND_LINES = 12  # легенда — не дальше стольких высот строки под заголовком
LEGEND_GAP = 3.0  # ... и строки без разрыва больше стольких высот
NOTE_MIN_CHARS = 60  # нумерованный абзац длиннее — общие указания, а не выноска
NOTE_MIN_WORDS = 15  # длинный абзац без длин — тоже указания
BARE_GAP = 2.5  # строка из одних длин — продолжение выноски не дальше стольких высот

LENGTH = re.compile(r"(?<![A-Za-zА-Яа-яЁё])L\s*(?P<sub>[A-Za-zА-Яа-яЁё]{0,5})\.?\s*[=:]\s*"
                    r"(?P<v>\d+(?:[.,]\d+)?)\s*(?P<u>к?[мМmM])?(?![A-Za-zА-Яа-яЁё\d])")
# курсивная «L» прочитана как «1», «l», «I» или «|» («ЗПТ40 1=16м»): только сразу перед «=»
# и только с единицей длины после числа
LENGTH_MISREAD = re.compile(r"[1lI|](?=\s?=\s?\d+(?:[.,]\d+)?\s?к?[мМmM](?![A-Za-zА-Яа-яЁё\d]))")
SEGMENT = re.compile(r"^[-–—~]\s*(\d{1,5}[.,]\d{1,2})\s*[-–—~]$")
SUB = str.maketrans({"m": "т", "p": "р", "k": "к", "a": "а", "b": "б", "M": "т", "P": "р", "K": "к"})
ACTIONS = ("монтаж", "установк", "прокладк", "врезк", "устройств", "подвеск", "укладк", "замен", "демонтаж",
           "перекладк", "переустройств", "отшурф", "разработк", "засыпк", "восстановлен")
LEGEND_TITLE = "условные обозначения"
# Строка легенды без заголовка: «КК-n — колодец ККС-2», «ВОК – кабель…»: короткий знак
# (без строчного слова), тире с пробелами и строчное пояснение; или марка с номером-заглушкой.
LEGEND_ENTRY = re.compile(r"^\s*(?![^\s—–]*[а-яёa-z]{3})[^\s—–]{1,15}\s+[—–-]\s+[а-яёa-z]")
PLACEHOLDER = re.compile(r"(?<![A-Za-zА-Яа-яЁё])[A-ZА-ЯЁ]{1,5}\s?-\s?[nNiхпи](?![A-Za-zА-Яа-яЁё\d])")
NUMBERED = re.compile(r"^\d{1,2}\s*[.)]\s*\S")


@dataclass
class Text:
    box: tuple[float, float, float, float]  # x0, y0, x1, y1 в координатах выпрямленного листа
    text: str  # как прочитано
    score: float
    vertical: bool = False

    @property
    def norm(self) -> str:
        return to_cyr(self.text)

    @property
    def w(self) -> float: return self.box[2] - self.box[0]
    @property
    def h(self) -> float: return self.box[3] - self.box[1]
    @property
    def thickness(self) -> float: return min(self.w, self.h)


@dataclass
class Length:
    value: float  # в метрах
    kind: str  # L | тр | каб | запас | отрезок
    line: int  # номер строки в блоке
    text: str  # строка, где записана длина


@dataclass
class Block:
    """Выноска или отдельная надпись: строки, стоящие друг под другом."""
    page: int
    lines: list[Text]
    lengths: list[Length] = field(default_factory=list)
    near: list[Text] = field(default_factory=list)  # соседние надписи (у длины участка)
    legend: bool = False
    notes: bool = False

    @property
    def text(self) -> str:
        return " ".join(t.norm for t in self.lines)

    @property
    def box(self) -> tuple[float, float, float, float]:
        ts = self.lines + self.near
        return (min(t.box[0] for t in ts), min(t.box[1] for t in ts),
                max(t.box[2] for t in ts), max(t.box[3] for t in ts))

    @property
    def soft(self) -> str:
        return self.text.lower().translate(SOFT)

    @property
    def existing(self) -> bool:
        """Надпись о существующем объекте: «Сущ. колодец», «Сущ.ОККТМ-…»."""
        return self.soft.startswith("суш")

    @property
    def action(self) -> bool:
        first = self.soft.split()[0] if self.soft.split() else ""
        return first.startswith(tuple(a.translate(SOFT) for a in ACTIONS))


# ---------- чтение ----------

def _unrotate(box: np.ndarray, k: int, H: int, W: int) -> np.ndarray:
    """Точки рамки из np.rot90(img, k) — обратно в координаты листа (H×W)."""
    x, y = box[:, 0], box[:, 1]
    if k == 1:
        return np.stack([W - 1 - y, x], 1)
    if k == 3:
        return np.stack([y, H - 1 - x], 1)
    return box


def _texts(boxes, txts, scores, scale: float = 1.0, k: int = 0, H: int = 0, W: int = 0) -> list[Text]:
    out = []
    for b, t, s in zip(boxes, txts, scores):
        b = _unrotate(np.asarray(b, dtype=np.float64) / scale, k, H, W)
        x0, y0 = b.min(0)
        x1, y1 = b.max(0)
        out.append(Text((float(x0), float(y0), float(x1), float(y1)), str(t).strip(), float(s),
                        vertical=(y1 - y0) > 1.5 * (x1 - x0) and len(str(t).strip()) > 1))
    return out


def read_texts(page: Page) -> list[Text]:
    """Надписи листа: прочтения всех проходов, по одному на место."""
    return merge(candidates(page))


def candidates(page: Page) -> list[Text]:
    """Все прочтения листа: обычный проход (уже сделан при подготовке листа) и дополнительные."""
    H, W = page.image.shape[:2]
    cands = _texts([ln.box for ln in page.lines], [ln.text for ln in page.lines], [ln.score for ln in page.lines])
    for k, scale in PASSES:
        img = np.ascontiguousarray(np.rot90(page.image, k))
        if scale != 1.0:
            img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        r = rapid(img, det=True, cls=True, rec=True)
        if r.boxes is not None:
            cands += _texts(r.boxes, r.txts, r.scores, scale, k, H, W)
    return cands


def _area(b) -> float:
    return max(b[2] - b[0], 0) * max(b[3] - b[1], 0)


def _inter(a, b) -> float:
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def merge(cands: list[Text]) -> list[Text]:
    """Одно место листа — одно прочтение. Крупные рамки первыми: обрывок строки, целиком
    лежащий в уже принятой рамке, отбрасывается; из двух рамок близкого размера остаётся
    более уверенное прочтение."""
    order = sorted((c for c in cands if c.score >= MIN_SCORE and c.text),
                   key=lambda c: (-_area(c.box), -c.score, c.box, c.text))
    kept: list[Text] = []
    for c in order:
        clash = [i for i, k in enumerate(kept)
                 if _inter(c.box, k.box) >= SAME_PLACE * min(_area(c.box), _area(k.box))]
        if not clash:
            kept.append(c)
            continue
        for i in clash:
            k = kept[i]
            if _area(c.box) >= SIMILAR_SIZE * _area(k.box) and c.score > k.score:
                kept[i] = c
                break
    return sorted(kept, key=lambda t: (round(t.box[1]), round(t.box[0]), t.text))


# ---------- выноски ----------

def _stacked(a: Text, b: Text) -> bool:
    """b — следующая строка той же выноски (под a) или продолжение той же строки."""
    h = min(a.h, b.h)
    gap = b.box[1] - a.box[3]
    overlap = min(a.box[2], b.box[2]) - max(a.box[0], b.box[0])
    below = -STACK_OVERLAP * h <= gap <= STACK_GAP * h and (
        overlap >= 0.5 * min(a.w, b.w) or abs(b.box[0] - a.box[0]) <= STACK_SHIFT * h)
    same_line = abs((a.box[1] + a.box[3]) - (b.box[1] + b.box[3])) / 2 < 0.4 * h and \
        0 <= b.box[0] - a.box[2] <= 1.0 * h
    return below or same_line


def group(texts: list[Text]) -> list[list[Text]]:
    """Строки выносок — в блоки (горизонтальные); вертикальные надписи — каждая сама по себе."""
    flat = [t for t in texts if not t.vertical]
    parent = list(range(len(flat)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(flat):
        for j, b in enumerate(flat):
            if i != j and _stacked(a, b):
                parent[find(j)] = find(i)
    groups: dict[int, list[Text]] = {}
    for i, t in enumerate(flat):
        groups.setdefault(find(i), []).append(t)
    out = [sorted(g, key=lambda t: (round(t.box[1]), t.box[0])) for g in groups.values()]
    out += [[t] for t in texts if t.vertical]
    return sorted(out, key=lambda g: (round(g[0].box[1]), round(g[0].box[0])))


def strip_lengths(line: str) -> str:
    """Строка без записей длин («Lкаб=29м») — для сравнения слов."""
    line = line.translate(str.maketrans({"δ": "б"}))
    return LENGTH.sub(" ", LENGTH_MISREAD.sub("L", line) if not LENGTH.search(line) else line)


def display(line: str) -> str:
    """Строка для отчёта: кириллица, длины в едином виде («Lmp =16m» → «Lтр=16м»)."""
    line = line.translate(str.maketrans({"δ": "б"}))
    if not LENGTH.search(line):
        line = LENGTH_MISREAD.sub("L", line)
    out, pos = [], 0
    for m in LENGTH.finditer(line):
        sub = m.group("sub").translate(SUB).lower()
        kind = "тр" if sub.startswith("тр") else "каб" if sub.startswith("к") else ""
        unit = "км" if (m.group("u") or "").lower().startswith("к") else "м"
        out += [to_cyr(line[pos:m.start()]), f"L{kind}={m.group('v').replace('.', ',')}{unit}"]
        pos = m.end()
    out.append(to_cyr(line[pos:]))
    return " ".join("".join(out).split())


def lengths_in(line: str) -> list[tuple[float, str]]:
    """Длины в строке выноски: (метры, вид). «L=15м» в строке «Запас …» — запас."""
    out = []
    reserve = "запас" in to_cyr(line).lower()
    line = line.translate(str.maketrans({"δ": "б"}))
    if not LENGTH.search(line):
        line = LENGTH_MISREAD.sub("L", line)
    for m in LENGTH.finditer(line):
        sub = m.group("sub").translate(SUB).lower()
        kind = "тр" if sub.startswith("тр") else "каб" if sub.startswith("к") else "L"
        if reserve and kind == "L":
            kind = "запас"
        v = float(m.group("v").replace(",", "."))
        if (m.group("u") or "").lower().startswith("к"):
            v *= 1000
        out.append((v, kind))
    return out


def segment_value(text: str) -> float | None:
    m = SEGMENT.match(text.strip())
    return float(m.group(1).replace(",", ".")) if m else None


def _dist(a, b) -> float:
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return float(np.hypot(dx, dy))


def mark_legend(blocks: list[Block], texts: list[Text]) -> None:
    """Блоки под заголовком «Условные обозначения» (и сам заголовок) — легенда."""
    for head in texts:
        t = head.norm.lower().translate(SOFT)
        title = LEGEND_TITLE.translate(SOFT)
        if len(t) < 0.8 * len(title) or fuzz.partial_ratio(title, t) < 80:
            continue
        h = head.h
        legend = {id(head)}
        last = head.box[3]
        for t2 in sorted(texts, key=lambda x: x.box[1]):
            if t2.vertical or t2.box[1] < head.box[3] - 0.3 * h or t2.box[1] > head.box[3] + LEGEND_LINES * h:
                continue
            if abs(t2.box[0] - head.box[0]) <= 3 * h and t2.box[1] - last <= LEGEND_GAP * h:
                legend.add(id(t2))
                last = max(last, t2.box[3])
        for b in blocks:
            if any(id(t) in legend for t in b.lines):
                b.legend = True


def is_bare_lengths(line: Text) -> bool:
    """Строка из одних длин («Lкаб=29м, Lтр=29м.»): продолжение выноски над ней."""
    rest = LENGTH.sub("", line.text.translate(str.maketrans({"δ": "б"})))
    return bool(lengths_in(line.text)) and not re.search(r"[A-Za-zА-Яа-яЁё]{3,}", rest)


def attach_bare(groups: list[list[Text]]) -> list[list[Text]]:
    """Строку из одних длин присоединяем к выноске над ней, даже если между ними пропала
    нечитаемая строка: зазор до BARE_GAP высот, левые края рядом."""
    out = [g for g in groups]
    for g in sorted(groups, key=lambda g: g[0].box[1]):
        if g[0].vertical or not all(is_bare_lengths(t) for t in g):
            continue
        top = g[0]
        best, best_gap = None, None
        for other in out:
            if other is g or other[0].vertical:
                continue
            last = other[-1]
            gap = top.box[1] - last.box[3]
            h = min(top.h, last.h)
            if -STACK_OVERLAP * h <= gap <= BARE_GAP * h and abs(top.box[0] - other[0].box[0]) <= STACK_SHIFT * h:
                if best_gap is None or gap < best_gap:
                    best, best_gap = other, gap
        if best is not None:
            best.extend(g)
            out = [x for x in out if x is not g]
    return out


def blocks_of(number: int, texts: list[Text]) -> list[Block]:
    blocks = [Block(number, g) for g in attach_bare(group(texts))]
    mark_legend(blocks, texts)
    for b in blocks:
        if any(LEGEND_ENTRY.match(t.norm) or PLACEHOLDER.search(t.norm) for t in b.lines):
            b.legend = True
    for b in blocks:
        for i, line in enumerate(b.lines):
            for v, kind in lengths_in(line.text):
                b.lengths.append(Length(v, kind, i, line.text))
            if (v := segment_value(line.text)) is not None:
                b.lengths.append(Length(v, "отрезок", i, line.text))
                if len(b.lines) == 1:
                    # одиночное число в тире: изделие подписано рядом, вдоль той же линии
                    r = NEAR * line.thickness
                    b.near = [t for t in texts if t is not line and _dist(line.box, t.box) <= r
                              and segment_value(t.text) is None]
        first = b.lines[0].norm
        if not b.lengths and ((NUMBERED.match(first) and len(b.text) >= NOTE_MIN_CHARS)
                              or len(b.text.split()) >= NOTE_MIN_WORDS):
            b.notes = True
    return blocks


def read_drawing(page: Page) -> list[Block]:
    """Выноски и надписи листа без таблицы (схема, план, разрез)."""
    return blocks_of(page.number, read_texts(page))
