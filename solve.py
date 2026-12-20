"""PDF → answer.json.  Запуск: python solve.py документ.pdf answer.json"""
from __future__ import annotations

import json
import sys
import time


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    src, dst = argv[1], argv[2]
    t0 = time.time()
    from smetchik.pipeline import run

    answer = run(src)
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(answer, f, ensure_ascii=False, indent=1)
    print(f"{dst}: материалов {len(answer['materials'])}, работ {len(answer['works'])}, "
          f"{time.time() - t0:.1f} с", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
