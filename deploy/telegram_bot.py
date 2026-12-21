"""Телеграм-бот хакатона: ключ и сдача текущего задания.

  «Получить ключ» (/key)       личный ключ к оценщику задания; уже выдан — тот же ключ снова
  «Сдать задание» (/submit)    ссылка на репозиторий GitHub; только с ключом, последняя сдача заменяет прежнюю
  «Что сдано» (/status)        текущая сдача

Участник в боте — его аккаунт Телеграма: uid = tg:<id>, так чужой ключ по имени не получить.
Бот отвечает только в личных сообщениях: в группе ключ увидели бы все.

С 20.12 (решение пользователя) бот обслуживает второе задание «Сметчик»: ключи — свой файл keys/keys-vok.tsv
(оценщик deploy/score_server.py), сдачи — keys/submissions-vok.tsv. Ключи мини-веба (keys/keys.tsv) бот
больше не выдаёт; выданные раньше работают, как работали. Запись — под той же блокировкой, что у make_keys.py.

  TELEGRAM_BOT_TOKEN=… python3 telegram_bot.py --keys keys/keys-vok.tsv --site http://hackathon2.hahaton.cloudpark.site/
  --submissions ПУТЬ  --api URL (сервер Bot API, для проверки — поддельный)

Только стандартная библиотека Python 3.11+, long polling (getUpdates): входящих портов не нужно.
"""

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_keys import KEYS, BadUid, create_key_if_not_exist  # noqa: E402
from submissions import BadRepo, NoKey, read, submit  # noqa: E402

KEY_BTN, SUBMIT_BTN, STATUS_BTN = "Получить ключ", "Сдать задание", "Что сдано"
KEYBOARD = {"keyboard": [[{"text": KEY_BTN}, {"text": SUBMIT_BTN}], [{"text": STATUS_BTN}]],
            "resize_keyboard": True, "is_persistent": True}
COMMANDS = [{"command": "key", "description": "Получить личный ключ к заданию «Сметчик»"},
            {"command": "submit", "description": "Сдать задание: ссылка на репозиторий GitHub"},
            {"command": "status", "description": "Что сейчас сдано"},
            {"command": "help", "description": "Что умеет бот"}]
LINK = re.compile(r"(?:https?://)?(?:www\.)?github\.com/\S*", re.IGNORECASE)


def help_text(site: str) -> str:
    return (
        "Бот хакатона, задание «Сметчик»: ключ к оценщику и сдача решения.\n\n"
        f"<b>{KEY_BTN}</b> (/key) — личный ключ к оценщику задания. Если ключ уже получали, придёт тот же. "
        "Это новый ключ, не ключ мини-веба из первого задания.\n"
        f"<b>{SUBMIT_BTN}</b> (/submit &lt;ссылка&gt;) — ссылка на ваш репозиторий GitHub. "
        "Сдавать можно сколько угодно раз, засчитывается последняя ссылка. Сначала нужен ключ.\n"
        f"<b>{STATUS_BTN}</b> (/status) — что сейчас сдано.\n\n"
        f"Задание, документ и описание API: {html.escape(site)}"
    )


def uid_of(user: dict) -> str:
    return f"tg:{user['id']}"


def contact_of(user: dict) -> str:
    name = " ".join(p for p in (user.get("first_name"), user.get("last_name")) if p)
    return " ".join(p for p in (f"@{user['username']}" if user.get("username") else "", name) if p)


def give_key(uid: str, keys: Path, site: str) -> str:
    uid, key, existing = create_key_if_not_exist(uid, keys)
    log(("возвращён существующий ключ: " if existing else "выдан ключ: ") + uid)
    head = "Ваш ключ к заданию «Сметчик» уже был выдан, вот он:" if existing else "Ваш личный ключ к заданию «Сметчик»:"
    api = site.rstrip("/") + "/api/score"
    return (f"{head}\n<code>{key}</code>\n\n"
            f"Передавайте его в запросе к оценщику:\n<code>Authorization: Bearer {key}</code>\n"
            f"Оценщик: <code>POST {html.escape(api)}</code> — проверять можно сколько угодно.\n\n"
            f"Задание и документ: {html.escape(site)}")


def do_submit(uid: str, repo: str, keys: Path, subs: Path | None, contact: str) -> str:
    try:
        out = submit(uid, repo, keys, subs, contact)
    except NoKey:
        return f"Сдавать задание можно только с ключом. Сначала нажмите «{KEY_BTN}» (/key)."
    except (BadRepo, BadUid) as e:
        return f"Задание не сдано: {html.escape(str(e))}."
    log(f"сдано задание: {uid} {contact} -> {out['repo']}")
    text = f"Задание сдано: {html.escape(out['repo'])}\nВремя сдачи: {out['submittedAt']} (UTC)"
    if out["replaced"]:
        text += f"\nПрежняя сдача ({html.escape(out['previous'])}) заменена."
    return text + "\n\nМожно сдать снова: засчитывается последняя ссылка."


