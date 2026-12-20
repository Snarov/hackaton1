"""Калибровочный оценщик второго задания: HTTP API «номер задания + ответ → оценка».

Не точка сдачи решения, а калибровка: участник проверяет, насколько его разбор совпадает с эталоном.
Оценка детерминированная: та же функция сопоставления, что в цикле autoresearch
(задание-2/autoresearch/evaluate.py: match — одинаковые страница, единица и количество, похожее
наименование, наибольшее число пар). Построчных ошибок сервер не показывает — только итоги.

  python3 deploy/score_server.py --etalons ЭТАЛОНЫ --keys deploy/keys/keys-vok.tsv --port 9200 [--site ПАПКА]

С --site сервер отдаёт и сайт задания: GET / — ПАПКА/index.html, остальные файлы папки — по своим путям
(архив задания и прочее), а API — под /api/ (без --site — от корня, как раньше).

Эталоны — ПАПКА/<задание>.json (только у организаторов, в git не кладутся):
  {"title": "...", "match_page": true, "materials": [{page, name, mark, unit, qty}], "works": [{page, name, unit, qty}]}
  match_page: false — страница не сверяется (эталон без страниц, например из таблиц автора).

API (ключ участника — заголовок Authorization: Bearer <ключ>; с --site пути начинаются с /api):
  GET  /            справка
  GET  /tasks       список заданий
  POST /score       {"task": "vok", "answer": {"materials": [...], "works": [...]}}
                    → {"task", "score", "materials": {f1, precision, recall, rows, etalon_rows}, "works": {...}, "mark_acc"}
Коды: 400 — неверный запрос, 401 — нет ключа, 404 — нет задания, 413 — слишком большой ответ,
429 — лимит (заголовок Retry-After). Лимиты — раздел ["оценщик"] в config.toml, по участнику.
Неверный запрос (400, 404) попытку не тратит: лимит списывается только за оценку.
Журнал — ПАПКА-журналов/score.tsv: время, участник, задание, score, мс.
"""

import argparse
import asyncio
import json
import mimetypes
import sys
import threading
import time
import tomllib
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "задание-2" / "autoresearch"))
from evaluate import match, norm_mark  # noqa: E402  оценщик цикла: одна метрика и в цикле, и здесь

from rapidfuzz import fuzz  # noqa: E402

CONFIG = ROOT / "config.toml"
REASON = {200: "OK", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
          413: "Payload Too Large", 429: "Too Many Requests", 500: "Internal Server Error"}
HELP = "API" + __doc__.split("\nAPI", 1)[1].split("Журнал", 1)[0]


def fmt_wait(sec: float) -> str:
    m, s = divmod(max(1, int(sec + 0.999)), 60)
    return f"{m} мин {s} с" if m else f"{s} с"


class Keys:
    """ключ → участник из файла ключ<TAB>участник; файл перечитывается при изменении, не чаще раза в 5 секунд."""

    def __init__(self, path: Path):
        self.path, self.mtime, self.checked, self.owners = path, -1.0, 0.0, {}

    def owner(self, key: str) -> str | None:
        now = time.monotonic()
        if now - self.checked > 5 or not self.owners:
            self.checked = now
            m = self.path.stat().st_mtime
            if m != self.mtime:
                owners = {}
                for ln in self.path.read_text(encoding="utf-8").splitlines():
                    if ln.strip() and not ln.startswith("#"):
                        k, _, uid = ln.partition("\t")
                        owners[k.strip()] = uid.strip()
                self.owners, self.mtime = owners, m
        return self.owners.get(key)


