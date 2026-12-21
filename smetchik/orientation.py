from __future__ import annotations

import re

import cv2
import numpy as np

from .preprocess import line_orientation_ratio, rotate_quarter
from .types import Token


def _scaled(image: np.ndarray, max_side: int = 1000) -> np.ndarray:
    scale = max_side / max(image.shape[:2])
    if scale >= 1:
        return image
    return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def _score_tokens(tokens: list[Token]) -> float:
    if not tokens:
        return 0.0
    horizontal = 0
    high_cyrillic = 0
    for token in tokens:
        if token.width > token.height * 1.5:
            horizontal += 1
        if token.score >= 0.7 and len(re.findall(r"[А-Яа-я]", token.text)) >= 2:
            high_cyrillic += 1
    return 30.0 * horizontal / len(tokens) + 2.0 * high_cyrillic


def choose_orientation(image: np.ndarray, engine) -> tuple[np.ndarray, int, dict[int, float]]:
    """Select a quarter-turn using line geometry plus OCR text-line geometry.

    Upright pages are not probed at all. For landscape content scanned into a
    portrait frame (vertical line pixels dominate), OCR probes distinguish a
    correct quarter-turn from a horizontal but upside-down one.
    """
    ratio = line_orientation_ratio(image)
    if ratio >= 0.68:
        return image, 0, {0: -1.0}

    small = _scaled(image)
    scores: dict[int, float] = {}
    for code in (0, 1, 3):
        probe = rotate_quarter(small, code)
        scores[code] = _score_tokens(engine.orientation_probe(probe))
    best = max(scores, key=lambda key: (scores[key], -key))
    return rotate_quarter(image, best), best, scores
