"""Сверка: ключи (марки, слова), надписи чертежей (длины, выноски, легенда) и сама сверка
спецификации, ВОР и чертежей. Без OCR: надписи задаются готовыми рамками и текстом."""
import pytest

from smetchik.crosscheck import attribute_conflicts, crosscheck, make_rows, multiplier, object_class, scan, vocabulary
from smetchik.drawings import Text, blocks_of, display, lengths_in, merge, segment_value
from smetchik.keys import Keys, Word, codes_in, shape, to_cyr, word_match


# ---------- ключи ----------

@pytest.mark.parametrize("raw, cyr", [
    ("BOK-8L=17M", "ВОК-8L=17М"),  # двойники — в кириллицу, «L» остаётся
    ("3ПТ 40", "ЗПТ 40"),  # цифра 3 перед кириллицей — буква З
    ("КД3С-60", "КДЗС-60"),
    ("Монтаж КPC-8 LC/UPC", "Монтаж КРС-8 LC/UPC"),  # настоящая латиница остаётся
    ("3ΠT40", "ЗПТ40"),  # греческая П
    ("Врезка 3аnас", "Врезка Запас"),
])
def test_to_cyr(raw, cyr):
    assert to_cyr(raw) == cyr


@pytest.mark.parametrize("text, codes", [
    ("Кабель ОККТМ-10-01-0,22-8(2,7) ТУ BY 811000331.001-2005", ["ОККТМ-10-01-0.22-8-2.7"]),
    ("Прокладка ОККТМ -10-01-0,22-8(2,7)", ["ОККТМ-10-01-0.22-8-2.7"]),
    ("Трубы защитная (3ПТ) ф40", ["ЗПТ", "ЗПТ-40", "Ø40"]),
    ("Труба ПнД диам.25мм", ["ПНД", "ПНД-25", "Ø25"]),
    ("ПЭТф110 ВОК-8", ["ПЭТ", "ПЭТ-110", "Ø110", "ВОК-8"]),
    ("Установка плит 50х50", ["50x50"]),
    ("Провод ПуГВ-6,0", ["ПУГВ-6.0"]),
    ("а/д Р-23 км 106", []),  # одна заглавная буква — не марка
])
def test_codes_in(text, codes):
    assert [c.full for c in codes_in(to_cyr(text))] == codes


def test_shape_tolerates_ocr_confusions():
    assert shape("ЗПТ-40") == shape(to_cyr("37T 40")) == shape("3ПТ40")
    assert shape("КРС-8") != shape("КРН-4")


@pytest.mark.parametrize("a, b, same", [
    (Word("сущ", True), Word("существующую"), True),  # сокращение с точкой
    (Word("гофр", True), Word("гофрированной"), True),
    (Word("трубе"), Word("трубы"), True),  # словоформы
    (Word("сишестбиющию"), Word("существующую"), True),  # курсив: и/у, б/в
    (Word("труде"), Word("трубе"), True),  # курсив: д/б
    (Word("гофриробанной"), Word("гофрированная"), True),  # одна основа
    (Word("провода"), Word("ввода"), False),
    (Word("колодца"), Word("кольца"), False),
    (Word("кол"), Word("колодца"), False),  # короткое без точки — не сокращение
])
def test_word_match(a, b, same):
    assert word_match(a, b) is same


# ---------- надписи чертежей ----------

@pytest.mark.parametrize("line, found", [
    ("ЗПТ 40 L=18м", [(18.0, "L")]),
    ("Lmp =16m", [(16.0, "тр")]),  # курсивные «тр» прочитаны как «mp»
    ("Lkaδ=29m, Lmp=29M.", [(29.0, "каб"), (29.0, "тр")]),
    ("Запас BOK-8 L=15m", [(15.0, "запас")]),
    ("37401=16M", [(16.0, "L")]),  # «L» прочитана как «1» — только перед «=» и с единицей
    ("Отшурфовать (руч.способ L=0,3км)", [(300.0, "L")]),
    ("М 1:500, сечение рельефа через 0.5 м", []),
    ("162.91", []),
])
def test_lengths_in(line, found):
    assert lengths_in(line) == found


def test_segment_and_display():
    assert segment_value("-327,0-") == 327.0
    assert segment_value("-6.0-") == 6.0
    assert segment_value("163.21") is None and segment_value("-0,38") is None
    assert display("Lkaδ=7m, Lmp=7m.") == "Lкаб=7м, Lтр=7м."
    assert display("BOK-8 L=17M") == "ВОК-8 L=17м"


