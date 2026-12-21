from smetchik.rows import assemble_rows
from smetchik.types import ParsedLine


def line(text, pos="", units=None, qtys=None, row_start=False, left_ratio=0.0):
    return ParsedLine(
        y=0.0,
        text=text,
        pos=pos,
        mark="",
        unit_text="x" if units else "",
        qty_text="x" if qtys else "",
        units=units or [],
        qtys=qtys or [],
        row_start=row_start,
        centered=False,
        x1=0.0,
        x2=0.0,
        name_left_ratio=left_ratio,
    )


def test_spec_parent_joins_valid_continuation():
    rows = assemble_rows([
        line("Длинное наименование", pos="1.2", row_start=True),
        line("продолжение", units=["м"], qtys=[2.0]),
    ], "spec", 8)
    assert rows == [{"page": 8, "name": "Длинное наименование продолжение", "unit": "м", "qty": 2.0, "pos": "1.2", "mark": ""}]


def test_vor_unnumbered_subitem_inherits_parent():
    rows = assemble_rows([
        line("Родительская работа", pos="1", row_start=True),
        line("подпункт без распознанного тире", units=["шт"], qtys=[1.0]),
    ], "vor", 5)
    assert rows[0]["name"] == "Родительская работа подпункт без распознанного тире"


def test_requirements_rows_are_not_works():
    rows = assemble_rows([
        line("Потребное кол-во", pos="8", row_start=True),
        line("материал", units=["шт"], qtys=[2.0]),
    ], "vor", 6)
    assert rows == []
