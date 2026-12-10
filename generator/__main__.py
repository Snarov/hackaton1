"""Посмотреть мир: python -m generator [зерно] [--sites N] [--cases] [--out ПАПКА]"""

import argparse
from collections import Counter

from .build import build_world
from .cases import candidates
from .world import load_config

ap = argparse.ArgumentParser(prog="python -m generator")
ap.add_argument("seed", type=int, nargs="?", default=7, help="зерно")
ap.add_argument("--sites", type=int, help="число сайтов вместо значения из config.toml")
ap.add_argument("--cases", action="store_true", help="показать кейсы и отбраковку")
ap.add_argument("--out", help="собрать мини-веб в эту папку: HTML и картинки")
args = ap.parse_args()

cfg = load_config()
if args.sites:
    cfg["число сайтов"] = args.sites
w = build_world(args.seed, cfg)

print(f"Зерно {args.seed}: сайтов {len(w.sites)}, страниц {len(w.pages)}, "
      f"следов {len(w.traces)}, фактов {len(w.facts)}, персонажей {len(w.persons)}")
print("Темы:", ", ".join(f"{t} {n}" for t, n in Counter(w.sites.values()).most_common()))
print("Языки страниц:", dict(Counter(w.langs.values())))

if args.out:
    from .render import render

    print("Собрано в", args.out, render(w, args.out, args.seed))

if args.cases:
    cs = candidates(w, cfg)
    print(f"\nКандидатов {len(cs)}:",
          dict(Counter(r for _, rs in cs for r in (rs or ["принят"]))))
    for c, rs in cs:
        mark = ("ПРИНЯТ" + (", трудный" if c.hard else "")) if not rs else "отбракован: " + "; ".join(rs)
        print(f"\n{c.question}\n  ответ: {w.visible(c.answer)}  [{mark}]")
        print("  сила доказательства:", ", ".join(f"{w.visible(a)} {v}" for a, v in
              sorted(c.strength.items(), key=lambda x: -x[1])),
              f"| ответов глазами участника: {c.seen_answers}")
        for t in c.traces:
            print(f"  {t.site}{t.page}: {t.subject.split('#')[0]} — {t.relation} — {t.object.split('#')[0]}")