def status(uid: str, keys: Path, subs: Path | None) -> str:
    got = read(subs or keys.parent / "submissions.tsv").get(uid)
    if not got:
        return f"Пока ничего не сдано. Пришлите ссылку на репозиторий GitHub или нажмите «{SUBMIT_BTN}»."
    return f"Сдано: {html.escape(got[0])}\nВремя сдачи: {got[1]} (UTC)"


def answer(msg: dict, keys: Path, subs: Path | None, site: str) -> str | None:
    """Входящее сообщение → текст ответа (HTML) или None, если отвечать не нужно."""
    chat, user = msg.get("chat") or {}, msg.get("from") or {}
    if chat.get("type") != "private" or "id" not in user or user.get("is_bot"):
        return None
    text = (msg.get("text") or "").strip()
    cmd, _, arg = text.partition(" ")
    cmd = cmd.split("@", 1)[0].lower()
    uid = uid_of(user)
    if cmd == "/key" or text == KEY_BTN:
        return give_key(uid, keys, site)
    if cmd == "/status" or text == STATUS_BTN:
        return status(uid, keys, subs)
    if cmd == "/submit" and arg.strip():
        return do_submit(uid, arg.strip(), keys, subs, contact_of(user))
    if cmd == "/submit" or text == SUBMIT_BTN:
        return "Пришлите ссылку на ваш репозиторий GitHub, например https://github.com/имя/репозиторий"
    if LINK.search(text):
        return do_submit(uid, LINK.search(text).group(0).rstrip(".,;)»"), keys, subs, contact_of(user))
    return help_text(site)


# ---------------------------------------------------------------------------------------------- Bot API


class Api:
    def __init__(self, base: str, token: str):
        self.url = f"{base.rstrip('/')}/bot{token}/"

    def __call__(self, method: str, _wait: float = 30, **params):
        params = {k: v for k, v in params.items() if v is not None}
        req = urllib.request.Request(self.url + method, json.dumps(params).encode(),
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=_wait) as r:
                out = json.loads(r.read())
        except urllib.error.HTTPError as e:
            out = json.loads(e.read() or b"{}")
        if not out.get("ok"):
            raise RuntimeError(f"{method}: {out.get('error_code')} {out.get('description')}")
        return out["result"]


def run(api: Api, keys: Path, subs: Path | None, site: str) -> None:
    me = api("getMe")
    api("setMyCommands", commands=COMMANDS)
    log(f"бот @{me.get('username')} запущен, ключи — {keys}, задание — {site}")
    offset, pause = None, 1
    while True:
        try:
            ups = api("getUpdates", 60, offset=offset, timeout=50, allowed_updates=["message"])
            pause = 1
        except (OSError, RuntimeError, ValueError) as e:
            log(f"getUpdates: {e!r}, повтор через {pause} с")
            time.sleep(pause)
            pause = min(pause * 2, 60)
            continue
        for up in ups:
            offset = up["update_id"] + 1
            msg = up.get("message")
            if not msg:
                continue
            try:
                text = answer(msg, keys, subs, site)
                if text:
                    api("sendMessage", chat_id=msg["chat"]["id"], text=text, parse_mode="HTML",
                        link_preview_options={"is_disabled": True}, reply_markup=KEYBOARD)
            except Exception as e:  # noqa: BLE001 — бот не должен падать от одного сообщения
                log(f"ошибка на сообщении {up['update_id']}: {e!r}")


def log(text: str) -> None:
    print(f"telegram_bot: {text}", file=sys.stderr, flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keys", default=str(KEYS), help="файл ключ<TAB>участник")
    ap.add_argument("--submissions", help="файл сдач (по умолчанию submissions.tsv рядом с ключами)")
    ap.add_argument("--site", required=True, help="сайт задания для участников, например http://hackathon2.miniweb.example/")
    ap.add_argument("--api", default="https://api.telegram.org", help="сервер Bot API")
    a = ap.parse_args()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not re.fullmatch(r"\d+:[\w-]{20,}", token):
        sys.exit("Нужен токен бота: TELEGRAM_BOT_TOKEN (выдаёт @BotFather)")
    try:
        run(Api(a.api, token), Path(a.keys), Path(a.submissions) if a.submissions else None, a.site)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
