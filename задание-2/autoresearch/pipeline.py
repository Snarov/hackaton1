"""Разборщик тендерного PDF. Этот файл правит агент в цикле autoresearch.

Запуск: python pipeline.py <doc.pdf> <out.json>
Вывод: {"materials": [...], "works": [...], "needed": [...]}
  materials: pos, name, mark, unit, qty, page
  works:     section, num, name, unit, qty, page
  needed:    section, name, unit, qty, page   (раздел «Потребное кол-во» ВОР)
page — номер страницы PDF, с 1.
"""

import bisect
import json
import math
import os
import re
import sys
from collections import namedtuple

import cv2
import numpy as np
import pymupdf
import tesserocr
from rapidfuzz import fuzz
from PIL import Image

TESSDATA = os.environ.get("TESSDATA_PREFIX", "")
DPI = 200

LAT2CYR = str.maketrans("aceopxykmtbhABCEHKMOPTXY", "асеорхукмтвнАВСЕНКМОРТХУ")
NOISE = ".,:;'’‘`\"|°”“«»"  # пунктуация и шум OCR вокруг числа или единицы
NUM_RE = re.compile(r"^[-–]?\d+(?:[.,]\d+)?$")
DOUBLE_RE = re.compile(r"^([-–]|\d+(?:[.,]\d+)?)/([-–]|\d+(?:[.,]\d+)?)$")


def unit_of(tok):
    """Единица из токена OCR с учётом типичных искажений; None — не единица."""
    raw = tok.lower().strip(NOISE)
    if "/" in raw.strip("/"):
        parts = [unit_of(x) for x in raw.split("/") if x]
        return "/".join(parts) if all(parts) else None
    if raw in ("wm", "win", "wn", "um", "iw", "wт", "wim", "чт", "uw", "wr", "wt"):
        return "шт"
    if raw in ("№", "n°"):
        return "м?"  # Tesseract читает «м²» и «м³» одинаково, как «№»: решает вид работы
    cyr = raw.translate(LAT2CYR)
    sup = re.fullmatch(r"\$?м\$?([23])\$?", cyr)
    if sup:
        return "м" + sup.group(1)  # надстрочный индекс в рамке «$»: «$M2$»
    if re.fullmatch(r"\$?м[р$]+|\$м\$?", cyr):
        return "м?"  # индекс без цифры («M$», «MP$»): м² или м³, решает вид работы
    t = re.sub(r"[^а-яёa-z0-9?²³/]", "", cyr)
    if t.startswith("км") and ("ка" in t or "кд" in t):
        return "км.каб"
    if re.match(r"^км[тм]р", t):
        return "км.тр"
    if re.match(r"^с[тм]р", t):
        return "стр.дл"
    if t.startswith("кмлен"):
        return "км"
    table = {"км": "км", "м": "м", "м2": "м2", "м?": "м2", "м²": "м2", "м3": "м3", "м³": "м3", "мз": "м3",
             "кг": "кг", "к2": "кг", "ке": "кг", "участок": "участок", "стрдл": "стр.дл", "компл": "компл",
             "ит": "шт", "шм": "шт",
             # прочие единицы ОКЕИ и ГЭСН и их написания: «п.м», «пог.м», «кв.м», «к-т», «маш.-ч»
             "пм": "м", "погм": "м", "мп": "м", "мпог": "м", "квм": "м2", "кубм": "м3", "т": "т", "тн": "т",
             "л": "л", "га": "га", "кт": "компл", "комп": "компл", "комплект": "компл", "пара": "пара",
             "упак": "упак", "рул": "рулон", "рулон": "рулон", "ед": "ед", "машч": "маш.ч", "челч": "чел.ч"}
    if t in table:
        return table[t]
    if t.startswith("шт") or t in ("шп", "шн", "ш"):
        return "шт"
    return None


def to_num(tok):
    tok = tok.strip(NOISE)
    if NUM_RE.match(tok):
        if re.match(r"^0\d+$", tok):  # потерянная запятая: «045» → 0,45
            tok = "0." + tok[1:]
        return float(tok.replace(",", ".").replace("–", "-"))
    return None


def clean_name(tokens):
    """Срезает мусор OCR в начале наименования: до первого слова из 2+ кириллических букв."""
    for k, t in enumerate(tokens):
        if len(re.findall(r"[а-яёА-ЯЁ]", t)) >= 2 or len(re.findall(r"[A-Za-z]", t)) >= 3:
            tail = list(tokens[k:])
            tail[0] = re.sub(r"^[(\[]([а-яё]{2,})", r"С\1", tail[0])  # Tesseract читает «С» как «(» или «["
            while tail and len(re.findall(r"[а-яёА-ЯЁA-Za-z]", tail[-1])) < 2:
                tail = tail[:-1]  # мусор в конце: «_», «о», цифры
            return " ".join(tail).strip(" -–|.,:;")
    return ""


def render(page):
    pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def osd_deg(img):
    """Поворот листа по Tesseract OSD: 0, 90, 180 или 270°."""
    with tesserocr.PyTessBaseAPI(path=TESSDATA, lang="osd", psm=tesserocr.PSM.OSD_ONLY) as api:
        api.SetImage(img)
        info = api.DetectOrientationScript()
    return (info or {}).get("orient_deg", 0) or 0


def orient(img):
    deg = osd_deg(img)
    return img.rotate(deg, expand=True) if deg else img


def ink(img):
    """Чернила листа: адаптивный порог по окрестности 31×31 (неровный фон скана не мешает)."""
    return cv2.adaptiveThreshold(np.array(img), 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)


