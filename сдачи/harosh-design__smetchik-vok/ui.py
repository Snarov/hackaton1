"""Простой локальный интерфейс: загрузить PDF → увидеть материалы и работы, лист-источник каждой
строки, непрочитанное; скачать answer.json.

  .venv/bin/python ui.py            → http://127.0.0.1:8765

Сервер слушает только 127.0.0.1, документ обрабатывается на этой машине тем же конвейером, что и
solve.py; наружу ничего не уходит. Только стандартная библиотека Python.
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import re
import tempfile
import threading
import time
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2

from smetchik.pipeline import public, run

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "smetchik" / "ui" / "index.html"
MAX_UPLOAD = 300 * 1024 * 1024
PREVIEW_WIDTH = 1600  # ширина превью листа, px

JOBS: dict[str, dict] = {}
LOCK = threading.Lock()
WORK: "queue.Queue[str]" = queue.Queue()


def _run_job(jid: str) -> None:
    """Обработать одно задание: конвейер → превью-листы → ответ. Ошибка не роняет сервер."""
    job = JOBS[jid]
    job.update(status="running", started=time.time(), stage="Начало разбора")

    def progress(stage: str, done: int, total: int) -> None:
        job.update(stage=stage, done=done, total=total)

    keep: dict = {}
    try:
        full = run(job["path"], progress=progress, keep=keep)
        previews = {}
        pages = []
        for n, (img, kind) in sorted(keep["pages"].items()):
            h, w = img.shape[:2]
            scale = min(1.0, PREVIEW_WIDTH / w)
            small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 82])
            previews[n] = buf.tobytes()
            xs, ys = keep["tables"].get(n, (None, None))
            pages.append({"n": n, "kind": kind, "w": w, "h": h,
                          "table": {"xs": xs, "ys": ys} if xs else None})
        job.update(status="done", result={
            "materials": full["materials"], "works": full["works"],
            "report": full.get("_report", []), "pages": pages,
            "checks": (full.get("_crosscheck") or {}).get("checks", []),
        }, answer=public(full), previews=previews)
    except Exception as e:  # показываем ошибку в интерфейсе, сервер продолжает работать
        job.update(status="error", error=f"{type(e).__name__}: {e}")
    finally:
        job["elapsed"] = round(time.time() - job["started"], 1)
        try:
            os.unlink(job["path"])
        except OSError:
            pass


def worker() -> None:
    """Задания выполняются по одному: движок OCR один на процесс."""
    while True:
        _run_job(WORK.get())


class Handler(BaseHTTPRequestHandler):
    server_version = "smetchik-ui"

    def log_message(self, fmt, *args):  # без шума в консоли
        pass

    def send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, obj, code: int = 200, extra: dict | None = None) -> None:
        self.send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", extra)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self.send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        m = re.fullmatch(r"/api/jobs/([0-9a-f]{32})(?:/(answer\.json|page/(\d+)\.jpg))?", path)
        if not m or m.group(1) not in JOBS:
            return self.send_json({"error": "не найдено"}, 404)
        job = JOBS[m.group(1)]
        if m.group(2) == "answer.json":
            if job["status"] != "done":
                return self.send_json({"error": "ещё не готово"}, 409)
            name = Path(job["name"]).stem + ".answer.json"
            body = json.dumps(job["answer"], ensure_ascii=False, indent=1).encode()
            return self.send(200, body, "application/json; charset=utf-8", {
                "Content-Disposition": f"attachment; filename*=UTF-8''{_quote(name)}"})
        if m.group(3):
            img = job.get("previews", {}).get(int(m.group(3)))
            return self.send(200, img, "image/jpeg") if img else self.send_json({"error": "нет листа"}, 404)
        state = {k: job.get(k) for k in ("status", "name", "stage", "done", "total", "error", "elapsed")}
        if job["status"] == "queued":
            with LOCK:
                ahead = sum(1 for j in JOBS.values() if j["status"] == "running"
                            or (j["status"] == "queued" and j.get("seq", 0) < job.get("seq", 0)))
            state["stage"] = f"В очереди: впереди {ahead}" if ahead else "В очереди"
        if job["status"] == "running":
            state["elapsed"] = round(time.time() - job["started"], 1)
        if job["status"] == "done":
            state["result"] = job["result"]
        return self.send_json(state)

    def do_POST(self):
        if self.path != "/api/jobs":
            return self.send_json({"error": "не найдено"}, 404)
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 < size <= MAX_UPLOAD:
            return self.send_json({"error": "файл пустой или больше 300 МБ"}, 413)
        data = self.rfile.read(size)
        if not data.startswith(b"%PDF"):
            return self.send_json({"error": "это не PDF"}, 400)
        fd, path = tempfile.mkstemp(suffix=".pdf", prefix="smetchik-")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        jid = uuid.uuid4().hex
        name = _unquote(self.headers.get("X-Filename") or "документ.pdf")
        with LOCK:
            JOBS[jid] = {"status": "queued", "name": name, "path": path, "stage": "В очереди",
                         "done": 0, "total": 1, "seq": len(JOBS)}
        WORK.put(jid)
        return self.send_json({"id": jid}, 201)


def _quote(s: str) -> str:
    from urllib.parse import quote
    return quote(s)


def _unquote(s: str) -> str:
    from urllib.parse import unquote
    return Path(unquote(s)).name[:200]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="не открывать браузер")
    a = ap.parse_args()
    threading.Thread(target=worker, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://127.0.0.1:{a.port}"
    print(f"Сметчик: {url}  (Ctrl+C — выход)")
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
