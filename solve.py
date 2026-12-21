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
    from smetchik.pipeline import public, run

    full = run(src)
    report = full.get("_report", [])
    answer = public(full)
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(answer, f, ensure_ascii=False, indent=1)
    # что не удалось прочитать — отдельным файлом рядом с ответом: в ответ не подставляется
    if report:
        with open(f"{dst.removesuffix('.json')}.report.json", "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
        print(f"не прочитано: {len(report)} (см. отчёт рядом с ответом)", file=sys.stderr)
    print(f"{dst}: материалов {len(answer['materials'])}, работ {len(answer['works'])}, "
          f"{time.time() - t0:.1f} с", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
