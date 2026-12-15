"""Сервер ключей (ОВ-8): MCP-сервер с двумя инструментами.

createKeyIfNotExist(uid) выдаёт участнику личный ключ к мини-вебу; если ключ у него уже есть,
возвращает этот ключ с флагом existing=true, новый не создаёт. Ключи пишутся в тот же
keys/keys.tsv, что и у make_keys.py; шлюз перечитывает файл сам, новый ключ начинает работать
через несколько секунд.

submitTask(uid, repo) сдаёт задание: ссылку на репозиторий GitHub. Только участнику, у которого
уже есть ключ. Сдавать можно много раз, последняя сдача заменяет прежнюю (keys/submissions.tsv).

  python3 keys_mcp.py                       stdio: агент запускает сервер сам
  python3 keys_mcp.py --http 9100           Streamable HTTP на 127.0.0.1:9100/mcp,
                                            токен — переменная KEYS_MCP_TOKEN (Authorization: Bearer)
  --keys ПУТЬ                               файл ключей вместо deploy/keys/keys.tsv
  --submissions ПУТЬ                        файл сдач (по умолчанию submissions.tsv рядом с ключами)

Только стандартная библиотека Python 3.11+, как и шлюз.
"""

import argparse
import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_keys import KEYS, BadUid, create_key_if_not_exist  # noqa: E402
from submissions import BadRepo, NoKey, submit  # noqa: E402

NAME = "createKeyIfNotExist"
SUBMIT = "submitTask"
VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
SERVER = {"name": "miniweb-keys", "title": "Ключи мини-веба", "version": "1.1.0"}
TOOL = {
    "name": NAME,
    "title": "Выдать ключ, если его нет",
    "description": (
        "Выдаёт участнику личный ключ к мини-вебу. uid — имя участника или команды. "
        "Если у этого uid ключа ещё нет, создаёт его и возвращает (existing=false). "
        "Если ключ уже есть, новый не создаёт и возвращает существующий (existing=true). "
        "Ключ передаётся в каждом запросе к мини-вебу: Authorization: Bearer <ключ>."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {"uid": {"type": "string", "minLength": 1, "maxLength": 128,
                               "description": "Имя участника или команды, без табуляций и переводов строк"}},
        "required": ["uid"],
        "additionalProperties": False,
    },
    "outputSchema": {
        "type": "object",
        "properties": {
            "uid": {"type": "string"},
            "key": {"type": "string", "description": "Личный ключ участника"},
            "existing": {"type": "boolean",
                         "description": "true — ключ был выдан раньше и возвращён, false — создан сейчас"},
        },
        "required": ["uid", "key", "existing"],
    },
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True,
                    "openWorldHint": False},
}
SUBMIT_TOOL = {
    "name": SUBMIT,
    "title": "Сдать задание",
    "description": (
        "Сдаёт задание участника: ссылку на его репозиторий GitHub. Только участнику, которому уже выдан "
        "ключ (createKeyIfNotExist); без ключа — ошибка. Сдавать можно сколько угодно раз: новая сдача "
        "заменяет прежнюю (replaced=true, previous — прежняя ссылка)."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "uid": {"type": "string", "minLength": 1, "maxLength": 128,
                    "description": "Имя участника или команды — то же, под которым выдан ключ"},
            "repo": {"type": "string", "minLength": 1, "maxLength": 300,
                     "description": "Ссылка на репозиторий: https://github.com/<владелец>/<репозиторий>"},
        },
        "required": ["uid", "repo"],
        "additionalProperties": False,
    },
    "outputSchema": {
        "type": "object",
        "properties": {
            "uid": {"type": "string"},
            "repo": {"type": "string", "description": "Сданный репозиторий, приведённый к https://github.com/<владелец>/<репозиторий>"},
            "submittedAt": {"type": "string", "description": "Время сдачи, UTC, ISO 8601"},
            "replaced": {"type": "boolean", "description": "true — была прежняя сдача, она заменена"},
            "previous": {"type": ["string", "null"], "description": "Прежний сданный репозиторий или null"},
        },
        "required": ["uid", "repo", "submittedAt", "replaced", "previous"],
    },
    "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True,
                    "openWorldHint": False},
}
TOOLS = {NAME: TOOL, SUBMIT: SUBMIT_TOOL}


