"""Шаги для сервера ключей (ОВ-8): deploy/keys_mcp.py, deploy/make_keys.py, deploy/submissions.py
и телеграм-бот deploy/telegram_bot.py."""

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
import submissions  # noqa: E402
import telegram_bot  # noqa: E402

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


@step("в списке инструментов createKeyIfNotExist и submitTask")
def tools(context):
    names = [t["name"] for t in _rpc(context, "tools/list")["tools"]]
    assert names == ["createKeyIfNotExist", "submitTask"], names


@step("агент вызывает submitTask для «{uid}» с репозиторием {repo}")
def rpc_submit(context, uid, repo):
    a = _rpc(context, "tools/call", {"name": "submitTask", "arguments": {"uid": uid, "repo": repo}})
    assert not a["isError"], a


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


# --- сдача задания


def _subs(context):
    return submissions.read(context.keys_file.parent / "submissions.tsv")


@step("сервер ключей получает submitTask для «{uid}» с репозиторием {repo}")
def call_submit(context, uid, repo):
    context.answers.append(keys_mcp.call_tool(
        context.keys_file, {"name": "submitTask", "arguments": {"uid": uid, "repo": repo}}))


@step("ответ — задание сдано, прежней сдачи не было")
def submitted_first(context):
    a = context.answers[-1]
    assert not a["isError"] and a["structuredContent"]["replaced"] is False, a
    assert a["structuredContent"]["previous"] is None, a


@step("ответ — задание сдано вместо {old}")
def submitted_again(context, old):
    a = context.answers[-1]
    assert not a["isError"] and a["structuredContent"]["replaced"] is True, a
    assert a["structuredContent"]["previous"] == old and old in a["content"][0]["text"], a


@step("ответ — ошибка, задание не сдано")
def submit_error(context):
    a = context.answers[-1]
    assert a["isError"] and "structuredContent" not in a, a


@step("сдача «{uid}» — {repo}")
def submission_is(context, uid, repo):
    got = _subs(context).get(uid)
    assert got and got[0] == repo, got


@step("у «{uid}» нет сдачи")
def no_submission(context, uid):
    assert uid not in _subs(context), _subs(context)


@step("в файле сдач у «{uid}» одна строка")
def one_submission(context, uid):
    lines = (context.keys_file.parent / "submissions.tsv").read_text().splitlines()
    assert sum(ln.split("\t")[0] == uid for ln in lines) == 1, lines


# --- телеграм-бот: ответ на сообщение, без сети


def _bot(context, user, text, chat_type="private"):
    msg = {"message_id": 1, "text": text, "chat": {"id": user if chat_type == "private" else -100, "type": chat_type},
           "from": {"id": user, "is_bot": False, "first_name": "Участник", "username": f"u{user}"}}
    context.bot_reply = telegram_bot.answer(msg, context.keys_file, None, "http://miniweb.test/")


@step("участник {user:d} пишет боту «{text}»")
def bot_says(context, user, text):
    _bot(context, user, text)


@step("участник {user:d} пишет «{text}» в группе, где есть бот")
def bot_group(context, user, text):
    _bot(context, user, text, "group")


@step("бот отвечает, что сначала нужен ключ")
def bot_needs_key(context):
    assert "только с ключом" in context.bot_reply, context.bot_reply


@step("бот присылает ключ «{uid}» из файла ключей")
def bot_key(context, uid):
    key = next(k for k, owner in _lines(context) if owner == uid)
    assert f"<code>{key}</code>" in context.bot_reply, context.bot_reply
    context.bot_key = key


@step("бот присылает тот же ключ")
def bot_same_key(context):
    assert f"<code>{context.bot_key}</code>" in context.bot_reply and "уже был" in context.bot_reply, context.bot_reply


@step("бот отвечает, что прежняя сдача заменена")
def bot_replaced(context):
    assert "заменена" in context.bot_reply, context.bot_reply


@step("бот отвечает «{text}»")
def bot_text(context, text):
    assert text in context.bot_reply, context.bot_reply


@step("бот молчит")
def bot_silent(context):
    assert context.bot_reply is None, context.bot_reply


# --- связка: ключ из сервера ключей и из бота → настоящий шлюз мини-веба


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_port(port: int) -> None:
    for _ in range(200):
        try:
            socket.create_connection(("127.0.0.1", port), 0.1).close()
            return
        except OSError:
            time.sleep(0.05)
    raise AssertionError(f"порт {port} не открылся")