def t(x0, y0, x1, y1, text, score=0.9, vertical=False):
    return Text((x0, y0, x1, y1), text, score, vertical)


def test_merge_keeps_whole_line_over_fragment_and_more_confident_reading():
    whole = t(100, 100, 600, 150, "Монтаж ККС-1 (ППК)", 0.86)
    fragment = t(300, 100, 600, 150, "ж ККС-1(ППК)", 0.95)  # обрывок на краю прохода
    a = t(100, 200, 380, 270, "37401=16M", 0.81)
    b = t(105, 205, 375, 268, "37T40 L=16M", 0.82)
    junk = t(100, 300, 300, 340, "шодао", 0.4)
    kept = merge([fragment, whole, a, b, junk])
    assert [x.text for x in kept] == ["Монтаж ККС-1 (ППК)", "37T40 L=16M"]


def test_blocks_stack_callout_lines_and_attach_bare_lengths():
    texts = [
        t(100, 100, 700, 150, "Прокладка ВОК-8 в ПНД трубе гофрированной"),
        t(100, 150, 700, 200, "атмосферостойкой по сущ кабельросту"),
        # нечитаемая строка пропала: зазор в полторы строки
        t(100, 270, 400, 320, "Lkaδ=29m, Lmp=29m."),
        # абзац ниже с большим зазором — отдельно
        t(100, 400, 900, 450, "1. Проект разработан в соответствии с действующими нормами и правилами."),
    ]
    blocks = blocks_of(4, texts)
    first = blocks[0]
    assert [x.text for x in first.lines][-1] == "Lkaδ=29m, Lmp=29m."
    assert [(L.value, L.kind) for L in first.lengths] == [(29.0, "каб"), (29.0, "тр")]
    assert first.action and not first.existing
    assert blocks[1].notes


def test_blocks_segment_takes_codes_of_neighbours_and_legend_is_excluded():
    texts = [
        t(100, 100, 145, 220, "-327,0-", vertical=True),
        t(40, 110, 90, 210, "3ПТ 40", vertical=True),
        t(1000, 1000, 1400, 1050, "Условные обозначения:"),
        t(1000, 1060, 1700, 1110, "Колодец кабельной канализации проектируемый (ККС-1 ППК)"),
        t(500, 500, 800, 550, "Сущ.колодец"),
    ]
    blocks = {b.lines[0].text: b for b in blocks_of(3, texts)}
    seg = blocks["-327,0-"]
    assert [(L.value, L.kind) for L in seg.lengths] == [(327.0, "отрезок")]
    assert [x.text for x in seg.near] == ["3ПТ 40"]
    assert blocks["Условные обозначения:"].legend
    assert blocks["Сущ.колодец"].existing


# ---------- сверка ----------

def m(pos, name, mark, unit, qty, page=8):
    return {"page": page, "pos": pos, "name": name, "mark": mark, "unit": unit, "qty": qty, "_rows": [1, 1]}


def w(name, unit, qty, page=5):
    return {"page": page, "name": name, "unit": unit, "qty": qty, "_rows": [1, 1]}


def by_type(result, kind):
    return [c for c in result["checks"] if c["type"] == kind]


def test_spec_quantity_is_sum_of_work_rows_with_the_same_mark():
    mats = [m("1.1", "Кабель волоконно-оптический", "ОКЛ-0,22-16 ТУ 3587-024", "км", 0.5)]
    works = [w("Прокладка ВОК ОКЛ-0,22-16", "км.каб", 0.4), w("Запас ОКЛ-0,22-16 в колодцах", "м", 100),
             w("Измерения затухания ОКЛ-0,22-16", "участок", 2)]
    [c] = crosscheck(mats, works, [])["checks"]
    assert c["status"] == "ok" and "0,4 км.каб + 100 м" in c["detail"]


def test_spec_quantity_differs_from_work_rows():
    mats = [m("2.1", "Труба защитная полиэтиленовая (ЗПТ) ф40", "", "м", 57)]
    works = [w("Устройство канализации из труб ЗПТ ф40", "м", 56)]
    [c] = crosscheck(mats, works, [])["checks"]
    assert c["status"] == "differs" and "разница -1 м" in c["detail"]


def test_count_with_multiplier_from_work_text():
    mats = [m("3.1", "Кольцо колодца", "", "шт", 6)]
    works = [w("Устройство колодца ККС-1 в составе конус, З кольца, дно, люк", "шт", 2)]
    [c] = crosscheck(mats, works, [])["checks"]
    assert c["status"] == "ok" and "2 шт × 3" in c["detail"]