class Rpc(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def call_tool(keys: Path, params: dict, subs: Path | None = None) -> dict:
    if params.get("name") not in TOOLS:
        raise Rpc(-32602, f"Нет инструмента {params.get('name')!r}, есть {', '.join(TOOLS)}")
    args = params.get("arguments") or {}
    if params["name"] == SUBMIT:
        return submit_tool(keys, args if isinstance(args, dict) else {}, subs)
    try:
        uid, key, existing = create_key_if_not_exist(args.get("uid") if isinstance(args, dict) else None, keys)
    except BadUid as e:
        return {"content": [{"type": "text", "text": f"Ключ не выдан: {e}."}], "isError": True}
    if existing:
        log(f"возвращён существующий ключ: {uid}")
        head = f"Ключ для «{uid}» уже был, новый не создан. Существующий ключ: {key}"
    else:
        log(f"выдан ключ: {uid}")
        head = f"Ключ для «{uid}» выдан: {key}"
    out = {"uid": uid, "key": key, "existing": existing}
    text = f"{head}\nПередавать в каждом запросе: Authorization: Bearer {key}"
    return {"content": [{"type": "text", "text": text}], "structuredContent": out, "isError": False}


def submit_tool(keys: Path, args: dict, subs: Path | None = None) -> dict:
    try:
        out = submit(args.get("uid"), args.get("repo"), keys, subs)
    except (BadUid, BadRepo, NoKey) as e:
        return {"content": [{"type": "text", "text": f"Задание не сдано: {e}."}], "isError": True}
    log(f"сдано задание: {out['uid']} -> {out['repo']}" + (f" (было {out['previous']})" if out["replaced"] else ""))
    text = f"Задание «{out['uid']}» сдано: {out['repo']}"
    if out["replaced"]:
        text += f"\nПрежняя сдача заменена (была {out['previous']})."
    return {"content": [{"type": "text", "text": text}], "structuredContent": out, "isError": False}


def handle(keys: Path, msg, subs: Path | None = None) -> dict | None:
    """Одно сообщение JSON-RPC → ответ; на уведомление ответа нет."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return {"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) else None,
                "error": {"code": -32600, "message": "Invalid Request"}}
    method, params = msg["method"], msg.get("params") or {}
    if "id" not in msg:
        return None
    try:
        if method == "initialize":
            asked = params.get("protocolVersion")
            result = {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0],
                      "capabilities": {"tools": {"listChanged": False}},
                      "serverInfo": SERVER,
                      "instructions": f"{NAME}(uid) — выдать участнику ключ, если его ещё нет, "
                                      "или вернуть существующий (existing=true). "
                                      f"{SUBMIT}(uid, repo) — сдать задание участника с ключом: ссылку "
                                      "на репозиторий GitHub; новая сдача заменяет прежнюю."}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": list(TOOLS.values())}
        elif method == "tools/call":
            result = call_tool(keys, params, subs)
        else:
            raise Rpc(-32601, f"Method not found: {method}")
    except Rpc as e:
        return {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": e.code, "message": str(e)}}
    except Exception as e:  # noqa: BLE001 — сервер не должен падать от одного запроса
        log(f"ошибка: {e!r}")
        return {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32603, "message": "Internal error"}}
    return {"jsonrpc": "2.0", "id": msg["id"], "result": result}


def handle_raw(keys: Path, raw: str | bytes, subs: Path | None = None):
    """Текст сообщения (или пачки сообщений) → ответ для отправки или None."""
    try:
        msg = json.loads(raw)
    except ValueError:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
    if isinstance(msg, list):
        out = [r for r in (handle(keys, m, subs) for m in msg) if r is not None]
        return out or None
    return handle(keys, msg, subs)


def log(text: str) -> None:
    print(f"keys_mcp: {text}", file=sys.stderr, flush=True)


def serve_stdio(keys: Path, subs: Path | None = None) -> None:
    for line in sys.stdin:
        if not line.strip():
            continue
        out = handle_raw(keys, line, subs)
        if out is not None:
            sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def serve_http(keys: Path, host: str, port: int, token: str, subs: Path | None = None) -> None:
    local = {"localhost", "127.0.0.1", "::1", "[::1]"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def reply(self, code: int, body=None, extra: dict | None = None):
            data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            if data:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if urlsplit(self.path).path != "/mcp":
                return self.reply(404)
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).hostname not in local:
                return self.reply(403)  # защита от DNS rebinding
            auth = self.headers.get("Authorization", "")
            if not hmac.compare_digest(auth.encode(), f"Bearer {token}".encode()):
                return self.reply(401, extra={"WWW-Authenticate": "Bearer"})
            n = int(self.headers.get("Content-Length") or 0)
            out = handle_raw(keys, self.rfile.read(n), subs)
            if out is None:
                return self.reply(202)
            self.reply(200, out)

        def do_GET(self):
            self.reply(405, extra={"Allow": "POST"})

        do_DELETE = do_GET

        def log_message(self, fmt, *args):
            log(f"{self.address_string()} {fmt % args}")

    srv = ThreadingHTTPServer((host, port), Handler)
    log(f"Streamable HTTP на http://{host}:{port}/mcp, ключи — {keys}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keys", default=str(KEYS), help="файл ключ<TAB>участник")
    ap.add_argument("--submissions", help="файл сдач (по умолчанию submissions.tsv рядом с ключами)")
    ap.add_argument("--http", type=int, metavar="ПОРТ", help="Streamable HTTP вместо stdio")
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    keys = Path(a.keys)
    subs = Path(a.submissions) if a.submissions else None
    if a.http is None:
        return serve_stdio(keys, subs)
    token = os.environ.get("KEYS_MCP_TOKEN", "")
    if len(token) < 16:
        sys.exit("Нужен токен: KEYS_MCP_TOKEN, не короче 16 символов")
    serve_http(keys, a.host, a.http, token, subs)


if __name__ == "__main__":
    main()
