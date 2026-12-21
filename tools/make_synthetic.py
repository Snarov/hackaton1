"""Синтетические «сканы» рабочей документации того же рода, что и выданный документ.

Вымышленные объекты, вымышленные марки и объёмы; подписи и организации закрашены чёрным, как в
оригинале. Рядом с каждым PDF пишется эталон `<имя>.gold.json` в формате answer.json.

  python tools/make_synthetic.py каталог/                       → каталог/<имя>.pdf + <имя>.gold.json
  python tools/make_synthetic.py каталог/ --font noteworthy …  → каталог/<шрифт>/<имя>.pdf + эталон
  python tools/make_synthetic.py каталог/ --font all            → все шрифты из FONTS

Рукописные шрифты (hand=True) рисуются по словам с разбросом: сдвиг строки, наклон и размер
каждого слова слегка гуляют, как у надписи от руки. Шрифты — системные шрифты macOS с кириллицей.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

DPI = 200
MM = DPI / 25.4
INK = 20

_SYS = "/System/Library/Fonts/"
_SUP = _SYS + "Supplemental/"
# имя → ((файл, индекс) обычного, (файл, индекс) жирного, рукописный ли)
FONTS = {
    "arial": ((_SUP + "Arial Italic.ttf", 0), (_SUP + "Arial Bold Italic.ttf", 0), False),
    "noteworthy": ((_SYS + "Noteworthy.ttc", 0), (_SYS + "Noteworthy.ttc", 1), True),
    "bradley": ((_SUP + "Bradley Hand Bold.ttf", 0), (_SUP + "Bradley Hand Bold.ttf", 0), True),
    "comic": ((_SUP + "Comic Sans MS.ttf", 0), (_SUP + "Comic Sans MS Bold.ttf", 0), True),
    "chalkboard": ((_SUP + "ChalkboardSE.ttc", 0), (_SUP + "ChalkboardSE.ttc", 2), True),
    "marker": ((_SYS + "MarkerFelt.ttc", 0), (_SYS + "MarkerFelt.ttc", 1), True),
    "brush": ((_SUP + "Brush Script.ttf", 0), (_SUP + "Brush Script.ttf", 0), True),
}
FONT, FONT_B, HAND = FONTS["arial"]
JIT = random.Random(0)  # разброс рукописных слов; пересоздаётся на каждый документ


WIDTH = 1.0  # множитель кегля: строка в любом шрифте занимает ту же ширину, что в Arial, и вёрстка не едет


def set_font(name: str) -> None:
    global FONT, FONT_B, HAND, JIT, WIDTH
    FONT, FONT_B, HAND = FONTS[name]
    JIT = random.Random(0)
    sample = "Прокладка кабеля в трубе ПНД 0,492 шт."
    ref = ImageFont.truetype(FONTS["arial"][0][0], 100).getlength(sample)
    WIDTH = min(1.0, ref / ImageFont.truetype(FONT[0], 100, index=FONT[1]).getlength(sample)) * (0.95 if HAND else 1.0)


def mm(v: float) -> int:
    return round(v * MM)


_cache: dict = {}


def font(size_mm: float, bold: bool = False) -> ImageFont.FreeTypeFont:
    path, idx = FONT_B if bold else FONT
    key = (path, idx, mm(size_mm * WIDTH))
    if key not in _cache:
        _cache[key] = ImageFont.truetype(path, key[2], index=idx)
    return _cache[key]


def hand_text(img: Image.Image, xy, s: str, fnt: ImageFont.FreeTypeFont, anchor: str, fill: int) -> None:
    """Надпись «от руки»: слова по одному, у каждого свой сдвиг, наклон и размер."""
    sp = fnt.getlength(" ")
    words = [(w, fnt.font_variant(size=max(6, round(fnt.size * JIT.uniform(0.93, 1.07)))), sp * JIT.uniform(1.0, 1.5))
             for w in s.split(" ")]
    total = sum(f.getlength(w) + gap for w, f, gap in words) - words[-1][2]
    x = {"l": xy[0], "m": xy[0] - total / 2, "r": xy[0] - total}[anchor[0]]
    asc, desc = fnt.getmetrics()  # у всех слов общая линия строки, как её задаёт вертикальная привязка
    base = xy[1] + {"a": asc, "t": asc, "m": (asc - desc) / 2, "s": 0, "b": -desc, "d": -desc}[anchor[1]]
    for w, f, gap in words:
        if not w:
            x += gap
            continue
        l, t, r, b = f.getbbox(w, anchor="ls")
        pad = mm(1)
        tile = Image.new("L", (r - l + 2 * pad, b - t + 2 * pad), 0)
        ImageDraw.Draw(tile).text((pad - l, pad - t), w, font=f, fill=255, anchor="ls")
        tile = tile.rotate(JIT.uniform(-2.5, 2.5), resample=Image.BICUBIC, expand=True)
        dx = (tile.width - (r - l + 2 * pad)) // 2
        dy = (tile.height - (b - t + 2 * pad)) // 2
        ox = round(x + l - pad - dx)
        oy = round(base + t - pad - dy + JIT.uniform(-0.4, 0.4) * MM)
        img.paste(fill, (ox, oy), tile)
        x += f.getlength(w) + gap


def fmt(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def disp_unit(u: str) -> str:
    return {"м2": "м²", "м3": "м³"}.get(u, u)


# ───────────────────────── листы и штамп ─────────────────────────

class Sheet:
    def __init__(self, w_mm: float, h_mm: float, rng: random.Random):
        self.w, self.h = mm(w_mm), mm(h_mm)
        self.img = Image.new("L", (self.w, self.h), 255)
        self.d = ImageDraw.Draw(self.img)
        self.rng = rng
        self.left, self.top, self.right, self.bottom = mm(20), mm(5), self.w - mm(5), self.h - mm(5)
        self.d.rectangle([self.left, self.top, self.right, self.bottom], outline=INK, width=4)

    def text(self, xy, s, size=5.0, bold=False, anchor="la", fill=INK):
        if HAND and s.strip():
            hand_text(self.img, xy, s, font(size, bold), anchor, fill)
        else:
            self.d.text(xy, s, font=font(size, bold), fill=fill, anchor=anchor)

    def line(self, p, q, w=2):
        self.d.line([p, q], fill=INK, width=w)

    def cell(self, x0, y0, x1, y1, s="", size=4.2, anchor="mm", bold=False):
        self.d.rectangle([x0, y0, x1, y1], outline=INK, width=2)
        if s:
            ax = {"l": x0 + mm(1.5), "m": (x0 + x1) // 2, "r": x1 - mm(1.5)}[anchor[0]]
            fnt = font(size, bold)
            lines = wrap(s, fnt, x1 - x0 - mm(3))
            while len(lines) * mm(size * 1.2) > y1 - y0 - mm(1) and size > 2.4:
                size -= 0.3
                fnt = font(size, bold)
                lines = wrap(s, fnt, x1 - x0 - mm(3))
            for k, ln in enumerate(lines):
                cy = (y0 + y1) // 2 + round((k - (len(lines) - 1) / 2) * mm(size * 1.2))
                self.text((ax, cy), ln, size, bold, anchor)

    def redact(self, x0, y0, x1, y1):
        self.d.rectangle([x0, y0, x1, y1], fill=0)

    def stamp(self, code: str, obj: str, title: str, n: int, total: int):
        """Основная надпись по ГОСТ 21.101: 185 × 55 мм в правом нижнем углу."""
        x1, y1 = self.right, self.bottom
        x0, y0 = x1 - mm(185), y1 - mm(55)
        # левый блок: 11 строк по 5 мм, колонки 7+10+10+15+10+10 (изм…дата) и ролей 17+23+15+10
        cols = [mm(v) for v in (7, 10, 10, 15, 15, 10)]
        xs = [x0]
        for c in cols:
            xs.append(xs[-1] + c)
        for r in range(11):
            ya, yb = y0 + mm(5 * r), y0 + mm(5 * r + 5)
            if r == 5:
                for c, lab in enumerate(["Изм.", "Кол.уч", "Лист", "№док.", "Подп.", "Дата"]):
                    self.cell(xs[c], ya, xs[c + 1], yb, lab, 3.0)
            elif r > 5:
                roles = ["Разраб.", "Провер.", "ГИП", "Н.контр.", "Утв."]
                self.cell(xs[0], ya, xs[2], yb, roles[r - 6], 3.2)
                self.cell(xs[2], ya, xs[4], yb)
                self.cell(xs[4], ya, xs[5], yb)
                self.cell(xs[5], ya, xs[6], yb, "2026", 3.0)
            else:
                for c in range(6):
                    self.cell(xs[c], ya, xs[c + 1], yb)
        self.redact(xs[2] + 4, y0 + mm(31), xs[5] - 4, y0 + mm(54))
        # правый блок
        bx = xs[6]
        self.cell(bx, y0, x1, y0 + mm(15), code, 6.0, bold=False)
        mid = x1 - mm(50)
        self.cell(bx, y0 + mm(15), mid, y0 + mm(40), obj, 3.6)
        self.cell(bx, y0 + mm(40), mid, y1, title, 4.6)
        self.cell(mid, y0 + mm(15), mid + mm(18), y0 + mm(20), "Стадия", 3.0)
        self.cell(mid + mm(18), y0 + mm(15), mid + mm(34), y0 + mm(20), "Лист", 3.0)
        self.cell(mid + mm(34), y0 + mm(15), x1, y0 + mm(20), "Листов", 3.0)
        self.cell(mid, y0 + mm(20), mid + mm(18), y0 + mm(27), "П", 4.2)
        self.cell(mid + mm(18), y0 + mm(20), mid + mm(34), y0 + mm(27), str(n), 4.2)
        self.cell(mid + mm(34), y0 + mm(20), x1, y0 + mm(27), str(total), 4.2)
        self.cell(mid, y0 + mm(27), x1, y1)
        self.redact(mid + 6, y0 + mm(30), x1 - 6, y1 - mm(3))
        # штампы «Инв. № подл.» над левой рамкой
        self.text((self.left + mm(2), self.top + mm(2)), "Инв. № подл.   Подп. и дата   Взам. инв. №", 3.0)
        self.text((self.right - mm(2), self.bottom + mm(1.5)), "Формат " + ("А3" if self.w > mm(400) else "А4"), 2.8, anchor="ra")

    def body_bottom(self) -> int:
        return self.bottom - mm(55) - mm(2)


# ───────────────────────── таблицы ─────────────────────────

def wrap(s: str, fnt: ImageFont.FreeTypeFont, width: int) -> list[str]:
    if HAND:
        width *= 0.97  # запас на разброс размера и пробелов у рукописных слов
    out, cur = [], ""
    for word in s.split(" "):
        t = (cur + " " + word).strip()
        if fnt.getlength(t) <= width or not cur:
            cur = t
        else:
            out.append(cur)
            cur = word
    out.append(cur)
    return out


class Table:
    def __init__(self, sh: Sheet, x0: int, y0: int, widths: list[int], header: list[str], size: float = 4.4,
                 header_h: float = 14, align: list[str] | None = None):
        self.sh, self.x0, self.y, self.widths, self.size = sh, x0, y0, widths, size
        self.xs = [x0]
        for w in widths:
            self.xs.append(self.xs[-1] + w)
        self.align = align or ["m"] * len(widths)
        self.pad = mm(1.5)
        h = mm(header_h)
        for i, lab in enumerate(header):
            fnt = font(4.0)
            lines = wrap(lab, fnt, widths[i] - 2 * self.pad)
            sh.d.rectangle([self.xs[i], self.y, self.xs[i + 1], self.y + h], outline=INK, width=2)
            for k, ln in enumerate(lines):
                cy = self.y + h // 2 + round((k - (len(lines) - 1) / 2) * mm(4.8))
                sh.text(((self.xs[i] + self.xs[i + 1]) // 2, cy), ln, 4.0, anchor="mm")
        self.y += h

    def row(self, cells: list[str], kind: str = "row", indent: int = 0, min_h: float = 8.0) -> bool:
        """Рисует строку; False, если не помещается на лист."""
        sh, fnt = self.sh, font(self.size, kind == "group")
        wrapped = []
        for i, c in enumerate(cells):
            ind = indent if i == self.name_col() else 0
            wrapped.append(wrap(c, fnt, self.widths[i] - 2 * self.pad - ind) if c else [])
        lines = max([len(w) for w in wrapped] + [1])
        h = max(mm(min_h), lines * mm(self.size * 1.25) + mm(3))
        if self.y + h > sh.body_bottom():
            raise RuntimeError(f"строка не помещается на лист: {cells[:2]}")
        for i, w in enumerate(wrapped):
            sh.d.rectangle([self.xs[i], self.y, self.xs[i + 1], self.y + h], outline=INK, width=2)
            for k, ln in enumerate(w):
                ty = self.y + mm(1.8) + k * mm(self.size * 1.25)
                if kind == "group" and i == self.name_col():
                    cx = (self.xs[i] + self.xs[i + 1]) // 2
                    sh.text((cx, ty), ln, self.size, True, "ma")
                    wd = fnt.getlength(ln)
                    sh.line((cx - wd / 2, ty + mm(self.size * 1.15)), (cx + wd / 2, ty + mm(self.size * 1.15)), 2)
                elif self.align[i] == "m":
                    sh.text(((self.xs[i] + self.xs[i + 1]) // 2, ty), ln, self.size, False, "ma")
                elif self.align[i] == "r":
                    sh.text((self.xs[i + 1] - self.pad, ty), ln, self.size, False, "ra")
                else:
                    sh.text((self.xs[i] + self.pad + (indent if i == self.name_col() else 0), ty), ln, self.size, False, "la")
        self.y += h
        return True

    def name_col(self) -> int:
        return getattr(self, "_name_col", 1)

    def fill(self, h_mm: float = 8.0):
        while self.y + mm(h_mm) <= self.sh.body_bottom():
            for i in range(len(self.widths)):
                self.sh.d.rectangle([self.xs[i], self.y, self.xs[i + 1], self.y + mm(h_mm)], outline=INK, width=2)
            self.y += mm(h_mm)
        if self.y < self.sh.body_bottom():
            for i in range(len(self.widths)):
                self.sh.d.rectangle([self.xs[i], self.y, self.xs[i + 1], self.sh.body_bottom()], outline=INK, width=2)


# ───────────────────────── страницы ─────────────────────────

def vor_page(sh, doc, rows, n, total):
    """rows: ('group', title) | ('item', num, name, unit, qty) | ('multi', num, name, [(sub, unit, qty)...]) | ('need', ...)"""
    sh.text((sh.left + (sh.right - sh.left) // 2, sh.top + mm(8)), "", 6)
    t = Table(sh, sh.left + mm(5), sh.top + mm(12), [mm(14), mm(100), mm(20), mm(22), mm(11)],
              ["№№ п/п", "Наименование работ", "Ед. изм.", "Кол-во", "Прим."], 4.6, 14, ["m", "l", "m", "m", "l"])
    t._name_col = 1
    for r in rows:
        if r[0] == "group":
            t.row(["", r[1], "", "", ""], "group")
        elif r[0] == "item":
            t.row([str(r[1]), r[2], disp_unit(r[3]), fmt(r[4]), ""])
        else:
            t.row([str(r[1]), r[2], "", "", ""])
            for sub, u, q in r[3]:
                t.row(["", "- " + sub, disp_unit(u), fmt(q), ""], indent=mm(12))
    t.fill()
    sh.stamp(doc["code"] + ".ВОР", doc["obj"], "Ведомость объемов работ", n, total)


def spec_page(sh, doc, rows, n, total):
    """rows: ('group', title) | ('item', pos, name, mark, unit, qty)"""
    ws = [mm(v) for v in (12, 78, 55, 20, 22, 16, 16, 18, 28)]
    t = Table(sh, sh.left + mm(5), sh.top + mm(12), ws,
              ["Поз.", "Наименование и техническая характеристика", "Тип, марка, обозначение документа, опросного листа",
               "Код продукции", "Поставщик", "Ед. изм.", "Кол-во", "Масса 1 ед., кг", "Примечание"], 4.4, 16,
              ["m", "l", "m", "m", "m", "m", "m", "m", "l"])
    t._name_col = 1
    for r in rows:
        if r[0] == "group":
            t.row(["", r[1], "", "", "", "", "", "", ""], "group")
        else:
            t.row([r[1], r[2], r[3], "", "", disp_unit(r[4]), fmt(r[5]), "", ""], min_h=9)
    t.fill(9)
    sh.stamp(doc["code"] + ".С", doc["obj"], "Спецификация оборудования, изделий и материалов", n, total)


def title_page(sh, doc, contents, n, total):
    cx = sh.left + (sh.right - sh.left) // 2
    sh.text((cx, sh.top + mm(22)), "Содержание тома", 8, True, "ma")
    t = Table(sh, sh.left + mm(5), sh.top + mm(40), [mm(40), mm(105), mm(20)], ["Обозначение", "Наименование", "Примечание"],
              4.6, 10, ["l", "l", "l"])
    t._name_col = 1
    for code, name in contents:
        t.row([code, name, ""])
    t.fill()
    sh.stamp(doc["code"] + ".С", doc["obj"], "Содержание тома", n, total)


def notes_page(sh, doc, paragraphs, n, total):
    cx = sh.left + (sh.right - sh.left) // 2
    sh.text((cx, sh.top + mm(12)), "Общие данные", 8, True, "ma")
    y = sh.top + mm(30)
    fnt = font(4.6)
    for p in paragraphs:
        for ln in wrap(p, fnt, sh.right - sh.left - mm(20)):
            sh.text((sh.left + mm(8), y), ln, 4.6)
            y += mm(6.4)
        y += mm(2.5)
    sh.stamp(doc["code"] + ".ОД", doc["obj"], "Общие данные", n, total)


def scheme_page(sh, doc, spec, n, total, rng):
    """Схема трассы: дорога, трасса ВОК, колодцы с пикетажом."""
    L, R = sh.left + mm(10), sh.right - mm(10)
    cy = sh.top + mm(95)
    for dy in (-mm(18), mm(18)):
        sh.line((L, cy + dy), (R, cy + dy), 3)
    for x in range(L, R, mm(14)):
        sh.line((x, cy), (x + mm(7), cy), 2)
    sh.text((L + mm(2), cy - mm(30)), spec["road"], 5, True)
    route_y = cy + mm(30)
    for x in range(L, R, mm(8)):
        sh.line((x, route_y), (x + mm(5), route_y), 5)
    n_w = spec["wells"]
    step = (R - L - mm(30)) // max(n_w - 1, 1)
    for i in range(n_w):
        x = L + mm(15) + i * step
        sh.d.rectangle([x - mm(4), route_y - mm(4), x + mm(4), route_y + mm(4)], outline=INK, width=3, fill=255)
        sh.text((x, route_y + mm(8)), f"{spec['well']}-{i + 1}", 3.6, anchor="ma")
        if i:
            sh.text((x - step // 2, route_y - mm(8)), f"{rng.randrange(40, 520)} м", 3.6, anchor="ms")
            sh.line((x - step + mm(4), route_y - mm(14)), (x - mm(4), route_y - mm(14)), 2)
    for i, lab in enumerate(spec["legend"]):
        yy = sh.top + mm(190) + i * mm(9)
        sh.line((L + mm(2), yy + mm(2)), (L + mm(22), yy + mm(2)), 5 if i == 0 else 2)
        sh.text((L + mm(26), yy), lab, 4.2)
    sh.text((R, sh.top + mm(190)), "М 1:2000", 4.6, anchor="ra")
    sh.stamp(doc["code"] + ".ГЧ", doc["obj"], spec["title"], n, total)


# ───────────────────────── данные: документ 1 ─────────────────────────

DOC1 = {
    "name": "ВОЛС_вдоль_дороги_М-12",
    "code": "ВЛ-14-ПД",
    "obj": "Строительство ВОЛС вдоль а/д М-12, км 214 – км 219",
    "vor": [
        [("group", "Линейные работы"),
         ("item", 1, "Разработка грунта мех. способом под траншеи", "м3", 312),
         ("item", 2, "Разработка грунта ручным способом в местах пересечений", "м3", 18.4),
         ("item", 3, "Устройство каб. канализации (1 отв) из труб ПНД Ø110", "м", 5120),
         ("multi", 4, "Прокладка ВОК в трубе ПНД потоком воздуха", [("в ПНД Ø110", "км.тр", 5.12), ("ОКЛ-0,22-16", "км.каб", 5.18)]),
         ("item", 5, "Устройство подстилающего слоя из песка", "м3", 128),
         ("item", 6, "Засыпка траншей мех. способом", "м3", 301.6),
         ("item", 7, "Укладка сигнальной ленты", "км.ленты", 5.12),
         ("item", 8, "Планировка площадей бульдозерами (грунт 1 гр.)", "м2", 1840),
         ("group", "Колодцы и переходы"),
         ("item", 9, "Устройство колодцев ККС-2 из сборного железобетона", "шт", 11),
         ("item", 10, "Установка люков тяжёлого типа с запорным устройством", "шт", 11),
         ("item", 11, "Устройство перехода под автодорогой методом ГНБ Ø110", "м", 46)],
        [("item", 12, "Герметизация вводов труб в колодцах", "шт", 44),
         ("group", "Монтаж и измерения"),
         ("item", 13, "Монтаж оптической муфты МОГ-Т3-16", "шт", 9),
         ("item", 14, "Сварка волокон", "шт", 144),
         ("item", 15, "Запас ВОК ОКЛ-0,22-16 в колодцах", "м", 110),
         ("item", 16, "Монтаж оптического кросса на 16 портов (КРН-4 LC/UPC)", "шт", 2),
         ("item", 17, "Измерения рефлектометром волокон", "шт", 144),
         ("item", 18, "Измерения затухания ОКЛ-0,22-16", "участок", 2),
         ("item", 19, "Входной контроль ВОК", "стр.дл", 13),
         ("item", 20, "Установка информационных знаков (столбиков)", "шт", 14),
         ("item", 21, "Установка плит 50х50", "шт", 22),
         ("item", 22, "Восстановление дорожного покрытия", "м2", 36),
         ("need", 23, "Потребное кол-во", [("ОКЛ-0,22-16", "км.каб", 5.31), ("труба ПНД Ø110", "м", 5166), ("колодец ККС-2", "шт", 11)])],
    ],
    "spec": [
        [("group", "ЛИНЕЙНЫЕ СООРУЖЕНИЯ"),
         ("group", "1. КАБЕЛЬНЫЕ ИЗДЕЛИЯ"),
         ("item", "1.1", "Кабель волоконно-оптический", "ОКЛ-0,22-16 ТУ 3587-024-00217959-2005", "км", 5.31),
         ("item", "1.2", "Лента сигнальная ЛСО-250", "ТУ 2245-001-48795234-2002", "м", 5120),
         ("group", "2. ТРУБЫ"),
         ("item", "2.1", "Труба полиэтиленовая ПНД Ø110x6,3", "ГОСТ 18599-2001", "м", 5166),
         ("item", "2.2", "Труба защитная полиэтиленовая (ЗПТ) ф40", "ф40x3,5", "м", 5180),
         ("item", "2.3", "Муфта соединительная для труб ПНД Ø110", "ТУ 2248-003-71523450-2010", "шт", 86),
         ("group", "3. КОЛОДЦЫ"),
         ("item", "3.1", "Колодец ККС-2 сборный железобетонный, комплект", "ККС-2", "шт", 11),
         ("item", "3.2", "Люк тяжёлого типа полимерно-песчаный с запорным устройством, h=110мм", "ТУ 5799-003-56784535-2011", "шт", 11),
         ],
        [("group", "4. ОБОРУДОВАНИЕ И МАТЕРИАЛЫ"),
         ("item", "4.1", "Муфта оптическая тупиковая на 16 волокон", "МОГ-Т3-16", "шт", 9),
         ("item", "4.2", "Кросс оптический настенный на 16 портов LC/UPC", "КРН-4", "шт", 2),
         ("item", "4.3", "Гильза термоусаживаемая для защиты сварного соединения", "КЗДС 60", "шт", 144),
         ("item", "4.4", "Смазка для протяжки ВОК", "", "кг", 4.5),
         ("item", "4.5", "Знак информационный (столбик) железобетонный", "ЗИ-1", "шт", 14),
         ("item", "4.6", "Плиты бетонные защитные 50х50", "ТМП-Р 4-6", "м2", 5.5)],
    ],
    "contents": [("ВЛ-14-ПД.ОД", "Общие данные"), ("ВЛ-14-ПД.ГЧ", "План трассы ВОЛС"),
                 ("ВЛ-14-ПД.ВОР", "Ведомость объемов работ (листы 1–2)"), ("ВЛ-14-ПД.С", "Спецификация оборудования, изделий и материалов (листы 6–7)")],
    "notes": [
        "1. Рабочая документация разработана на строительство волоконно-оптической линии связи вдоль автомобильной дороги М-12 на участке км 214 – км 219.",
        "2. Протяжённость трассы 5,12 км. Кабель прокладывается в защитных трубах ПНД Ø110 мм на глубине не менее 1,2 м от поверхности земли.",
        "3. Колодцы ККС-2 устанавливаются через 450–520 м; в колодцах размещаются оптические муфты и запас кабеля 10 м.",
        "4. Пересечение автодороги выполняется методом горизонтально-направленного бурения, длина перехода 46 м.",
        "5. Работы вести в соответствии с СП 76.13330.2016 и техническими условиями на пересечение. Объёмы работ даны по ведомости на листах 4–5.",
        "6. Принятые в спецификации оборудование и материалы могут быть заменены на аналогичные при условии сохранения параметров.",
    ],
    "scheme": {"road": "Автомобильная дорога М-12", "wells": 11, "well": "КК", "title": "План трассы ВОЛС",
               "legend": ["Проектируемая трасса ВОК в ПНД Ø110", "Ось автодороги", "КК-n — колодец ККС-2"]},
}

# ───────────────────────── данные: документ 2 ─────────────────────────

DOC2 = {
    "name": "ВОЛС_по_опорам_и_канализации",
    "code": "ТС-07-РД",
    "obj": "ВОЛС по опорам и в кабельной канализации, ул. Заводская – ул. Лесная",
    "vor": [
        [("group", "Подвеска по опорам"),
         ("item", 1, "Установка промежуточной подвески на опоре", "шт", 38),
         ("multi", 2, "Подвеска ВОК по опорам ВЛ 0,4 кВ", [("протяжённость", "км", 1.92), ("ОКСНМ-10-01-0,22-24", "км.каб", 1.98)]),
         ("item", 3, "Установка натяжных зажимов", "шт", 6),
         ("item", 4, "Запас ВОК на опорах ОКСНМ-10-01-0,22-24", "м", 60),
         ("group", "Кабельная канализация"),
         ("item", 5, "Прокладка ВОК в существующей канализации (занятый канал)", "км.тр", 0.64),
         ("item", 6, "Прокладка ВОК в проектной канализации (свободный канал)", "км.тр", 0.22),
         ("item", 7, "Устройство колодцев ККС-1 полимерно-песчаных", "шт", 3),
         ("item", 8, "Устройство ввода в здание", "шт", 2),
         ("item", 9, "Прокладка труб ПНД Ø63 методом ГНБ", "м", 74),
         ("item", 10, "Герметизация канала кабельной канализации (занятый канал)", "шт", 12)],
        [("group", "Монтаж и измерения"),
         ("item", 11, "Монтаж оптической муфты МОГ-Т3-24", "шт", 4),
         ("item", 12, "Сварка волокон", "шт", 96),
         ("item", 13, "Монтаж оптического кросса КРН-8 на 8 портов", "шт", 2),
         ("item", 14, "Измерения затухания ОКСНМ-10-01-0,22-24", "участок", 4),
         ("item", 15, "Измерения рефлектометром волокон", "шт", 96),
         ("item", 16, "Входной контроль ВОК", "стр.дл", 3),
         ("group", "Земляные работы и благоустройство"),
         ("item", 17, "Разработка грунта ручным способом под траншеи", "м3", 9.6),
         ("item", 18, "Засыпка траншей ручным способом", "м3", 9.6),
         ("item", 19, "Уплотнение грунта пневматической трамбовкой", "м3", 0.96),
         ("item", 20, "Восстановление асфальтового покрытия", "м2", 42),
         ("item", 21, "Установка пассивных электронных маркеров", "шт", 7)],
    ],
    "spec": [
        [("group", "1. КАБЕЛЬНЫЕ ИЗДЕЛИЯ"),
         ("item", "1.1", "Кабель волоконно-оптический самонесущий", "ОКСНМ-10-01-0,22-24 ТУ 3587-018-12345678-2012", "км", 2.08),
         ("item", "1.2", "Лента крепёжная стальная 20х0,7", "ГОСТ 503-81", "м", 120),
         ("group", "2. ЛИНЕЙНАЯ АРМАТУРА"),
         ("item", "2.1", "Зажим натяжной спиральный", "НС-24", "шт", 6),
         ("item", "2.2", "Зажим поддерживающий спиральный", "ПС-24", "шт", 38),
         ("item", "2.3", "Бугель анкерный с кронштейном", "БА-1", "шт", 44),
         ("group", "3. ТРУБЫ"),
         ("item", "3.1", "Труба полиэтиленовая ПНД Ø63x5,8 для ГНБ", "ГОСТ 18599-2001", "м", 76),
         ("item", "3.2", "Труба защитная полиэтиленовая (ЗПТ) ф40", "ф40x3,5", "м", 880)],
        [("group", "4. КОЛОДЦЫ"),
         ("item", "4.1", "Колодец ККС-1 полимерно-песчаный, комплект (кольца, дно, конус)", "ТУ 5799-003-56784535-2011", "шт", 3),
         ("item", "4.2", "Люк тяжёлого типа с запорным устройством", "Т (С250)", "шт", 3),
         ("item", "4.3", "Прокладка герметизирующая для ввода труб", "", "шт", 6),
         ],
        [("group", "5. ОБОРУДОВАНИЕ"),
         ("item", "5.1", "Муфта оптическая тупиковая на 24 волокна", "МОГ-Т3-24", "шт", 4),
         ("item", "5.2", "Кросс оптический настенный на 8 портов LC/UPC", "КРН-8", "шт", 2),
         ("item", "5.3", "Гильза термоусаживаемая для защиты сварного соединения", "КЗДС 60", "шт", 96),
         ("item", "5.4", "Маркер пассивный электронный", "ЭМ-3", "шт", 7),
         ("item", "5.5", "Смазка для протяжки ВОК", "", "кг", 2.5),
         ("item", "5.6", "Асфальтобетонная смесь для ремонта покрытия", "", "м2", 42)],
    ],
    "contents": [("ТС-07-РД.ВОР", "Ведомость объемов работ (листы 2–3)"), ("ТС-07-РД.ГЧ", "Схема трассы ВОЛС"),
                 ("ТС-07-РД.С", "Спецификация оборудования, изделий и материалов (листы 5–7)")],
    "scheme": {"road": "ул. Заводская – ул. Лесная", "wells": 6, "well": "КК", "title": "Схема трассы ВОЛС",
               "legend": ["Проектируемая трасса ВОК", "Проезжая часть", "КК-n — колодец ККС-1"]},
}


def gold_from(doc, vor_pages, spec_pages):
    works, mats = [], []
    for pg, rows in vor_pages:
        for r in rows:
            if r[0] == "item":
                works.append({"page": pg, "name": r[2], "unit": r[3], "qty": r[4]})
            elif r[0] == "multi":
                for sub, u, q in r[3]:
                    works.append({"page": pg, "name": f"{r[2]} {sub}", "unit": u, "qty": q})
    for pg, rows in spec_pages:
        for r in rows:
            if r[0] == "item":
                mats.append({"page": pg, "pos": r[1], "name": r[2], "mark": r[3], "unit": r[4], "qty": r[5]})
    return {"materials": mats, "works": works}


def build_doc1(rng):
    d = DOC1
    total = 7
    pages, vor_pg, spec_pg = [], [], []
    s = Sheet(210, 297, rng); title_page(s, d, d["contents"], 1, total); pages.append(s.img)
    s = Sheet(210, 297, rng); notes_page(s, d, d["notes"], 2, total); pages.append(s.img)
    s = Sheet(210, 297, rng); scheme_page(s, d, d["scheme"], 3, total, rng); pages.append(s.img)
    for i, rows in enumerate(d["vor"]):
        s = Sheet(210, 297, rng); vor_page(s, d, rows, 4 + i, total); pages.append(s.img); vor_pg.append((4 + i, rows))
    for i, rows in enumerate(d["spec"]):
        s = Sheet(420, 297, rng); spec_page(s, d, rows, 6 + i, total)
        pages.append(s.img.rotate(90, expand=True))  # лист спецификации отсканирован боком, как в оригинале
        spec_pg.append((6 + i, rows))
    return pages, gold_from(d, vor_pg, spec_pg)


def build_doc2(rng):
    d = DOC2
    total = 7
    pages, vor_pg, spec_pg = [], [], []
    s = Sheet(210, 297, rng); title_page(s, d, d["contents"], 1, total); pages.append(s.img)
    for i, rows in enumerate(d["vor"]):
        s = Sheet(210, 297, rng); vor_page(s, d, rows, 2 + i, total); pages.append(s.img); vor_pg.append((2 + i, rows))
    s = Sheet(210, 297, rng); scheme_page(s, d, d["scheme"], 4, total, rng); pages.append(s.img)
    for i, rows in enumerate(d["spec"]):
        s = Sheet(297, 210, rng); spec_page(s, d, rows, 5 + i, total); pages.append(s.img); spec_pg.append((5 + i, rows))
    return pages, gold_from(d, vor_pg, spec_pg)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--font", action="append", help=f"шрифт ({', '.join(FONTS)} или all); можно несколько раз")
    a = ap.parse_args()
    names = list(FONTS) if a.font == ["all"] else (a.font or ["arial"])
    for name in names:
        set_font(name)
        out = Path(a.out) / name if a.font else Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        for doc, build in ((DOC1, build_doc1), (DOC2, build_doc2)):
            rng = random.Random(7)
            pages, gold = build(rng)
            pages = [p.filter(ImageFilter.GaussianBlur(0.6)) for p in pages]
            pdf = out / f"{doc['name']}.pdf"
            pages[0].save(pdf, save_all=True, append_images=pages[1:], resolution=DPI)
            (out / f"{doc['name']}.gold.json").write_text(json.dumps(gold, ensure_ascii=False, indent=1), encoding="utf-8")
            print(pdf, len(pages), "стр.", len(gold["materials"]), "материалов", len(gold["works"]), "работ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