def test_numbers_at_the_same_word_conflict():
    assert attribute_conflicts("Бокс оптический на 4 волокна", "Монтаж бокса на 8 волокон") == ["волокно: 4 и 8"]
    mats = [m("5.2", "Бокс оптический на 4 волокна", "КРН-4", "шт", 1)]
    works = [w("Монтаж бокса оптического на 8 волокон (КРН-4)", "шт", 1)]
    [c] = crosscheck(mats, works, [])["checks"]
    assert c["status"] == "differs" and "волокно: 4 и 8" in c["detail"]


def test_transposed_letters_in_mark_are_reported():
    mats = [m("5.4", "Комплект защиты сростка", "КДЗС-60", "шт", 10)]
    works = [w("Врезка в муфту гильзы КЗДС", "шт", 10)]
    [c] = crosscheck(mats, works, [])["checks"]
    assert c["status"] == "ok" and "написана по-разному" in c["detail"]


def test_spec_item_without_work_is_missing():
    [c] = crosscheck([m("5.1", "Наконечник медный луженый", "ТМР 4-6", "шт", 1)], [w("Сварка волокон", "шт", 4)], [])["checks"]
    assert c["status"] == "missing"


def test_head_noun_matches_any_parse_of_the_work_word():
    # pymorphy разбирает «люков» прежде всего как «люковый»: голова «люк» должна совпасть
    mats = [m("3.2", "Люк тяжёлого типа полимерно-песчаный с запорным устройством, h=110мм", "", "шт", 11)]
    works = [w("Установка люков тяжёлого типа с запорным устройством", "шт", 11)]
    [c] = crosscheck(mats, works, [])["checks"]
    assert c["status"] == "ok"


def test_related_row_in_other_units_is_named_not_hidden():
    mats = [m("6.1", "Плиты бетонные защитные 50х50", "", "м2", 5.5), m("1.2", "Лента сигнальная ЛСО-250", "", "м", 5120),
            m("7.1", "Смазка для протяжки ВОК", "", "кг", 4.5)]
    works = [w("Установка плит 50х50", "шт", 22), w("Укладка сигнальной ленты", "«м.ленть", 5.12),
             w("Входной контроль ВОК", "стр.дл", 13), w("Прокладка труб ПНД Ø63 методом ГНБ", "м", 74)]
    mats.append(m("4.2", "Прокладка герметизирующая для ввода труб", "", "шт", 6))
    got = {c["title"]: c for c in crosscheck(mats, works, [])["checks"]}
    assert all(c["status"] == "missing" for c in got.values())
    assert "«Установка плит 50х50» 22 шт — единицы не сравнить" in got["Плиты бетонные защитные 50х50"]["detail"]
    assert "«Укладка сигнальной ленты»" in got["Лента сигнальная ЛСО-250"]["detail"]
    assert got["Смазка для протяжки ВОК"]["detail"].endswith("в ВОР нет строки с этим изделием")
    assert got["Прокладка герметизирующая для ввода труб"]["detail"].endswith("в ВОР нет строки с этим изделием")


def test_object_class_and_multiplier():
    assert object_class("Прокладка ВОК-8 в гофрированной трубе") == "cable"
    assert object_class("Прокладка гофр. трубы диам.25") == "pipe"
    rows = make_rows([], [w("Устройство колодца в составе 3 кольца", "шт", 2)])
    assert multiplier(rows[0], "кольцо") == 3


def test_scan_finds_table_marks_in_garbled_drawing_text():
    rows = make_rows([], [w("Прокладка ВОК-8 в 3ПТ-40", "км.тр", 0.016)])
    vocab = vocabulary(rows)
    assert {c.full for c in scan("37T40L=16M", vocab)} == {"ЗПТ-40"}
    assert {c.full for c in scan("Прокладка Вок-8 в стойке", vocab)} == {"ВОК-8"}
    assert scan("ВОК-80", vocab) == []  # другая марка


def drawing(page, lines):
    """Блоки листа из строк (текст, рамка)."""
    return blocks_of(page, [t(*box, text) for text, box in lines])


def test_drawing_callout_repeating_row_name_is_compared_with_it():
    works = [w("Прокладка проект. ВОК-8 в стойке портала", "км", 0.01),
             w("Прокладка проект. ВОК-8 в гофрированной атмосферостойкой трубе", "км", 0.029)]
    blocks = drawing(4, [("Прокладка ВОК-8 в стойке портала", (100, 100, 700, 150)),
                         ("Lkaδ=7m, Lmp=7m.", (100, 150, 400, 200)),
                         ("Прокладка ВОК-8 в ПНД трубе гофрированной атмосферостойкой", (100, 400, 900, 450)),
                         ("Lkaδ=29m, Lmp=29m.", (100, 450, 400, 500))])
    checks = by_type(crosscheck([], works, blocks), "drawing-length")
    assert sorted((c["status"], c["table"][0]["qty"]) for c in checks) == [("differs", 0.01), ("ok", 0.029)]
    differs = next(c for c in checks if c["status"] == "differs")
    assert "разница 3 м" in differs["detail"] and differs["drawing"][0]["page"] == 4


