"""Нагрузочный тест мини-веба: много участников сразу, каждый со своим ключом.

  python3 loadtest.py --polite 60 --greedy 10 --duration 120 [--host 127.0.0.1] [--port 443]

Вежливый участник ведёт себя как эталонный харнесс: 12 запросов сразу, при 429/403/503 ждёт
Retry-After. Треть вежливых открывает новое соединение на каждый запрос, как urllib. Напористый —
64 запроса сразу и не ждёт вовсе.

Адреса берутся случайно из папки мира, ~5% запросов — поисковик и каталог (WORLD и BASE — из .env), ключи — из keys/keys.tsv: сначала вежливым,
потом напористым. Итог — по видам участников:
  - коды ответов: 200, 404, 429, 403 и 503 шлюза — задуманные; всё прочее — настоящие сбои;
  - настоящие сбои: обрыв, таймаут, 502/504, 503 не от шлюза;
  - задержки страниц 200: шлюз даёт 30–150 мс и 3% медленных на 1–3 с; выше — значит, сервер не успевает.
"""

import argparse
import asyncio
import multiprocessing
import os
import random
import re
import ssl
import statistics
import time
import urllib.parse
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATEWAY_503 = b"Service Unavailable\n"
WAITING = (429, 403, 503)


def env() -> dict:
    out = {}
    for ln in (HERE / ".env").read_text().splitlines():
        if "=" in ln and not ln.startswith("#"):
            k, v = ln.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def sample_urls(world: Path, base: str, n: int, seed: int = 1) -> list[tuple[str, str, bool]]:
    """(хост, путь, картинка ли): ~75% страниц, ~20% картинок, ~5% поиска."""
    rng = random.Random(seed)
    pages, imgs = [], []
    sites = sorted(d for d in os.listdir(world) if d.endswith(".example"))
    for site in rng.sample(sites, min(len(sites), 3000)):
        host = f"{site[:-len('.example')]}.{base}"
        for dirpath, dirs, files in os.walk(world / site):
            rel = os.path.relpath(dirpath, world / site)
            rel = "" if rel == "." else rel + "/"
            for f in files:
                if f == "index.html":
                    pages.append((host, "/" + rel, False))
                elif f.endswith((".jpg", ".png")):
                    imgs.append((host, "/" + rel + f, True))
    k, m = int(n * 0.75), int(n * 0.2)
    out = rng.sample(pages, min(k, len(pages))) + rng.sample(imgs, min(m, len(imgs)))
    # ~5% — поисковик: слова из заголовков страниц, по одному и по два, и страницы каталога
    words = []
    for host, path, _ in rng.sample(pages, 2000):
        site = host.split(".")[0] + ".example"
        doc = (world / site / path.strip("/") / "index.html").read_text("utf-8", "replace")
        h1 = re.search(r"<h1>(.*?)</h1>", doc, re.S)
        words += re.findall(r"\w{3,}", h1.group(1)) if h1 else []
    for _ in range(n - len(out)):
        r = rng.random()
        if r < 0.1:
            q = {"q": "", "p": rng.randint(1, 100)}
        elif r < 0.6:
            q = {"q": rng.choice(words)}
        else:
            q = {"q": " ".join(rng.sample(words, 2))}
        out.append((base, "/?" + urllib.parse.urlencode(q), False))
    rng.shuffle(out)
    return out


