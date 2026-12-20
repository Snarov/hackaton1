"""Сборка строк ответа на синтетических таблицах (правила задания)."""
from smetchik.assemble import Report, assemble_materials, assemble_works
from tests.helpers import c, table


def works(rows, page=5):
    return assemble_works([table("vor", rows, page)], Report())


def test_subitem_joins_parent_name():
    w = works([
        ["1", "Прокладка кабеля", "", ""],
        ["", c("– в лотке", 0.5), "км", "0,02"],
    ])
    assert w == [{"page": 5, "name": "Прокладка кабеля в лотке", "unit": "км", "qty": 0.02}]


def test_needed_quantity_block_is_not_works():
    w = works([
        ["1", "Сварка волокон", "шт", "6"],
        ["2", "Потребное кол-во", "", ""],
        ["", c("- муфта", 0.5), "шт", "1"],
        ["", c("- кабель", 0.5), "км", "0,1"],
        ["3", "Разработка грунта вручную", "м3", "1,5"],
    ])
    assert [x["name"] for x in w] == ["Сварка волокон", "Разработка грунта вручную"]


def test_double_values_split_and_dash_dropped():
    w = works([
        ["1", "Установка плит", c("шт./м²", sup="2"), "4/1"],
        ["2", "Котлованы:", "", ""],
        ["", c("- рытье мех./руч.", 0.5), c("м3"), "-/1,5"],
    ])
    assert [(x["name"], x["unit"], x["qty"]) for x in w] == [
        ("Установка плит", "шт", 4), ("Установка плит", "м2", 1),
        ("Котлованы рытье мех./руч", "м3", 1.5),
    ]


def test_section_title_and_continuation():
    w = works([
        [c(""), c("Грунт", 0.4), "", ""],
        ["4", "Устройство колодца полимерно-", "шт", "2"],
        ["", c("песчаного в составе:", 0.0), "", ""],
        ["", c("Канализация", 0.4), "", ""],
        ["", c("- рытье", 0.5), "м3", "3"],
    ])
    assert w[0]["name"] == "Устройство колодца полимерно- песчаного в составе"
    assert w[1]["name"] == "рытье"  # после заголовка раздела родителя нет


def test_empty_row_breaks_continuation():
    w = works([
        ["1", "Уплотнение грунта", "м3", "0,24"],
        ["", "", "", ""],
        ["", c("Объем работ", 0.05), "", ""],
    ])
    assert w[0]["name"] == "Уплотнение грунта"


def test_subitem_without_quantity_is_skipped():
    w = works([["1", "Монтаж", "", ""], ["", c("- деталь", 0.5), "", ""]])
    assert w == []


def test_unreadable_quantity_reported_not_guessed():
    rep = Report()
    w = assemble_works([table("vor", [["1", "Монтаж", "шт", "?x"]])], rep)
    assert w == [] and rep.items and rep.items[0]["problem"] == "количество не прочитано"


def test_materials():
    m = assemble_materials([table("spec", [
        ["1", "2", "3", "4", "5"],                              # номера граф
        ["", "1. КАБЕЛЬНЫЕ ИЗДЕЛИЯ", "", "", ""],               # раздел
        ["", "1.1 Кабель волоконно-оптический", "ОКЛ-0,22-4", "км", "0,15"],
        ["", "1.2 Провод медный, с изоляцией", "ПуГВ-6", "", ""],
        ["", "сечением 6мм2", "ТУ BY 1", "м", "2"],             # продолжение с количеством
        ["4.2", "Муфта оптическая", "", "шт", "1"],             # позиция в своей графе
        ["", "2. ТРУБЫ", "", "м2", "2"],                        # раздел с числом — не позиция
        ["", "2.1 Без количества", "", "", ""],
    ], page=8)], Report())
    assert [(x["pos"], x["name"], x["mark"], x["unit"], x["qty"]) for x in m] == [
        ("1.1", "Кабель волоконно-оптический", "ОКЛ-0,22-4", "км", 0.15),
        ("1.2", "Провод медный, с изоляцией сечением 6мм2", "ПуГВ-6 ТУ BY 1", "м", 2),
        ("4.2", "Муфта оптическая", "", "шт", 1),
    ]
    assert all(x["page"] == 8 for x in m)


def test_struck_value_without_replacement_is_reported():
    from smetchik.tables import Cell
    q = Cell(text="", struck=["29"])
    rep = Report()
    w = assemble_works([table("vor", [["1", "Прокладка трубы", "м", q]])], rep)
    assert w == [] and "зачёркнуто" in rep.items[0]["text"]


def test_struck_value_with_replacement_uses_replacement():
    from smetchik.tables import Cell
    q = Cell(text="31", lines=[("31", 0.9)], struck=["29"])
    w = assemble_works([table("vor", [["1", "Прокладка трубы", "м", q]])], Report())
    assert w[0]["qty"] == 31


def test_two_competing_values_are_not_guessed():
    from smetchik.tables import Cell
    q = Cell(text="29\n31", lines=[("29", 0.9), ("31", 0.8)])
    rep = Report()
    w = assemble_works([table("vor", [["1", "Прокладка трубы", "м", q]])], rep)
    assert w == [] and "несколько значений" in rep.items[0]["text"]


def test_needed_qty_without_number_and_page_start_title():
    rows5 = [["1", "Сварка", "шт", "4"],
             ["", "Потребное кол-во", "", ""],          # номер не прочитан
             ["", c("- муфта", 0.5), "шт", "1"]]
    rows6 = [["", "Котлованы:", "", ""],                 # номер не прочитан, первая строка листа
             ["", c("- рытье", 0.5), "м3", "2,4"]]
    w = assemble_works([table("vor", rows5, 5), table("vor", rows6, 6)], Report())
    assert [x["name"] for x in w] == ["Сварка", "Котлованы рытье"]


def test_numbered_row_without_name_ends_previous_work():
    rows6 = [["5", "Планировка площадей", "м2", "28"]]
    rows7 = [["6", "", "", ""],                          # «Котлованы:» не прочитано
             ["", c("- рытье", 0.5), "м3", "2,4"]]
    rep = Report()
    w = assemble_works([table("vor", rows6, 6), table("vor", rows7, 7)], rep)
    assert w[1]["name"] == "рытье" and any("не прочитано" in i["problem"] for i in rep.items)
