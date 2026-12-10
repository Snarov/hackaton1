"""Шлюз мини-веба (ОВ-8): у каждого сайта свой домен, ключ участника — в заголовке Authorization.

  за nginx (вечер):  python -m generator.gateway МИР --base miniweb.example.org --host 0.0.0.0 --port 9000 \\
                         --workers 4 --keys keys.tsv --accel /_w/
  без nginx (дома):  python -m generator.gateway МИР --base miniweb.localhost --scheme http --port 8090 --keys keys.tsv

Сайт `bagokorp.example` из папки мира живёт по адресу `https://bagokorp.<base>/`. Сайты друг на друга не
ссылаются; на корневом домене `https://<base>/` — поисковик мини-веба: `/?q=слова` — поиск, `/?q=` (пустой
запрос, кнопка «Все сайты») — каталог всех сайтов. Индекс строит generator/search_index.py.
Ссылки на страницах шлюз переписывает на лету: `/сайт.example/путь/` -> `/путь/`. Текст страниц и картинки
не трогает: имя сайта в подвале страницы и в адресах на картинках остаётся `сайт.example`.

Каждый запрос — с заголовком `Authorization: Bearer <ключ>`. Ключи — файл ключ<TAB>участник; шлюз
перечитывает его, когда файл меняется, так что новые ключи работают без перезапуска.

Шлюз ведёт себя как настоящий интернет: задержка, иногда сбой 503, частые запросы — 429 с Retry-After,
за напор — блокировка 403 (generator/limits.py, раздел ["сервер"] в config.toml). Лимиты — на ключ.

С --accel картинки отдаёт nginx (заголовок X-Accel-Redirect), шлюз только решает и выдерживает паузу.
С --workers N шлюз запускает N процессов на портах port..port+N-1; nginx раскладывает ключи по ним
(hash $http_authorization), так у каждого ключа один процесс и одни лимиты.

Журнал запросов — ПАПКА-журналов/<ключ>.log: время, код, байты, адрес.
"""

import argparse
import asyncio
import html
import multiprocessing
import os
import re
import sqlite3
import sys
import threading
import time
import tomllib
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .limits import Limits

CONFIG = Path(__file__).resolve().parent.parent / "config.toml"
TYPES = {".html": "text/html; charset=utf-8", ".jpg": "image/jpeg", ".png": "image/png"}
LINK = re.compile(r'(href|src)="/([a-z0-9-]+)\.example(/[^"]*)?"')
KEY_OK = re.compile(r"[A-Za-z0-9_-]{8,64}")
REASON = {200: "OK", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
          429: "Too Many Requests", 503: "Service Unavailable"}


class Keys:
    """Ключи из файла; файл перечитывается при изменении, не чаще раза в 5 секунд."""

    def __init__(self, path: Path):
        self.path, self.mtime, self.checked, self.keys = path, -1.0, 0.0, set()

    def __contains__(self, key: str) -> bool:
        now = time.monotonic()
        if now - self.checked > 5:
            self.checked = now
            m = self.path.stat().st_mtime
            if m != self.mtime:
                self.mtime = m
                self.keys = {ln.split("\t")[0].strip() for ln in self.path.read_text().splitlines()
                             if ln.strip() and not ln.startswith("#")}
        return key in self.keys


