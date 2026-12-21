from __future__ import annotations

import itertools
from dataclasses import dataclass

import cv2
import numpy as np

from .preprocess import binary_inv
from .types import Layout, VLine


def _clusters(values: np.ndarray, threshold: float, gap: int = 5) -> list[tuple[float, float, float]]:
    ids = np.where(values >= threshold)[0]
    if len(ids) == 0:
        return []
    result = []
    start = prev = int(ids[0])
    for raw in ids[1:]:
        current = int(raw)
        if current - prev > gap:
            weights = values[start : prev + 1].astype(float)
            xs = np.arange(start, prev + 1, dtype=float)
            result.append((float(np.average(xs, weights=weights)), float(weights.max()), float(weights.sum())))
            start = current
        prev = current
    weights = values[start : prev + 1].astype(float)
    xs = np.arange(start, prev + 1, dtype=float)
    result.append((float(np.average(xs, weights=weights)), float(weights.max()), float(weights.sum())))
    return result


def detect_vertical_lines(image: np.ndarray) -> list[VLine]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    h, w = gray.shape
    # The main table always starts above the signature stamp. Restricting the
    # projection suppresses narrow stamp columns while preserving table columns.
    hh = int(h * 0.82)
    inv = binary_inv(gray[:hh])
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(55, hh // 38)))
    vertical = cv2.morphologyEx(inv, cv2.MORPH_OPEN, kernel)
    projection = np.sum(vertical > 0, axis=0).astype(float)
    clusters = _clusters(projection, hh * 0.08, gap=6)
    return [VLine(x=x, strength=maximum) for x, maximum, _ in clusters]


def select_layout(lines: list[VLine], expected_lines: int) -> Layout | None:
    if len(lines) < expected_lines:
        return None

    # GOST forms have stable proportions even though their absolute position,
    # rotation and scan scale vary.  The wide column is the name column; the
    # narrow columns around it are units, quantities, mass and remarks.
    templates = {
        6: np.array([0.08, 0.57, 0.075, 0.12, 0.155], dtype=float),
        10: np.array([0.05, 0.34, 0.142, 0.088, 0.114, 0.051, 0.051, 0.063, 0.101], dtype=float),
    }
    template = templates.get(expected_lines)

    def combo_score(combo: list[VLine], enforce_shape: bool) -> float | None:
        xs = [line.x for line in combo]
        gaps = np.diff(xs)
        if len(gaps) < 2:
            return None
        widest = int(np.argmax(gaps))
        total = xs[-1] - xs[0]
        if total <= 0:
            return None
        if enforce_shape:
            if widest != 1 or gaps[1] / total < 0.25 or gaps[1] / total > 0.78:
                return None
            if gaps[0] > gaps[1] * 0.55 or gaps[2] > gaps[1] * 0.55:
                return None
        strength = sum(line.strength for line in combo)
        shape_penalty = 0.0
        if template is not None and len(gaps) == len(template):
            shape_penalty = float(np.sum(np.abs(gaps / total - template))) * 6000.0
        return float(total + 0.35 * strength - shape_penalty)

    best: tuple[float, list[VLine]] | None = None
    combos = list(itertools.combinations(lines, expected_lines))
    for combo in combos:
        score = combo_score(list(combo), enforce_shape=True)
        if score is not None and (best is None or score > best[0]):
            best = (score, list(combo))
    if best is None:
        # Fallback for imperfect scans: still use the proportional template,
        # but do not insist on the exact wide-column position.
        for combo in combos:
            score = combo_score(list(combo), enforce_shape=False)
            if score is not None and (best is None or score > best[0]):
                best = (score, list(combo))
    if best is None:
        return None
    combo = best[1]
    return Layout(lines=[float(line.x) for line in combo], strengths=[float(line.strength) for line in combo])


def detect_horizontal_lines(image: np.ndarray, x1: float, x2: float) -> list[float]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    left = max(0, int(x1) - 3)
    right = min(gray.shape[1], int(x2) + 4)
    cropped = gray[:, left:right]
    inv = binary_inv(cropped)
    width = cropped.shape[1]
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(45, width // 30), 1))
    horizontal = cv2.morphologyEx(inv, cv2.MORPH_OPEN, kernel)
    projection = np.sum(horizontal > 0, axis=1).astype(float)
    clusters = _clusters(projection, width * 0.10, gap=5)
    if len(clusters) >= 6:
        # Merged cells often produce a short partial ruling immediately before
        # the real full-width row boundary.  Such pairs are much closer than
        # the dominant row pitch; keep the stronger member of each close pair.
        positions = [x for x, _, _ in clusters]
        gaps = [b - a for a, b in zip(positions, positions[1:])]
        plausible = [gap for gap in gaps if 55 <= gap <= 135]
        if plausible:
            pitch = float(np.median(plausible))
            deduplicated: list[tuple[float, float, float]] = []
            for cluster in clusters:
                if deduplicated and cluster[0] - deduplicated[-1][0] < pitch * 0.45:
                    if cluster[1] > deduplicated[-1][1]:
                        deduplicated[-1] = cluster
                else:
                    deduplicated.append(cluster)
            clusters = deduplicated
    return [x for x, _, _ in clusters]


def estimate_table_bottom(horizontal_lines: list[float], image_height: int) -> float:
    if not horizontal_lines:
        return float(image_height)
    ys = sorted(float(y) for y in horizontal_lines)
    gaps = [b - a for a, b in zip(ys, ys[1:])]
    plausible = [g for g in gaps if 55 <= g <= 135]
    if not plausible:
        return float(image_height)
    # Ruled bodies have a dominant pitch. The title block uses shorter and less
    # regular intervals, so the first long deviation terminates the body grid.
    pitch = float(np.median(plausible))
    best_chain: list[float] = []
    for start in range(len(ys)):
        chain = [ys[start]]
        for index in range(start, len(ys) - 1):
            gap = ys[index + 1] - ys[index]
            multiple = gap / pitch if pitch else 99.0
            if 0.88 <= multiple <= 1.12:
                chain.append(ys[index + 1])
            else:
                break
        if len(chain) > len(best_chain) or (len(chain) == len(best_chain) and chain[-1] > (best_chain[-1] if best_chain else 0)):
            best_chain = chain
    if len(best_chain) >= 4:
        return float(best_chain[-1] + max(8, pitch * 0.12))
    return float(max(ys) + 10)
