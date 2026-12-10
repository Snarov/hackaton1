"""Шлюз мини-веба (ОВ-8): у каждого сайта свой домен, ключ участника — в заголовке Authorization.

  за nginx (вечер):  python -m generator.gateway МИР --base miniweb.example.org --host 0.0.0.0 --port 9000 \\
                         --workers 4 --keys keys.tsv --accel /_w/
  без nginx (дома):  python -m generator.gateway МИР --base miniweb.localhost --scheme http --port 8090 --keys keys.tsv

Сайт `bagokorp.example` из папки мира живёт по адресу `https://bagokorp.<base>/`. Сайты друг на друга не
ссылаются; на корневом домене `https://<base>/` — поисковик мини-веба: `/?q=слова` — поиск, `/?q=` (пустой
запрос, кнопка «Все сайты») — каталог всех сайтов; `/search` — пустая страница поиска. Индекс строит
generator/search_index.py. Браузер без заголовка Authorization на `https://<base>/` получает главную страницу
(generator/landing.html, без ключа и лимитов): что это за мир и вопрос задания; её кнопка ведёт на `/search`.
Ссылки на страницах шлюз переписывает на лету: `/сайт.example/путь/` -> `/путь/`. Текст страниц и картинки
не трогает: имя сайта в подвале страницы и в адресах на картинках остаётся `сайт.example`.

Каждый запрос — с заголовком `Authorization: Bearer <ключ>`. Ключи — файл ключ<TAB>участник; шлюз
перечитывает его, когда файл меняется, так что новые ключи работают без перезапуска.

Гостевой доступ (раздел ["гость"] в config.toml): человеку в браузере ключ не нужен. Браузер без ключа получает
страницу-проверку; её скрипт делает POST /.mw-guest, и шлюз ставит cookie mwkey с гостевым ключом на домен
мини-веба (все поддомены). Гостевой ключ подписан секретом шлюза, привязан к адресу клиента и живёт сутки; лимиты
у него жёсткие — 1 страница в секунду, картинки отдельно. Выдача ключей ограничена на адрес, и все гости с одного
адреса делят общий лимит («... с адреса» в разделе «гость»): сколько гостевых ключей ни набери, быстрее не станет.
Гостевой ключ принимается только из cookie (в Authorization — только личный) и только с адреса, которому выдан.
Адрес клиента за nginx — X-Real-IP: nginx ставит его сам, затирая присланный клиентом.

Шлюз ведёт себя как настоящий интернет: задержка, иногда сбой 503, частые запросы — 429 с Retry-After,
за напор — блокировка 403 (generator/limits.py, раздел ["сервер"] в config.toml). Лимиты — на ключ.

С --accel картинки отдаёт nginx (заголовок X-Accel-Redirect), шлюз только решает и выдерживает паузу.
С --workers N шлюз запускает N процессов на портах port..port+N-1; nginx раскладывает ключи по ним
(hash $http_authorization), так у каждого ключа один процесс и одни лимиты.

Журнал запросов — ПАПКА-журналов/<ключ>.log: время, код, байты, адрес.
"""