class Search:
    """Поисковик на корневом домене: поиск по словам и каталог сайтов (индекс — generator/search_index.py)."""

    PER_PAGE, PER_CATALOG, MAX_WORDS = 20, 100, 12
    STYLE = ("body{margin:0;font-family:Arial,sans-serif;color:#222}header{padding:16px 24px;background:#f3f3f3;"
             "border-bottom:1px solid #ddd}header b{font-size:1.4em;margin-right:16px}input{width:420px;padding:6px}"
             "button{padding:6px 14px}main{max-width:820px;margin:16px 24px}li{margin:0 0 14px}"
             ".u{color:#1a7f37;font-size:.85em}.n{color:#666}")

    def __init__(self, path: Path, origin: str):
        self.path, self.origin = path, origin
        self.local = threading.local()
        self.pool = ThreadPoolExecutor(2)

    def db(self) -> sqlite3.Connection:
        c = getattr(self.local, "db", None)
        if c is None:
            c = self.local.db = sqlite3.connect(f"file:{self.path}?mode=ro&immutable=1", uri=True)
        return c

    async def page(self, query: str) -> bytes:
        return await asyncio.get_running_loop().run_in_executor(self.pool, self._page, query)

    def _page(self, query: str) -> bytes:
        qs = urllib.parse.parse_qs(query, keep_blank_values=True)
        q = qs.get("q", [None])[0]
        try:
            p = max(1, min(10000, int(qs.get("p", ["1"])[0])))
        except ValueError:
            p = 1
        if q is None:
            return self.wrap("", "<p class=n>Поиск по мини-вебу. Пустой запрос — все сайты.</p>")
        words = re.findall(r"\w+", q.replace("ё", "е").replace("Ё", "Е").lower())[:self.MAX_WORDS]
        db = self.db()
        if not words:
            n = db.execute("SELECT count(*) FROM sites").fetchone()[0]
            rows = db.execute("SELECT slug, title, descr FROM sites ORDER BY slug LIMIT ? OFFSET ?",
                              (self.PER_CATALOG, (p - 1) * self.PER_CATALOG)).fetchall()
            items = [(self.origin.format(s) + "/", t, html.escape(d)) for s, t, d in rows]
            return self.wrap(q, self.results(f"Все сайты: {n}", items, (p - 1) * self.PER_CATALOG,
                                             q, p, n > p * self.PER_CATALOG))
        match = " ".join(f'"{w}"' for w in words)
        n = db.execute("SELECT count(*) FROM pages WHERE pages MATCH ?", (match,)).fetchone()[0]
        rows = db.execute(
            "SELECT site, path, title, site_title, snippet(pages, 4, char(2), char(3), '…', 24) FROM pages "
            "WHERE pages MATCH ? ORDER BY bm25(pages, 0, 0, 8.0, 4.0, 1.0) LIMIT ? OFFSET ?",
            (match, self.PER_PAGE, (p - 1) * self.PER_PAGE)).fetchall()
        items = []
        for site, path, title, site_title, snip in rows:
            head = title if title == site_title or not site_title else f"{title} — {site_title}"
            snip = html.escape(snip).replace("\x02", "<b>").replace("\x03", "</b>")
            items.append((self.origin.format(site[:-len(".example")]) + path, head, snip))
        return self.wrap(q, self.results(f"Найдено: {n}", items, (p - 1) * self.PER_PAGE, q, p, n > p * self.PER_PAGE))

    def results(self, total: str, items: list, start: int, q: str, p: int, more: bool) -> str:
        out = [f"<p class=n>{total}</p>", f'<ol start="{start + 1}">']
        for url, head, text in items:
            out.append(f'<li><a href="{html.escape(url)}">{html.escape(head)}</a><br>'
                       f'<span class=u>{html.escape(url)}</span><br>{text}</li>')
        out.append("</ol>")
        nav = []
        if p > 1:
            nav.append(f'<a href="/?{urllib.parse.urlencode({"q": q, "p": p - 1})}">Назад</a>')
        if more:
            nav.append(f'<a href="/?{urllib.parse.urlencode({"q": q, "p": p + 1})}">Дальше</a>')
        if nav:
            out.append("<p>" + " · ".join(nav) + "</p>")
        return "\n".join(out)

    def wrap(self, q: str, body: str) -> bytes:
        title = f"{html.escape(q)} — Поиск" if q else "Поиск"
        return (f'<!DOCTYPE html>\n<html lang="ru"><head><meta charset="utf-8"><title>{title}</title>'
                f"<style>{self.STYLE}</style></head>\n<body><header><b>Поиск</b>"
                f'<form action="/" method="get" style="display:inline"><input name="q" value="{html.escape(q or "")}"> '
                f'<button>Найти</button></form> <a href="/?q=">Все сайты</a></header>\n<main>{body}</main></body></html>\n'
                ).encode()


