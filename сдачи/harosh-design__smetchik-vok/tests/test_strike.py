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


def test_vertical_streak_is_not_text():
    # тонкий прерывистый штрих через всю ячейку (след сканера) — не буква «i»
    from smetchik.tables import only_vertical_streak

    ink = np.zeros((84, 390), np.uint8)
    for y0, y1 in ((4, 40), (46, 52), (58, 80)):
        ink[y0:y1, 106:110] = 255
    ink[27:29, 334:338] = 255  # пятнышко
    assert only_vertical_streak(ink, line_h=30)
    # штрих высотой со строку — это может быть «1» или «l»
    one = np.zeros((84, 390), np.uint8)
    one[25:55, 106:110] = 255
    assert not only_vertical_streak(one, line_h=30)
    # рядом с штрихом есть текст — читаем как обычно
    ink[30:50, 200:260] = 255
    assert not only_vertical_streak(ink, line_h=30)


def test_merged_repeated_digits_are_reread_stretched(monkeypatch):
    # «11» тонким шрифтом: CTC слил две единицы в одну; растянутая строка читается как «11»
    import smetchik.tables as tables

    ink = np.zeros((40, 30), np.uint8)
    ink[2:38, 8:11] = 255
    ink[2:38, 18:21] = 255
    seen = []

    class Lat:
        text, score = "11", 0.9

    monkeypatch.setattr(tables, "read_lattice", lambda img: seen.append(img.shape) or Lat())
    crop = 255 - ink
    assert tables.unmerge_repeats(crop, ink, "1", 0.8) == ("11", 0.9)
    assert seen == [(40, 60)]  # растянута по ширине вдвое
    # штрихов столько же, сколько цифр, — повторно не читаем
    assert tables.unmerge_repeats(crop, ink, "11", 0.8) == ("11", 0.8) and len(seen) == 1
    # повторное чтение не сходится со штрихами — остаётся прежнее
    Lat.text = "111"
    assert tables.unmerge_repeats(crop, ink, "1", 0.8) == ("1", 0.8)
    # запятая и дробь: «8/2» — три высоких штриха, «/» считается
    ink2 = np.zeros((40, 60), np.uint8)
    for x in (5, 25, 45):
        ink2[2:38, x:x + 3] = 255
    assert tables.unmerge_repeats(255 - ink2, ink2, "8/2", 0.8) == ("8/2", 0.8)
