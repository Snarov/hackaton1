"""Сервер мини-веба с замедлялками (ОВ-8).

  калибровка:  python -m generator.serve ПАПКА --port 8771 [--port 8772 ...]   у каждого порта свои лимиты
  участникам:  python -m generator.serve ПАПКА --port 8080 --host 0.0.0.0 --keys ключи.tsv
               адрес участника — https://<ключ>.<домен>/ ; лимиты у каждого ключа свои

Ведёт себя как настоящий интернет: ответ приходит с задержкой, иногда сбой (503), частые запросы
ограничиваются (429 с Retry-After), за упорство — временная блокировка (403). Картинки идут
через узкую полосу. Скачать мини-веб целиком можно, но долго: страницы — около 20 минут,
картинки — около часа. Кто качает только нужное, тратит минуты.

Лимиты считаются на личный ключ. Ключ — первая часть имени хоста: <ключ>.miniweb.<домен>, так любой
агент и любая программа просто ходят по адресу, а ссылки на страницах (/сайт/путь/) работают как есть.
Ключи — файл ключ<TAB>участник. В калибровке ключ — порт. Параметры — раздел ["сервер"] в config.toml.
Журнал запросов — ПАПКА-журналов/<ключ или порт>.log.
"""

import argparse
import math
import random
import threading
import time
import urllib.parse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .world import load_config

TYPES = {".html": "text/html; charset=utf-8", ".jpg": "image/jpeg", ".png": "image/png"}


class Limits:
    """Состояние одного ключа: запросы в полёте, корзина запросов, полоса картинок, отказы, блокировка."""

    def __init__(self, cfg: dict, log: Path):
        self.c = cfg
        self.lock = threading.Lock()
        self.flying = 0
        self.tokens = float(cfg["запас запросов"])
        self.last = time.monotonic()
        self.band_free = 0.0
        self.strikes: deque[float] = deque()
        self.banned_until = 0.0
        self.bans = 0
        self.log = log.open("a", buffering=1)
        self.rng = random.Random()

    def admit(self) -> tuple[int, float]:
        """Пускать ли запрос: (0, 0) — да; иначе (код, через сколько секунд повторить)."""
        c = self.c
        with self.lock:
            now = time.monotonic()
            if now < self.banned_until:
                return 403, self.banned_until - now
            self.tokens = min(c["запас запросов"], self.tokens + (now - self.last) * c["запросов в секунду"])
            self.last = now
            if self.flying >= c["одновременных запросов"]:
                return self._strike(now, 1.0)
            if self.tokens < 1:
                return self._strike(now, (1 - self.tokens) / c["запросов в секунду"])
            self.tokens -= 1
            self.flying += 1
            return 0, 0.0

    def _strike(self, now: float, wait: float) -> tuple[int, float]:
        c = self.c
        self.strikes.append(now)
        while self.strikes and self.strikes[0] < now - 10:
            self.strikes.popleft()
        if len(self.strikes) >= c["отказов до блокировки"]:
            self.bans += 1
            self.strikes.clear()
            self.banned_until = now + min(600, c["блокировка, с"] * 2 ** (self.bans - 1))
            return 403, self.banned_until - now
        return 429, wait

    def done(self) -> None:
        with self.lock:
            self.flying -= 1

    def bandwidth(self, size: int) -> float:
        """Когда закончится передача картинки: полоса общая на все запросы ключа."""
        with self.lock:
            now = time.monotonic()
            start = max(now, self.band_free)
            self.band_free = start + size / (self.c["полоса картинок, КБ/с"] * 1024)
            return self.band_free - now


def handler(root: Path, limits_for):
    """limits_for(запрос) -> Limits или None, если ключ не узнан."""

    class H(BaseHTTPRequestHandler):
        server_version = "miniweb"
        sys_version = ""

        def log_message(self, *args) -> None:
            pass

        lim: Limits | None = None

        def _send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8", wait: float = 0) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            if wait:
                self.send_header("Retry-After", str(max(1, math.ceil(wait))))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            if self.lim:
                self.lim.log.write(f"{time.time():.2f}\t{code}\t{len(body)}\t{self.path}\n")

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            self.lim = lim = limits_for(self)
            if lim is None:
                return self._send(403, "Нужен личный ключ: адрес вида https://<ключ>.<домен>/\n".encode())
            code, wait = lim.admit()
            if code == 403:
                return self._send(403, "Доступ ограничен: слишком много запросов. Повторите позже.\n".encode(), wait=wait)
            if code == 429:
                return self._send(429, "Too Many Requests\n".encode(), wait=wait)
            try:
                self._serve()
            finally:
                lim.done()

        def _serve(self) -> None:
            lim = self.lim
            c = lim.c
            lo, hi = c["задержка ответа, мс"]
            delay = lim.rng.uniform(lo, hi) / 1000
            if lim.rng.random() < c["доля медленных ответов"]:
                delay += lim.rng.uniform(1, 3)
            time.sleep(delay)
            if lim.rng.random() < c["доля сбоев"]:
                return self._send(503, "Service Unavailable\n".encode(), wait=1)
            rel = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).lstrip("/")
            f = (root / rel).resolve()
            if root not in f.parents and f != root:
                return self._send(404, b"Not Found\n")
            if f.is_dir():
                f = f / "index.html"
            if not f.is_file() or f.name.startswith("."):
                return self._send(404, b"Not Found\n")
            body = f.read_bytes()
            if f.suffix != ".html":
                time.sleep(lim.bandwidth(len(body)))
            self._send(200, body, TYPES.get(f.suffix, "application/octet-stream"))

    return H


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m generator.serve")
    ap.add_argument("root", help="папка собранного мини-веба")
    ap.add_argument("--port", type=int, action="append", required=True, help="порт; без --keys у каждого порта свои лимиты")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--keys", help="файл ключ<TAB>участник: лимиты на личный ключ из имени хоста")
    ap.add_argument("--logs", default=None, help="папка журналов, по умолчанию рядом с мини-вебом")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    cfg = load_config()["сервер"]
    logs = Path(args.logs or root.parent / "serve-logs")
    logs.mkdir(parents=True, exist_ok=True)
    servers = []
    if args.keys:
        known = {ln.split("\t")[0].strip().lower() for ln in Path(args.keys).read_text().splitlines()
                 if ln.strip() and not ln.startswith("#")}
        per_key: dict[str, Limits] = {}
        lock = threading.Lock()

        def by_key(req) -> Limits | None:
            key = (req.headers.get("Host") or "").split(":")[0].split(".")[0].lower()
            if key not in known:
                return None
            with lock:
                if key not in per_key:
                    per_key[key] = Limits(cfg, logs / f"{key}.log")
                return per_key[key]

        for port in args.port:
            servers.append(ThreadingHTTPServer((args.host, port), handler(root, by_key)))
        print(f"мини-веб {root}: ключей {len(known)}, порт {args.port}; адрес участника — http://<ключ>.<домен>:<порт>/",
              flush=True)
    else:
        for port in args.port:
            lim = Limits(cfg, logs / f"{port}.log")
            servers.append(ThreadingHTTPServer((args.host, port), handler(root, lambda req, lim=lim: lim)))
            print(f"мини-веб {root} на http://{args.host}:{port}/", flush=True)
    for srv in servers:
        srv.daemon_threads = True
        srv.request_queue_size = 256
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
