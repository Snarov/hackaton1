"""Отправка answer.json в API оценки (лимит: 1 раз в 10 минут до начала конкурса).
Ключ берётся из переменной SCORE_API_KEY или файла .env (не коммитится).
  python tools/score.py answer.json        — оценка
  python tools/score.py --tasks            — список заданий (лимит не тратит)
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

API = "http://hackathon2.hahaton.cloudpark.site/api"


def key() -> str:
    k = os.environ.get("SCORE_API_KEY")
    env = Path(__file__).resolve().parent.parent / ".env"
    if not k and env.is_file():
        for line in env.read_text().splitlines():
            if line.startswith("SCORE_API_KEY="):
                k = line.split("=", 1)[1].strip()
    if not k:
        sys.exit("нет ключа: SCORE_API_KEY или .env")
    return k


def call(path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        f"{API}/{path}",
        data=None if body is None else json.dumps(body, ensure_ascii=False).encode(),
        headers={"Authorization": f"Bearer {key()}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"http": e.code, **json.load(e)}


if __name__ == "__main__":
    if sys.argv[1:] == ["--tasks"]:
        res = call("tasks")
    else:
        answer = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else "answer.json").read_text())
        res = call("score", {"task": "vok", "answer": answer})
    print(json.dumps(res, ensure_ascii=False, indent=1))
