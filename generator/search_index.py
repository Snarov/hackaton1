"""Поисковик мини-веба (ОВ-8): индекс по собранному миру.

  python -m generator.search_index МИР          -> МИР/.search.sqlite, около двух минут на 10 000 сайтов

Сайты мини-веба друг на друга не ссылаются, как в настоящем вебе их находят поисковиком. Поисковик живёт
на корневом домене мини-веба, его отдаёт шлюз (generator/gateway.py):
  - запрос — поиск по близости слов (формы слова, опечатки, синонимы, транслит; см. Search в gateway.py):
    страницы, где есть все слова запроса, по силе совпадения (BM25), а если таких нет — с частью слов;
    заголовок страницы и название сайта весят больше текста;
  - пустой запрос — каталог: все сайты в случайном (но постоянном) порядке, с названием и первой фразой главной.

Индекс — SQLite FTS5. Ищется текст страниц: заголовок, название сайта, абзацы, подписи. Картинки не
распознаются. Файлы файлообменника по ссылке (/f/…) не индексируются: их никто не публиковал, как и в
настоящем вебе файлы «по ссылке». Буква ё приравнена к е.

Индекс — отдельный файл рядом с миром, мир не меняется. Строится один раз после сборки мира.
"""

import html
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

INDEX_NAME = ".search.sqlite"
TAG = re.compile(r"<[^>]+>")
SPACE = re.compile(r"\s+")
UNLISTED = re.compile(r"^[^/]+/f/")          # файл по ссылке на файлообменнике


def fold(text: str) -> str:
    return text.replace("ё", "е").replace("Ё", "Е")


def text_of(fragment: str) -> str:
    return SPACE.sub(" ", html.unescape(TAG.sub(" ", fragment))).strip()


def parse(doc: str) -> tuple[str, str, str]:
    """(заголовок страницы, название сайта, текст)."""
    site_title = text_of((re.search(r"<header>(.*?)</header>", doc, re.S) or [None, ""])[1])
    main = doc.split("<main>", 1)[-1].split("</main>", 1)[0]
    title = text_of((re.search(r"<h1>(.*?)</h1>", main, re.S) or [None, ""])[1])
    main = re.sub(r"<h1>.*?</h1>", " ", main, count=1, flags=re.S)
    main = re.sub(r'<p><a href="[^"]*">(?:Главная|Home)</a></p>\s*$', " ", main.strip())
    return title, site_title, text_of(main)


def build(world: Path) -> Path:
    out = world / INDEX_NAME
    tmp = out.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript("""
        PRAGMA journal_mode = OFF;
        PRAGMA synchronous = OFF;
        CREATE TABLE sites(slug TEXT PRIMARY KEY, title TEXT, descr TEXT);
        CREATE VIRTUAL TABLE pages USING fts5(site UNINDEXED, path UNINDEXED, title, site_title, body,
                                              tokenize = 'unicode61 remove_diacritics 2');
    """)
    t0, n = time.time(), 0
    sites = sorted(d for d in os.listdir(world) if d.endswith(".example"))
    for i, site in enumerate(sites, 1):
        rows = []
        for dirpath, dirs, files in os.walk(world / site):
            dirs.sort()
            if "index.html" not in files:
                continue
            rel = os.path.relpath(dirpath, world)
            path = "/" if rel == site else "/" + rel[len(site) + 1:] + "/"
            if UNLISTED.match(rel + "/"):
                continue
            title, site_title, body = parse((Path(dirpath) / "index.html").read_text("utf-8"))
            rows.append((site, path, fold(title), fold(site_title), fold(body)))
            if path == "/":
                first = re.split(r"(?<=[.!?])\s", body, maxsplit=1)[0] if body else ""
                db.execute("INSERT INTO sites VALUES (?, ?, ?)", (site[:-len(".example")], site_title, first[:200]))
        db.executemany("INSERT INTO pages VALUES (?, ?, ?, ?, ?)", rows)
        n += len(rows)
        if i % 1000 == 0:
            print(f"  сайтов {i}/{len(sites)}, страниц {n}, {time.time() - t0:.0f} с", flush=True)
    db.execute("INSERT INTO pages(pages) VALUES ('optimize')")
    db.commit()
    db.close()
    tmp.replace(out)
    print(f"индекс: {out}, сайтов {len(sites)}, страниц {n}, {out.stat().st_size / 1e6:.0f} МБ, "
          f"{time.time() - t0:.0f} с")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(Path(sys.argv[1]).resolve())
