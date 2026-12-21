"""Чтение по словарю на синтетических вероятностях распознавателя (без OCR) и сверка
жадного прочтения с RapidOCR на настоящей картинке."""
import math
from copy import deepcopy
from itertools import product

import numpy as np
import pytest

from smetchik.context import settle_ties
from smetchik.ctc import LETTERS, Lattice, ctc_prob
from smetchik.decode import read_line, variants
from smetchik.lexicon import fix_six

CHARS = ["blank"] + list(LETTERS) + list(LETTERS.upper()) + list(" .,-()/0123456789*;cHx")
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


def test_forward_probability_matches_all_alignments_with_repeats():
    # Три кадра, два символа и пустой. Суммируем все 27 путей независимо от прямого прохода.
    frames = np.array([[.2, .5, .3], [.6, .3, .1], [.2, .4, .4]])
    expected = {}
    for path in product(range(3), repeat=len(frames)):
        word = "".join(" аб"[ch] for i, ch in enumerate(path) if ch and (i == 0 or ch != path[i - 1]))
        expected[word] = expected.get(word, 0.) + math.prod(frames[i, ch] for i, ch in enumerate(path))
    for word, probability in expected.items():
        assert ctc_prob(frames[:, 0], frames[:, 1:], word) == pytest.approx(probability)
    assert ctc_prob(frames[:, 0], frames[:, 1:], "ааа") == 0


def test_greedy_reading_matches_rapidocr():
    import cv2

    from smetchik.ocr import rapid
    from smetchik.pages import recognize

    img = np.full((60, 420), 255, np.uint8)
    cv2.putText(img, "Cable 4x2.5 mm", (8, 42), cv2.FONT_HERSHEY_SIMPLEX, 1.1, 0, 2)
    r = rapid(img, det=False, cls=False, rec=True)
    assert recognize(img) == (r.txts[0], pytest.approx(float(r.scores[0]), abs=1e-5))


def test_adjective_is_not_replaced_by_agreeing_noun():
    # «литая»/«стальная» — прилагательные: с соседним прилагательным не согласуются никогда,
    # и существительное-вариант («лития», «спальная») их не заменяет
    lat = lattice("клиновая литая", alts={11: {"и": 0.3}})
    assert read_line(lat) == "клиновая литая"
    lat = lattice("Труба стальная", alts={8: {"п": 0.3}})
    assert read_line(lat) == "Труба стальная"


def test_near_tie_is_settled_by_document():
    # «труды» и «трубы» модель почти не различает, согласование — тоже; решает документ
    ties = []
    text = read_line(lattice("Труды напорные", alts={3: {"б": 0.45}}), ties=ties)
    assert text == "Труды напорные"
    tie, = ties
    assert tie.start == tie.source_start == 0 and tie.word == "Труды" and tie.known
    choice, = tie.choices
    assert choice.word == "Трубы" and choice.log_ratio == pytest.approx(math.log(.45 / .55), abs=1e-5)
    assert settle_ties([text, "Труба стальная"], [ties, []]) == ["Трубы напорные", "Труба стальная"]
    assert settle_ties([text, "Задвижка"], [ties, []]) == ["Труды напорные", "Задвижка"]


def test_valve_seal_code():
    # «*» на месте курсивной «ж» в обозначении арматуры: модель «ж» видела, «нж» — код по ЦКБА
    lat = lattice("30с41Н*", {6: {"ж": 0.15, "х": 0.2}})
    assert lat.text == "30с41Н*"
    assert read_line(lat, lowercase_only=True) == "30с41нж"
    assert read_line(lattice("30с41нж"), lowercase_only=True) == "30с41нж"
    assert read_line(lattice("ГОСТ 10704-91"), lowercase_only=True) == "ГОСТ 10704-91"


@pytest.mark.parametrize("text", [
    "30с41нж, ГОСТ", "30с41нж)", "30с41нж.", "10х20мм,", "10x20м", "12А123АБВ", "25с10мкг",
])
def test_valve_does_not_consume_delimiters_or_dimensions(text):
    lat = lattice(text, {i: {"п": .2} for i, ch in enumerate(text) if ch == "м"})
    assert read_line(lat, lowercase_only=True) == text


def test_valve_recovers_before_punctuation_and_preserves_execution_number():
    log = []
    lat = lattice("30c41H*1, ГОСТ", {6: {"ж": .15}})
    assert read_line(lat, lowercase_only=True, corrections=log) == "30c41нж1, ГОСТ"
    change, = log
    assert (change.start, change.end, change.original, change.replacement, change.reason) == (5, 7, "H*", "нж", "valve")
    assert read_line(lattice("30с41Н*", {6: {"ж": .2, "т": .19}}), lowercase_only=True) == "30с41Н*"


@pytest.mark.parametrize("gap", [" - ", ", ", " 15 ", " (", "/"])
def test_agreement_does_not_cross_separators(gap):
    text = "горловина" + gap + "сборный"
    assert read_line(lattice(text, {7: {"к": .2}})) == text


