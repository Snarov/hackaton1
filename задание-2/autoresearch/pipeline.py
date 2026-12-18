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
NUM_RE = re.compile(r"^[-–]?\d+(?:[.,]\d+)?$")
DOUBLE_RE = re.compile(r"^([-–]|\d+(?:[.,]\d+)?)/([-–]|\d+(?:[.,]\d+)?)$")


def unit_of(tok):
    """Единица из токена OCR с учётом типичных искажений; None — не единица."""
    raw = tok.lower().strip(".,:;'’`\"|")
    if raw in ("wm", "win", "wn", "um", "iw", "wт", "wim", "чт", "uw"):
        return "шт"
    if raw in ("№", "n°"):
        return "м3"  # Tesseract читает «м³» как «№»
    t = re.sub(r"[^а-яёa-z0-9?²³/]", "", raw.translate(LAT2CYR))
    if t.startswith("км") and ("ка" in t or "кд" in t):
        return "км.каб"
    if re.match(r"^км[тм]р", t):
        return "км.тр"
    if re.match(r"^с[тм]р", t):
        return "стр.дл"
    if t.startswith("кмлен"):
        return "км"
    if "/" in t:
        parts = [unit_of(x) for x in t.split("/")]
        return "/".join(parts) if all(parts) else None
    table = {"км": "км", "м": "м", "м2": "м2", "м?": "м2", "м²": "м2", "м3": "м3", "м³": "м3", "мз": "м3",
             "кг": "кг", "участок": "участок", "стрдл": "стр.дл", "компл": "компл", "ит": "шт", "шм": "шт"}
    if t in table:
        return table[t]
    if t.startswith("шт") or t in ("шп", "шн", "ш"):
        return "шт"
    return None


def to_num(tok):
    tok = tok.strip(".,:;'’`\"|")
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


def ocr(img):
    with tesserocr.PyTessBaseAPI(path=TESSDATA, lang="rus+eng", psm=tesserocr.PSM.SINGLE_BLOCK) as api:
        api.SetImage(img)
        return api.GetUTF8Text()


def parse_line(line):
    """Строка таблицы → список (имя, единица, количество). Пустой список — не строка с объёмом."""
    toks = line.split()
    for k in range(len(toks) - 1, 0, -1):
        dm = DOUBLE_RE.match(toks[k].strip(".,:;'’`\"|"))
        q = to_num(toks[k])
        if q is None and not dm:
            if re.search(r"[а-яёА-ЯЁ]{3,}", toks[k]):
                return []  # после количества не бывает слов: число в середине строки — не объём
            continue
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
    return bool(CIPHER_RE.search(line)) or sum(w in low for w in STAMP_WORDS) >= 2


def parse_page(text):
    """Строки страницы: (вид, имя, единица, количество, предшествующий текст)."""
    out, needed, pending = [], False, []
    for line in text.splitlines():
        low = line.lower()
        if is_stamp(line):
            break  # основная надпись (штамп): таблица закончилась
        if "наименован" in low:
            continue  # шапка таблицы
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
            if txt:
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


def main(pdf_path, out_path):
    doc = pymupdf.open(pdf_path)
    result = {"materials": [], "works": [], "needed": []}
    for i, page in enumerate(doc, start=1):
        text = ocr(remove_lines(orient(render(page))))
        low = text.lower()
        head = low[:600]
        if has_header(low[:300], "наименование работ"):
            for kind, name, u, q, _ in parse_page(text):
                key = "needed" if kind == "needed" else "works"
                result[key].append({"section": "", "num": "", "name": name, "unit": u, "qty": q, "page": i})
        elif any(has_header(head, k) for k in ("техническая", "поставщик", "опросного", "код продукции")):
            for kind, name, u, q, before in parse_page(text):
                m = re.match(r"^(\d+[.,]?\d*)\s+(.*)$", name)
                if m:
                    pos, nm = m.group(1), m.group(2)
                else:  # продолжение многострочного наименования
                    pos, nm = "", (before + " " + name).strip()
                result["materials"].append({"pos": pos, "name": nm, "mark": "", "unit": u, "qty": q, "page": i})
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
