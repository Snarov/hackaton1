"""Raster and geometry. All coordinates are in deskewed render pixels."""
from pathlib import Path
import cv2
import numpy as np
import pypdfium2 as pdf


def pages(path, dpi=200, *, with_text=False):
    with pdf.PdfDocument(path) as doc:
        for i, page in enumerate(doc):
            scale = min(dpi / 72, 5000 / max(page.get_size()))
            bitmap = page.render(scale=scale, grayscale=True)
            textpage = None
            try:
                image = bitmap.to_numpy().reshape(bitmap.height, bitmap.width)
                if with_text:
                    textpage = page.get_textpage()
                    lookup = visible_text(page, bitmap, textpage)
                    yield i+1, image, lookup
                else:
                    yield i+1, image.copy()
            finally:
                if textpage is not None:
                    textpage.close()
                bitmap.close()
                page.close()


def visible_text(page, bitmap, textpage):
    """Use only digital pages. Raster overlays and invisible OCR layers are unsafe."""
    if textpage.count_chars() < 10:
        return None
    for obj in page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE, pdf.raw.FPDF_PAGEOBJ_TEXT]):
        if obj.type == pdf.raw.FPDF_PAGEOBJ_IMAGE:
            return None
        if pdf.raw.FPDFTextObj_GetTextRenderMode(obj) not in (0,1,2):
            return None
    conv = bitmap.get_posconv(page)
    def lookup(box, turns):
        x1,y1,x2,y2 = box
        w,h = bitmap.width,bitmap.height
        if turns % 2:
            w,h = h,w
        for _ in range(turns):
            x1,y1,x2,y2 = h-y2,x1,h-y1,x2
            w,h = h,w
        a,b = conv.to_page(x1+2,y1+2)
        c,d = conv.to_page(x2-2,y2-2)
        text = textpage.get_text_bounded(min(a,c), min(b,d), max(a,c), max(b,d))
        if not text or any(0xe000 <= ord(ch) <= 0xf8ff or ch == "\ufffd" for ch in text):
            return ""
        return " ".join(text.split())
    return lookup


def deskew(gray):
    h, w = gray.shape
    scale = min(1., 1200 / max(h, w))
    thumb = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    # Segment detection avoids a dense Hough accumulator. Long rules vote first.
    lines = cv2.createLineSegmentDetector(cv2.LSD_REFINE_NONE).detect(thumb)[0]
    if lines is None:
        return gray, 0.
    lines = lines.reshape(-1, 4)
    dx, dy = (lines[:, 2:] - lines[:, :2]).T
    angles = (np.degrees(np.arctan2(dy, dx)) + 45) % 90 - 45
    length = np.hypot(dx, dy)
    for ratio in (.22, .10, .05):
        near = angles[(abs(angles) < 12) & (length >= min(thumb.shape) * ratio)]
        if len(near) >= 4:
            break
    angle = float(np.median(near)) if len(near) else 0.
    if abs(angle) < .18:
        return gray, 0.
    mat = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.)
    return cv2.warpAffine(gray, mat, (w, h), borderValue=255), round(angle, 3)


def runs(mask, gap=1):
    indexes = np.flatnonzero(mask)
    if not len(indexes):
        return []
    return [(int(a[0]), int(a[-1] + 1)) for a in np.split(indexes, np.where(np.diff(indexes) > gap)[0] + 1)]


def lines(gray, *, faint=False):
    if faint:
        ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                    cv2.THRESH_BINARY_INV, 31, 12)
        ink = cv2.dilate(ink, np.ones((3, 3), np.uint8))
    else:
        ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    extent = max(35, min(75, round(min(gray.shape) * .05)))
    def along(vertical):
        def kernel(width):
            return np.ones((width, 1) if vertical else (1, width), np.uint8)
        joined = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, kernel(5 if faint else 7))
        return cv2.morphologyEx(joined, cv2.MORPH_OPEN, kernel(extent))
    return along(True), along(False)


def axes(mask, fraction):
    h, w = mask.shape
    counts = cv2.reduce(mask, 0, cv2.REDUCE_SUM, dtype=cv2.CV_32S).ravel() / 255
    # Each scanline votes at most once, even when a short border is thick.
    thick = cv2.dilate(mask, np.ones((1, 13), np.uint8))
    merged = cv2.reduce(thick, 0, cv2.REDUCE_SUM, dtype=cv2.CV_32S).ravel() / 255
    result = []
    for a, b in runs(merged >= h * fraction, 3):
        x = int(np.average(np.arange(a, b), weights=counts[a:b])) if counts[a:b].any() else (a+b)//2
        ys = np.flatnonzero(mask[:, a:b].any(axis=1))
        if len(ys) >= h * fraction:
            result.append((x, int(ys[0]), int(ys[-1]), len(ys)))
    return result


if __name__ == "__main__":
    import sys
    for page, image in pages(Path(sys.argv[1])):
        im, angle = deskew(image)
        v, h = lines(im)
        print(page, im.shape, angle)
        for m in (v, h.T):
            items = axes(m, .35)
            print(len(items), [(x, n) for x, y1, y2, n in items][:40])