class Gateway:
    def __init__(self, a, cfg: dict):
        self.root = Path(a.root).resolve()
        self.base = a.base.lower()
        port = f":{a.public_port}" if a.public_port else ""
        self.origin = f"{a.scheme}://{{}}.{self.base}{port}"
        self.accel = a.accel
        self.cfg = cfg
        self.keys = Keys(Path(a.keys))
        self.logs = Path(a.logs or self.root.parent / "gateway-logs")
        self.logs.mkdir(parents=True, exist_ok=True)
        self.limits: dict[str, Limits] = {}
        self.sites = {d[:-len(".example")] for d in os.listdir(self.root) if d.endswith(".example")}
        index = Path(a.index) if a.index else self.root / ".search.sqlite"
        self.search = Search(index, self.origin) if index.exists() else None

    # --- адреса ---

    def site_of(self, host: str) -> str | None:
        """Папка сайта по имени хоста; "" — корень мини-веба; None — такого сайта нет."""
        host = host.split(":")[0].lower().rstrip(".")
        if host == self.base:
            return ""
        label, dot, rest = host.partition(".")
        if dot and rest == self.base and label in self.sites:
            return f"{label}.example"
        return None

    def rewrite(self, doc: str, site: str) -> str:
        own = site[:-len(".example")] if site else None

        def sub(m: re.Match) -> str:
            attr, slug, rest = m.group(1), m.group(2), m.group(3) or "/"
            return f'{attr}="{rest}"' if slug == own else f'{attr}="{self.origin.format(slug)}{rest}"'

        return LINK.sub(sub, doc)

    # --- ответ ---

    async def respond(self, method: str, target: str, h: dict) -> tuple[int, dict, bytes, str]:
        """(код, заголовки, тело, ключ для журнала)."""
        auth = h.get("authorization", "")
        key = auth[7:].strip() if auth[:7].lower() == "bearer " else ""
        if not KEY_OK.fullmatch(key) or key not in self.keys:
            return 401, {"WWW-Authenticate": 'Bearer realm="miniweb"'}, \
                "Нужен личный ключ: заголовок Authorization: Bearer <ключ>\n".encode(), ""
        lim = self.limits.get(key)
        if lim is None:
            lim = self.limits[key] = Limits(self.cfg, self.logs / f"{key}.log")
        code, wait = lim.admit()
        if code == 403:
            return 403, retry(wait), "Доступ ограничен: слишком много запросов. Повторите позже.\n".encode(), key
        if code == 429:
            return 429, retry(wait), b"Too Many Requests\n", key
        try:
            await asyncio.sleep(lim.delay())
            if lim.fails():
                return 503, retry(1), b"Service Unavailable\n", key
            if method not in ("GET", "HEAD"):
                return 405, {"Allow": "GET, HEAD"}, b"Method Not Allowed\n", key
            site = self.site_of(h.get("host", ""))
            path = urllib.parse.unquote(urllib.parse.urlsplit(target).path)
            parts = [p for p in path.split("/") if p]
            if site is None or any(p in ("..", ".") or p.startswith(".") or "\0" in p for p in parts):
                return 404, {}, b"Not Found\n", key
            if site == "":
                if parts or self.search is None:
                    return 404, {}, b"Not Found\n", key
                body = await self.search.page(urllib.parse.urlsplit(target).query)
                return 200, {"Content-Type": TYPES[".html"]}, body, key
            rel = "/".join(([site] if site else []) + parts)
            f = self.root / rel
            if f.is_dir():
                f, rel = f / "index.html", (rel + "/index.html").lstrip("/")
            if not f.is_file():
                return 404, {}, b"Not Found\n", key
            if f.suffix == ".html":
                body = self.rewrite(f.read_text("utf-8"), site).encode()
                return 200, {"Content-Type": TYPES[".html"]}, body, key
            size = f.stat().st_size
            await asyncio.sleep(lim.bandwidth(size))
            ctype = TYPES.get(f.suffix, "application/octet-stream")
            if self.accel:
                return 200, {"X-Accel-Redirect": self.accel + urllib.parse.quote(rel), "Content-Type": ctype,
                             "X-Size": str(size)}, b"", key
            return 200, {"Content-Type": ctype}, f.read_bytes(), key
        finally:
            lim.done()

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                try:
                    head = await reader.readuntil(b"\r\n\r\n")
                except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
                    return
                lines = head.decode("latin-1").split("\r\n")
                try:
                    method, target, version = lines[0].split(" ", 2)
                except ValueError:
                    return
                h = {}
                for ln in lines[1:]:
                    k, sep, v = ln.partition(":")
                    if sep:
                        h[k.strip().lower()] = v.strip()
                if int(h.get("content-length") or 0):
                    await reader.readexactly(int(h["content-length"]))
                conn = h.get("connection", "").lower()
                keep = conn != "close" if version == "HTTP/1.1" else conn == "keep-alive"
                code, extra, body, key = await self.respond(method, target, h)
                out = [f"HTTP/1.1 {code} {REASON.get(code, '')}"]
                extra.setdefault("Content-Type", "text/plain; charset=utf-8")
                sent = int(extra.pop("X-Size", len(body)))
                out += [f"{k}: {v}" for k, v in extra.items()]
                out += [f"Content-Length: {len(body)}", "Connection: " + ("keep-alive" if keep else "close"), "", ""]
                writer.write("\r\n".join(out).encode("latin-1") + (body if method != "HEAD" else b""))
                await writer.drain()
                lim = self.limits.get(key) if key else None
                if lim and lim.log:
                    lim.log.write(f"{time.time():.2f}\t{code}\t{sent}\t{h.get('host', '')}{target}\n")
                if not keep:
                    return
        except ConnectionError:
            pass
        finally:
            writer.close()


