"""Шаги для сервера ключей (ОВ-8): deploy/keys_mcp.py и deploy/make_keys.py."""

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from behave import step

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "deploy"))
import keys_mcp  # noqa: E402

from generator.gateway import Keys  # noqa: E402

BAD = {"пустое": "", "из пробелов": "   ", "с табуляцией": "Команда\tРомашка",
       "с переводом строки": "Команда\nРомашка", "длиннее 128 символов": "я" * 129, "не строка": 42}


def _lines(context):
    return [ln.split("\t") for ln in context.keys_file.read_text().splitlines() if ln.strip()]


def _call(context, uid):
    return keys_mcp.call_tool(context.keys_file, {"name": "createKeyIfNotExist", "arguments": {"uid": uid}})


@step("файл ключей:")
def keys_file(context):
    d = Path(tempfile.mkdtemp(prefix="keys-"))
    context.add_cleanup(shutil.rmtree, d, ignore_errors=True)
    context.keys_file = d / "keys.tsv"
    context.keys_file.write_text("".join(f"{r['ключ']}\t{r['участник']}\n" for r in context.table))
    context.keys_before = context.keys_file.read_text()
    context.answers = []


@step("сервер ключей получает createKeyIfNotExist для «{uid}»")
def call(context, uid):
    context.answers.append(_call(context, uid))


@step("сервер ключей получает createKeyIfNotExist для имени {name}")
def call_bad(context, name):
    context.answers.append(_call(context, BAD[name]))


@step("сервер ключей получает {n:d} запросов createKeyIfNotExist для «{uid}» одновременно")
def call_many(context, n, uid):
    with ThreadPoolExecutor(n) as ex:
        context.answers = list(ex.map(lambda _: _call(context, uid), range(n)))


@step("ответ — ключ выдан")
def created(context):
    a = context.answers[-1]
    assert not a["isError"] and a["structuredContent"]["existing"] is False, a
    assert a["structuredContent"]["key"] in a["content"][0]["text"], a


@step("ответ — существующий ключ {which}")
def existing(context, which):
    a = context.answers[-1]
    expected = (context.answers[0]["structuredContent"]["key"] if which == "из первого ответа" else which)
    assert not a["isError"] and a["structuredContent"]["existing"] is True, a
    assert a["structuredContent"]["key"] == expected and expected in a["content"][0]["text"], (a, expected)


@step("ответ — ошибка, ключ не выдан")
def error(context):
    a = context.answers[-1]
    assert a["isError"] and "structuredContent" not in a, a


@step("в файле ключей у «{uid}» одна строка {which}")
def one_line(context, uid, which):
    rows = [key for key, owner in _lines(context) if owner == uid]
    assert len(rows) == 1, rows
    if which == "с этим ключом" or which == "с ключом из первого ответа":
        expected = context.answers[0]["structuredContent"]["key"]
    elif which == "с выданным ключом":
        expected = next(a["structuredContent"]["key"] for a in context.answers
                        if not a["structuredContent"]["existing"])
    else:
        expected = which.removeprefix("с ключом ")
    assert rows[0] == expected, (rows, expected)


@step("шлюз знает этот ключ")
def gateway_knows(context):
    assert context.answers[-1]["structuredContent"]["key"] in Keys(context.keys_file)


@step("ключ выдан ровно в одном ответе, в остальных — он же как существующий")
def exactly_one(context):
    got = [(a["structuredContent"]["key"], a["structuredContent"]["existing"]) for a in context.answers]
    assert [e for _, e in got].count(False) == 1 and len({k for k, _ in got}) == 1, got


@step("ключи в файле ключей все разные")
def distinct(context):
    keys = [key for key, _ in _lines(context)]
    assert len(keys) == len(set(keys)) == 3, keys


@step("файл ключей не изменился")
def unchanged(context):
    assert context.keys_file.read_text() == context.keys_before


# --- по протоколу MCP: настоящий процесс сервера ключей


@step("сервер ключей запущен через {how}")
def start(context, how):
    cmd = [sys.executable, str(ROOT / "deploy" / "keys_mcp.py"), "--keys", str(context.keys_file)]
    context.how = how
    if how == "stdio":
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        context.add_cleanup(p.wait, 5)
        context.add_cleanup(p.stdin.close)
    else:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        context.token = secrets.token_urlsafe(24)
        p = subprocess.Popen(cmd + ["--http", str(port)], env={**os.environ, "KEYS_MCP_TOKEN": context.token},
                             stderr=subprocess.DEVNULL)
        context.add_cleanup(p.wait, 5)
        context.add_cleanup(p.terminate)
        context.url = f"http://127.0.0.1:{port}/mcp"
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 0.1).close()
                break
            except OSError:
                time.sleep(0.05)
    context.proc, context.next_id = p, 0


def _http(context, msg, token):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": "2025-11-25"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(context.url, json.dumps(msg).encode(), headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            body = r.read()
            return r.status, json.loads(body) if body else None
    except urllib.error.HTTPError as e:
        return e.code, None


def _rpc(context, method, params=None, notify=False):
    msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if not notify:
        context.next_id += 1
        msg["id"] = context.next_id
    if context.how == "stdio":
        context.proc.stdin.write(json.dumps(msg) + "\n")
        context.proc.stdin.flush()
        if notify:
            return None
        out = json.loads(context.proc.stdout.readline())
    else:
        code, out = _http(context, msg, context.token)
        assert code == (202 if notify else 200), code
        if notify:
            return None
    assert out["id"] == msg["id"] and "error" not in out, out
    return out["result"]


@step("агент подключается к серверу ключей")
def connect(context):
    init = _rpc(context, "initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                        "clientInfo": {"name": "сценарий", "version": "1"}})
    assert init["protocolVersion"] == "2025-11-25" and "tools" in init["capabilities"], init
    _rpc(context, "notifications/initialized", notify=True)


@step("в списке инструментов один — createKeyIfNotExist")
def tools(context):
    names = [t["name"] for t in _rpc(context, "tools/list")["tools"]]
    assert names == ["createKeyIfNotExist"], names


@step("агент вызывает createKeyIfNotExist для «{uid}» дважды")
def call_twice(context, uid):
    args = {"name": "createKeyIfNotExist", "arguments": {"uid": uid}}
    context.answers = [_rpc(context, "tools/call", args) for _ in range(2)]
    context.uid = uid


@step("первый вызов выдаёт ключ из файла ключей, второй возвращает его же как существующий")
def first_created_then_exists(context):
    first, second = (a["structuredContent"] for a in context.answers)
    assert first["existing"] is False and second == {**first, "existing": True}, (first, second)
    assert [first["key"], context.uid] in _lines(context), _lines(context)


@step("агент вызывает сервер ключей без токена")
def no_token(context):
    msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
           "params": {"name": "createKeyIfNotExist", "arguments": {"uid": "Команда Ромашка"}}}
    context.code, _ = _http(context, msg, None)


@step("сервер отвечает {code:d}")
def http_code(context, code):
    assert context.code == code, context.code