@step("мини-веб с сайтом bagokorp запущен на файле ключей")
def start_gateway(context):
    root = context.keys_file.parent / "world"
    (root / "bagokorp.example" / "img").mkdir(parents=True)
    (root / "bagokorp.example" / "index.html").write_text(
        '<!DOCTYPE html><html><body><h1>БагоКорп</h1><img src="/bagokorp.example/img/logo.jpg"></body></html>', "utf-8")
    (root / "bagokorp.example" / "img" / "logo.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 64)
    port = _free_port()
    p = subprocess.Popen([sys.executable, "-m", "generator.gateway", str(root), "--base", "miniweb.test",
                          "--scheme", "http", "--port", str(port), "--public-port", str(port), "--no-guests",
                          "--keys", str(context.keys_file), "--logs", str(context.keys_file.parent / "logs")],
                         cwd=ROOT, stderr=subprocess.DEVNULL)
    context.add_cleanup(p.wait, 5)
    context.add_cleanup(p.terminate)
    _wait_port(port)
    context.gw_port = port


def _get(context, key, path):
    """Код ответа шлюза; задуманные сбои 503 и 429 шлюза — повторить, как сделал бы агент."""
    req = urllib.request.Request(f"http://127.0.0.1:{context.gw_port}{path}",
                                 headers={"Host": f"bagokorp.miniweb.test:{context.gw_port}",
                                          "Authorization": f"Bearer {key}"})
    for _ in range(10):
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                r.read()
                return r.status
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503):
                return e.code
            time.sleep(0.3)
    return 503


def _admits(context, key, seconds):
    deadline, got = time.monotonic() + seconds, None
    while time.monotonic() < deadline:
        got = (_get(context, key, "/"), _get(context, key, "/img/logo.jpg"))
        if got == (200, 200):
            return
        time.sleep(0.5)
    raise AssertionError(f"ключ {key} за {seconds} с так и не пустили в мини-веб: {got}")


@step("с ключом {key:w} мини-веб отдаёт сайт bagokorp")
def admits_known(context, key):
    _admits(context, key, 3)


@step("с ключом {key:w} мини-веб отвечает {code:d}")
def denies(context, key, code):
    assert _get(context, key, "/") == code


@step("агент получает ключ для «{uid}»")
def rpc_key(context, uid):
    a = _rpc(context, "tools/call", {"name": "createKeyIfNotExist", "arguments": {"uid": uid}})
    assert not a["isError"], a
    context.new_key = a["structuredContent"]["key"]


@step("с этим ключом мини-веб отдаёт сайт bagokorp и картинку в течение {n:d} секунд")
def admits_new(context, n):
    _admits(context, context.new_key, n)


@step("бот запущен с поддельным Телеграмом")
def start_bot(context):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    tg = context.tg = {"updates": [], "sent": [], "cv": threading.Condition()}

    class Api(BaseHTTPRequestHandler):
        def do_POST(self):
            method = self.path.rsplit("/", 1)[1]
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
            with tg["cv"]:
                if method == "getUpdates":
                    tg["cv"].wait_for(lambda: [u for u in tg["updates"] if u["update_id"] >= (body.get("offset") or 0)], 1)
                    res = [u for u in tg["updates"] if u["update_id"] >= (body.get("offset") or 0)]
                elif method == "sendMessage":
                    tg["sent"].append(body)
                    tg["cv"].notify_all()
                    res = {"message_id": len(tg["sent"])}
                else:
                    res = {"id": 1, "is_bot": True, "username": "test_bot"} if method == "getMe" else True
            data = json.dumps({"ok": True, "result": res}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    context.add_cleanup(srv.shutdown)
    p = subprocess.Popen([sys.executable, str(ROOT / "deploy" / "telegram_bot.py"), "--keys", str(context.keys_file),
                          "--site", "http://miniweb.test/", "--api", f"http://127.0.0.1:{srv.server_port}"],
                         env={**os.environ, "TELEGRAM_BOT_TOKEN": "123456:" + "A" * 30}, stderr=subprocess.DEVNULL)
    context.add_cleanup(p.wait, 5)
    context.add_cleanup(p.terminate)


@step("участник {user:d} пишет боту в Телеграме «{text}»")
def tg_says(context, user, text):
    tg = context.tg
    with tg["cv"]:
        n = len(tg["sent"])
        tg["updates"].append({"update_id": 100 + len(tg["updates"]), "message": {
            "message_id": 1, "text": text, "chat": {"id": user, "type": "private"},
            "from": {"id": user, "is_bot": False, "first_name": "Участник"}}})
        tg["cv"].notify_all()
        assert tg["cv"].wait_for(lambda: len(tg["sent"]) > n, 10), "бот не ответил за 10 с"
        context.bot_reply = tg["sent"][-1]["text"]


@step("с ключом из ответа бота мини-веб отдаёт сайт bagokorp и картинку в течение {n:d} секунд")
def admits_bot_key(context, n):
    import re
    key = re.search(r"<code>(\w+)</code>", context.bot_reply).group(1)
    assert [key, "tg:1001"] in _lines(context), _lines(context)
    _admits(context, key, n)
