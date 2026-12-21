"""Raster and geometry. All coordinates are in deskewed render pixels."""
from pathlib import Path
import cv2
import numpy as np
import pypdfium2 as pdf


def pages(path, dpi=200):
    with pdf.PdfDocument(path) as doc:
        for i, page in enumerate(doc):
            scale = min(dpi / 72, 5000 / max(page.get_size()))
            bitmap = page.render(scale=scale, grayscale=True)
            image = bitmap.to_numpy().reshape(bitmap.height, bitmap.width).copy()
            bitmap.close()
            page.close()
            yield i + 1, image


def deskew(gray):
    h, w = gray.shape
    scale = min(1., 1400 / max(h, w))
    thumb = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    edges = cv2.Canny(thumb, 60, 170)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 900, 85,
                            minLineLength=min(thumb.shape) // 4, maxLineGap=10)
    if lines is None:
        return gray, 0.
    lines = lines.reshape(-1, 4)
    dx, dy = (lines[:, 2:] - lines[:, :2]).T
    angles = (np.degrees(np.arctan2(dy, dx)) + 45) % 90 - 45
    near = angles[abs(angles) < 5]
    angle = float(np.median(near)) if len(near) else 0.
    if abs(angle) < .04:
        return gray, 0.
    mat = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.)
    return cv2.warpAffine(gray, mat, (w, h), borderValue=255), round(angle, 3)


def runs(mask, gap=1):
    indexes = np.flatnonzero(mask)
    if not len(indexes):
        return []
    return [(int(a[0]), int(a[-1] + 1)) for a in np.split(indexes, np.where(np.diff(indexes) > gap)[0] + 1)]


def lines(gray):
    ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    def along(im):
        joined = cv2.morphologyEx(im, cv2.MORPH_CLOSE, np.ones((1, 7), np.uint8))
        opened = cv2.morphologyEx(joined, cv2.MORPH_OPEN, np.ones((1, 75), np.uint8))
        return opened
    return along(ink.T).T, along(ink)


def axes(mask, fraction):
    h, w = mask.shape
    counts = (mask > 0).sum(axis=0)
    # Each scanline votes at most once, even when a short border is thick.
    merged = cv2.dilate(mask, np.ones((1, 13), np.uint8)).sum(axis=0) / 255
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
