"""Навигатор по большим сайтам мини-веба: идёт прямо к нужному, не скачивая всё.

  python3 tools/nav.py sites АДРЕС КЛЮЧ [ОРГ]     каталог поисковика и главные страницы всех сайтов -> data/sites.tsv
  python3 tools/nav.py search "слова" [N]          поисковик мини-веба: первые N результатов (по умолчанию 50)
  python3 tools/nav.py url ПУТЬ ...                полные адреса страниц — для ответа
  python3 tools/nav.py site САЙТ                   небольшой сайт целиком: текст каждой страницы и картинки
  python3 tools/nav.py page ПУТЬ                   одна страница: заголовок, текст, ссылки, картинки
  python3 tools/nav.py day ДАТА [ДАТА2]            архивы по дням всех соцсетей и трекеров за даты:
                                                   каждая запись — автор, дата, картинки; списки картинок
                                                   для листов: data/day-photos.txt, data/day-maps.txt
  python3 tools/nav.py profile ПУТЬ                профиль со всеми страницами «раньше» и всеми записями
  python3 tools/nav.py forum КОД                   темы теневых форумов, в названии которых этот код
  python3 tools/nav.py flight "TV 239" 2026-05-21  строка рейса на табло всех аэропортов в этот день
  python3 tools/nav.py mask "R***** C*******"      спортсмены трекеров и люди соцсетей под маску, со страницами

АДРЕС — поисковик мини-веба, корневой домен (https://miniweb.ru); у каждого сайта свой домен.
ПУТЬ — /сайт/путь/, полный адрес https://сайт/путь/ или адрес с картинки вида сайт.example/путь.
Страницы и картинки ложатся в data/mirror и
повторно не качаются. Картинки здесь не качаются: kb.py get и kb.py sheet докачивают их по спискам.
"""

import html
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BASE_FILE, DATA, WORKERS, canon, get, search_all, url_of  # noqa: E402

TAG = re.compile(r"<[^>]+>")
A = re.compile(r'<a href="(/[^"#?]*/)">(.*?)</a>', re.S)
IMG = re.compile(r'<img src="([^"]+)"(?: width="(\d+)" height="(\d+)")?')


def norm(path: str) -> str:
    path = canon(path)
    return path if path.endswith("/") else path + "/"


def fetch(path: str) -> str:
    data = get(norm(path))
    return data.decode("utf-8", "replace") if data else ""


def fetch_many(paths: list[str]) -> list[str]:
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(fetch, paths))


def parse(doc: str) -> dict:
    main = doc.split("<main>", 1)[-1].split("</main>", 1)[0]
    h1 = html.unescape(TAG.sub("", (re.search(r"<h1>(.*?)</h1>", main, re.S) or [None, ""])[1])).strip()
    paras = [html.unescape(TAG.sub(" ", p)).strip() for p in re.findall(r"<p>(.*?)</p>", main, re.S)]
    links = [(href, html.unescape(TAG.sub("", t)).strip()) for href, t in A.findall(main)]
    imgs = [(src, f"{w_}x{h_}" if w_ else "") for src, w_, h_ in IMG.findall(main)]
    return {"h1": h1, "paras": [p for p in paras if p and not p.startswith("<")], "links": links, "imgs": imgs}


def sites_of(kind: str) -> list[str]:
    f = DATA / "sites.tsv"
    if not f.exists():
        sys.exit("сначала: python3 tools/nav.py sites АДРЕС КЛЮЧ")
    return [ln.split("\t")[0] for ln in f.read_text().splitlines()[1:] if ln.split("\t")[2] == kind]


def show(path: str, p: dict, links: bool = True) -> None:
    print(f"== {norm(path)}  «{p['h1']}»")
    for t in p["paras"]:
        print("   ", t)
    for src, size in p["imgs"]:
        print("    картинка", src, size)
    if links:
        for href, t in p["links"]:
            print("    ссылка", href, t)


def cmd_sites(start: str, key_: str, org: str | None) -> None:
    import subprocess
    subprocess.run([sys.executable, str(Path(__file__).parent / "crawl.py"), start, "--key", key_, "--roots"],
                   check=True)
    rows = [ln.split("\t") for ln in (DATA / "sites.tsv").read_text().splitlines()[1:]]
    by = {}
    for site, title, kind, _ in rows:
        by.setdefault(kind, []).append(f"{site} «{title}»")
    for kind in ("соцсеть", "трекер", "форум со сливами", "файлообменник", "аэропорт", "отель"):
        items = by.get(kind, [])
        print(f"{kind} ({len(items)}):", "; ".join(items[:12]) + (" …" if len(items) > 12 else ""))
    if org:
        from common import key
        hits = [f"{s} «{t}»" for s, t, _, _ in rows if key(t) == key(org)]
        print("организация:", "; ".join(hits) or "нет — проверь написание в data/sites.tsv")


def cmd_site(site: str) -> None:
    site = norm(site).split("/")[1]
    seen, todo = set(), [f"/{site}/"]
    while todo:
        docs = fetch_many(todo)
        nxt = []
        for path, doc in zip(todo, docs):
            seen.add(path)
            p = parse(doc)
            show(path, p, links=False)
            for href, _ in p["links"]:
                if href.startswith(f"/{site}/") and href not in seen and href not in todo and href not in nxt:
                    nxt.append(href)
        todo = nxt


def cmd_page(path: str) -> None:
    show(path, parse(fetch(path)))


