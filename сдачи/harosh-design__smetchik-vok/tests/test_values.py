"""Единицы, количества, наименования."""
import pytest

from smetchik.assemble import clean_name, fix_twins, is_dash_line, is_needed_qty, parse_qty, split_units
from tests.helpers import c


@pytest.mark.parametrize("text,sup,want", [
    ("шт.", "", ["шт"]),
    ("шm.", "", ["шт"]),                 # курсивная «т» читается как m
    ("КМ", "", ["км"]),
    ("кМ.mp", "", ["км.тр"]),
    ("км.каб", "", ["км.каб"]),
    ("M", "", ["м"]),
    ("MP", "3", ["м3"]),                 # индекс распознан отдельно
    ("M$", "3", ["м3"]),
    ("M2$", "2", ["м2"]),
    ("M3$", "", ["м3"]),
    ("$M²$", "", ["м2"]),
    ("м^2", "2", ["м2"]),
    ("шm./M²", "2", ["шт", "м2"]),       # двойная единица
    ("участок", "", ["участок"]),
    ("кг", "", ["кг"]),
])
def test_units(text, sup, want):
    assert split_units(c(text, sup=sup)) == want


@pytest.mark.parametrize("text,want", [
    ("0,029", [0.029]),
    ("29", [29.0]),
    ("8/2", [8.0, 2.0]),
    ("-/2,4", [None, 2.4]),              # прочерк не пишется
    ("2,4/-", [2.4, None]),
    ("–/1,5", [None, 1.5]),
    ("0", [None]),                        # ноль не пишется
    ("О,5", [0.5]),                       # буква О вместо нуля
    ("", []),
])
def test_qty(text, want):
    assert parse_qty(c(text)) == want


def test_qty_unreadable_is_error_not_guess():
    with pytest.raises(ValueError):
        parse_qty(c("2б,х"))


def test_qty_keeps_document_scale():
    assert parse_qty(c("0,492")) == [0.492]  # км остаются км, без пересчёта в метры


@pytest.mark.parametrize("text,want", [
    ("OKT-16-0,22(3,0)", "ОКТ-16-0,22(3,0)"),
    ("TY BY 100000000.001-2020", "ТУ BY 100000000.001-2020"),
    ("KPC-2 LC/UPC", "КРС-2 LC/UPC"),
    ("SDR 17", "SDR 17"),
    ("3апас кабеля", "Запас кабеля"),
])
def test_twins(text, want):
    assert fix_twins(text) == want


def test_dash_and_clean():
    assert is_dash_line("- в стойке")
    assert is_dash_line(" . — плиты")
    assert not is_dash_line("Прокладка")
    assert clean_name(" . — плиты 50x50 . . .") == "плиты 50x50"
    assert clean_name("Котлованы:") == "Котлованы"


def test_needed_qty():
    assert is_needed_qty("Потребное кол-во")
    assert is_needed_qty("Потребное количество")
    assert not is_needed_qty("Прокладка кабеля")


def test_qty_stray_dot():
    assert parse_qty(c("4.")) == [4.0]


def test_column_numbers_row_with_misread_cell():
    from smetchik.assemble import is_column_numbers
    assert is_column_numbers([c("1"), c("2"), c("3"), c("Ч"), c("5"), c("6"), c("7")])
    assert not is_column_numbers([c("1.1"), c("Кабель"), c("км"), c("2")])


@pytest.mark.parametrize("text,want", [("к2", ["кг"]), ("км.каδ", ["км.каб"]), ("м2", ["м2"]), ("км.лeнты", ["км.ленты"])])
def test_unit_ocr_confusions(text, want):
    assert split_units(c(text)) == want


def test_superscript_letter_twins():
    assert split_units(c("Mв", sup="3")) == ["м3"]
    assert split_units(c("Мр", sup="")) == ["м?"]  # индекс есть, цифра не прочитана — не угадываем
    assert parse_qty(type(c())(text="2\n2", lines=[("2", 0.9), ("2", 0.8)])) == [2.0]
