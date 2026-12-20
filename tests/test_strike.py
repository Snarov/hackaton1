"""Зачёркнутое значение в ячейке количества — на синтетическом изображении."""
import cv2
import numpy as np

from smetchik.tables import binarize, is_struck, text_bands


def cell_image(text: str, strike: bool) -> np.ndarray:
    img = np.full((80, 260), 255, np.uint8)
    cv2.putText(img, text, (60, 55), cv2.FONT_HERSHEY_SIMPLEX, 1.2, 0, 3)
    if strike:
        cv2.line(img, (50, 40), (175, 36), 0, 3)
    return img


def band_of(img):
    bw = binarize(img)
    (band, _), = text_bands(bw)
    return bw, band


def test_struck_detected():
    bw, band = band_of(cell_image("29,5", strike=True))
    assert is_struck(bw, band)


def test_plain_value_and_dash_not_struck():
    for text in ("29,5", "-/2,4", "0,029", "8/2", "7", "4", "47"):
        bw, band = band_of(cell_image(text, strike=False))
        assert not is_struck(bw, band), text
