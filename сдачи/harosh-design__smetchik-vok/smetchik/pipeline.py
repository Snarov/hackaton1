"""Конвейер разбора: PDF → листы → тип листа → таблицы → строки ответа; надписи чертежей → сверка."""
from __future__ import annotations

from dataclasses import asdict

from .assemble import EXTRA_FIELDS, Report, assemble_materials, assemble_works
from .classify import MIN_COLUMNS, classify, near_kind
from .context import settle_ties
from .crosscheck import crosscheck
from .drawings import read_drawing
from .pages import prepare, render
from .tables import Table, find_table


def public(answer: dict) -> dict:
    """Ответ в формате answer.json: без служебных ключей (начинаются с «_») и без граф,
    которых нет в формате ответа (код, завод, масса, примечание — только для интерфейса)."""
    return {k: [{f: v for f, v in row.items() if not f.startswith("_") and f not in EXTRA_FIELDS}
                for row in rows]
            for k, rows in answer.items() if not k.startswith("_")}


def settle_document(tables: list[Table]) -> None:
    """Сравниваем только наименования. Шапки, марки и примечания не голосуют."""
    cells = [row[t.roles["name"]] for t in tables if t.cells and "name" in t.roles
             for row in t.cells[t.header_rows:]]
    lines = [(i, reading) for i, cell in enumerate(cells) for reading in cell.readings]
    texts = settle_ties([r.text for _, r in lines], [r.ties for _, r in lines],
                        groups=[i for i, _ in lines], corrections=[r.corrections for _, r in lines])
    for (_, reading), text in zip(lines, texts, strict=True):
        reading.text = text
        reading.ties.clear()
    for cell in cells:
        if cell.readings:
            cell.lines = [(r.text.strip(), score) for r, (_, score) in zip(cell.readings, cell.lines, strict=True)]
            cell.text = "\n".join(t for t, _ in cell.lines)


def _trace(tables: list[Table]):
    for table in tables:
        for row_no, row in enumerate(table.cells, 1):
            for col, cell in enumerate(row):
                for line_no, reading in enumerate(cell.readings, 1):
                    yield {"page": table.page, "row": row_no, "role": table.role_of(col), "line": line_no,
                           "raw": reading.raw, "text": reading.text,
                           "corrections": [asdict(c) for c in sorted(reading.corrections, key=lambda c: c.start)]}


def run(pdf_path: str, progress=None, keep: dict | None = None, trace: list[dict] | None = None) -> dict:
    """Разбор PDF. progress(этап, сделано, всего) — для интерфейса. В keep записываем
    листы и сетки таблиц, в trace — принятые текстовые строки и исправления до сборки.
    «_crosscheck» — сверка спецификации, ВОР и чертежей (только отчёт, ответ не меняет)."""
    say = progress or (lambda *a: None)
    say("Рендер листов", 0, 1)
    raws = render(pdf_path)
    n = len(raws)
    pages = []
    for i, raw in enumerate(raws, 1):
        say(f"Лист {i} из {n}: поворот, наклон, распознавание", i - 1, n)
        page = prepare(i, raw)
        classify(page)
        pages.append(page)
    tables = []
    todo = [p for p in pages if p.kind != "other" or near_kind(p)]
    for j, page in enumerate(todo):
        say(f"Таблица на листе {page.number}: ячейки", j, len(todo))
        if page.kind == "other":
            # шапка опознана не целиком: решают ячейки шапки, прочитанные по сетке
            page.kind = near_kind(page)
            table = find_table(page, min_roles=MIN_COLUMNS)
            if table is None:
                page.kind = "other"
        else:
            table = find_table(page)
        if table is not None:
            tables.append(table)
    settle_document(tables)
    drawings = [p for p in pages if p.kind == "other"]
    blocks = []
    for j, page in enumerate(drawings):
        say(f"Чертёж на листе {page.number}: надписи", j, len(drawings))
        blocks += read_drawing(page)
    if trace is not None:
        trace.extend(_trace(tables))
    if keep is not None:
        keep["pages"] = {p.number: (p.image, p.kind) for p in pages}
        keep["tables"] = {t.page: (t.xs, t.ys) for t in tables}
    say("Сборка ответа", 0, 1)
    report = Report()
    materials = assemble_materials(tables, report)
    works = assemble_works(tables, report)
    check = crosscheck(materials, works, blocks)
    return {"materials": materials, "works": works, "_report": report.items, "_crosscheck": check}
