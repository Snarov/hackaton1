"""Печать таблиц из debug/tableNN.tsv в читаемом виде (пустые ячейки — «·»)."""
import glob
import sys

for f in sorted(glob.glob(f"{sys.argv[1] if len(sys.argv) > 1 else 'debug'}/table*.tsv")):
    print(f"=== {f}")
    for line in open(f, encoding="utf-8"):
        print(" | ".join(c if c else "·" for c in line.rstrip("\n").split("\t")))
