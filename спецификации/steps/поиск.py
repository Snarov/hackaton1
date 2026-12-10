"""Шаги поисковика (ОВ-8): маленький мир из таблицы, индекс generator/search_index.py, выдача шлюза."""

import html
import re
import tempfile
import urllib.parse
from pathlib import Path

from behave import step

from generator.gateway import Search
from generator.search_index import build


@step("в мини-вебе страницы:")
def pages(context):
    root = Path(tempfile.mkdtemp(prefix="mw-search-"))
    for row in context.table:
        d = root / row["сайт"]
        d.mkdir()
        (d / "index.html").write_text(
            f"<!DOCTYPE html><html><body><header>{html.escape(row['заголовок'])}</header><main>"
            f"<h1>{html.escape(row['заголовок'])}</h1><p>{html.escape(row['текст'])}</p></main></body></html>",
            "utf-8")
    context.search = Search(build(root), "http://{}.mw")


@step("в поисковике ищут «{q}»")
def ask(context, q):
    context.page = context.search._page("q=" + urllib.parse.quote(q)).decode()


@step("в поисковике ищут «»")
def ask_empty(context):
    ask(context, "")


def _sites(context) -> set:
    return {m + ".example" for m in re.findall(r'<li><a href="http://([^."]+)\.mw/', context.page)}


@step("найдены сайты {sites}")
def found(context, sites):
    want = {s.strip() for s in sites.split(",")}
    assert _sites(context) == want, f"ждали {sorted(want)}, найдено {sorted(_sites(context))}"
    assert "часть слов" not in context.page, "показаны страницы только с частью слов"


@step("найдено 0 страниц со всеми словами, и показаны страницы с частью слов")
def partial(context):
    assert "часть слов" in context.page and _sites(context), context.page


@step("найдено 0 страниц")
def nothing(context):
    assert "Найдено: 0" in context.page and not _sites(context), sorted(_sites(context))


@step("в выдаче «{text}»")
def shows(context, text):
    assert text in context.page, context.page
