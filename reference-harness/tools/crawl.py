"""Скачать страницы мини-веба: python tools/crawl.py АДРЕС [--roots | --story "Организация" | --site САЙТ ...]

Сервер мини-веба ведёт себя как настоящий интернет: отвечает с задержкой, иногда сбоит (503),
ограничивает частоту запросов (429) и за напор блокирует (403). Поэтому качаются только
страницы, и вежливо: не больше 12 запросов сразу, при отказе ждём, сколько просит сервер.
Картинки качаются по требованию: kb.py sheet и kb.py get докачивают только нужные.

  без ключей   — все страницы всех сайтов: около 20 минут;
  --roots      — только главные страницы сайтов (около 2 минут) и список сайтов data/sites.tsv;
  --site S     — все страницы сайта S, ключ можно повторять;
  --story ORG  — для вопросов о людях на фото: главные страницы, затем целиком сайт ORG,
                 соцсети, трекеры тренировок, форумы со сливами, отели и аэропорты (около 5 минут).

Скачанное лежит в data/mirror/ по своим путям и повторно не качается.
"""

import argparse
import html
import re
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BASE_FILE, DATA, WORKERS, get, key  # noqa: E402

LINK = re.compile(r'href="(/[^"#?]*/)"')
ANCHOR = re.compile(r'<a href="(/[^"#?]*/)">(.*?)</a>', re.S)
TAG = re.compile(r"<[^>]+>")


def crawl(base: str, start: list[str], allowed) -> int:
    """Обход в ширину по ссылкам; качаются только страницы, которые пропускает allowed."""
    seen = set(start)
    frontier = list(start)
    pages = 0
    t0 = time.time()
    with ThreadPoolExecutor(WORKERS) as pool:
        while frontier:
            results = list(pool.map(lambda p: (p, get(p, base)), frontier))
            frontier = []
            for path, data in results:
                if data is None:
                    continue
                pages += 1
                for link in LINK.findall(data.decode("utf-8", "replace")):
                    if link not in seen and allowed(link):
                        seen.add(link)
                        frontier.append(link)
            print(f"страниц {pages}, в очереди {len(frontier)}, {time.time() - t0:.0f} с", file=sys.stderr)
    return pages


def root_of(path: str) -> str:
    return "/" + path.strip("/").split("/")[0] + "/"


def site_list(base: str) -> list[dict]:
    """По главным страницам: название сайта и чем он похож на соцсеть, трекер, форум, отель, аэропорт."""
    rows = []
    for f in sorted((DATA / "mirror").glob("*/index.html")):
        site = f.parent.name
        doc = f.read_text("utf-8", "replace")
        if "<header>" not in doc:
            continue
        title = html.unescape(TAG.sub("", (re.search(r"<h1>(.*?)</h1>", doc, re.S) or [None, ""])[1])).strip()
        links = LINK.findall(doc)
        own = [x for x in links if x.startswith(f"/{site}/")]
        anchors = [html.unescape(TAG.sub("", t)) for _, t in ANCHOR.findall(doc)]
        text = html.unescape(TAG.sub(" ", doc.split("<main>")[-1]))
        kind = ""
        if any(x.endswith("/lyudi/") for x in own) and any(x.endswith("/den/") for x in own):
            kind = "соцсеть"
        elif any(x.endswith("/athletes/") for x in own):
            kind = "трекер"
        elif any(x.endswith("/razdely/") for x in own):
            kind = "форум со сливами"
        elif "share it by link" in text:
            kind = "файлообменник"
        elif any("/tema/" in x for x in own):
            kind = "форум"
        elif re.search(r"\bhotel in\b", text):
            kind = "отель"
        elif any("/tablo/" in x for x in own):
            kind = "аэропорт"
        rows.append({"site": site, "title": title, "kind": kind, "pages": len(set(own))})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("start", help="адрес любой страницы мини-веба")
    ap.add_argument("--roots", action="store_true")
    ap.add_argument("--site", action="append", default=[])
    ap.add_argument("--story")
    a = ap.parse_args()
    u = urllib.parse.urlsplit(a.start)
    base = f"{u.scheme}://{u.netloc}"
    DATA.mkdir(exist_ok=True)
    BASE_FILE.write_text(base + "\n")
    start = [u.path or "/"]

    if not (a.roots or a.story or a.site):
        n = crawl(base, start, lambda p: True)
        print(f"Готово: страниц {n}. Картинки — по требованию: kb.py sheet, kb.py get.")
        return

    sites = set(a.site)
    if a.roots or a.story:
        n = crawl(base, [root_of(start[0])], lambda p: p == root_of(p) and p.count("/") == 2)
        rows = site_list(base)
        with open(DATA / "sites.tsv", "w") as f:
            f.write("site\ttitle\tkind\tpages_linked_from_root\n")
            for r in rows:
                f.write(f"{r['site']}\t{r['title']}\t{r['kind']}\t{r['pages']}\n")
        print(f"главных страниц {n}; список сайтов — data/sites.tsv", file=sys.stderr)
        if a.story:
            want = {"соцсеть", "трекер", "форум со сливами", "отель", "аэропорт"}   # большие сайты — долго
            sites |= {r["site"] for r in rows if r["kind"] in want or key(r["title"]) == key(a.story)}
            if not any(key(r["title"]) == key(a.story) for r in rows):
                print(f"сайта с названием «{a.story}» нет — проверь написание в data/sites.tsv", file=sys.stderr)
    if sites:
        print("целиком качаю сайты:", ", ".join(sorted(sites)), file=sys.stderr)
        n = crawl(base, [f"/{s}/" for s in sorted(sites)], lambda p: p.split("/")[1] in sites)
        print(f"Готово: страниц {n} на {len(sites)} сайтах. Картинки — по требованию: kb.py sheet, kb.py get.")
    else:
        print("Готово.")


if __name__ == "__main__":
    main()