def test_drawing_sheet_total_and_cable_allowance():
    mats = [m("2.1", "Трубы защитная полиэтиленовая (3ПТ) ф40", "", "м", 57)]
    works = [w("Прокладка проект. ВОК-8 ОКЛ-0,22-8", "км.каб", 0.039)]
    blocks = drawing(2, [("ЗПТ 40 L=18м", (100, 100, 400, 150)), ("ЗПТ 40 L=16м", (1100, 100, 1400, 150)),
                         ("ЗПТ 40 L=6м", (100, 900, 400, 950)), ("ЗПТ 40 L=16м", (1100, 900, 1400, 950))])
    blocks += drawing(4, [("Прокладка ВОК-8 в стойке портала", (100, 100, 700, 150)), ("Lкаб=7м", (100, 150, 300, 200)),
                          ("Прокладка ВОК-8 в трубе", (100, 900, 700, 950)), ("Lкаб=29м", (100, 950, 300, 1000)),
                          ("Прокладка ВОК-8 в сущ. трубе ввода", (1100, 900, 1700, 950)), ("Lкаб=2м", (1100, 950, 1300, 1000))])
    totals = {c["table"][0]["qty"]: c for c in by_type(crosscheck(mats, works, blocks), "drawing-total")}
    assert totals[57]["status"] == "differs" and "18 + 16 + 6 + 16 = 56 м" in totals[57]["detail"]
    assert totals[0.039]["status"] == "close" and "запас кабеля 2,6 %" in totals[0.039]["detail"]


def test_drawing_counts_projected_labels_but_not_existing_or_legend():
    works = [w("Устройство колодца ККС-1 полимерно-песчаного", "шт", 2)]
    blocks = drawing(3, [("ККС-1 ППК (проект.)", (100, 100, 500, 150)), ("ККС-1 ППК (проект.)", (1100, 900, 1500, 950)),
                         ("Сущ. ККС-1", (2000, 100, 2300, 150)),
                         ("Условные обозначения:", (100, 2000, 500, 2050)),
                         ("Колодец проектируемый (ККС-1)", (100, 2060, 700, 2110))])
    [c] = by_type(crosscheck([], works, blocks), "drawing-count")
    assert c["status"] == "ok" and "лист 3 — 2" in c["detail"]


def test_legend_line_without_heading_is_not_counted():
    works = [w("Устройство колодцев ККС-2 из сборного железобетона", "шт", 11)]
    blocks = drawing(3, [("КК-n — колодец ККС-2", (100, 2000, 700, 2050)),
                         ("ВОК – кабель в трубе ККС-2", (100, 2300, 700, 2350))])
    assert all(b.legend for b in blocks)
    assert by_type(crosscheck([], works, blocks), "drawing-count") == []


def test_drawing_mark_missing_from_tables_with_similar_hint():
    mats = [m("5.2", "Бокс оптический", "КРН-4 LC/UPC", "шт", 1)]
    blocks = drawing(4, [("Монтаж КPC-8 LC/UPC", (100, 100, 600, 150)), ("а/д Р-23 км 106", (100, 900, 600, 950))])
    [c] = by_type(crosscheck(mats, [], blocks), "drawing-mark")
    assert c["status"] == "missing" and "«КРС-8»" in c["detail"] and "«КРН-4»" in c["detail"]


def test_drawing_lengths_without_pair_are_listed_and_inputs_untouched():
    works = [w("Прокладка ВОК-8 в ЗПТ-40", "км.тр", 0.327)]
    blocks = drawing(3, [("-327,0-", (100, 100, 145, 220)), ("3ПТ 40", (40, 110, 90, 210)),
                         ("-18,0-", (800, 100, 845, 220)), ("3ПТ 40", (740, 110, 790, 210))])
    blocks[0].lines[0].vertical = True
    before = [dict(x) for x in works]
    result = crosscheck([], works, blocks)
    assert [c["status"] for c in by_type(result, "drawing-length")] == ["ok"]
    [only] = by_type(result, "drawing-only")
    assert "18 м" in only["detail"] and only["status"] == "missing"
    assert works == before
