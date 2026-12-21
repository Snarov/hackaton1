"""Чтение по словарю на синтетических вероятностях распознавателя (без OCR) и сверка
жадного прочтения с RapidOCR на настоящей картинке."""
import numpy as np
import pytest

from smetchik.decode import LETTERS, Lattice, ctc_prob, read_line
from smetchik.lexicon import fix_six

CHARS = ["blank"] + list(LETTERS) + list(LETTERS.upper()) + list(" .,-()/0123456789")
IDX = {c: i for i, c in enumerate(CHARS)}


def lattice(text: str, alts: dict | None = None, gaps: dict | None = None) -> Lattice:
    """Строка text, по кадру на символ и пустой кадр после каждого. alts: {позиция: {буква: p}} —
    другие варианты модели для символа; gaps: {позиция: {буква: p}} — буква в пустом кадре после
    символа (модель её «видела», но жадный разбор её выбросил)."""
    alts, gaps = alts or {}, gaps or {}
    rows = []
    for i, ch in enumerate(text):
        for dist in ({ch: 1 - sum(alts.get(i, {}).values()), **alts.get(i, {})},
                     {"blank": 1 - sum(gaps.get(i, {}).values()), **gaps.get(i, {})}):
            row = np.full(len(CHARS), 1e-7)
            for c, p in dist.items():
                row[IDX[c]] = p
            rows.append(row / row.sum())
    return Lattice(np.array(rows, dtype=np.float32), CHARS)


def test_greedy_reading_is_kept_as_is():
    lat = lattice("Кабель силовой")
    assert lat.text == "Кабель силовой"
    assert read_line(lat) == "Кабель силовой"


def test_unknown_word_takes_models_second_choice():
    # «в» прочитана как «б», но модель давала «в» заметную вероятность
    lat = lattice("Задвижка клинобая", alts={14: {"в": 0.1}})
    assert read_line(lat) == "Задвижка клиновая"


def test_no_fix_without_support_from_model():
    # варианта «в» у модели нет — слово остаётся как прочитано, словарь сам букв не придумывает
    assert read_line(lattice("Задвижка клинобая")) == "Задвижка клинобая"


def test_too_unlikely_variant_is_rejected():
    lat = lattice("Задвижка клинобая", alts={14: {"в": 1e-3}})
    assert read_line(lat) == "Задвижка клинобая"


def test_ambiguous_variants_are_not_guessed():
    # «балка» и «палка» модель почти не различает — оставляем как прочитано
    assert read_line(lattice("стальная далка", alts={9: {"б": 0.2, "п": 0.19}})) == "стальная далка"
    assert read_line(lattice("стальная далка", alts={9: {"б": 0.2, "п": 0.02}})) == "стальная балка"


def test_dropped_letter_is_restored():
    # «р» модель видела в пустом кадре после «т»
    lat = lattice("констукция", gaps={4: {"р": 0.2}})
    assert read_line(lat) == "конструкция"


def test_document_typo_is_not_corrected():
    # лишняя буква, которую модель видела уверенно, — опечатка документа: печатаем как есть
    lat = lattice("класссы", alts={4: {"blank": 0.2}})
    assert read_line(lat) == "класссы"


def test_case_and_several_swaps():
    lat = lattice("КЛИНОБАЯ задвижка", alts={5: {"В": 0.1}})
    assert read_line(lat) == "КЛИНОБАЯ задвижка"  # слово прописью — сокращение или заголовок
    lat = lattice("Силобой", alts={4: {"в": 0.2}})
    assert read_line(lat) == "Силовой"


def test_compound_word_parts():
    # первая часть составного прилагательного отдельно в словаре только как «асбестоцементный»
    assert read_line(lattice("асбестоцементно-напорная")) == "асбестоцементно-напорная"
    lat = lattice("асбестоцеменшно-напорная", alts={12: {"т": 0.2}})
    assert read_line(lat) == "асбестоцементно-напорная"


@pytest.mark.parametrize("text", ["каб. канализация", "ПнГВ-6", "кабель 2кб", "лист б/н"])
def test_abbreviations_and_codes_are_left(text):
    alts = {i: {"в": 0.3} for i, ch in enumerate(text) if ch in "бн"}
    assert read_line(lattice(text, alts=alts)) == text


def test_real_word_fixed_by_agreement():
    # «зверь» — слово из словаря, но с «стальная» не согласовано, а вариант модели «дверь» — да
    lat = lattice("стальная зверь", alts={9: {"д": 0.1}})
    assert read_line(lat) == "стальная дверь"
    # согласовано («дикий зверь») — не трогаем, сколько бы ни давала модель другой букве
    lat = lattice("дикий зверь", alts={6: {"д": 0.4}})
    assert read_line(lat) == "дикий зверь"


def test_marks_fix_only_lowercase_words():
    lat = lattice("Клинобая клинобая", alts={5: {"в": 0.1}, 14: {"в": 0.1}})
    assert read_line(lat, lowercase_only=True) == "Клинобая клиновая"


def test_dropped_letter_in_mark_word():
    text = "Т.ПР. 901 - 09 - 1184,альом 1"
    lat = lattice(text, gaps={text.index("ь"): {"б": 0.2}})
    assert read_line(lat, lowercase_only=True) == "Т.ПР. 901 - 09 - 1184,альбом 1"


def test_six_before_unit_comes_before_dictionary():
    lat = lattice("сечением бмм2", alts={9: {"м": 0.3}})
    assert read_line(lat) == "сечением 6мм2"


@pytest.mark.parametrize("text, want", [
    ("сечением бмм2", "сечением 6мм2"), ("б,0 мм", "6,0 мм"), ("бокс 6 мм", "бокс 6 мм"), ("б", "б"),
])
def test_fix_six(text, want):
    assert fix_six(text) == want


def test_ctc_probability():
    lat = lattice("аб")
    blank, letters = lat.span(0, 2)
    assert ctc_prob(blank, letters, "аб") == pytest.approx(1.0, abs=1e-4)
    assert ctc_prob(blank, letters, "ав") < 1e-5


def test_greedy_reading_matches_rapidocr():
    import cv2

    from smetchik.ocr import rapid
    from smetchik.pages import recognize

    img = np.full((60, 420), 255, np.uint8)
    cv2.putText(img, "Cable 4x2.5 mm", (8, 42), cv2.FONT_HERSHEY_SIMPLEX, 1.1, 0, 2)
    r = rapid(img, det=False, cls=False, rec=True)
    assert recognize(img) == (r.txts[0], pytest.approx(float(r.scores[0]), abs=1e-5))