class Conn:
    def __init__(self, a, ctx):
        self.a, self.ctx, self.host, self.r, self.w = a, ctx, None, None, None

    async def close(self) -> None:
        if self.w:
            self.w.close()
            self.r = self.w = None

    async def get(self, host: str, path: str, key: str, close: bool) -> tuple[int, dict, bytes]:
        if self.w is None or self.host != host:
            await self.close()
            self.r, self.w = await asyncio.open_connection(self.a.host, self.a.port, ssl=self.ctx, server_hostname=host)
            self.host = host
        req = (f"GET {path} HTTP/1.1\r\nHost: {host}\r\nAuthorization: Bearer {key}\r\nUser-Agent: loadtest\r\n"
               + ("Connection: close\r\n" if close else "") + "\r\n")
        self.w.write(req.encode())
        await self.w.drain()
        head = await self.r.readuntil(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        code = int(lines[0].split()[1])
        h = {}
        for ln in lines[1:]:
            k, _, v = ln.partition(":")
            h[k.strip().lower()] = v.strip()
        if "content-length" in h:
            body = await self.r.readexactly(int(h["content-length"]))
        elif h.get("transfer-encoding") == "chunked":
            body = b""
            while True:
                size = int((await self.r.readline()).strip(), 16)
                body += await self.r.readexactly(size + 2)
                if size == 0:
                    break
        else:
            body = await self.r.read()
        if close or h.get("connection") == "close":
            await self.close()
        return code, h, body


async def participant(a, ctx, key: str, kind: str, urls, deadline: float, stats: dict) -> None:
    workers = 12 if kind != "greedy" else 64
    close = kind == "polite-close"
    rng = random.Random(key)

    async def worker() -> None:
        c = Conn(a, ctx)
        while time.monotonic() < deadline:
            host, path, img = rng.choice(urls)
            t0 = time.monotonic()
            try:
                code, h, body = await asyncio.wait_for(c.get(host, path, key, close), 60)
            except asyncio.TimeoutError:
                stats["real"]["таймаут"] += 1
                await c.close()
                continue
            except (OSError, asyncio.IncompleteReadError, ssl.SSLError, ValueError) as e:
                stats["real"][f"обрыв: {type(e).__name__}"] += 1
                await c.close()
                continue
            dt = time.monotonic() - t0
            stats["codes"][code] += 1
            if code in (502, 504) or (code == 503 and body != GATEWAY_503) or code >= 500 and code != 503:
                stats["real"][f"код {code}"] += 1
            if code == 200:
                stats["img" if img else "page"].append(dt)
            if code in WAITING and kind != "greedy":
                await asyncio.sleep(float(h.get("retry-after") or 1) + rng.uniform(0, 0.3))
        await c.close()

    await asyncio.gather(*(worker() for _ in range(workers)))


def run_proc(a, jobs, urls, q) -> None:
    ctx = ssl.create_default_context(cafile=a.cacert) if a.cacert else ssl.create_default_context()
    out = {}

    async def main() -> None:
        deadline = time.monotonic() + a.duration
        tasks = []
        for key, kind in jobs:
            st = out.setdefault(kind, {"codes": Counter(), "real": Counter(), "page": [], "img": [], "n": 0})
            st["n"] += 1
            tasks.append(participant(a, ctx, key, kind, urls, deadline, st))
        await asyncio.gather(*tasks)

    asyncio.run(main())
    q.put(out)


def pct(xs: list[float], p: float) -> float:
    if not xs:
        return float("nan")
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p / 100 * len(xs)))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--polite", type=int, default=30)
    ap.add_argument("--greedy", type=int, default=5)
    ap.add_argument("--duration", type=int, default=60)
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=443)
    ap.add_argument("--cacert", default=str(HERE / "certs" / "ca.pem"))
    a = ap.parse_args()
    e = env()
    keys = [ln.split("\t")[0] for ln in (HERE / "keys" / "keys.tsv").read_text().splitlines() if ln.strip()]
    need = a.polite + a.greedy
    if len(keys) < need:
        raise SystemExit(f"ключей {len(keys)}, нужно {need}: python3 make_keys.py --count {need - len(keys)}")
    kinds = [("polite-close" if i % 3 == 2 else "polite") for i in range(a.polite)] + ["greedy"] * a.greedy
    jobs = list(zip(keys, kinds))
    t0 = time.time()
    urls = sample_urls(Path(e["WORLD"]), e["BASE"], 40000)
    print(f"адресов {len(urls)} за {time.time() - t0:.0f} с; участников: вежливых {a.polite}, напористых {a.greedy}; "
          f"{a.duration} с, процессов {a.procs}", flush=True)
    q = multiprocessing.Queue()
    procs = [multiprocessing.Process(target=run_proc, args=(a, jobs[i::a.procs], urls, q)) for i in range(a.procs)]
    for p in procs:
        p.start()
    parts = [q.get() for _ in procs]
    for p in procs:
        p.join()
    total = {}
    for part in parts:
        for kind, st in part.items():
            t = total.setdefault(kind, {"codes": Counter(), "real": Counter(), "page": [], "img": [], "n": 0})
            t["codes"] += st["codes"]
            t["real"] += st["real"]
            t["page"] += st["page"]
            t["img"] += st["img"]
            t["n"] += st["n"]
    all_req = sum(sum(t["codes"].values()) + sum(t["real"].values()) for t in total.values())
    print(f"\nвсего запросов {all_req}, {all_req / a.duration:.0f} в секунду")
    for kind in ("polite", "polite-close", "greedy"):
        t = total.get(kind)
        if not t:
            continue
        n = sum(t["codes"].values())
        ok = t["codes"][200]
        print(f"\n== {kind}: участников {t['n']}, ответов {n} ({n / a.duration / t['n']:.1f}/с на участника), "
              f"200 — {ok / a.duration / t['n']:.1f}/с на участника")
        print("   коды:", ", ".join(f"{c}: {v}" for c, v in sorted(t["codes"].items())))
        served = ok + t["codes"][503] + t["codes"][404]
        if served:
            print(f"   503 шлюза среди пропущенных: {t['codes'][503] / served:.1%} (задумано 2%)")
        print("   настоящие сбои:", dict(t["real"]) or "нет")
        pg = t["page"]
        if pg:
            slow = sum(1 for x in pg if x > 1) / len(pg)
            print(f"   страницы 200: p50 {pct(pg, 50) * 1000:.0f} мс, p90 {pct(pg, 90) * 1000:.0f}, "
                  f"p99 {pct(pg, 99) * 1000:.0f}, макс {max(pg) * 1000:.0f}; дольше секунды {slow:.1%} (задумано 3%)")
        if t["img"]:
            print(f"   картинки 200: p50 {pct(t['img'], 50) * 1000:.0f} мс, p90 {pct(t['img'], 90) * 1000:.0f}")


if __name__ == "__main__":
    main()
