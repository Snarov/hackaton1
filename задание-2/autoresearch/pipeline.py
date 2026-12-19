"""Разборщик тендерного PDF. Этот файл правит агент в цикле autoresearch.

Запуск: python pipeline.py <doc.pdf> <out.json>
Вывод: {"materials": [...], "works": [...], "needed": [...]}
  materials: pos, name, mark, unit, qty, page
  works:     section, num, name, unit, qty, page
  needed:    section, name, unit, qty, page   (раздел «Потребное кол-во» ВОР)
page — номер страницы PDF, с 1.
"""

import json
import os
import re
import sys

import cv2
import numpy as np
import pymupdf
import tesserocr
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
    if raw in ("wm", "win", "wn", "um", "iw", "wт", "wim", "чт", "uw"):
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
             "ит": "шт", "шм": "шт"}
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


def orient(img):
    with tesserocr.PyTessBaseAPI(path=TESSDATA, lang="osd", psm=tesserocr.PSM.OSD_ONLY) as api:
        api.SetImage(img)
        info = api.DetectOrientationScript()
    deg = (info or {}).get("orient_deg", 0) or 0
    return img.rotate(deg, expand=True) if deg else img


def remove_lines(img):
    """Убирает длинные горизонтальные и вертикальные линии сетки таблицы."""
    a = np.array(img)
    bw = cv2.adaptiveThreshold(a, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    h = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (a.shape[1] // 30, 1)))
    v = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, a.shape[0] // 30)))
    lines = cv2.dilate(cv2.bitwise_or(h, v), np.ones((3, 3), np.uint8))
    text = cv2.bitwise_and(bw, cv2.bitwise_not(lines))
    return Image.fromarray(255 - text)


TESS_FAST = os.path.join(os.path.dirname(TESSDATA.rstrip("/")), "tessdata_fast") + "/"
_PP = []


def ocr(img, path=None):
    with tesserocr.PyTessBaseAPI(path=path or TESSDATA, lang="rus+eng", psm=tesserocr.PSM.SINGLE_BLOCK) as api:
        api.SetImage(img)
        return api.GetUTF8Text()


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
        return ""
    items = []
    for box, txt in zip(r.boxes, r.txts):
        ys = [p[1] for p in box]
        items.append(((min(ys) + max(ys)) / 2, min(p[0] for p in box), max(ys) - min(ys), txt))
    items.sort()
    lines = []
    for yc, x, h, txt in items:
        if lines and abs(yc - lines[-1]["y"]) < 0.5 * max(h, lines[-1]["h"]):
            lines[-1]["parts"].append((x, txt))
        else:
            lines.append({"y": yc, "h": h, "parts": [(x, txt)]})
    return "\n".join(" ".join(t for _, t in sorted(ln["parts"])) for ln in lines)


# Работы, которые по ГЭСН измеряются площадью: планировка, покрытия, укладка, посев, окраска
AREA_WORK = re.compile(r"планировк|покрыти|укладк|мощени|посев|окраск|огрунтовк|облицовк", re.I)


def resolve_unit(name, u):
    if u != "м?":
        return u
    return "м2" if AREA_WORK.search(name) else "м3"


def parse_line(line):
    return _parse_line(line)


def _parse_line(line):
    """Строка таблицы → список (имя, единица, количество). Пустой список — не строка с объёмом."""
    toks = line.split()
    for k in range(len(toks) - 1, 0, -1):
        dm = DOUBLE_RE.match(toks[k].strip(NOISE))
        q = to_num(toks[k])
        if q is None and not dm:
            if re.search(r"[а-яёА-ЯЁ]{3,}", toks[k]):
                return []  # после количества не бывает слов: число в середине строки — не объём
            continue
        if dm and k >= 2 and unit_of(toks[k - 2]) and unit_of(toks[k - 1]) and "/" not in toks[k - 2] + toks[k - 1]:
            # двойное значение при двойной единице без «/» («шт. м² 8/2»: слэш потерян при OCR)
            name, units = clean_name(toks[:k - 2]), (unit_of(toks[k - 2]), unit_of(toks[k - 1]))
            return [(name, uu, float(v.replace(",", "."))) for uu, v in zip(units, dm.groups()) if v not in "-–"]
        for w in (2, 1):
            if k - w < 0:
                continue
            u = unit_of("".join(toks[k - w:k]))
            if u:
                name = clean_name(toks[:k - w])
                if dm and "/" in u:
                    units, vals = u.split("/"), dm.groups()
                    return [(name, uu, float(v.replace(",", "."))) for uu, v in zip(units, vals) if v not in "-–"]
                if dm:
                    return [(name, u, float(v.replace(",", "."))) for v in dm.groups() if v not in "-–"]
                return [(name, u, q)]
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
    low = line.lower()
    words = set(re.findall(r"[\w.№]+", low))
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


def parse_page(text):
    """Строки страницы: (вид, имя, единица, количество, предшествующий текст)."""
    out, needed, pending = [], False, []
    for line in text.splitlines():
        low = line.lower()
        if "наименован" in low or sum(w in low for w in HEADER_WORDS) >= 2 or is_column_numbers(line):
            pending = []
            continue  # шапка таблицы
        if is_stamp(line):
            break  # основная надпись (штамп): таблица закончилась
        if "потребн" in low or re.search(r"кол-?[вb6][о0o]", low):
            needed = True
            pending = []
            continue
        rows = parse_line(line)
        if not rows:
            words = re.findall(r"[А-ЯЁ][а-яё]{4,}", line)
            if needed and words and not line.strip().startswith(("-", "–")):
                needed = False
            txt = clean_name(line.split())
            if txt and is_caps_header(txt):
                pending = []  # заголовок раздела не входит в наименование позиции
            elif txt:
                pending.append(txt)
            continue
        for name, u, q in rows:
            if is_caps_header(name):
                continue
            out.append(("needed" if needed else "rows", name, u, q, " ".join(pending)))
        pending = []
    return out


def has_header(text, phrase):
    """Слово шапки с допуском на опечатки OCR («Наиненование», «ха кто истика»)."""
    from rapidfuzz import fuzz
    return fuzz.partial_ratio(phrase, text) >= 85


# Словарь русского языка (pymorphy3, OpenCorpora): все словоформы
_MORPH = []
ITALIC = {"a": "а", "b": "в", "c": "с", "d": "б", "e": "е", "g": "д", "h": "н", "k": "к", "m": "т", "n": "п",
          "o": "о", "p": "р", "r": "г", "t": "т", "u": "и", "x": "х", "y": "у", "3": "з", "6": "б"}
CONFUSE = [("б", "в"), ("в", "б"), ("д", "б"), ("б", "д"), ("ч", "у"), ("п", "т"), ("т", "п"), ("и", "н"),
           ("н", "и"), ("ш", "щ"), ("з", "э"), ("е", "с"), ("с", "е"), ("ы", "ь"), ("а", "о"), ("о", "а"),
           ("г", "т"), ("т", "г"), ("л", "п"), ("п", "л"), ("к", "х"), ("р", "п"), ("н", "п"), ("е", "ё")]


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


def fix_text(text):
    return "\n".join(" ".join(fix_word(t) for t in line.split()) for line in text.splitlines())


def known_share(name):
    words = [w.lower() for w in re.findall(r"[А-Яа-яЁё]{3,}", name)]
    return sum(known(w) for w in words) / len(words) if words else 0.0


def classify(text):
    low = text.lower()
    if has_header(low[:300], "наименование работ"):
        return "vor"
    if any(has_header(low[:600], k) for k in ("техническая", "поставщик", "опросного", "код продукции")):
        return "so"
    return None


def extract(text, kind, i):
    res = {"materials": [], "works": [], "needed": []}
    if kind == "vor":
        for k, name, u, q, _ in parse_page(text):
            res["needed" if k == "needed" else "works"].append(
                {"section": "", "num": "", "name": name, "unit": u, "qty": q, "page": i})
    elif kind == "so":
        for k, name, u, q, before in parse_page(text):
            m = re.match(r"^(\d+[.,]?\d*)\s+(.*)$", name)
            if m:
                pos, nm = m.group(1), m.group(2)
            else:  # продолжение многострочного наименования
                pos, nm = "", (before + " " + name).strip()
            res["materials"].append({"pos": pos, "name": nm, "mark": "", "unit": u, "qty": q, "page": i})
    return res


def name_sim(a, b):
    from rapidfuzz import fuzz
    return fuzz.token_set_ratio(a["name"].lower().translate(LAT2CYR), b["name"].lower().translate(LAT2CYR))


def row_sim(a, b):
    """Похожесть строк двух моделей: наименование (0–1) + та же единица + то же количество."""
    s = name_sim(a, b) / 100
    if unit_family(a["unit"]) == unit_family(b["unit"]):
        s += 0.3
    if round(a["qty"], 6) == round(b["qty"], 6):
        s += 0.5
    elif digits(a["qty"]) == digits(b["qty"]):
        s += 0.3
    return s


def align(groups, rows, e, min_sim=0.95):
    """Добавляет строки модели e к группам с сохранением порядка (взвешенная LCS).

    Все модели читают страницу сверху вниз, поэтому i-я строка одной модели
    соответствует строке другой модели с тем же местом в последовательности.
    Пара допустима при row_sim ≥ min_sim: почти одинаковое наименование, или наименование
    похоже частично и совпали единица или количество. Результат не меняется при min_sim 0,8–1,0.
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


def vote(lists, need=2, solo_known=0.75):
    """Строки нескольких моделей → итог.

    Группа — строки разных моделей на одном месте страницы (выравнивание по порядку).
    Количество, которое подтвердили need моделей, принимается. Строка одной модели
    принимается, если её наименование почти целиком из словаря и другие модели
    не дают для неё другого количества.
    """
    groups = []
    for e, rows in enumerate(lists):
        groups = align(groups, rows, e)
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
        pick = lambda rs: max(rs, key=lambda r: (known_share(r["name"]), len(r["name"])))
        if len(agree) >= need or (len(rows) >= need and len({digits(q) for q in by_qty}) == 1):
            best = pick(agree)
            out.append(dict(best, unit=pick_unit([r["unit"] for r in rows], best["name"]), qty=agree[0]["qty"]))
        elif len(rows) == 1 and known_share(rows[0]["name"]) >= solo_known:
            out.append(dict(rows[0], unit=pick_unit([rows[0]["unit"]], rows[0]["name"])))
    return out


def pick_unit(units, name):
    """Единица группы. м² и м³, прочитанные явно, точнее «м?» (индекс не прочитан), а «м?» точнее «м»."""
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
    for i, page in enumerate(doc, start=1):
        img = orient(render(page))
        clean = remove_lines(img)
        t_fast = ocr(clean, TESS_FAST)
        kind = classify(fix_text(t_fast))
        if kind is None:
            continue
        texts = [t_fast, ocr(clean, TESSDATA), ocr_pp(img)]
        per_engine = [extract(fix_text(t), kind, i) for t in texts]
        for cat in result:
            result[cat] += vote([r[cat] for r in per_engine])
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
