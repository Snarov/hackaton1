"""Выдать личные ключи участникам: дописывает keys/keys.tsv (ключ<TAB>участник).

  python3 make_keys.py участники.txt      по ключу на строку файла (имя или команда)
  python3 make_keys.py --count 50         50 ключей без имён: участник-01, участник-02, …

У кого ключ уже есть, тому новый не выдаётся: повторный запуск дописывает только новых.
Ключи по одному выдаёт и сервер ключей (keys_mcp.py); файл общий, запись под блокировкой.
Шлюз перечитывает keys.tsv сам, новые ключи работают через несколько секунд, без перезапуска.
Ключ участник передаёт в каждом запросе: Authorization: Bearer <ключ>.
"""

import fcntl
import secrets
import string
import sys
from contextlib import contextmanager
from pathlib import Path

KEYS = Path(__file__).resolve().parent / "keys" / "keys.tsv"
ALPHABET = string.ascii_lowercase + string.digits
UID_MAX = 128


class BadUid(ValueError):
    """Имя участника нельзя записать в файл ключей."""


def check_uid(uid: object) -> str:
    if not isinstance(uid, str) or not uid.strip():
        raise BadUid("uid — непустая строка")
    uid = uid.strip()
    if len(uid) > UID_MAX:
        raise BadUid(f"uid длиннее {UID_MAX} символов")
    if any(ch < " " or ch == "\x7f" for ch in uid):
        raise BadUid("в uid не должно быть табуляций, переводов строк и других служебных символов")
    return uid


@contextmanager
def _locked(path: Path):
    """Файл ключей под исключительной блокировкой: (ключи, участники, файл для дописывания)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            f.seek(0)
            keys, owners = set(), {}
            for ln in f.read().splitlines():
                if not ln.strip() or ln.startswith("#"):
                    continue
                key, _, owner = ln.partition("\t")
                keys.add(key.strip())
                owners.setdefault(owner.strip(), key.strip())
            yield keys, owners, f
            f.flush()
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _new_key(taken: set) -> str:
    while True:
        key = "".join(secrets.choice(ALPHABET) for _ in range(24))
        if key not in taken:
            return key


def issue(uids: list, path: Path = KEYS) -> list:
    """Выдать ключи тем, у кого их нет: [(участник, ключ, ключ уже был)]."""
    uids = [check_uid(u) for u in uids]
    out = []
    with _locked(path) as (keys, owners, f):
        for uid in uids:
            if uid in owners:
                out.append((uid, owners[uid], True))
                continue
            key = _new_key(keys)
            keys.add(key)
            owners[uid] = key
            f.write(f"{key}\t{uid}\n")
            out.append((uid, key, False))
    return out


def create_key_if_not_exist(uid: str, path: Path = KEYS) -> tuple:
    """(участник, ключ, ключ уже был): новый ключ или тот, что у участника уже есть."""
    return issue([uid], path)[0]


def main() -> None:
    args = sys.argv[1:]
    path = KEYS
    if args[:1] == ["--keys"] and len(args) >= 2:  # другой файл ключей, например keys/keys-vok.tsv второго задания
        path, args = Path(args[1]), args[2:]
    if not args:
        sys.exit(__doc__)
    if args[0] == "--count":
        names = [f"участник-{i:02d}" for i in range(1, int(args[1]) + 1)]
    else:
        names = [ln.strip() for ln in Path(args[0]).read_text().splitlines() if ln.strip()]
    got = issue(names, path)
    new = [f"{key}\t{uid}" for uid, key, existed in got if not existed]
    print("\n".join(new))
    print(f"\nдописано ключей: {len(new)}, уже были: {len(got) - len(new)} -> {path}", file=sys.stderr)


if __name__ == "__main__":
    main()