def retry(wait: float) -> dict:
    return {"Retry-After": str(max(1, int(wait + 0.999)))}


def run_worker(a, cfg: dict, port: int) -> None:
    gw = Gateway(a, cfg)

    async def main() -> None:
        srv = await asyncio.start_server(gw.serve, a.host, port, backlog=4096, limit=65536)
        print(f"шлюз мини-веба: {a.host}:{port}, сайтов {len(gw.sites)}, адреса {gw.origin.format('<сайт>')}, "
              f"поисковик {'есть' if gw.search else 'НЕТ: нет индекса'}", flush=True)
        async with srv:
            await srv.serve_forever()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m generator.gateway")
    ap.add_argument("root", help="папка собранного мини-веба")
    ap.add_argument("--base", required=True, help="домен мини-веба: сайт x.example живёт на x.<base>")
    ap.add_argument("--scheme", default="https", help="схема адресов в ссылках")
    ap.add_argument("--public-port", type=int, help="порт в ссылках, если не 80/443")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--workers", type=int, default=1, help="процессов; больше одного — только за nginx")
    ap.add_argument("--keys", required=True, help="файл ключ<TAB>участник")
    ap.add_argument("--accel", help="префикс X-Accel-Redirect: картинки отдаёт nginx")
    ap.add_argument("--logs", help="папка журналов, по умолчанию рядом с мини-вебом")
    ap.add_argument("--index", help="индекс поисковика, по умолчанию МИР/.search.sqlite")
    ap.add_argument("--config", default=str(CONFIG))
    a = ap.parse_args()
    with open(a.config, "rb") as f:
        cfg = tomllib.load(f)["сервер"]
    if a.workers == 1:
        return run_worker(a, cfg, a.port)
    procs = [multiprocessing.Process(target=run_worker, args=(a, cfg, a.port + i), daemon=True)
             for i in range(a.workers)]
    for p in procs:
        p.start()
    try:
        for p in procs:
            p.join()
    except KeyboardInterrupt:
        pass
    sys.exit(1)


if __name__ == "__main__":
    main()
