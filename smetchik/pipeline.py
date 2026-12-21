"""Конвейер разбора: PDF → листы → тип листа → таблицы → строки ответа."""
from __future__ import annotations

from .assemble import EXTRA_FIELDS, Report, assemble_materials, assemble_works
from .classify import classify
from .pages import prepare, render
from .tables import find_table


def public(answer: dict) -> dict:
    """Ответ в формате answer.json: без служебных ключей (начинаются с «_») и без граф,
    которых нет в формате ответа (код, завод, масса, примечание — только для интерфейса)."""
    return {k: [{f: v for f, v in row.items() if not f.startswith("_") and f not in EXTRA_FIELDS}
                for row in rows]
            for k, rows in answer.items() if not k.startswith("_")}


def run(pdf_path: str, progress=None, keep: dict | None = None) -> dict:
    """Разбор PDF. progress(этап, сделано, всего) — для интерфейса; keep — если передан словарь,
    в него кладутся выпрямленные листы (keep["pages"]) и сетки таблиц (keep["tables"])."""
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
    todo = [p for p in pages if p.kind != "other"]
    for j, page in enumerate(todo):
        say(f"Таблица на листе {page.number}: ячейки", j, len(todo))
        table = find_table(page)
        if table is not None:
            tables.append(table)
    if keep is not None:
        keep["pages"] = {p.number: (p.image, p.kind) for p in pages}
        keep["tables"] = {t.page: (t.xs, t.ys) for t in tables}
    say("Сборка ответа", 0, 1)
    report = Report()
    materials = assemble_materials(tables, report)
    works = assemble_works(tables, report)
    return {"materials": materials, "works": works, "_report": report.items}
