"""Выдать личные ключи участникам: дописывает keys/keys.tsv (ключ<TAB>участник).

  python3 make_keys.py участники.txt      по ключу на строку файла (имя или команда)
  python3 make_keys.py --count 50         50 ключей без имён: участник-01, участник-02, …

Шлюз перечитывает keys.tsv сам, новые ключи работают через несколько секунд, без перезапуска.
Ключ участник передаёт в каждом запросе: Authorization: Bearer <ключ>.
"""

import secrets
import string
import sys
from pathlib import Path

KEYS = Path(__file__).resolve().parent / "keys" / "keys.tsv"
ALPHABET = string.ascii_lowercase + string.digits


def main() -> None:
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    if args[0] == "--count":
        names = [f"участник-{i:02d}" for i in range(1, int(args[1]) + 1)]
    else:
        names = [ln.strip() for ln in Path(args[0]).read_text().splitlines() if ln.strip()]
    KEYS.parent.mkdir(exist_ok=True)
    have = KEYS.read_text().splitlines() if KEYS.exists() else []
    taken = {ln.split("\t")[0] for ln in have}
    out = []
    for name in names:
        key = "".join(secrets.choice(ALPHABET) for _ in range(24))
        assert key not in taken
        out.append(f"{key}\t{name}")
    with KEYS.open("a") as f:
        f.writelines(ln + "\n" for ln in out)
    print("\n".join(out))
    print(f"\nдописано ключей: {len(out)} -> {KEYS}", file=sys.stderr)


if __name__ == "__main__":
    main()