def remove_lines(img, grow=1, gray=False, noisy=None):
    """Убирает длинные горизонтальные и вертикальные линии сетки таблицы.

    grow — во сколько раз лист увеличен: края линий шире. gray — лист мелкого шрифта:
    вместо своих чернил отдаётся серый лист с забеленными линиями, порог Tesseract выбирает
    сам. У тонких штрихов мелкого шрифта ореол размытия скана сравним со штрихом, и
    адаптивный порог с постоянным сдвигом склеивает буквы в пятна («шт» — в кляксу);
    общий порог по серому листу оставляет штрихи тонкими. noisy — решение о медиане,
    принятое по исходному листу (на увеличенном точка в 1 px уже пятно 2×2): тёмный крап
    скана общий порог не отсекает, медиана 3×3 на увеличенном листе убирает его и оставляет
    штрихи. Для своих чернил (gray=False) крап решается по самому листу, noisy не нужен.
    """
    assert noisy is None or gray, "noisy — только для серого листа"
    a = np.array(img)
    bw = ink(img)
    h = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (a.shape[1] // 30, 1)))
    v = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, a.shape[0] // 30)))
    lines = cv2.dilate(cv2.bitwise_or(h, v), np.ones((2 * math.ceil(grow) + 1,) * 2, np.uint8))
    if gray:
        a = cv2.medianBlur(a, 3) if noisy else a.copy()
        a[lines > 0] = 255
        return Image.fromarray(a)
    text = cv2.bitwise_and(bw, cv2.bitwise_not(lines))
    if speck_share(bw) > 0.25:
        # скан с крапом: доля точек в 1–2 px среди пятен листа у чистых растров и размытых сканов
        # не выше ~10 %, у сканов с крапом и шумом — от ~30 %; порог — середина зазора. Медиана 3×3
        # убирает точки и оставляет штрихи; на чистом листе не нужна — там она подъедает тонкие знаки
        text = cv2.medianBlur(text, 3)
    return Image.fromarray(255 - text)


# Высота знаков, на которой настроены модели и правила: эмпирическая рабочая точка набора
# настройки — 75-й процентиль высоты пятен 20–23 px при 200 dpi (таблицы шрифтом ~10 пт)
GLYPH = 20


def text_scale(clean, edges, tops):
    """Во сколько раз увеличить лист для моделей: мелкий шрифт (таблица, набранная 7–8 пт или
    уменьшенная при печати) читается много хуже. Высота знаков — 75-й процентиль высоты
    связных пятен очищенного листа внутри сетки таблицы (штамп, поле, чертёж не в счёт):
    строчные без выносных ниже, прописные и с выносными — около него; точки (меньше 4 px),
    черты (шире трёх высот) и крупные пятна (больше 80 px) не в счёт. Увеличение — только
    если знаки ниже 16 px (мельче на пятую часть): мелкие колебания размера не трогаются.
    Не больше чем вдвое и не больше 25 Мп: время и память Tesseract."""
    pw, ph = clean.size
    if len(edges) >= 2:
        clean = clean.crop((int(edges[0] * pw), int(min(tops) * ph), int(edges[-1] * pw), ph))
    bw = (np.array(clean) < 128).astype(np.uint8)
    _, _, st, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    h, w = st[1:, cv2.CC_STAT_HEIGHT], st[1:, cv2.CC_STAT_WIDTH]
    h = h[(h >= 4) & (h <= 80) & (w <= 3 * h)]
    if len(h) < 50:
        return 1.0
    k = GLYPH / float(np.percentile(h, 75))
    return min(k, 2.0, (25e6 / (pw * ph)) ** 0.5) if k >= 1.25 else 1.0


def speck_share(bw):
    """Доля связных пятен бинарного листа размером 1–2 px."""
    _, _, stats, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    areas = stats[1:, cv2.CC_STAT_AREA]
    return float((areas <= 2).mean()) if len(areas) else 0.0


def column_edges(img):
    return table_grid(img)[0]


def table_grid(img):
    """Границы граф таблицы (доли ширины): вертикальные линии длиннее четверти листа,
    и верхние концы этих линий (доли высоты) — по линии на границу.

    Линии граф таблиц по ГОСТ 21.110 идут через большую часть листа, а линии
    основной надписи (штампа) короче: штамп занимает около 55 мм из 297.
    """
    a = np.array(img)
    h, w = a.shape
    bw = cv2.adaptiveThreshold(a, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    v = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, h // 20)))
    groups = []
    for x in np.where(v.any(axis=0))[0]:  # соседние столбцы пикселей — одна линия (толщина, перекос скана)
        if groups and x - groups[-1][-1] <= 3:
            groups[-1].append(x)
        else:
            groups.append([x])
    rows = [np.where(v[:, g].any(axis=1))[0] for g in groups]
    long = [(g, r) for g, r in zip(groups, rows) if len(r) >= h / 4]
    return [float(np.mean(g)) / w for g, _ in long], [float(r.min()) / h for _, r in long]


def above_table(line, edges, tops):
    """Строка текста целиком выше сетки таблицы: у каждого слова ближайшие линии граф слева
    и справа начинаются ниже слова. Проверка по месту, а не по общему верху таблицы: линии
    штампа, полосы граф «Инв. № подл.» или второй таблицы начинаются ниже, но слова тела
    и штампа стоят между своими линиями. Слово без координаты — не выше таблицы."""
    def over(t):
        if t.y is None:
            return False
        k = bisect.bisect(edges, (t.x0 + t.x1) / 2)
        return all(top > t.y for top in tops[max(k - 1, 0):k + 1])
    return bool(tops and line) and all(map(over, line))


QTY_HEAD = re.compile(r"^кол(?:-|\.|и-|ич)")  # «Кол-во», «Кол.», «Коли-чество», «Количество»
MARK_HEAD = re.compile(r"^(?:тип|марк)")  # «Тип, марка, обозначение документа» (СО по ГОСТ 21.110)
NAME_HEAD = re.compile(r"^наимен")  # «Наименование и техническая характеристика»
UNIT_HEAD = re.compile(r"^ед(?:[.,]|$|ин)")  # «Ед. изм.», «Единица измерения»
# Полное слово шапки: прочитанное с ошибкой в букве («Колмчество» — начало уже не «кол») узнаётся
# нечётким сравнением с тем же допуском, что шапка в типе листа. Короткие слова («Тип», «Кол.»)
# так не сравниваются: одна ошибка в них — уже другое слово.
HEAD_WORDS = {QTY_HEAD: "количество", NAME_HEAD: "наименование", UNIT_HEAD: "единица"}


def header_column(engine_lines, edges, head, tops=None):
    """Графа по слову шапки в любой модели.

    Шапка стоит над телом таблицы, поэтому слово ищется только до первой строки
    с объёмом: «Потребное кол-во» внутри таблицы и «Кол.» в штампе — не шапка.
    Строка с числом целиком выше сетки таблицы (tops — верхние концы линий граф) — заголовок
    листа, а не строка таблицы: число в ней («Приложение № 3», номер листа) поиск шапки
    не обрывает, но и слова шапки в ней не ищутся. В строках выше сетки без числа слово
    шапки — только запасной ход, если внутри сетки его не нашла ни одна модель: в блоке
    заголовка бывают «Наименование объекта», «Марка …», но шапка без линий граф — тоже.
    """
    spare = None
    for lines in engine_lines:
        for line in lines:
            up = above_table(line, edges, tops)
            if parse_line(line):
                if up:
                    continue
                break
            for t in line:
                low = t.text.lower().translate(LAT2CYR)
                if head.match(low) or (head in HEAD_WORDS and fuzz.ratio(low.strip(NOISE), HEAD_WORDS[head]) >= 85):
                    x = (t.x0 + t.x1) / 2
                    lo, hi = [e for e in edges if e <= x], [e for e in edges if e > x]
                    if lo and hi:
                        if not up:
                            return lo[-1], hi[0]
                        spare = spare or (lo[-1], hi[0])
    return spare


def row_bands(img, col):
    """Границы строк таблицы (доли высоты): горизонтальные линейки поперёк графы col.

    Линейка проходит через всю ячейку, а штрихи цифр и тире короче четверти её ширины.
    """
    a = np.array(img)
    h, w = a.shape
    x0, x1 = int(col[0] * w) + 3, int(col[1] * w) - 3  # без самих вертикальных линий графы
    if x1 - x0 < 8:
        return []
    bw = cv2.adaptiveThreshold(a[:, x0:x1], 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    hl = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, ((x1 - x0) * 3 // 4, 1)))
    ys, bands = np.where(hl.any(axis=1))[0], []
    for y in ys:  # соседние ряды пикселей — одна линейка (толщина, перекос скана)
        if bands and y - bands[-1][-1] <= 3:
            bands[-1].append(y)
        else:
            bands.append([y])
    return [float(np.mean(b)) / h for b in bands]


def merge_cells(lines, bands, ucol, qcol):
    """Ячейки «Ед. изм.» и «Кол-во» одной строки таблицы — в одну строку текста.

    В многострочной строке таблицы единица и количество стоят посередине ячейки, и модель
    может отнести их к разным строкам текста; длинное число в узкой графе переносится
    («102,723» и ниже «5»). Строка таблицы — полоса между горизонтальными линейками.
    Единица и количество ставятся в строку текста, где начинается количество. Ячейка
    с несколькими числами (кроме переноса) или словами единицы не трогается: полоса могла
    захватить две строки таблицы, если линейка между ними не найдена. Слова без координаты — тоже.
    """
    has = lambda t: t.y is not None and t.text.strip(NOISE + "-–—*")
    inq = lambda t: has(t) and qcol[0] <= (t.x0 + t.x1) / 2 < qcol[1]
    inu = lambda t: has(t) and ucol and ucol[0] <= (t.x0 + t.x1) / 2 < ucol[1]
    cells = {}
    for li, line in enumerate(lines):
        for k, t in enumerate(line):
            if inq(t) or inu(t):
                cells.setdefault(bisect.bisect(bands, t.y), []).append((li, k, t))
    out, moved = [list(line) for line in lines], set()
    for toks in cells.values():
        q = [t for li, k, t in toks if inq(t)]
        u = [t for li, k, t in toks if not inq(t)]
        parts = [t.text.translate(LAT2CYR).rstrip("-") for t in u]  # латинские двойники кириллицы — ошибка OCR
        word = "".join(parts).lower()
        if (len(u) > 1 and all(re.fullmatch(r"[а-яёА-ЯЁ]+", p) for p in parts) and not any(map(unit_of, parts))
                and (known(word) or unit_of(word))):
            # слово единицы перенесено внутри узкой графы («анте» / «нна»): части — не единицы, целое — слово
            u = [u[0]._replace(text=word, x1=max(t.x1 for t in u))]
        if not q or len(u) > 1 or len({li for li, _, _ in toks}) == 1:
            continue  # всё уже в одной строке текста или ячейка неоднозначна
        if len(q) == 2 and wrapped(q[0], q[1], qcol):
            q = [q[0]._replace(text=q[0].text.strip(NOISE) + q[1].text.strip(NOISE), x1=max(q[0].x1, q[1].x1))]
        elif len(q) > 1:
            continue
        target = next(li for li, _, t in toks if inq(t))
        moved |= {(li, k) for li, k, _ in toks}
        out[target] += q + u
    res = []
    for li, line in enumerate(out):
        n = len(lines[li])
        kept = [t for k, t in enumerate(line) if k >= n or (li, k) not in moved]
        res.append(sorted(kept, key=lambda t: t.x0))
    return res


def wrapped(a, b, col):
    """b — перенос числа a в узкой графе: a с дробной частью, b — только цифры, и a заполняет
    графу: продолжение вместе с полями ячейки (по знаку с каждой стороны) рядом уже не поместилось бы.
    Ещё знак — запас на ширину рамки слова: у Tesseract рамка по краям букв, уже шага письма."""
    ta, tb = a.text.strip(NOISE), b.text.strip(NOISE)
    if b.y <= a.y or not re.fullmatch(r"\d+[.,]\d+", ta) or not re.fullmatch(r"\d+", tb):
        return False
    char = (a.x1 - a.x0) / len(ta)
    return (col[1] - col[0]) - (a.x1 - a.x0) < char * (len(tb) + 3)


def natural_units(lines, ucol, bands):
    """Слово русского языка в графе «Ед. изм.» — единица, даже если его нет в словаре единиц:
    натуральные единицы ГЭСН и ведомостей («антенна», «прибор», «место»). Не в составной
    единице: если в той же ячейке есть число или единица («100 м трубопровода», в том числе
    с переносом внутри ячейки), слово — часть составной единицы, а не единица. Ячейка —
    строка таблицы между линейками; без линеек — строка текста."""
    cell = lambda li, t: bisect.bisect(bands, t.y) if bands and t.y is not None else ("line", li)
    inu = lambda t: ucol[0] <= (t.x0 + t.x1) / 2 < ucol[1]
    compound = {cell(li, t) for li, line in enumerate(lines) for t in line
                if inu(t) and (to_num(t.text) is not None or unit_of(t.text))}
    out = []
    for li, line in enumerate(lines):
        row = list(line)
        for k, t in enumerate(line):
            w = t.text.strip(NOISE).translate(LAT2CYR).lower()  # латинские двойники — ошибка OCR
            if inu(t) and cell(li, t) not in compound and re.fullmatch(r"[а-яё]{4,}", w) and known(w):
                row[k] = t._replace(text=w, nat=True)
        out.append(row)
    return out


def same_form(edges, form):
    """Лист продолжает таблицу прежнего листа: тот же бланк — то же число граф и те же их ширины
    (сдвиг скана ширин не меняет). Допуск — десятая доля ширины графы: толщина линии и перекос."""
    w = [b - a for a, b in zip(edges, edges[1:])]
    return bool(form) and len(w) == len(form) >= 3 and all(abs(x - y) <= 0.1 * y for x, y in zip(w, form))


def page_tables(img, fixed, kind, i, carry=None):
    """Строки таблиц листа по моделям: графы по сетке и шапке, ячейки единицы и количества.

    carry — бланк прежнего листа таблицы (ширины граф и номера граф «Кол-во», «Марка»,
    «Наименование»): на листе-продолжении шапка не повторяется, графы берутся с прежнего
    листа, если бланк тот же. Возвращает строки по моделям и бланк этого листа.
    """
    edges, tops = table_grid(img)
    cols = [header_column(fixed, edges, QTY_HEAD, tops), header_column(fixed, edges, MARK_HEAD, tops) if kind == "so" else None,
            header_column(fixed, edges, NAME_HEAD, tops)]
    if not cols[0] and carry and same_form(edges, carry["widths"]):
        cols = [(edges[j], edges[j + 1]) if j is not None else None for j in carry["cols"]]
    qcol, mcol, ncol = cols
    form = {"widths": [b - a for a, b in zip(edges, edges[1:])],
            "cols": [edges.index(c[0]) if c and c[0] in edges else None for c in cols]}
    if ncol and qcol and ncol[0] >= qcol[0]:
        ncol = None  # наименование левее количества: слово шапки найдено неточно
    if mcol and ncol and mcol[0] <= ncol[0]:
        mcol = None  # «Тип, марка» стоит правее «Наименования» (ГОСТ 21.110): слово шапки найдено неточно
    if qcol:
        left = [e for e in edges if e < qcol[0] - 1e-6]
        bands, ucol = row_bands(img, qcol), (left[-1], qcol[0]) if left else None
        if bands:
            fixed = [merge_cells(f, bands, ucol, qcol) for f in fixed]
        if ucol and header_column(fixed, edges, UNIT_HEAD, tops) == ucol:  # графа единиц подтверждена шапкой
            fixed = [natural_units(f, ucol, bands) for f in fixed]
    per = table_rows(fixed, kind, i, edges, qcol, mcol, ncol if kind == "so" else None)
    if kind == "vor" and qcol and bands and ncol:
        per = [band_names(res, f, bands, ncol) for res, f in zip(per, fixed)]
    return per, (form if qcol else None)


def band_names(res, lines, bands, ncol):
    """Наименование работы — весь текст графы «Наименование» её строки таблицы (между линейками):
    многострочное наименование стоит и выше, и ниже строки текста с количеством.

    Только если строка таблицы ограничена линейками с обеих сторон, в ней одно количество
    и новое наименование содержит слова прежнего: иначе полоса могла захватить несколько
    работ, заголовок раздела или текст под таблицей.
    """
    names = {}
    for line in lines:
        for t in line:
            if t.y is not None and ncol[0] <= (t.x0 + t.x1) / 2 < ncol[1]:
                names.setdefault(bisect.bisect(bands, t.y), []).append(t.text)
    band = lambda r: bisect.bisect(bands, r["y"]) if r.get("y") is not None else None
    count = {}
    for r in res["works"]:
        count.setdefault(band(r), set()).add(r["y"])  # двойное значение «8/2» — одно количество
    for r in res["works"]:
        b = band(r)
        if b is None or not 0 < b < len(bands) or len(count[b]) > 1:
            continue
        name = clean_name(names.get(b, []))
        if name and set(r["name"].split()) <= set(name.split()):
            r["name"] = name
    return res


def in_column(res, col):
    return {cat: [r for r in rows if col[0] <= r["x"] < col[1]] for cat, rows in res.items()}


def table_rows(engine_lines, kind, i, edges, qcol, mcol=None, ncol=None):
    """Строки таблицы по моделям: количество — только из графы «Кол-во».

    Числа правее графы по шапке — масса, примечание — не принимаются за количество.
    Иначе графа — та, где количество у большинства строк. Графа по шапке — свойство листа,
    а не модели: она принимается для всех моделей сразу, если по всем вместе даёт не меньше
    строк, чем графа большинства (защита от ошибочно найденной шапки). Модель, которая
    не прочла часть ячеек единиц, не уводит свои строки в соседнюю графу.
    """
    count = lambda per: sum(len(rows) for res in per for rows in res.values())
    major = [in_qty_column(extract(t, kind, i, mcol=mcol, ncol=ncol), edges) for t in engine_lines]
    if qcol:
        res = [in_column(extract(t, kind, i, right=qcol[1], mcol=mcol, ncol=ncol), qcol) for t in engine_lines]
        if count(res) >= count(major):
            return res
    return major


def in_qty_column(res, edges):
    """Оставляет строки, у которых количество стоит в той же графе, что у большинства строк листа.

    Число в другой графе — не объём: например, номер километра в заголовке раздела
    посреди графы наименования. Нет сетки или мало строк — фильтра нет.
    """
    xs = sorted(r["x"] for rows in res.values() for r in rows)
    if len(xs) < 3:
        return res
    m = xs[len(xs) // 2]
    lo, hi = [e for e in edges if e <= m], [e for e in edges if e > m]
    if not lo or not hi:
        return res
    return in_column(res, (lo[-1], hi[0]))


TESS_FAST = os.path.join(os.path.dirname(TESSDATA.rstrip("/")), "tessdata_fast") + "/"
_PP = []

# Слово OCR: текст, уверенность модели (0–1, у каждой модели своя шкала), края по x в долях ширины листа
Tok = namedtuple("Tok", "text conf x0 x1 y nat", defaults=(None, False))
# x — доли ширины листа, y — середина слова в долях высоты; nat — слово из графы «Ед. изм.» (натуральная единица)


class Lines(list):
    """Строки слов OCR; vertical — доля вертикальных фрагментов текста (признак неверного поворота листа)."""
    vertical = 0.0


def as_text(lines):
    return "\n".join(" ".join(t.text for t in line) for line in lines)


def ocr(img, path=None):
    """Tesseract: строки из слов с уверенностью и положением."""
    level = tesserocr.RIL.WORD
    lines, w, h = [], img.width, img.height
    with tesserocr.PyTessBaseAPI(path=path or TESSDATA, lang="rus+eng", psm=tesserocr.PSM.SINGLE_BLOCK) as api:
        api.SetVariable("thresholding_method", "0")  # общий порог Otsu (умолчание Tesseract 5) — явно
        api.SetImage(img)
        api.Recognize()
        for it in tesserocr.iterate_level(api.GetIterator(), level):
            if it.IsAtBeginningOf(tesserocr.RIL.TEXTLINE) or not lines:
                lines.append([])
            text = it.GetUTF8Text(level)
            if not text or not text.strip():
                continue
            x0, y0, x1, y1 = it.BoundingBox(level)
            lines[-1].append(Tok(text.strip(), it.Confidence(level) / 100, x0 / w, x1 / w, (y0 + y1) / 2 / h))
    return lines


def ocr_pp(img):
    """PP-OCRv5 (eslav): фрагменты с рамками → строки текста по вертикали."""
    if not _PP:
        from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
        _PP.append(RapidOCR(params={
            "Det.ocr_version": OCRVersion.PPOCRV5, "Det.model_type": ModelType.MOBILE,
            "Rec.lang_type": LangRec.ESLAV, "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE,
            "Global.log_level": "error"}))
    r = _PP[0](np.array(img.convert("RGB")))
    if r.txts is None:
        return Lines()
    items, w = [], img.width
    long_boxes = [(max(p[0] for p in b) - min(p[0] for p in b), max(p[1] for p in b) - min(p[1] for p in b))
                  for b, t in zip(r.boxes, r.txts) if len(t.strip()) >= 3]  # одна цифра — узкая рамка и в строке
    for box, txt, score in zip(r.boxes, r.txts, r.scores):
        ys, xs = [float(p[1]) for p in box], [float(p[0]) for p in box]
        items.append(((min(ys) + max(ys)) / 2, min(xs), max(xs), max(ys) - min(ys), txt, float(score)))
    items.sort()
    lines = []
    for yc, x0, x1, h, txt, score in items:
        if lines and abs(yc - lines[-1]["y"]) < 0.5 * max(h, lines[-1]["h"]):
            lines[-1]["parts"].append((x0, x1, txt, score, yc))
        else:
            lines.append({"y": yc, "h": h, "parts": [(x0, x1, txt, score, yc)]})
    out = Lines()
    # доля — по листу с текстом: на почти пустом листе пара боковых граф рамки ничего не значит
    out.vertical = sum(h > w_ for w_, h in long_boxes) / len(long_boxes) if len(long_boxes) >= 10 else 0.0
    for ln in lines:
        toks = []
        for x0, x1, txt, score, yc in sorted(ln["parts"]):
            n = max(len(txt), 1)  # положение слова внутри фрагмента — по доле символов
            for m in re.finditer(r"\S+", txt):
                toks.append(Tok(m.group(), score, (x0 + (x1 - x0) * m.start() / n) / w,
                                (x0 + (x1 - x0) * m.end() / n) / w, yc / img.height))
        out.append(toks)
    return out


# Работы, которые по ГЭСН измеряются площадью: планировка, покрытия, укладка, посев, окраска
AREA_WORK = re.compile(r"планировк|покрыти|укладк|мощени|посев|окраск|огрунтовк|облицовк", re.I)


def resolve_unit(name, u):
    if u != "м?":
        return u
    return "м2" if AREA_WORK.search(name) else "м3"


def parse_line(words):
    """Строка таблицы (слова Tok) → список (имя, единица, количество, слово количества)."""
    nat = {k for k, t in enumerate(words) if t.nat}
    return [(n, u, q, words[k]) for n, u, q, k in _parse_tokens([t.text for t in words], nat)]


def _parse_tokens(toks, nat=frozenset()):
    """Строка таблицы → список (имя, единица, количество, номер слова количества). Пусто — не строка с объёмом.

    nat — номера слов из графы «Ед. изм.», которые сами по себе единица (натуральная единица ГЭСН).
    """
    for k in range(len(toks) - 1, 0, -1):
        dm = DOUBLE_RE.match(toks[k].strip(NOISE))
        q = to_num(toks[k])
        if q is None and not dm:
            continue
        if dm and k >= 2 and unit_of(toks[k - 2]) and unit_of(toks[k - 1]) and "/" not in toks[k - 2] + toks[k - 1]:
            # двойное значение при двойной единице без «/» («шт. м² 8/2»: слэш потерян при OCR)
            name, units = clean_name(toks[:k - 2]), (unit_of(toks[k - 2]), unit_of(toks[k - 1]))
            return [(name, uu, float(v.replace(",", ".")), k) for uu, v in zip(units, dm.groups()) if v not in "-–"]
        for w in (2, 1):
            if k - w < 0:
                continue
            u = unit_of("".join(toks[k - w:k])) or (toks[k - 1].strip(NOISE).lower() if w == 1 and k - 1 in nat else None)
            if u:
                name = clean_name(toks[:k - w])
                if dm and "/" in u:
                    units, vals = u.split("/"), dm.groups()
                    return [(name, uu, float(v.replace(",", ".")), k) for uu, v in zip(units, vals) if v not in "-–"]
                if dm:
                    return [(name, u, float(v.replace(",", ".")), k) for v in dm.groups() if v not in "-–"]
                return [(name, u, q, k)]
        return []
    return []


def is_caps_header(name):
    """Заголовок раздела спецификации пишется капсом: «2. САНИТАРНО-...»."""
    letters = re.findall(r"[а-яёА-ЯЁ]", name)
    return len(letters) >= 6 and sum(c.isupper() for c in letters) / len(letters) > 0.8


STAMP_WORDS = ("изм", "подпись", "подп", "дата", "разработал", "проверил", "н.контр", "№док", "лист")
CIPHER_RE = re.compile(r"\b\d{2,}-\d{2,}-[А-ЯЁA-Z]{2,}")


def is_stamp(line):
    """Строка основной надписи по ГОСТ: шифр документа или 2+ слова граф штампа."""
    words = set(re.findall(r"[\w.№]+", line.lower()))
    return bool(CIPHER_RE.search(line)) or sum(w in words for w in STAMP_WORDS) >= 2


HEADER_WORDS = ("тип, марка", "единица", "масса", "примечан", "опросного", "поставщик", "изме-", "обозначение")


def is_column_numbers(line):
    """Строка нумерации граф под шапкой формы («1 2 3 4 … 9»): номера по порядку, слов нет."""
    if re.search(r"[A-Za-zА-Яа-яЁё]{3,}", line):
        return False
    expected = 1
    for n in re.findall(r"\d+", line):
        if int(n) == expected:
            expected += 1
    return expected > 4  # хотя бы 1-2-3-4 по порядку: в формах 6–9 граф, OCR может потерять часть номеров


DOC_ABBR = {"ТУ", "ГОСТ", "СТБ", "ОСТ", "СТО"}  # обозначения нормативных документов пишутся кириллицей


def has_pos(texts):
    """В начале строки, до первого слова, стоит номер позиции («1.2», «12» с потерянной точкой)."""
    for t in texts:
        if len(re.findall(r"[а-яёА-ЯЁA-Za-z]", t)) >= 2:
            return False
        if re.fullmatch(r"\d+(?:[.,]\d+)*\.?", t):
            return True
    return False


def clean_mark(tokens):
    """Марка из слов графы «Тип, марка» без шума OCR.

    Латинские двойники кириллицы переводятся в кириллицу в обозначениях документов
    («TY» → «ТУ») и в словах, где уже есть кириллица («ПyГB» → «ПуГВ»): смесь алфавитов
    внутри слова — ошибка OCR. Чисто латинские слова («LC/UPC», «SDR») не трогаются.
    """
    toks = [t.translate(LAT2CYR) if t.translate(LAT2CYR) in DOC_ABBR or re.search(r"[а-яёА-ЯЁ]", t) else t
            for t in tokens]
    if not any(len(re.findall(r"\w", t)) >= 2 for t in toks):
        return ""  # одни одиночные знаки — пятна и засечки, а не марка
    return " ".join(toks).strip(NOISE + " -–—")


def starts_item(txt, pos):
    """Строка начинает позицию: номер позиции или заглавная буква. Продолжение наименования
    пишется со строчной, с цифры, с кавычки или скобки («полноразмерная USB», «178гр/178гр…»)."""
    return pos or (txt[:1].isalpha() and txt[:1].isupper())


def parse_page(lines, right=None, mcol=None, items=False, ncol=None):
    """Строки страницы: (вид, имя, единица, количество, предшествующий текст, слово количества, марка).

    Слова графы «Тип, марка» (mcol) не входят в наименование, а идут в марку. Марка
    многострочной позиции — из её первой строки, той, что начинается с номера позиции.
    items — спецификация: позиция собирается из своих строк (количество может стоять в первой
    строке или в последней), см. parse_items.
    """
    if items:
        return parse_items(lines, right, mcol, ncol)
    out, needed, pending = [], False, []
    for words in lines:
        line = " ".join(t.text for t in words)
        low = line.lower()
        in_mark = (lambda t: mcol[0] <= (t.x0 + t.x1) / 2 < mcol[1]) if mcol else (lambda t: False)
        mark = clean_mark([t.text for t in words if in_mark(t)])
        words = [t for t in words if not in_mark(t)]
        pos = has_pos([t.text for t in words])
        if "наименован" in low or sum(w in low for w in HEADER_WORDS) >= 2 or is_column_numbers(line):
            pending = []
            continue  # шапка таблицы
        if is_stamp(line):
            break  # основная надпись (штамп): таблица закончилась
        if "потребн" in low or re.search(r"кол-?[вb6][о0o]", low):
            needed = True
            pending = []
            continue
        rows = parse_line([t for t in words if right is None or (t.x0 + t.x1) / 2 < right])
        line = " ".join(t.text for t in words)
        if not rows:
            # перечень «потребного количества» — перечисление, его элементы начинаются с тире
            # (ГОСТ 2.105, п. 6.2.4); строка текста без тире — конец перечня
            if needed and re.search(r"[А-ЯЁ][а-яё]{4,}", line) and not line.strip().startswith(("-", "–")):
                needed = False
            txt = clean_name(line.split())
            if txt and is_caps_header(txt):
                pending = []  # заголовок раздела не входит в наименование позиции
            elif txt or mark:
                pending.append((txt, mark, pos))
            continue
        for name, u, q, qt in rows:
            if is_caps_header(name):
                continue
            first = [m for _, m, p in pending + [(name, mark, pos)] if p]
            row_mark = first[-1] if first else mark or next((m for _, m, _ in pending if m), "")
            before = " ".join(t for t, _, _ in pending if t)
            out.append(("needed" if needed else "rows", name, u, q, before, qt, row_mark))
        pending = []
    return out


def parse_items(lines, right, mcol, ncol=None):
    """Позиции спецификации: первая строка — с номера позиции или с заглавной буквы, следующие
    строки со строчной (цифры, кавычки) — продолжение той же позиции, даже если в продолжении
    стоят единица и количество. Наименование — весь текст позиции из графы «Наименование»
    (ncol, если найдена по шапке): шифр штампа, поставщик и код из других граф в него не входят.
    Марка — первая непустая."""
    out, cur = [], None

    def emit():
        if cur and cur["rows"]:
            name = " ".join(t for t in cur["texts"] if t)
            mark = next((m for m in cur["marks"] if m), "")
            out.extend(("rows", name, u, q, "", qt, mark) for _, u, q, qt in cur["rows"])

    for words in lines:
        line = " ".join(t.text for t in words)
        low = line.lower()
        in_mark = (lambda t: mcol[0] <= (t.x0 + t.x1) / 2 < mcol[1]) if mcol else (lambda t: False)
        mark = clean_mark([t.text for t in words if in_mark(t)])
        words = [t for t in words if not in_mark(t)]
        pos = has_pos([t.text for t in words])
        if "наименован" in low or sum(w in low for w in HEADER_WORDS) >= 2 or is_column_numbers(line):
            emit()
            cur = None
            continue  # шапка таблицы
        if is_stamp(line):
            break  # основная надпись (штамп): таблица закончилась
        words = [t for t in words if right is None or (t.x0 + t.x1) / 2 < right]  # масса, примечание — не имя
        rows = parse_line(words)
        in_name = [t.text for t in words if ncol is None or ncol[0] <= (t.x0 + t.x1) / 2 < ncol[1]]
        txt = clean_name(in_name) if ncol else rows[0][0] if rows else clean_name(in_name)
        num = next((t.text for t in words if re.fullmatch(r"\d+(?:[.,]\d+)*\.?", t.text)), "") if pos else ""
        if num and not txt.startswith(num):
            txt = f"{num} {txt}"  # номер позиции из графы «Поз.» левее наименования
        if txt and is_caps_header(txt):
            emit()
            cur = None  # заголовок раздела не входит в наименование позиции
            continue
        if not (rows or txt or mark):
            continue
        if cur is None or starts_item(txt, pos) or (rows and cur["rows"]):
            emit()
            cur = {"texts": [txt], "marks": [mark], "rows": rows}
        else:
            cur["texts"].append(txt)
            cur["marks"].append(mark)
            cur["rows"] = cur["rows"] or rows
    emit()
    return out


def has_header(text, phrase):
    """Слово шапки с допуском на опечатки OCR («Наиненование», «ха кто истика»), с начала слова:
    «техническая» внутри «Электротехническая» (заголовок раздела ВОР) — не шапка спецификации.
    Окно — длиной во фразу, от начала слова или со второго знака (приклеенный союз «и», черта);
    у края текста окно не укорачивается: обрывок строки не совпадает с началом фразы."""
    n = len(phrase)
    return any(fuzz.ratio(phrase, text[m.start() + d:m.start() + d + n].ljust(n, "\0")) >= 85
               for m in re.finditer(r"(?<![а-яёa-z0-9])[а-яёa-z0-9]", text) for d in (0, 1))


# Словарь русского языка (pymorphy3, OpenCorpora): все словоформы
_MORPH = []
ITALIC = {"a": "а", "b": "в", "c": "с", "d": "б", "e": "е", "g": "д", "h": "н", "k": "к", "m": "т", "n": "п",
          "o": "о", "p": "р", "r": "г", "t": "т", "u": "и", "x": "х", "y": "у", "3": "з", "6": "б"}
CONFUSE = [("б", "в"), ("в", "б"), ("д", "б"), ("б", "д"), ("ч", "у"), ("п", "т"), ("т", "п"), ("и", "н"),
           ("н", "и"), ("ш", "щ"), ("з", "э"), ("е", "с"), ("с", "е"), ("ы", "ь"), ("а", "о"), ("о", "а"),
           ("г", "т"), ("т", "г"), ("л", "п"), ("п", "л"), ("к", "х"), ("р", "п"), ("н", "п"), ("е", "ё"), ("ь", "ъ")]


def known(word):
    if not _MORPH:
        import pymorphy3
        _MORPH.append(pymorphy3.MorphAnalyzer(lang="ru"))
    return _MORPH[0].word_is_known(word)


def fix_word(tok):
    """Исправляет слово, которого нет в русском языке. Марки, аббревиатуры и короткое не трогает."""
    m = re.match(r"^([^\w]*)([\w]+)([^\w]*)$", tok)
    if not m:
        return tok
    pre, w, post = m.groups()
    if len(w) < 4 or (w.isupper() and len(w) <= 6) or sum(c.isdigit() for c in w) > 1 or "_" in w:
        return tok
    low = w.lower()
    if not re.search(r"[а-яё]", low) and not re.fullmatch(r"[a-z36]+", low):
        return tok
    if re.fullmatch(r"[а-яё]+", low) and known(low):
        return tok
    cand = "".join(ITALIC.get(c, c) for c in low)
    if not re.fullmatch(r"[а-яё]+", cand):
        return tok
    best = cand if known(cand) else None
    if best is None:
        for i, c in enumerate(cand):
            for a, b in CONFUSE:
                if c == a and known(cand[:i] + b + cand[i + 1:]):
                    best = cand[:i] + b + cand[i + 1:]
                    break
            if best:
                break
    if best is None:
        return tok
    if w[:1].isupper():
        best = best[:1].upper() + best[1:]
    return pre + best + post


def fix_text(lines):
    return [[t._replace(text=fix_word(t.text)) for t in line] for line in lines]


def dict_words(lines):
    """Число слов русского языка (от трёх букв) в строках OCR."""
    return sum(known(w) for w in re.findall(r"[а-яё]{3,}", as_text(lines).lower()))


def name_words(name):
    """Слова наименования (от трёх кириллических букв) и сколько из них в словаре.

    Аббревиатуры капсом («ЗПТ», «ККС») — не слова и не в счёт, если наименование набрано
    в смешанном регистре (целиком капсом пишут и обычные слова). Если остались одни
    аббревиатуры — считаются все слова.
    """
    words = re.findall(r"[А-Яа-яЁё]{3,}", name)
    if re.search(r"[а-яё]", name):
        words = [w for w in words if not (w.isupper() and len(w) <= 6)] or words
    return len(words), sum(known(w.lower()) for w in words)


def known_share(name):
    """Доля слов наименования из словаря."""
    n, k = name_words(name)
    return k / n if n else 0.0


def name_score(name):
    """Насколько чтение наименования похоже на текст: слова из словаря минус слова не из словаря.
    Обрывок в два слова («Teen иде») целиком «из словаря», но полное наименование с одной
    ошибкой OCR в слове содержит больше настоящих слов. Не меньше нуля: наименование из одних
    аббревиатур или марок кириллицей («АРМ», «Пеноплэкс») не проигрывает обрывку без слов —
    тогда решают доля и длина, как прежде."""
    n, k = name_words(name)
    return max(2 * k - n, 0)


def page_kind(img, t_pp):
    """Тип листа по тексту PP-OCR: всему и тексту таблицы — строкам не целиком выше сетки."""
    fixed, (edges, tops) = fix_text(t_pp), table_grid(img)
    table = [ln for ln in fixed if not above_table(ln, edges, tops)]
    return classify(as_text(fixed), as_text(table) if len(table) < len(fixed) else None)


def classify(text, table=None):
    """Тип листа: по шапке таблицы, иначе по наименованию документа в основной надписи (ГОСТ 21.101).

    Шапка — в начале текста листа или в начале текста таблицы (table — текст без строк выше
    сетки): блок заголовка над таблицей (объект, заказчик, основание) отодвигает шапку
    от начала листа.
    """
    low = text.lower().replace("ё", "е")
    starts = [low] + ([table.lower().replace("ё", "е")] if table else [])
    if any(has_header(t[:300], "наименование работ") for t in starts):
        return "vor"
    if any(has_header(t[:600], k) for t in starts for k in ("техническая", "поставщик", "опросного", "код продукции")):
        return "so"
    lines = low.splitlines()
    first = next((k for k, line in enumerate(lines) if is_stamp(line)), len(lines))
    stamp = "\n".join(lines[first:])  # основная надпись: от первой строки штампа (шифр, «Изм. Кол. Лист»)
    if has_header(stamp, "ведомость объемов работ"):  # перечень документов на «Общих данных» — выше штампа
        return "vor"
    if has_header(stamp, "спецификация оборудования"):
        return "so"
    return None


def extract(lines, kind, i, right=None, mcol=None, ncol=None):
    res = {"materials": [], "works": [], "needed": []}
    if kind == "vor":
        for k, name, u, q, _, qt, _ in parse_page(lines, right):
            res["needed" if k == "needed" else "works"].append(
                {"section": "", "num": "", "name": name, "unit": u, "qty": q, "page": i,
                 "conf": qt.conf, "x": (qt.x0 + qt.x1) / 2, "y": qt.y})
    elif kind == "so":
        for k, name, u, q, before, qt, mark in parse_page(lines, right, mcol, items=True, ncol=ncol):
            m = re.match(r"^(\d+[.,]?\d*)\s+(.*)$", name)
            if m:
                pos, nm = m.group(1), m.group(2)
            else:  # продолжение многострочного наименования
                pos, nm = "", (before + " " + name).strip()
            res["materials"].append({"pos": pos, "name": nm, "mark": mark, "unit": u, "qty": q, "page": i,
                                     "conf": qt.conf, "x": (qt.x0 + qt.x1) / 2})
    return res


def name_sim(a, b):
    """Похожесть наименований вместе с маркой: модель может отнести слово к любой из двух граф."""
    ta, tb = (f'{r["name"]} {r.get("mark", "")}'.lower().translate(LAT2CYR) for r in (a, b))
    return fuzz.token_set_ratio(ta, tb)


def row_sim(a, b):
    """Похожесть строк двух моделей в баллах: наименование (0–100) + та же единица + то же количество."""
    s = name_sim(a, b)
    if unit_family(a["unit"]) == unit_family(b["unit"]):
        s += 30
    if round(a["qty"], 6) == round(b["qty"], 6):
        s += 50
    elif digits(a["qty"]) == digits(b["qty"]):
        s += 30
    return s


def align(groups, rows, e, min_sim=95):
    """Добавляет строки модели e к группам с сохранением порядка (взвешенная LCS).

    Все модели читают страницу сверху вниз, поэтому i-я строка одной модели
    соответствует строке другой модели с тем же местом в последовательности.
    Пара допустима при row_sim ≥ min_sim: почти одинаковое наименование, или наименование
    похоже частично и совпали единица или количество. Результат не меняется при min_sim 80–100.
    """
    n, m = len(groups), len(rows)
    sim = [[max(row_sim(x, r) for x in g.values()) for r in rows] for g in groups]
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best = max(dp[i + 1][j], dp[i][j + 1])
            if sim[i][j] >= min_sim:
                best = max(best, sim[i][j] + dp[i + 1][j + 1])
            dp[i][j] = best
    out, i, j = [], 0, 0
    while i < n or j < m:
        if i < n and j < m and sim[i][j] >= min_sim and dp[i][j] == sim[i][j] + dp[i + 1][j + 1]:
            groups[i][e] = rows[j]
            out.append(groups[i])
            i, j = i + 1, j + 1
        elif i < n and (j == m or dp[i][j] == dp[i + 1][j]):
            out.append(groups[i])
            i += 1
        else:
            out.append({e: rows[j]})
            j += 1
    return out


ENGINES = ("tesseract_fast", "tesseract_best", "ppocr_v5")
# Независимые голоса: обе модели Tesseract читают одно очищенное изображение родственной сетью
# и ошибаются одинаково, поэтому их согласие — один голос, а не два
FAMILY = (0, 0, 1)
# счётные единицы ОКЕИ и ведомостей (штука, комплект, пара, упаковка, рулон, единица, набор, место,
# узел, секция, экземпляр; измерительный участок, строительная длина кабеля): количество целое
COUNTABLE = {"шт", "компл", "пара", "упак", "рулон", "ед", "набор", "место", "узел", "секция", "экз",
             "участок", "стр.дл"}


def vote(lists, need=2, solo_known=0.75):
    """Строки нескольких моделей → итог.

    Группа — строки разных моделей на одном месте страницы (выравнивание по порядку).
    Количество, которое подтвердили need моделей, принимается, если ему не противоречит
    независимая модель (другое семейство, FAMILY). Если модели разошлись и большинства
    нет или семейства спорят, сначала отбрасываются невозможные чтения (дробное
    количество при счётной единице), при тех же цифрах берётся меньшее (потерянная
    запятая), иначе — количество модели, которая в нём относительно увереннее: шкалы
    уверенности у моделей разные, поэтому сравнивается ранг слова среди количеств той
    же модели на странице. Строка одной модели принимается, если её наименование почти
    целиком из словаря.

    У каждой строки итога — источник: models (какие модели прочли это количество) и
    decision («большинство» независимых семейств, «одно семейство» — согласны только модели
    Tesseract, «запятая», «уверенность», «спор», «одна модель»). Строки не большинством —
    кандидаты для запасного пути (LLM), их доля — мера доли LLM.
    """
    groups = []
    for e, rows in enumerate(lists):
        groups = align(groups, rows, e)
    confs = [sorted(r.get("conf", 0) for r in rows) for rows in lists]

    def rank(e, r):  # доля количеств модели e на странице, прочитанных менее уверенно
        c, cs = r.get("conf", 0), confs[e]
        return (sum(x < c for x in cs) + 0.5 * sum(x == c for x in cs)) / len(cs)

    out = []
    for g in groups:
        rows = list(g.values())
        by_qty = {}
        for r in rows:
            by_qty.setdefault(round(r["qty"], 6), []).append(r)
        qty, agree = max(by_qty.items(), key=lambda kv: len(kv[1]))
        if len(agree) < need and len(by_qty) > 1 and len({digits(q) for q in by_qty}) == 1:
            agree = [r for r in rows if round(r["qty"], 6) == min(by_qty)]  # потерянная запятая: 105 → 10,5
            agree += [r for r in rows if r not in agree]
        pick = lambda rs: max(rs, key=lambda r: (name_score(r["name"]), known_share(r["name"]), len(r["name"])))
        src = lambda q: [ENGINES[e] for e, r in g.items() if round(r["qty"], 6) == round(q, 6)]
        marks = [r["mark"] for r in rows if r.get("mark")]
        mark = {"mark": max(marks, key=lambda m: sum(fuzz.ratio(m, o) for o in marks))} if marks else {}
        fams = lambda q: {FAMILY[e] for e, r in g.items() if round(r["qty"], 6) == round(q, 6)}
        disputed = len(agree) >= need and len(fams(qty)) == 1 and any(fams(q) - fams(qty) for q in by_qty)
        if disputed:  # согласны модели одного семейства, независимая модель читает другое
            unit = pick_unit([r["unit"] for r in rows], agree[0]["name"])
            cand = [q for q in by_qty if unit not in COUNTABLE or q == int(q)] or list(by_qty)
            if len({digits(q) for q in cand}) == 1:
                q = min(cand)  # потерянная запятая
            else:
                q = max(cand, key=lambda c: max(rank(e, r) for e, r in g.items() if round(r["qty"], 6) == c))
            best = pick(by_qty[q])
            out.append(dict(best, unit=unit, qty=best["qty"], models=src(q), decision="спор", **mark))
        elif len(agree) >= need or (len(rows) >= need and len({digits(q) for q in by_qty}) == 1):
            best, q = pick(agree), agree[0]["qty"]
            decision = ("запятая" if len(src(q)) < need else "большинство" if len(fams(q)) > 1 else "одно семейство")
            out.append(dict(best, unit=pick_unit([r["unit"] for r in rows], best["name"]), qty=q, models=src(q),
                            decision=decision, **mark))
        elif len(rows) >= need:
            ranked = sorted(((rank(e, r), r) for e, r in g.items()), key=lambda t: t[0], reverse=True)
            if ranked[0][0] > ranked[1][0]:
                top = ranked[0][1]
                out.append(dict(pick(rows), unit=pick_unit([r["unit"] for r in rows], top["name"]), qty=top["qty"],
                                models=src(top["qty"]), decision="уверенность", **mark))
        elif len(rows) == 1 and known_share(rows[0]["name"]) >= solo_known:
            out.append(dict(rows[0], unit=pick_unit([rows[0]["unit"]], rows[0]["name"]), models=src(rows[0]["qty"]),
                            decision="одна модель"))
    return out


def pick_unit(units, name):
    """Единица группы. м² и м³, прочитанные явно, точнее «м?» (индекс не прочитан), а «м?» точнее «м».
    Натуральная единица (слово графы «Ед. изм.» вне словаря единиц) — запасная: если другая модель
    прочла в этой строке единицу из словаря, а слово не прочло строгое большинство моделей,
    верна словарная единица, а слово — искажённое чтение той же ячейки."""
    natural = [u for u in units if not unit_of(u)]
    if natural and max(map(natural.count, natural)) * 2 <= len(units):
        units = [u for u in units if unit_of(u)] or units
    if all(unit_family(u) == "м" for u in units):
        idx = [u for u in units if u in ("м2", "м3")]
        if idx and idx.count("м2") != idx.count("м3"):
            return max(("м2", "м3"), key=idx.count)
        if idx or "м?" in units:
            return resolve_unit(name, "м?")  # индекс не прочитан или модели спорят: решает вид работы
        return "м"
    units = [resolve_unit(name, u) for u in units]
    return max(set(units), key=lambda u: (units.count(u) + (u != "м"), u))


def unit_family(u):
    return "м" if u in ("м", "м2", "м3", "м?") else u


def digits(q):
    return re.sub(r"[^1-9]", "", f"{q:.6f}")


def main(pdf_path, out_path):
    doc = pymupdf.open(pdf_path)
    result = {"materials": [], "works": [], "needed": []}
    form = None  # бланк последнего листа таблицы — для листов-продолжений без шапки
    for i, page in enumerate(doc, start=1):
        raw = render(page)
        deg = osd_deg(raw)
        img = raw.rotate(deg, expand=True) if deg else raw
        # тип листа — по PP-OCR: он сам уменьшает большой лист (на чертеже A2 ~2 с против ~7 с
        # у Tesseract) и на шумном скане читает шапку лучше; Tesseract — только на листах таблиц
        t_pp = ocr_pp(img)
        if deg == 180:
            # на мелком шрифте скана OSD путает 0 и 180°: PP читает перевёрнутый мелкий текст
            # мусором, и слов русского языка в верной ориентации в разы больше. На обычном
            # шрифте PP сам разворачивает строки (классификатор поворота) и читает обе ориентации
            # почти одинаково — тогда верен OSD. Поэтому лист не поворачивается, только если без
            # поворота слов хотя бы вдвое больше
            t0 = ocr_pp(raw)
            if dict_words(t0) >= 2 * dict_words(t_pp) + 5:
                img, t_pp = raw, t0
        kind = page_kind(img, t_pp)
        if t_pp.vertical > 0.5:
            # большая часть строк текста вертикальна: поворот листа по OSD неверен
            # (PP читает и вертикальный текст, поэтому проверка — и при определённом типе).
            # Берётся поворот, после которого текст горизонтален и тип листа определяется
            turns = [(img.rotate(deg, expand=True),) for deg in (90, 270)]
            turns = [(im, t2, page_kind(im, t2)) for (im,) in turns for t2 in (ocr_pp(im),)]
            turns = [t for t in turns if t[2] and t[1].vertical < 0.5]
            if turns:
                img, t_pp, kind = min(turns, key=lambda t: t[1].vertical)
        if kind is None and form and same_form(column_edges(img), form["widths"]):
            kind = form["kind"]  # лист-продолжение: шапки и наименования документа нет, бланк тот же
        if kind is None:
            continue
        clean = remove_lines(img)
        k = text_scale(clean, *table_grid(img))
        if k > 1:  # мелкий шрифт: модели читают увеличенный серый лист; координаты слов — доли листа
            big = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
            clean = remove_lines(big, grow=k, gray=True, noisy=speck_share(ink(img)) > 0.25)
            t_pp = ocr_pp(big)
        texts = [ocr(clean, TESS_FAST), ocr(clean, TESSDATA), t_pp]  # порядок моделей — как в ENGINES
        per_engine, page_form = page_tables(img, [fix_text(t) for t in texts], kind, i, form)
        if page_form:
            form = dict(page_form, kind=kind)
        for cat in result:
            result[cat] += vote([r[cat] for r in per_engine])
    rows = [r for cat in ("materials", "works") for r in result[cat]]
    decisions = {}
    for r in rows:
        decisions[r["decision"]] = decisions.get(r["decision"], 0) + 1
    # сводка по материалам и работам (не строкам таблиц): строки не большинством — кандидаты для LLM
    result["stats"] = {"rows": len(rows), "decisions": decisions,
                       "no_majority_share": round(1 - decisions.get("большинство", 0) / len(rows), 4) if rows else 0.0}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
