"""Обезличивание скана комплекта РД: закрасить фамилии, подписи, печати и названия организаций.

  ~/.cache/tender-autoresearch/venv/bin/python задание-2/mask_pdf.py ВХОД.pdf ВЫХОД.pdf [--extra правки.json] [--preview ПАПКА]

Маски накладываются вымарыванием PyMuPDF (redaction): под прямоугольником удаляются текст, векторная
графика и пиксели встроенных картинок, так что под маской ничего не остаётся. Остальное — скан, вектор,
текстовый слой — не трогается, поэтому распознавание вне масок не меняется. Области ищутся по растру листа. Что закрашивается:
  1. подписи и печати синими чернилами — по цвету (скан цветной), пятна от 7×7 мм;
  2. графы «Фамилия» и «Подпись» основной надписи (ГОСТ 21.101): строки «Разраб.», «Пров.», «Н.контр.», «ГИП»…
     находятся по OCR, графы стоят на 17–52 мм правее начала подписи роли; подписи ролей, даты и шифр остаются;
  3. название организации («РУП», «ООО», «ОАО»… и название в кавычках) — строка и продолжение в той же графе;
  4. фамилии из строк ролей и название организации — везде, где они ещё встретятся в комплекте;
  5. ручные правки из --extra: {"<страница>": [[x0, y0, x1, y1], ...]} в долях развёрнутого листа (0–1).
С --preview кладёт уменьшенные страницы с красной обводкой масок — для проверки глазами.
"""

import argparse
import io
import json
import os
import re
from pathlib import Path

import cv2
import numpy as np
import pymupdf
import tesserocr
from PIL import Image
from rapidfuzz import fuzz

TESSDATA = os.environ.get("TESSDATA_PREFIX", os.path.expanduser("~/.cache/tender-autoresearch/tessdata/"))
# подписи граф ролей основной надписи (ГОСТ 21.101); OCR курсивного шрифта искажает их, поэтому — нечётко
ROLES = ("разработал", "разраб", "проверил", "пров", "нконтр", "тконтр", "нормоконтроль", "утвердил", "утв",
         "начотд", "исполнил", "гип", "гап")
ORG_FORM = re.compile(r"^[«\"“„]?(РУП|ООО|ОАО|ЗАО|ЧУП|ЧТУП|ЧП|УП|ИП|АО|ПАО|ГП|ГУ|КУП|ОДО|СООО|ИООО)[»\"”]?$")
QUOTED = re.compile(r"[«\"“„]([А-ЯЁA-Z][^»\"”“]{2,})[»\"”“]")
LAT2CYR = str.maketrans("aceopxykmtbhABCEHKMOPTXY", "асеорхукмтвнАВСЕНКМОРТХУ")


def page_image(doc, page) -> Image.Image:
    """Пиксели страницы так, как их видит MuPDF (тот же декодер, что у разборщика), в разрешении скана."""
    imgs = page.get_images(full=True)
    dpi = 200
    if len(imgs) == 1:
        dpi = round(doc.extract_image(imgs[0][0])["width"] / (page.rect.width / 72))
    pix = page.get_pixmap(dpi=dpi)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def orientation(gray: Image.Image) -> int:
    with tesserocr.PyTessBaseAPI(path=TESSDATA, lang="osd", psm=tesserocr.PSM.OSD_ONLY) as api:
        api.SetImage(gray)
        info = api.DetectOrientationScript()
    return (info or {}).get("orient_deg", 0) or 0


def words(gray: Image.Image) -> list:
    """Слова OCR: (текст, x0, y0, x1, y1, номер строки)."""
    out, line = [], -1
    with tesserocr.PyTessBaseAPI(path=TESSDATA, lang="rus+eng", psm=tesserocr.PSM.SPARSE_TEXT) as api:
        api.SetImage(gray)
        api.Recognize()
        level = tesserocr.RIL.WORD
        for it in tesserocr.iterate_level(api.GetIterator(), level):
            if it.IsAtBeginningOf(tesserocr.RIL.TEXTLINE):
                line += 1
            t = it.GetUTF8Text(level)
            if t and t.strip():
                out.append((t.strip(), *it.BoundingBox(level), line))
    return out