import argparse
import asyncio
import hashlib
import hmac
import html
import multiprocessing
import os
import random
import re
import secrets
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
LANDING = Path(__file__).resolve().parent / "landing.html"
TYPES = {".html": "text/html; charset=utf-8", ".jpg": "image/jpeg", ".png": "image/png"}
IMAGES = {".jpg", ".png", ".gif", ".svg", ".webp", ".ico"}
LINK = re.compile(r'(href|src)="/([a-z0-9-]+)\.example(/[^"]*)?"')
KEY_OK = re.compile(r"[A-Za-z0-9_-]{8,64}")
GUEST_KEY = re.compile(r"g-([0-9a-f]{1,12})-([0-9a-f]{8})-([0-9a-f]{16})")
GUEST_PATH = "/.mw-guest"
COOKIE = "mwkey"
REASON = {200: "OK", 204: "No Content", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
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


class Guests:
    """Гостевые ключи для людей в браузере: выдача по проверке браузера, подпись секретом, лимит выдачи на адрес."""

    CHALLENGE = (
        '<!DOCTYPE html>\n<html lang="ru"><head><meta charset="utf-8"><title>Мини-веб</title></head><body>'
        "<p id=m>Проверяем браузер…</p><noscript><p>Для гостевого доступа нужны JavaScript и cookie. Программам — "
        "личный ключ в заголовке Authorization: Bearer &lt;ключ&gt;.</p></noscript><script>(async()=>{"
        "const m=document.getElementById('m'),t=+sessionStorage.mwTry||0;"
        "if(Date.now()-t<15000){m.textContent='Гостевой ключ не сохранился: разрешите cookie для этого сайта.';return}"
        "sessionStorage.mwTry=Date.now();"
        "let r;try{r=await fetch('" + GUEST_PATH + "',{method:'POST',credentials:'same-origin'})}"
        "catch(e){m.textContent='Сервер не отвечает. Обновите страницу через минуту.';return}"
        "if(r.ok){location.reload();return}"
        # отказ: показываем объяснение сервера; на 429 — отсчёт и сама новая попытка через минуту
        "const s=(await r.text()).trim()||'Гостевой ключ не выдан.';"
        "if(r.status!=429){m.textContent=s;return}"
        "let n=Math.max(60,+r.headers.get('Retry-After')||0);"
        "const tick=()=>{if(n<=0){sessionStorage.removeItem('mwTry');location.reload();return}"
        "m.textContent=s+' Новая попытка через '+n--+' с.';setTimeout(tick,1000)};tick()"
        "})()</script></body></html>\n").encode()
    TOO_MANY_KEYS = ("Гостевой доступ: с вашего адреса за последнюю минуту выдано слишком много гостевых ключей "
                     "(не больше {} в минуту). Попробуйте через минуту.\n")

    def __init__(self, cfg: dict, secret: bytes, base: str, secure: bool):
        self.c, self.secret, self.base, self.secure = cfg, secret, base, secure
        # корзины на адрес: выдача ключей, страницы и картинки всех гостей с этого адреса вместе
        self.ips: dict[str, tuple[float, float]] = {}
        self.pages: dict[str, tuple[float, float]] = {}
        self.images: dict[str, tuple[float, float]] = {}

    def sign(self, body: str) -> str:
        return hmac.new(self.secret, body.encode(), hashlib.sha256).hexdigest()[:16]

    def valid(self, key: str, ip: str) -> bool:
        """Ключ подписан нами, не истёк и выдан этому адресу: чужой или унесённый на другой адрес ключ не годится."""
        m = GUEST_KEY.fullmatch(key)
        if not m:
            return False
        exp, rnd, sig = m.groups()
        return int(exp, 16) > time.time() and hmac.compare_digest(sig, self.sign(f"{exp}-{rnd}-{ip}"))

    def new_key(self, ip: str) -> str:
        exp = f"{int(time.time() + self.c['срок ключа, ч'] * 3600):x}"
        rnd = secrets.token_hex(4)
        return f"g-{exp}-{rnd}-{self.sign(f'{exp}-{rnd}-{ip}')}"

    @staticmethod
    def take(store: dict, ip: str, rate: float, cap: float) -> float:
        """Корзина токенов на адрес: 0 — можно, иначе через сколько секунд."""
        now = time.monotonic()
        if len(store) > 100000:
            store.clear()
        tokens, last = store.get(ip, (cap, now))
        tokens = min(cap, tokens + (now - last) * rate)
        if tokens < 1:
            store[ip] = (tokens, now)
            return (1 - tokens) / rate
        store[ip] = (tokens - 1, now)
        return 0.0

    def allow(self, ip: str) -> float:
        """Можно ли выдать ключ на адрес: 0 — да, иначе через сколько секунд."""
        return self.take(self.ips, ip, self.c["ключей с адреса в минуту"] / 60, self.c["запас ключей с адреса"])

    def admit_ip(self, ip: str, image: bool) -> float:
        """Общий лимит всех гостей с адреса: лишние гостевые ключи скорости не дают. 0 — можно, иначе ждать."""
        if image:
            return self.take(self.images, ip, self.c["картинок в секунду с адреса"], self.c["запас картинок с адреса"])
        return self.take(self.pages, ip, self.c["страниц в секунду с адреса"], self.c["запас страниц с адреса"])

    def issue(self, method: str, h: dict, ip: str, scheme: str) -> tuple[int, dict, bytes]:
        """POST /.mw-guest из скрипта страницы-проверки: браузер сам шлёт Origin, а по HTTPS (и на localhost) ещё
        Sec-Fetch-*. По простому HTTP Sec-Fetch-* браузеры не шлют, поэтому они проверяются, только если пришли."""
        host = h.get("host", "").split(":")[0].lower().rstrip(".")
        if method != "POST":
            return 405, {"Allow": "POST"}, b"Method Not Allowed\n"
        if (h.get("sec-fetch-site", "same-origin") != "same-origin" or h.get("sec-fetch-mode", "cors") != "cors"
                or urllib.parse.urlsplit(h.get("origin", "")).hostname != host
                or not (host == self.base or host.endswith("." + self.base))):
            return 403, {}, "Гостевой ключ выдаётся только браузеру.\n".encode()
        if self.allow(ip):
            # повтор раньше минуты почти наверняка снова получит отказ: просим ровно минуту
            return 429, retry(60), self.TOO_MANY_KEYS.format(self.c["ключей с адреса в минуту"]).encode()
        age = int(self.c["срок ключа, ч"] * 3600)
        cookie = (f"{COOKIE}={self.new_key(ip)}; Domain={self.base}; Path=/; Max-Age={age}; HttpOnly; SameSite=Lax"
                  + ("; Secure" if self.secure else ""))
        return 204, {"Set-Cookie": cookie, "Cache-Control": "no-store"}, b""

    @staticmethod
    def slow_page(code: int, wait: float, text: str = "") -> bytes:
        """Ответ гостю в браузере на 429/403: страница сама обновится, когда можно."""
        sec = max(1, int(wait + 0.999))
        text = text or ("Гостевой доступ: не чаще 1 страницы в секунду." if code == 429
                        else "Слишком много запросов: гостевой доступ приостановлен.")
        return (f'<!DOCTYPE html>\n<html lang="ru"><head><meta charset="utf-8"><meta http-equiv="refresh" '
                f'content="{sec}"><title>Подождите</title></head><body><p>{text} Страница обновится через {sec} с.</p>'
                "</body></html>\n").encode()


def wants_html(h: dict) -> bool:
    return "text/html" in h.get("accept", "")


def client_ip(h: dict, peer: str) -> str:
    """Адрес клиента. За nginx (соединение с этой машины) — X-Real-IP: nginx ставит его сам из адреса соединения,
    затирая присланный клиентом. Без nginx — адрес соединения."""
    return h.get("x-real-ip", peer) if peer in ("127.0.0.1", "::1") else peer


def cookie_key(h: dict) -> str:
    for part in h.get("cookie", "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE:
            return v.strip()
    return ""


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
        self.catalog_rows: list | None = None

    def catalog(self) -> list:
        """Все сайты в случайном порядке, одном и том же между запросами и перезапусками: листать каталог можно."""
        if self.catalog_rows is None:
            rows = self.db().execute("SELECT slug, title, descr FROM sites ORDER BY slug").fetchall()
            random.Random(0).shuffle(rows)
            self.catalog_rows = rows
        return self.catalog_rows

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
        if words:
            return self.found(db, q, p, words)
        catalog = self.catalog()
        n = len(catalog)
        rows = catalog[(p - 1) * self.PER_CATALOG:p * self.PER_CATALOG]
        items = [(self.origin.format(s) + "/", t, html.escape(d)) for s, t, d in rows]
        return self.wrap(q, self.results(f"Все сайты: {n}", items, (p - 1) * self.PER_CATALOG,
                                         q, p, n > p * self.PER_CATALOG))

    # --- поиск по близости слов ---
    # Запрос «примитивного поисковика»: каждое слово запроса раскрывается в группу вариантов —
    #   само слово; основа слова (отрезано окончание) как префикс: отель -> отел* -> отели, отеля;
    #   слова словаря индекса на расстоянии правки 1–2 (опечатки): рыболка -> рыбалка;
    #   синонимы, в том числе русский <-> английский: отель -> гостиниц*, hotel*.
    # Страница подходит, если в ней есть вариант каждого слова (И); если таких нет — хоть одного (ИЛИ).

    ENDINGS_RU = sorted("""а я о е ы и у ю ь й ая яя ое ее ые ие ый ий ой ей ом ем ам ям ах ях ов ев ью ия ии ию
        ами ями ого его ому ему ыми ими ией ием иях иями ать ять ить еть ться ет ют ит ат ят ал ала али ило ил ила
        или ешь ишь ете ите""".split(), key=len, reverse=True)
    ENDINGS_EN = ("ies", "ing", "ed", "es", "s")
    SYNONYMS = [s.split() for s in (
        "отель гостиница хостел hotel hostel", "аэропорт airport", "рейс flight", "самолет airplane plane",
        "погода weather", "работа вакансия job vacancy", "ресторан кафе restaurant cafe", "завтрак breakfast",
        "фото фотография снимок photo", "бег пробежка забег run running", "ветеринар ветклиника vet",
        "школа school", "клуб club", "форум forum", "газета новости news", "контакты contacts",
        "адрес address", "путешествие поездка travel trip", "билет ticket", "конференция conference",
        "библиотека library", "город city", "номер room", "телефон phone", "выгрузка дамп база dump",
        "бронирование бронь booking", "файл file", "трекер tracker", "сотрудник employee staff")]

    TRANSLIT = str.maketrans({a: b for a, b in zip(
        "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
        "a b v g d e e zh z i i k l m n o p r s t u f kh ts ch sh shch  y  e iu ia".split(" "))})

    def stem(self, w: str) -> str:
        if len(w) <= 4 or w.isdigit():
            return w
        ends = self.ENDINGS_EN if w.isascii() else self.ENDINGS_RU
        for e in ends:
            if w.endswith(e) and len(w) - len(e) >= 4 - (len(w) <= 5):
                return w[:-len(e)]
        return w

    def vocab(self, db: sqlite3.Connection) -> dict:
        """Словарь индекса: слово -> число страниц, и триграммы -> слова (для опечаток). Один раз на поток."""
        v = getattr(self.local, "vocab", None)
        if v is None:
            db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.vocab USING fts5vocab(main, pages, row)")
            terms = dict(db.execute("SELECT term, doc FROM temp.vocab"))
            grams: dict[str, list[str]] = {}
            for t in terms:
                if len(t) >= 4 and not t.isdigit():
                    for g in self.trigrams(t):
                        grams.setdefault(g, []).append(t)
            v = self.local.vocab = (terms, grams)
        return v

    @staticmethod
    def trigrams(w: str) -> set:
        w = f" {w} "
        return {w[i:i + 3] for i in range(len(w) - 2)}

    @staticmethod
    def distance(a: str, b: str, limit: int) -> int:
        if abs(len(a) - len(b)) > limit:
            return limit + 1
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
            if min(cur) > limit:
                return limit + 1
            prev = cur
        return prev[-1]

    def typos(self, db: sqlite3.Connection, w: str) -> list[str]:
        """Слова словаря, похожие на w с точностью до опечатки, самые частые первыми."""
        if len(w) < 5 or w.isdigit():
            return []
        terms, grams = self.vocab(db)
        limit = 1 if len(w) < 8 else 2
        mine = self.trigrams(w)
        seen: dict[str, int] = {}
        for g in mine:
            for t in grams.get(g, ()):
                seen[t] = seen.get(t, 0) + 1
        near = [t for t, k in seen.items() if t != w and k >= len(mine) // 3
                and self.distance(w, t, limit) <= limit]
        return sorted(near, key=lambda t: -terms[t])[:6]

    def variants(self, db: sqlite3.Connection, w: str) -> str:
        """FTS5-выражение для одного слова запроса: (слово OR основа* OR опечатки OR синонимы*)."""
        out = {f'"{w}"'}
        s = self.stem(w)
        if len(s) >= 3 and not s.isdigit():
            out.add(f'"{s}"*')
        for t in self.typos(db, w):
            out.add(f'"{self.stem(t)}"*' if len(self.stem(t)) >= 4 else f'"{t}"')
        lat = s.translate(self.TRANSLIT)
        if lat != s and len(lat) >= 4:          # дубае -> duba* -> Dubai: латинские названия русскими буквами
            out.add(f'"{lat}"*')
        for group in self.SYNONYMS:
            if any(self.stem(x) == s or x == w for x in group):
                out.update(f'"{self.stem(x)}"*' if len(self.stem(x)) >= 3 else f'"{x}"' for x in group)
        return "(" + " OR ".join(sorted(out)) + ")"

    def found(self, db: sqlite3.Connection, q: str, p: int, words: list[str]) -> bytes:
        long = [w for w in dict.fromkeys(words) if len(w) > 2 or w.isdigit()]
        groups = [self.variants(db, w) for w in (long or dict.fromkeys(words))]   # предлоги и союзы не ищем
        note = ""
        match = " AND ".join(groups)
        n = db.execute("SELECT count(*) FROM pages WHERE pages MATCH ?", (match,)).fetchone()[0]
        if n == 0 and len(groups) > 1:
            match = " OR ".join(groups)
            n = db.execute("SELECT count(*) FROM pages WHERE pages MATCH ?", (match,)).fetchone()[0]
            if n:
                note = "<p class=n>Страниц со всеми словами нет. Показаны страницы, где есть часть слов.</p>"
        rows = db.execute(
            "SELECT site, path, title, site_title, snippet(pages, 4, char(2), char(3), '…', 24) FROM pages "
            "WHERE pages MATCH ? ORDER BY bm25(pages, 0, 0, 8.0, 4.0, 1.0) LIMIT ? OFFSET ?",
            (match, self.PER_PAGE, (p - 1) * self.PER_PAGE)).fetchall()
        items = []
        for site, path, title, site_title, snip in rows:
            head = title if title == site_title or not site_title else f"{title} — {site_title}"
            snip = html.escape(snip).replace("\x02", "<b>").replace("\x03", "</b>")
            items.append((self.origin.format(site[:-len(".example")]) + path, head, snip))
        return self.wrap(q, note + self.results(f"Найдено: {n}", items, (p - 1) * self.PER_PAGE, q, p, n > p * self.PER_PAGE))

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
        self.scheme = a.scheme
        self.guests = Guests(a.guest_cfg, a.guest_secret, self.base, a.scheme == "https") if a.guest_cfg else None
        g = a.guest_cfg or {}
        # лимиты гостя: как у личного ключа, кроме того, что задано в разделе ["гость"]; страницы — своя корзина
        self.guest_cfg = {**cfg, **g, **(g and {
            "запросов в секунду": g["страниц в секунду"], "запас запросов": g["запас страниц"]})}
        self.logs = Path(a.logs or self.root.parent / "gateway-logs")
        self.logs.mkdir(parents=True, exist_ok=True)
        self.limits: dict[str, Limits] = {}
        self.guest_logs: dict[str, object] = {}
        self.sites = {d[:-len(".example")] for d in os.listdir(self.root) if d.endswith(".example")}
        index = Path(a.index) if a.index else self.root / ".search.sqlite"
        self.search = Search(index, self.origin) if index.exists() else None
        self.landing = LANDING.read_bytes() if LANDING.exists() else None

    def guest_log(self, ip: str):
        """Журнал гостей одного адреса: guest-<адрес>.log, строки «гостевой ключ, время, код, байты, адрес»."""
        f = self.guest_logs.get(ip)
        if f is None:
            if len(self.guest_logs) > 2000:
                for old in self.guest_logs.values():
                    old.close()
                self.guest_logs.clear()
            name = re.sub(r"[^0-9A-Za-z.]", "_", ip) or "unknown"
            f = self.guest_logs[ip] = (self.logs / f"guest-{name}.log").open("a", buffering=1)
        return f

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

    async def respond(self, method: str, target: str, h: dict, peer: str = "") -> tuple[int, dict, bytes, str]:
        """(код, заголовки, тело, ключ для журнала)."""
        path = urllib.parse.unquote(urllib.parse.urlsplit(target).path)
        ip = client_ip(h, peer)
        if self.guests and path == GUEST_PATH:
            return *self.guests.issue(method, h, ip, self.scheme), ""
        auth = h.get("authorization", "")
        # главная страница: человеку в браузере, без ключа и лимитов; программе с ключом корень — поисковик
        if self.landing and not auth and target == "/" and method in ("GET", "HEAD") \
                and self.site_of(h.get("host", "")) == "":
            return 200, {"Content-Type": TYPES[".html"], "Cache-Control": "no-cache"}, self.landing, ""
        key = auth[7:].strip() if auth[:7].lower() == "bearer " else "" if auth else cookie_key(h)
        guest = False
        if not KEY_OK.fullmatch(key) or key not in self.keys:
            # гостевой ключ — только из cookie (не из Authorization) и только с адреса, которому выдан
            guest = bool(self.guests) and not auth and self.guests.valid(key, ip)
            if not guest:
                if self.guests and wants_html(h) and method in ("GET", "HEAD"):
                    return 401, {"WWW-Authenticate": 'Bearer realm="miniweb"', "Content-Type": TYPES[".html"],
                                 "Cache-Control": "no-store"}, self.guests.CHALLENGE, ""
                return 401, {"WWW-Authenticate": 'Bearer realm="miniweb"'}, \
                    "Нужен личный ключ: заголовок Authorization: Bearer <ключ>\n".encode(), ""
        image = Path(path).suffix.lower() in IMAGES
        if guest:
            # сначала общий лимит адреса: сколько гостевых ключей ни набери, с адреса быстрее не станет
            wait = self.guests.admit_ip(ip, image)
            if wait:
                text = "С вашего адреса слишком много гостевых запросов."
                if wants_html(h):
                    return 429, {**retry(wait), "Content-Type": TYPES[".html"]}, Guests.slow_page(429, wait, text), key
                return 429, retry(wait), (text + "\n").encode(), key
        lim = self.limits.get(key)
        if lim is None:
            # журнал гостя — один на адрес (guest-<адрес>.log, пишет serve), а не файл на каждый гостевой ключ
            lim = self.limits[key] = Limits(self.guest_cfg, None) if guest else \
                Limits(self.cfg, self.logs / f"{key}.log")
        code, wait = lim.admit(image=image)
        if code and guest and wants_html(h):
            return code, {**retry(wait), "Content-Type": TYPES[".html"]}, Guests.slow_page(code, wait), key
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
            parts = [p for p in path.split("/") if p]
            if site is None or any(p in ("..", ".") or p.startswith(".") or "\0" in p for p in parts):
                return 404, {}, b"Not Found\n", key
            if site == "":
                if parts not in ([], ["search"]) or self.search is None:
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
        peer = (writer.get_extra_info("peername") or ("",))[0]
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
                code, extra, body, key = await self.respond(method, target, h, peer)
                out = [f"HTTP/1.1 {code} {REASON.get(code, '')}"]
                extra.setdefault("Content-Type", "text/plain; charset=utf-8")
                sent = int(extra.pop("X-Size", len(body)))
                out += [f"{k}: {v}" for k, v in extra.items()]
                out += [f"Content-Length: {len(body)}", "Connection: " + ("keep-alive" if keep else "close"), "", ""]
                writer.write("\r\n".join(out).encode("latin-1") + (body if method != "HEAD" else b""))
                await writer.drain()
                line = f"{time.time():.2f}\t{code}\t{sent}\t{h.get('host', '')}{target}\n"
                lim = self.limits.get(key) if key else None
                if lim and lim.log:
                    lim.log.write(line)
                elif key.startswith("g-"):
                    self.guest_log(client_ip(h, peer)).write(key + "\t" + line)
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
              f"поисковик {'есть' if gw.search else 'НЕТ: нет индекса'}, "
              f"гости {'да' if gw.guests else 'нет'}", flush=True)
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
    ap.add_argument("--no-guests", action="store_true", help="без гостевого доступа из браузера")
    a = ap.parse_args()
    with open(a.config, "rb") as f:
        full = tomllib.load(f)
    cfg = full["сервер"]
    a.guest_cfg = None if a.no_guests else full.get("гость")
    # секрет подписи гостевых ключей: общий у всех процессов; после перезапуска браузер просто получит новый ключ
    a.guest_secret = os.environ.get("GUEST_SECRET", "").encode() or secrets.token_bytes(32)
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
