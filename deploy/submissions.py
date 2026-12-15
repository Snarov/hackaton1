"""Сдача задания: участник с ключом сдаёт ссылку на свой репозиторий GitHub.

Сдавать можно сколько угодно раз, у участника хранится только последняя сдача (прежняя
перезаписывается). Сдать может только тот, кому уже выдан ключ (keys/keys.tsv).
Сдачи лежат в keys/submissions.tsv рядом с ключами: участник<TAB>репозиторий<TAB>время<TAB>контакт,
запись под блокировкой файла. Пишут сервер ключей (keys_mcp.py) и телеграм-бот (telegram_bot.py).

  python3 submissions.py            показать сдачи (по умолчанию deploy/keys/submissions.tsv)
  python3 submissions.py ФАЙЛ
"""

import fcntl
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from make_keys import KEYS, _locked, check_uid

SUBMISSIONS = KEYS.parent / "submissions.tsv"
HEADER = "# участник\tрепозиторий\tвремя сдачи (UTC)\tконтакт\n"
REPO = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([A-Za-z0-9._-]{1,100})/?",
                  re.IGNORECASE)


class BadRepo(ValueError):
    """Это не ссылка на репозиторий GitHub."""


class NoKey(LookupError):
    """У участника нет ключа: сдавать ему ещё нечего."""


def check_repo(repo: object) -> str:
    """Ссылка на репозиторий GitHub → https://github.com/<владелец>/<репозиторий>."""
    if not isinstance(repo, str) or not repo.strip():
        raise BadRepo("repo — непустая строка, ссылка на репозиторий GitHub")
    m = REPO.fullmatch(repo.strip())
    name = m and m.group(2).removesuffix(".git")
    if not m or name in ("", ".", ".."):
        raise BadRepo("нужна ссылка на сам репозиторий GitHub: https://github.com/<владелец>/<репозиторий>")
    return f"https://github.com/{m.group(1)}/{name}"


def _clean(text: object) -> str:
    return "".join(" " if ch < " " or ch == "\x7f" else ch for ch in str(text or "")).strip()[:200]


def read(path: Path = SUBMISSIONS) -> dict:
    """{участник: (репозиторий, время, контакт)}."""
    out = {}
    if path.exists():
        for ln in path.read_text(encoding="utf-8").splitlines():
            if ln.strip() and not ln.startswith("#"):
                uid, repo, at, contact = (ln.split("\t") + ["", "", ""])[:4]
                out[uid] = (repo, at, contact)
    return out


def has_key(uid: str, keys: Path = KEYS) -> bool:
    with _locked(keys) as (_, owners, _f):
        return uid in owners


def submit(uid: object, repo: object, keys: Path = KEYS, path: Path | None = None, contact: str = "") -> dict:
    """Сдать задание: последняя сдача участника заменяет прежнюю.

    → {"uid", "repo", "submittedAt", "replaced": была ли прежняя сдача, "previous": её репозиторий или None}.
    """
    uid, repo = check_uid(uid), check_repo(repo)
    if not has_key(uid, keys):
        raise NoKey(f"у «{uid}» нет ключа: сначала нужно получить ключ")
    path = path or keys.parent / SUBMISSIONS.name
    at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            f.seek(0)
            rows, old, contact = [], None, _clean(contact)
            for ln in f.read().splitlines():
                if not ln.strip() or ln.startswith("#"):
                    continue
                cols = ln.split("\t") + ["", "", ""]
                if cols[0] == uid:
                    old, contact = cols[1], contact or cols[3]  # без нового контакта остаётся прежний
                    continue
                rows.append(ln + "\n")
            rows.append(f"{uid}\t{repo}\t{at}\t{contact}\n")
            f.seek(0)
            f.truncate()
            f.write(HEADER + "".join(rows))
            f.flush()
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
    return {"uid": uid, "repo": repo, "submittedAt": at, "replaced": old is not None, "previous": old}


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else SUBMISSIONS
    got = read(path)
    for uid, (repo, at, contact) in sorted(got.items(), key=lambda x: x[1][1]):
        print(f"{at}  {repo}  {uid}  {contact}")
    print(f"\nсдали: {len(got)} -> {path}", file=sys.stderr)


if __name__ == "__main__":
    main()
