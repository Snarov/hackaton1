"""Подготовка листов: рендер, поворот (0/90/180/270), устранение наклона, OCR строк текста."""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
import pypdfium2 as pdfium

from .ocr import rapid_engine

DPI = 300
ORIENT_SAMPLES = 30  # сколько самых крупных строк текста проверяем при выборе поворота
MAX_SKEW_DEG = 5.0
SKEW_SCALE = 0.4  # наклон меряем на уменьшенном листе: точности хватает, а Хаф в разы быстрее


@dataclass
class Line:
    """Строка текста, найденная детектором; координаты — в выпрямленном листе."""
    box: np.ndarray  # 4x2: левый верх, правый верх, правый низ, левый низ
    text: str
    score: float

    @property
    def x0(self): return float(self.box[:, 0].min())
    @property
    def x1(self): return float(self.box[:, 0].max())
    @property
    def y0(self): return float(self.box[:, 1].min())
    @property
    def y1(self): return float(self.box[:, 1].max())
    @property
    def cx(self): return (self.x0 + self.x1) / 2
    @property
    def cy(self): return (self.y0 + self.y1) / 2


@dataclass
class Page:
    number: int  # с 1
    image: np.ndarray  # выпрямленный лист, оттенки серого
    rotation: int  # сколько раз повёрнут на 90° против часовой
    skew: float  # исправленный наклон, градусы
    lines: list[Line] = field(default_factory=list)
    kind: str = "other"  # vor | spec | other
    kind_scores: dict = field(default_factory=dict)


def render(pdf_path: str, dpi: int = DPI) -> list[np.ndarray]:
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        return [np.asarray(p.render(scale=dpi / 72, grayscale=True).to_pil().convert("L")) for p in pdf]
    finally:
        pdf.close()


def _rgb(img: np.ndarray) -> np.ndarray:
    return np.stack([img] * 3, axis=-1) if img.ndim == 2 else img


def detect(img: np.ndarray) -> np.ndarray:
    r = rapid_engine()(_rgb(img), use_cls=False, use_rec=False)
    return np.zeros((0, 4, 2)) if r.boxes is None else np.asarray(r.boxes, dtype=np.float32)


def recognize(crop: np.ndarray) -> tuple[str, float]:
    r = rapid_engine()(_rgb(crop), use_det=False, use_cls=False, use_rec=True)
    if not r.txts:
        return "", 0.0
    return r.txts[0], float(r.scores[0])


def _box_sides(boxes: np.ndarray):
    w = np.linalg.norm(boxes[:, 1] - boxes[:, 0], axis=1)
    h = np.linalg.norm(boxes[:, 3] - boxes[:, 0], axis=1)
    return w, h


def _crop(img: np.ndarray, box: np.ndarray, pad: int = 4) -> np.ndarray:
    x0, y0 = np.floor(box.min(0)).astype(int) - pad
    x1, y1 = np.ceil(box.max(0)).astype(int) + pad
    H, W = img.shape[:2]
    return img[max(y0, 0):min(y1, H), max(x0, 0):min(x1, W)]


def orientation(img: np.ndarray) -> int:
    """Число поворотов np.rot90 (против часовой), после которых текст читается слева направо.

    Детектор даёт рамки строк: если их больше «стоячих», лист повёрнут на 90/270, иначе 0/180.
    Из двух вариантов выбираем тот, где распознаватель увереннее на самых крупных строках.
    """
    boxes = detect(img)
    if len(boxes) == 0:
        return 0
    w, h = _box_sides(boxes)
    candidates = (1, 3) if (h > 1.5 * w).sum() > (w > 1.5 * h).sum() else (0, 2)
    order = np.argsort(-(w * h))[:ORIENT_SAMPLES]
    crops = [_crop(img, boxes[i]) for i in order]
    best, best_score = candidates[0], -1.0
    for k in candidates:
        scores = [recognize(np.rot90(c, k))[1] for c in crops if c.size]
        s = float(np.mean(scores)) if scores else 0.0
        if s > best_score:
            best, best_score = k, s
    return best


def skew_from_rules(img: np.ndarray) -> float | None:
    """Наклон по длинным линиям (графы таблиц, рамка листа): взвешенная медиана углов отрезков."""
    small = cv2.resize(img, None, fx=SKEW_SCALE, fy=SKEW_SCALE, interpolation=cv2.INTER_AREA)
    bw = cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 15, 10)
    W = small.shape[1]
    segs = cv2.HoughLinesP(bw, 1, np.pi / 3600, threshold=100, minLineLength=W // 4, maxLineGap=5)
    if segs is None:
        return None
    s = segs.reshape(-1, 4).astype(np.float64)
    dx, dy = s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]
    ang = np.degrees(np.arctan2(dy, dx))
    ang = (ang + 90) % 180 - 90  # к диапазону [-90, 90)
    length = np.hypot(dx, dy)
    ok = np.abs(ang) < MAX_SKEW_DEG
    if ok.sum() < 3:
        return None
    a, w = ang[ok], length[ok]
    idx = np.argsort(a)
    cum = np.cumsum(w[idx])
    return float(a[idx][np.searchsorted(cum, cum[-1] / 2)])


def skew_angle(img: np.ndarray, boxes: np.ndarray | None = None) -> float:
    """Наклон листа в градусах: по линиям таблиц, а без них — по рамкам строк текста."""
    by_rules = skew_from_rules(img)
    if by_rules is not None:
        return by_rules
    boxes = detect(img) if boxes is None else boxes
    if len(boxes) == 0:
        return 0.0
    v = boxes[:, 1] - boxes[:, 0]
    w = np.linalg.norm(v, axis=1)
    ok = w > 3 * np.linalg.norm(boxes[:, 3] - boxes[:, 0], axis=1)
    if ok.sum() < 3:
        return 0.0
    ang = np.degrees(np.arctan2(v[ok, 1], v[ok, 0]))
    ang, w = ang[np.abs(ang) < MAX_SKEW_DEG], w[ok][np.abs(ang) < MAX_SKEW_DEG]
    if len(ang) == 0:
        return 0.0
    idx = np.argsort(ang)
    cum = np.cumsum(w[idx])
    return float(ang[idx][np.searchsorted(cum, cum[-1] / 2)])


def rotate(img: np.ndarray, deg: float) -> np.ndarray:
    H, W = img.shape[:2]
    m = cv2.getRotationMatrix2D((W / 2, H / 2), deg, 1.0)
    return cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR, borderValue=255)


def ocr_lines(img: np.ndarray) -> list[Line]:
    r = rapid_engine()(_rgb(img), use_det=True, use_cls=True, use_rec=True)
    if r.boxes is None:
        return []
    return [Line(np.asarray(b, dtype=np.float32), t, float(s)) for b, t, s in zip(r.boxes, r.txts, r.scores)]


def prepare(number: int, raw: np.ndarray) -> Page:
    k = orientation(raw)
    img = np.ascontiguousarray(np.rot90(raw, k))
    angle = skew_angle(img)
    if abs(angle) > 0.05:
        img = rotate(img, angle)
    return Page(number=number, image=img, rotation=k, skew=angle, lines=ocr_lines(img))