def blue_ink(rgb: np.ndarray, mm: float) -> list:
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    m = ((hsv[..., 0] >= 95) & (hsv[..., 0] <= 135) & (hsv[..., 1] > 70) & (hsv[..., 2] < 235)).astype(np.uint8)
    m = cv2.morphologyEx(m * 255, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    _, _, st, _ = cv2.connectedComponentsWithStats(m)
    pad = int(1.5 * mm)
    # подписи и печати компактны; вытянутые пятна — синие линии чертежа и карты
    return [(x - pad, y - pad, x + w + pad, y + h + pad) for x, y, w, h, _ in st[1:]
            if w * h >= (7 * mm) ** 2 and max(w, h) <= 4 * min(w, h)]


_MORPH = []


def surname(t: str) -> bool:
    """Похоже на фамилию: с заглавной, 4+ букв, словарь помечает как фамилию или не знает слова."""
    w = re.sub(r"[^А-Яа-яЁё]", "", t.translate(LAT2CYR))
    if len(w) < 4 or not w[0].isupper():
        return False
    if not _MORPH:
        import pymorphy3
        _MORPH.append(pymorphy3.MorphAnalyzer(lang="ru"))
    m = _MORPH[0]
    return not m.word_is_known(w.lower()) or any("Surn" in p.tag for p in m.parse(w))


def norm(t: str) -> str:
    return re.sub(r"[^\wа-яё]", "", t.lower().translate(LAT2CYR))


def is_role(t: str) -> bool:
    n = norm(t)
    if n in ("гип", "гап"):
        return True
    return len(n) >= 5 and max(fuzz.ratio(n, r) for r in ROLES if len(r) >= 5) >= 75


def stamp_masks(ws: list, mm: float, height: int) -> tuple[list, set, set]:
    """Графы фамилий и подписей, строки организаций; найденные фамилии и названия."""
    rects, names, orgs = [], set(), set()
    # подпись роли — в основной надписи внизу листа и в стопке с другими подписями ролей на той же вертикали
    cand = [w for w in ws if w[2] > 0.7 * height and is_role(w[0])]
    roles = [w for w in cand if sum(abs(o[1] - w[1]) < 5 * mm for o in cand) >= 2]
    stacks = []
    for w in sorted(roles, key=lambda w: w[1]):
        if stacks and abs(w[1] - stacks[-1][0][1]) < 5 * mm:
            stacks[-1].append(w)
        else:
            stacks.append([w])
    for st in stacks:  # строки ролей по 5 мм: блок от строки над верхней найденной до строки под нижней
        rx0 = min(w[1] for w in st)
        top, bottom = min((w[2] + w[4]) / 2 for w in st), max((w[2] + w[4]) / 2 for w in st)
        rects.append((int(rx0 + 15 * mm), int(top - 8 * mm), int(rx0 + 51 * mm), int(bottom + 8 * mm)))
    for t, x0, y0, x1, y1, ln in roles:
        yc = (y0 + y1) / 2
        rects.append((int(x0 + 15 * mm), int(yc - 3 * mm), int(x0 + 51 * mm), int(yc + 3 * mm)))
        for w in ws:  # фамилия — слово той же строки в графе «Фамилия»
            if w[5] == ln and x0 + 15 * mm <= w[1] <= x0 + 36 * mm and surname(w[0]):
                names.add(norm(w[0]))
    by_line = {}
    for w in ws:
        by_line.setdefault(w[5], []).append(w)
    for ln, line in by_line.items():  # шапка граф: «Изм. Кол.уч. Лист №док Подпись Дата»
        low = [norm(w[0]) for w in line]
        sig = next((w for w, n in zip(line, low) if n.startswith("подп")), None)
        date = next((w for w, n in zip(line, low) if n.startswith("дата")), None)
        sheet = next((w for w, n in zip(line, low) if n.startswith("лист")), None)
        if sig and date and date[1] > sig[1] and (sheet is None or sheet[1] < sig[1]):
            left = sheet[1] - 2 * mm if sheet else sig[1] - 21 * mm  # графы «Лист»+«№док» (фамилия) — 20 мм
            # под шапкой — строки ролей (Разраб., Пров., Т.контр., Н.контр., Утв.): 5 строк по 5 мм
            rects.append((int(left), int(sig[4] + 0.5 * mm), int(date[1] - mm), int(sig[4] + 26 * mm)))
    for i, (t, x0, y0, x1, y1, ln) in enumerate(ws):
        if not ORG_FORM.match(t):
            continue
        line = [w for w in ws if w[5] == ln]
        k = line.index(ws[i])
        span = [ws[i]] + line[k + 1:k + 4]  # правовая форма и название за ней (до закрывающей кавычки)
        if len(span) == 1 and ln + 1 in by_line:  # название перенесено на следующую строку
            span += by_line[ln + 1][:3]
        for j, w in enumerate(span[1:], 1):
            if re.search(r"[»\"”]$", w[0]):
                span = span[:j + 1]
                break
        else:
            span = span[:2]
        for w in span[1:]:
            if len(norm(w[0])) >= 4:
                orgs.add(norm(w[0]))
        if len(line) <= 4:  # короткая строка — графа штампа: вся графа с продолжением строкой ниже
            span = list(line)
            ly1, h = max(w[4] for w in line), max(w[4] for w in line) - min(w[2] for w in line)
            lx0, lx1 = min(w[1] for w in line), max(w[3] for w in line)
            span += [w for w in ws if w[5] != ln and 0 < w[2] - ly1 < 1.5 * h and w[1] < lx1 + 10 * mm and w[3] > lx0 - 10 * mm]
        for part in {w[5] for w in span}:  # по прямоугольнику на строку: перенос не закрывает строки целиком
            ps = [w for w in span if w[5] == part]
            rects.append((int(min(w[1] for w in ps) - mm), int(min(w[2] for w in ps) - mm),
                          int(max(w[3] for w in ps) + mm), int(max(w[4] for w in ps) + mm)))
    return rects, names, orgs


def to_page(rect, deg: int, size: tuple, scale: float) -> pymupdf.Rect:
    """Прямоугольник в пикселях развёрнутого растра → координаты страницы PDF (пункты)."""
    w, h = size  # размер растра до разворота
    x0, y0, x1, y1 = rect
    pts = [(x0, y0), (x1, y1)]
    if deg == 90:  # PIL rotate(90) — против часовой: (x, y) → (y, w - x)
        pts = [(w - y, x) for x, y in pts]
    elif deg == 270:
        pts = [(y, h - x) for x, y in pts]
    elif deg == 180:
        pts = [(w - x, h - y) for x, y in pts]
    xs, ys = [x for x, _ in pts], [y for _, y in pts]
    return pymupdf.Rect(min(xs) * scale, min(ys) * scale, max(xs) * scale, max(ys) * scale)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("src")
    p.add_argument("dst")
    p.add_argument("--extra", help="ручные правки: JSON {страница: [[x0,y0,x1,y1], ...]} в долях развёрнутого листа")
    p.add_argument("--preview", help="папка для уменьшенных страниц с обводкой масок")
    p.add_argument("--color", default="0,0,0", help="цвет заливки R,G,B")
    a = p.parse_args()
    extra = json.loads(Path(a.extra).read_text(encoding="utf-8")) if a.extra else {}
    fill = tuple(int(c) / 255 for c in a.color.split(","))
    doc = pymupdf.open(a.src)
    pages = []
    for i, page in enumerate(doc, start=1):
        raw = page_image(doc, page)
        deg = orientation(raw.convert("L"))
        img = raw.rotate(deg, expand=True) if deg else raw
        mm = raw.width / page.rect.width * 72 / 25.4
        ws = words(img.convert("L"))
        rects, names, orgs = stamp_masks(ws, mm, img.height)
        rects += blue_ink(np.array(img), mm)
        print(f"стр. {i}: поворот {deg}, масок {len(rects)}, фамилии {sorted(names)}, организации {sorted(orgs)}", flush=True)
        pages.append((raw.size, img, deg, mm, ws, rects, names | orgs))
    known = set().union(*(pg[6] for pg in pages))
    for i, (size, img, deg, mm, ws, rects, _) in enumerate(pages, start=1):
        page = doc[i - 1]
        for t, x0, y0, x1, y1, _ in ws:  # фамилии и названия везде в комплекте (с поправкой на искажения OCR)
            n = norm(t)
            if len(n) >= 5 and any(fuzz.ratio(n, k) >= 80 for k in known):
                rects.append((int(x0 - mm), int(y0 - mm), int(x1 + mm), int(y1 + mm)))
        for fx0, fy0, fx1, fy1 in extra.get(str(i), []):
            rects.append((int(fx0 * img.width), int(fy0 * img.height), int(fx1 * img.width), int(fy1 * img.height)))
        if a.preview and rects:
            Path(a.preview).mkdir(parents=True, exist_ok=True)
            pv = np.array(img).copy()
            for x0, y0, x1, y1 in rects:
                cv2.rectangle(pv, (x0, y0), (x1, y1), (255, 0, 0), 6)
            Image.fromarray(pv).resize((img.width // 3, img.height // 3)).save(f"{a.preview}/p{i}.jpg", quality=80)
        scale = page.rect.width / size[0]
        for r in rects:  # вымарывание: под прямоугольником удаляются текст, векторная графика и пиксели картинок
            page.add_redact_annot(to_page(r, deg, size, scale) * page.derotation_matrix, fill=fill)
        if rects:
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
        print(f"стр. {i}: закрашено областей {len(rects)}", flush=True)
    doc.save(a.dst, garbage=4, deflate=True)
    print(f"-> {a.dst}")


if __name__ == "__main__":
    main()