class Bucket:
    """Корзина оценок участника: «оценок в минуту», «запас оценок»; без лимита — всегда пускает."""

    def __init__(self, per_min: float, burst: float):
        self.rate, self.burst = per_min / 60, burst
        self.tokens, self.last = burst, time.monotonic()

    def take(self) -> float:
        """0 — можно; иначе через сколько секунд повторить."""
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.last) * self.rate)
        self.last = now
        if self.tokens >= 1:
            self.tokens -= 1
            return 0.0
        return (1 - self.tokens) / self.rate

    def take_preview(self) -> float:
        """Через сколько секунд будет можно (0 — уже можно); корзину не трогает."""
        tokens = min(self.burst, self.tokens + (time.monotonic() - self.last) * self.rate)
        return 0.0 if tokens >= 1 else (1 - tokens) / self.rate


class Limits:
    def __init__(self, cfg: dict):
        self.cfg, self.buckets, self.lock = cfg, {}, threading.Lock()

    def unlimited(self, uid: str) -> bool:
        return uid in self.cfg.get("без лимита", []) or not self.cfg.get("оценок в минуту")

    def bucket(self, uid: str) -> Bucket:
        return self.buckets.setdefault(uid, Bucket(self.cfg["оценок в минуту"], self.cfg["запас оценок"]))

    def admit(self, uid: str) -> float:
        if self.unlimited(uid):
            return 0.0
        with self.lock:
            return self.bucket(uid).take()

    def restore(self, log: Path) -> int:
        """Лимит переживает перезапуск: корзины восстанавливаются по журналу оценок (время, участник, …)."""
        if not log.exists() or not self.cfg.get("оценок в минуту"):
            return 0
        last: dict[str, list[float]] = {}
        for ln in log.read_text(encoding="utf-8").splitlines():
            parts = ln.split("\t")
            if len(parts) >= 2 and not self.unlimited(parts[1]):
                try:
                    last.setdefault(parts[1], []).append(time.mktime(time.strptime(parts[0], "%Y-%m-%dT%H:%M:%S")))
                except ValueError:
                    continue
        now = time.time()
        for uid, times in last.items():
            b, prev = self.bucket(uid), None
            b.tokens = b.burst
            for t in sorted(times):  # проигрываем оценки по порядку — как если бы сервер не перезапускался
                if prev is not None:
                    b.tokens = min(b.burst, b.tokens + (t - prev) * b.rate)
                b.tokens, prev = b.tokens - 1, t
            b.tokens, b.last = min(b.burst, b.tokens + max(0.0, now - prev) * b.rate), time.monotonic()
        return len(last)


def load_etalons(folder: Path) -> dict:
    out = {}
    for f in sorted(folder.glob("*.json")):
        et = json.loads(f.read_text(encoding="utf-8"))
        et.setdefault("match_page", all("page" in r for r in et.get("materials", []) + et.get("works", [])))
        out[f.stem] = et
    return out


def check_rows(rows, name: str, max_rows: int) -> list:
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise ValueError(f"answer.{name}: нужен список строк")
    if len(rows) > max_rows:
        raise ValueError(f"answer.{name}: больше {max_rows} строк")
    out = []
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            raise ValueError(f"answer.{name}[{i}] — объект с полями name, unit, qty, page")
        out.append(r)
    return out


def score(et: dict, answer: dict, max_rows: int) -> dict:
    """Оценка ответа по эталону; детерминированная: тот же ответ — та же оценка."""
    if not isinstance(answer, dict):
        raise ValueError("answer — объект {\"materials\": [...], \"works\": [...]}")
    res = {}
    f1s = []
    for cat in ("materials", "works"):
        pred = check_rows(answer.get(cat), cat, max_rows)
        gold = et.get(cat, [])
        if not et["match_page"]:  # страница не сверяется: у всех строк одна «страница»
            pred = [dict(r, page=None) for r in pred]
            gold = [dict(g, page=None) for g in gold]
        m = match(pred, gold)
        res[cat] = {"f1": round(m["f1"], 4), "precision": round(m["precision"], 4), "recall": round(m["recall"], 4),
                    "rows": len(pred), "etalon_rows": len(gold)}
        if cat == "materials":
            marks = [fuzz.ratio(norm_mark(pred[i].get("mark")), norm_mark(gold[j].get("mark"))) >= 85 for i, j in m["tp"]]
            res["mark_acc"] = round(sum(marks) / len(marks), 4) if marks else 0.0
        if gold:
            f1s.append(m["f1"])
    res["score"] = round(sum(f1s) / len(f1s), 4) if f1s else 0.0
    return res


