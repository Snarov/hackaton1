from __future__ import annotations

import cv2
import numpy as np


def binary_inv(gray: np.ndarray) -> np.ndarray:
    return cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]


def neutralize_filled_regions(image: np.ndarray) -> np.ndarray:
    """Whiten large solid dark rectangles while retaining ordinary text and lines."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image.copy()
    inv = binary_inv(gray)
    mask = (inv > 0).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    out = image.copy()
    min_area = max(700, int(gray.shape[0] * gray.shape[1] * 0.000015))
    for i in range(1, count):
        x, y, w, h, area = [int(v) for v in stats[i]]
        if w < 25 or h < 18 or area < min_area:
            continue
        fill = area / float(w * h)
        if fill > 0.68:
            out[labels == i] = 255
    return out


def line_orientation_ratio(image: np.ndarray) -> float:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    inv = binary_inv(gray)
    h, w = gray.shape
    horizontal = cv2.morphologyEx(inv, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(80, w // 20), 1)))
    vertical = cv2.morphologyEx(inv, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(80, h // 20))))
    return float(np.sum(horizontal > 0)) / max(1.0, float(np.sum(vertical > 0)))


def _weighted_median(values: list[float], weights: list[float]) -> float:
    order = np.argsort(values)
    v = np.asarray(values, dtype=float)[order]
    w = np.asarray(weights, dtype=float)[order]
    c = np.cumsum(w)
    return float(v[np.searchsorted(c, c[-1] / 2.0)])


def estimate_skew(image: np.ndarray) -> float:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    inv = binary_inv(gray)
    h, w = gray.shape
    horizontal = cv2.morphologyEx(inv, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(60, w // 28), 1)))
    lines = cv2.HoughLinesP(
        horizontal,
        1,
        np.pi / 1800,
        threshold=max(50, w // 20),
        minLineLength=max(120, w // 6),
        maxLineGap=max(12, w // 150),
    )
    if lines is None:
        return 0.0
    angles: list[float] = []
    weights: list[float] = []
    for x1, y1, x2, y2 in lines[:, 0]:
        dx = float(x2 - x1)
        dy = float(y2 - y1)
        if dx == 0:
            continue
        angle = float(np.degrees(np.arctan2(dy, dx)))
        if abs(angle) <= 4.0:
            angles.append(angle)
            weights.append(float(np.hypot(dx, dy)))
    if not angles:
        return 0.0
    angle = _weighted_median(angles, weights)
    return angle if abs(angle) >= 0.04 else 0.0


def rotate_same_size(image: np.ndarray, angle_degrees: float) -> np.ndarray:
    if abs(angle_degrees) < 1e-9:
        return image
    h, w = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle_degrees, 1.0)
    border = 255 if image.ndim == 2 else (255, 255, 255)
    return cv2.warpAffine(image, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=border)


def deskew(image: np.ndarray) -> tuple[np.ndarray, float]:
    angle = estimate_skew(image)
    if not angle:
        return image, 0.0
    return rotate_same_size(image, -angle), angle


def rotate_quarter(image: np.ndarray, code: int) -> np.ndarray:
    if code == 0:
        return image
    if code == 1:
        return cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
    if code == 2:
        return cv2.rotate(image, cv2.ROTATE_180)
    if code == 3:
        return cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
    raise ValueError(code)