def walk_list(first: str) -> list[tuple[str, str]]:
    """Список с продолжением «Дальше»/«Раньше»: все пункты всех страниц."""
    items, path = [], norm(first)
    while path:
        p = parse(fetch(path))
        nxt = None
        for href, t in p["links"]:
            if t in ("Дальше", "Next", "Раньше", "Older"):
                nxt = href
            elif t not in ("Главная", "Home", "Профиль", "Profile") and href.count("/") > 2:
                items.append((href, t))
        path = nxt
    return items


def cmd_day(d1: str, d2: str | None) -> None:
    lo = date.fromisoformat(d1)
    hi = date.fromisoformat(d2) if d2 else lo
    days = [(lo + timedelta(days=i)).isoformat() for i in range((hi - lo).days + 1)]
    photos, maps = [], []
    for kind, base in (("соцсеть", "den"), ("трекер", "day")):
        for site in sites_of(kind):
            for d in days:
                items = [(h, t) for h, t in walk_list(f"/{site}/{base}/{d}/") if h.startswith(f"/{site}/")]
                docs = fetch_many([h for h, _ in items])
                for (href, author), doc in zip(items, docs):
                    p = parse(doc)
                    pics = [src for src, size in p["imgs"]]
                    print(f"{d}\t{href}\t{author}\t{p['h1']}\t" + " ".join(pics))
                    for src, size in p["imgs"]:
                        if kind == "трекер":
                            maps.append(f"{src}\t{href}\t{author}\t{d}")
                        elif size in ("900x600", ""):
                            photos.append(f"{src}\t{href}\t{author}\t{d}")
    (DATA / "day-photos.txt").write_text("".join(x + "\n" for x in photos))
    (DATA / "day-maps.txt").write_text("".join(x + "\n" for x in maps))
    print(f"\nснимков 900×600: {len(photos)} -> data/day-photos.txt; карт тренировок: {len(maps)} -> data/day-maps.txt")


def cmd_profile(path: str) -> None:
    p = parse(fetch(path))
    show(path, p, links=False)
    site = norm(path).split("/")[1]
    posts = [(h, t) for h, t in p["links"] if re.search(r"/\d+/$", h) and "/page/" not in h]
    older = next((h for h, t in p["links"] if t in ("Раньше", "Older")), None)
    if older:
        posts += [(h, t) for h, t in walk_list(older) if re.search(r"/\d+/$", h) and "/page/" not in h]
    docs = fetch_many([h for h, _ in posts])
    out = []
    for (href, when), doc in zip(posts, docs):
        q = parse(doc)
        print(f"  {when}\t{href}\t" + " | ".join(q["paras"][1:2]) + "\t" + " ".join(f"{s} {z}" for s, z in q["imgs"]))
        out += [f"{s}\t{href}\t{when}" for s, _ in q["imgs"]]
    f = DATA / f"profile-{site}-{norm(path).strip('/').split('/')[-1]}.txt"
    f.write_text("".join(x + "\n" for x in out))
    print(f"записей {len(posts)}, картинок {len(out)} -> {f}")


def cmd_forum(code: str) -> None:
    forums = set(sites_of("форум со сливами"))
    for href, title, _ in search_all(code, 500):
        if href.split("/")[1] in forums and code.lower() in title.lower():
            q = parse(fetch(href))
            print(f"{href}\t{q['h1']}\t" + " ".join(s for s, _ in q["imgs"]))


def cmd_search(query: str, n: int) -> None:
    for href, title, snippet in search_all(query, n):
        print(f"{href}\t{title}\t{snippet[:160]}")


def cmd_url(paths: list[str]) -> None:
    print(" ".join(url_of(norm(p)) for p in paths))


def cmd_flight(flight: str, day: str) -> None:
    for site in sites_of("аэропорт"):
        doc = fetch(f"/{site}/tablo/{day}/")
        for row in re.findall(r"<tr>(.*?)</tr>", doc, re.S):
            cells = [html.unescape(TAG.sub("", c)).strip() for c in re.findall(r"<td>(.*?)</td>", row, re.S)]
            if cells and cells[0].replace(" ", "") == flight.replace(" ", ""):
                print(site, day, " | ".join(cells))


def cmd_mask(pattern: str) -> None:
    words = pattern.split()
    rx = re.compile(r"\s+".join(re.escape(w[0]) + r"\S{%d}" % (len(w) - 1) for w in words) + r"$", re.I)
    from common import translit
    for kind, index in (("трекер", "athletes"), ("соцсеть", "lyudi")):
        for site in sites_of(kind):
            for href, name in walk_list(f"/{site}/{index}/"):
                lat = name if name.isascii() else translit(name)
                if rx.match(lat):
                    print(f"{name}\t{href}")


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "sites":
        DATA.mkdir(exist_ok=True)
        cmd_sites(args[0], args[1], args[2] if len(args) > 2 else None)
        return
    if not BASE_FILE.exists():
        sys.exit("сначала: python3 tools/nav.py sites АДРЕС КЛЮЧ")
    {"search": lambda: cmd_search(args[0], int(args[1]) if len(args) > 1 else 50),
     "url": lambda: cmd_url(args), "site": lambda: cmd_site(args[0]), "page": lambda: cmd_page(args[0]),
     "day": lambda: cmd_day(args[0], args[1] if len(args) > 1 else None), "profile": lambda: cmd_profile(args[0]),
     "forum": lambda: cmd_forum(args[0]), "flight": lambda: cmd_flight(args[0], args[1]),
     "mask": lambda: cmd_mask(args[0])}[cmd]()


if __name__ == "__main__":
    main()