def test_agreement_protects_prepositions_and_weak_or_ambiguous_alternatives():
    text = "Труба стальная для воды"
    assert read_line(lattice(text, {text.index("для"): {"т": .2}})) == text
    assert read_line(lattice("стальная зверь", {9: {"д": .01}})) == "стальная зверь"
    # Две согласованные альтернативы — «дверь» и «тверь».
    assert read_line(lattice("стальная зверь", {9: {"д": .2, "т": .19}})) == "стальная зверь"


def test_frequency_cannot_break_agreement():
    ties = []
    text = read_line(lattice("дикий зверь", {6: {"д": .4}}), ties=ties)
    assert settle_ties([text, "дверь стальная"], [ties, []])[0] == "дикий зверь"


def test_repeated_word_after_insertion_uses_its_own_coordinates():
    raw = "  констукция труды и труды"
    ties, changes = [], []
    lat = lattice(raw, {raw.rindex("д"): {"б": .45}}, {raw.index("т"): {"р": .2}})
    text = read_line(lat, ties=ties, corrections=changes)
    assert text == "  конструкция труды и труды"
    out = settle_ties([text, "труба стальная"], [ties, []], corrections=[changes, []])
    assert out[0] == "  конструкция труды и трубы"
    assert [c.reason for c in changes] == ["dictionary", "lemma"]
    assert changes[1].start == raw.rindex("труды")
    for c in reversed(changes):
        assert raw[c.start:c.end] == c.original
        raw = raw[:c.start] + c.replacement + raw[c.end:]
    assert raw == out[0]


def test_document_counts_distinct_other_cells_only():
    ties = []
    text = read_line(lattice("труды", {3: {"б": .45}}), ties=ties)
    texts = [text, "труба трубы", "труды"]
    assert settle_ties(texts, [ties, [], []])[0] == text
    assert settle_ties([text, "труба"], [ties, []], groups=[0, 0])[0] == text
    assert settle_ties([text, "ТРУБА123"], [ties, []])[0] == text
    assert settle_ties([text, text], [ties, ties])[0] == text


def test_unknown_word_requires_repeated_phrase_not_just_frequent_lemma():
    ties = []
    text = read_line(lattice("новая стальная далка", {15: {"б": .19, "п": .2}}), ties=ties)
    assert text == "новая стальная далка"
    assert len(ties) == 1 and not ties[0].known
    for context in [["балка", "балка"], ["стальная балка"], ["новая стальная, балка"],
                    ["новая стальная палка", "новая стальная балка"]]:
        assert settle_ties([text, *context], [ties] + [[] for _ in context])[0] == text
    for context in [["новая стальная балка"], ["стальная балка", "стальная балка"]]:
        log = []
        out = settle_ties([text, *context], [ties] + [[] for _ in context],
                          corrections=[log] + [[] for _ in context])
        assert out[0] == "новая стальная балка"
        assert log[0].reason == "phrase" and log[0].margin < 0


def test_exact_ctc_rescores_beam_shortlist(monkeypatch):
    # Усечённый луч потерял часть путей для более вероятного слова.
    monkeypatch.setattr("smetchik.decode.dictionary_beam",
                        lambda *_: [("палка", .02), ("балка", .001)])
    lat = lattice("далка", {0: {"б": .2, "п": .02}})
    first, second = variants(lat, 0, 5, False)
    assert first.word == "балка" and second.word == "палка"
    assert first.log_ratio == pytest.approx(math.log(.2 / .78), abs=1e-5)
    assert read_line(lat) == "балка"


def test_weak_single_substitution_in_long_word_and_abbreviated_prefix():
    assert read_line(lattice("полизтиленовая", {4: {"э": .0015}})) == "полизтиленовая"
    assert read_line(lattice("Хоз-противопожарный", {1: {"а": .2}})) == "Хоз-противопожарный"


def test_pipeline_keeps_line_boundaries_and_limits_context_to_names():
    from helpers import c, table
    from smetchik.pipeline import settle_document
    from smetchik.tables import Reading

    cell = c("труды\nтруды")
    cell.lines = [("труды", .97), ("труды", .8)]
    raw = "  труды  "
    ties = []
    text = read_line(lattice(raw, {5: {"б": .45}}), ties=ties)
    cell.readings = [Reading("труды", "труды"), Reading(raw, text, ties)]
    mark = c("трубы")
    mark.readings = [Reading("трубы", "трубы")]
    spec = table("spec", [["1", cell, mark, "м", "1"]])
    isolated = deepcopy(spec)
    settle_document([isolated])
    assert isolated.cells[1][1].text == "труды\nтруды"
    another = c("труба")
    another.readings = [Reading("труба", "труба")]
    settle_document([spec, table("vor", [["1", another, "м", "2"]])])
    assert cell.text == "труды\nтрубы"
    assert cell.lines == [("труды", .97), ("трубы", .8)]
    assert cell.readings[1].corrections[0].start == 2
    settle_document([spec])
    assert len(cell.readings[1].corrections) == 1