class Server:
    def __init__(self, a, cfg: dict):
        self.keys, self.limits, self.cfg = Keys(Path(a.keys)), Limits(cfg), cfg
        self.etalons = load_etalons(Path(a.etalons))
        self.pool = ThreadPoolExecutor(max(2, cfg.get("потоков оценки", 4)))
        self.site = Path(a.site).resolve() if a.site else None
        self.log = None
        if a.logs:
            Path(a.logs).mkdir(parents=True, exist_ok=True)
            n = self.limits.restore(Path(a.logs) / "score.tsv")
            if n:
                print(f"лимиты восстановлены по журналу: участников {n}", flush=True)
            self.log = (Path(a.logs) / "score.tsv").open("a", buffering=1, encoding="utf-8")

    def static(self, path: str) -> tuple[int, dict, dict | bytes]:
        """Файл сайта задания: / — index.html; за пределы папки сайта не выходим, скрытые файлы не отдаём."""
        rel = urllib.parse.unquote(path).lstrip("/") or "index.html"
        f = (self.site / rel).resolve()
        if not f.is_relative_to(self.site) or any(part.startswith(".") for part in f.relative_to(self.site).parts):
            return 404, {}, {"error": "нет такой страницы"}
        if f.is_dir():
            f = f / "index.html"
        if not f.is_file():
            return 404, {}, {"error": "нет такой страницы"}
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/json", "application/javascript"):
            ctype += "; charset=utf-8"
        extra = {"Content-Type": ctype, "Cache-Control": "no-cache"}
        if f.suffix in (".zip", ".pdf"):
            extra["Content-Disposition"] = f"attachment; filename*=UTF-8''{urllib.parse.quote(f.name)}"
        return 200, extra, f.read_bytes()

    def tasks(self) -> dict:
        return {"tasks": [{"task": t, "title": et.get("title", t), "match_page": et["match_page"],
                           "materials_rows": len(et.get("materials", [])), "works_rows": len(et.get("works", []))}
                          for t, et in self.etalons.items()]}

    async def handle(self, method: str, path: str, headers: dict, body: bytes) -> tuple[int, dict, dict | bytes]:
        path = path.split("?", 1)[0]
        if self.site:  # сайт задания от корня, API — под /api/
            if path != "/api" and not path.startswith("/api/"):
                if method not in ("GET", "HEAD"):
                    return 405, {"Allow": "GET"}, {"error": "сайт задания — только GET; API — под /api/"}
                return self.static(path)
            path = path[4:] or "/"
        if path == "/" and method == "GET":
            return 200, {}, {"help": HELP.strip()}
        auth = headers.get("authorization", "")
        uid = self.keys.owner(auth[7:].strip()) if auth.lower().startswith("bearer ") else None
        if uid is None:
            return 401, {}, {"error": "нужен личный ключ: Authorization: Bearer <ключ>"}
        if path == "/tasks" and method == "GET":
            return 200, {}, self.tasks()
        if path != "/score":
            return 404, {}, {"error": "нет такого адреса; см. GET /"}
        if method != "POST":
            return 405, {"Allow": "POST"}, {"error": "оценка — POST /score"}
        # сначала проверяем запрос, потом списываем лимит: опечатка в JSON попытку не тратит
        try:
            req = json.loads(body.decode("utf-8"))
            task = str(req["task"]).strip()
            answer = req["answer"]
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
            return 400, {}, {"error": "тело — JSON {\"task\": \"<задание>\", \"answer\": {\"materials\": [...], \"works\": [...]}}"}
        if task not in self.etalons:
            return 404, {}, {"error": f"нет задания «{task}»", "tasks": list(self.etalons)}
        max_rows = self.cfg.get("строк в разделе", 5000)
        try:
            if not isinstance(answer, dict):
                raise ValueError("answer — объект {\"materials\": [...], \"works\": [...]}")
            for cat in ("materials", "works"):
                check_rows(answer.get(cat), cat, max_rows)
        except ValueError as e:
            return 400, {}, {"error": str(e)}
        wait = self.limits.admit(uid)
        if wait:
            return 429, {"Retry-After": str(max(1, int(wait + 0.999)))}, {
                "error": f"лимит оценок, следующая через {fmt_wait(wait)}", "retry_after": round(wait, 1)}
        t0 = time.monotonic()
        res = await asyncio.get_running_loop().run_in_executor(self.pool, score, self.etalons[task], answer, max_rows)
        ms = (time.monotonic() - t0) * 1000
        if self.log:
            self.log.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')}\t{uid}\t{task}\t{res['score']:.4f}\t{ms:.0f}\n")
        out = {"task": task, **res}
        if not self.limits.unlimited(uid):
            out["next_score_in_s"] = round(self.limits.bucket(uid).take_preview())
        return 200, {}, out

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        code, extra, payload, line = 500, {}, {"error": "внутренняя ошибка"}, []
        try:
            line = (await asyncio.wait_for(reader.readline(), 30)).decode("latin-1").split()
            headers = {}
            while True:
                h = (await asyncio.wait_for(reader.readline(), 30)).decode("latin-1")
                if h in ("\r\n", "\n", ""):
                    break
                k, _, v = h.partition(":")
                headers[k.strip().lower()] = v.strip()
            if len(line) < 2:
                code, payload = 400, {"error": "неверный запрос"}
            else:
                size = int(headers.get("content-length") or 0)
                limit = self.cfg.get("байт в ответе", 5_000_000)
                if size > limit:
                    code, payload = 413, {"error": f"ответ больше {limit} байт"}
                else:
                    body = await asyncio.wait_for(reader.readexactly(size), 60) if size else b""
                    code, extra, payload = await self.handle(line[0].upper(), line[1], headers, body)
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError, ValueError):
            return writer.close()
        except Exception as e:  # noqa: BLE001  ответить 500, а не уронить соединение молча
            print(f"ошибка: {e!r}", file=sys.stderr)
        if isinstance(payload, bytes):
            data = payload
        else:
            data = json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8") + b"\n"
            extra = {"Content-Type": "application/json; charset=utf-8", **extra}
        head = [f"HTTP/1.1 {code} {REASON.get(code, '')}", f"Content-Length: {len(data)}", "Connection: close",
                *(f"{k}: {v}" for k, v in extra.items())]
        if line and line[0].upper() == "HEAD":
            data = b""
        try:
            writer.write(("\r\n".join(head) + "\r\n\r\n").encode("utf-8") + data)
            await writer.drain()
        finally:
            writer.close()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--etalons", required=True, help="папка с эталонами <задание>.json")
    p.add_argument("--keys", default=str(ROOT / "deploy" / "keys" / "keys-vok.tsv"),
                   help="ключи этого задания (свои, не ключи мини-веба): ключ<TAB>участник")
    p.add_argument("--site", help="папка сайта задания: тогда сайт от корня, API — под /api/")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=9200)
    p.add_argument("--logs", default=str(ROOT / "deploy" / "logs"))
    p.add_argument("--config", default=str(CONFIG))
    a = p.parse_args()
    cfg = tomllib.loads(Path(a.config).read_text(encoding="utf-8")).get("оценщик", {})
    srv = Server(a, cfg)

    async def run():
        s = await asyncio.start_server(srv.serve, a.host, a.port, limit=1 << 20)
        print(f"оценщик второго задания на http://{a.host}:{a.port}/, заданий: {', '.join(srv.etalons) or 'нет'}", flush=True)
        async with s:
            await s.serve_forever()
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
