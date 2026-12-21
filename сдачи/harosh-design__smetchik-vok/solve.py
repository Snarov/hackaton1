"""PDF → answer.json.  Запуск: python solve.py документ.pdf answer.json"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf")
    parser.add_argument("answer")
    parser.add_argument("--trace", type=Path, help="Сохранить строки OCR и исправления в отдельный JSON")
    args = parser.parse_args(argv[1:])
    src, dst = args.pdf, args.answer
    report_path = Path(f"{dst.removesuffix('.json')}.report.json")
    check_path = Path(f"{dst.removesuffix('.json')}.check.json")
    if args.trace and args.trace.resolve() in {Path(src).resolve(), Path(dst).resolve(), report_path.resolve(),
                                               check_path.resolve()}:
        parser.error("Для --trace нужен отдельный файл")
    t0 = time.time()
    from smetchik.pipeline import public, run

    trace = [] if args.trace else None
    full = run(src, trace=trace)
    report = full.get("_report", [])
    answer = public(full)
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(answer, f, ensure_ascii=False, indent=1)
    # что не удалось прочитать — отдельным файлом рядом с ответом: в ответ не подставляется
    if report:
        with report_path.open("w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
        print(f"не прочитано: {len(report)} (см. отчёт рядом с ответом)", file=sys.stderr)
    # сверка спецификации, ВОР и чертежей — отдельным файлом: на ответ не влияет
    check = full.get("_crosscheck")
    if check is not None:
        check_path.write_text(json.dumps(check, ensure_ascii=False, indent=1), encoding="utf-8")
        s = check["summary"]
        print(f"сверка: расходится {s['differs']}, нет пары {s['missing']}, в пределах запаса {s['close']}, "
              f"сходится {s['ok']} (см. {check_path.name})", file=sys.stderr)
    if args.trace:
        args.trace.write_text(json.dumps(trace, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8")
    print(f"{dst}: материалов {len(answer['materials'])}, работ {len(answer['works'])}, "
          f"{time.time() - t0:.1f} с", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
