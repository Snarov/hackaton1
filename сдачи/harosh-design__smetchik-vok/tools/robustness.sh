#!/bin/sh
# Прогон по искажённым копиям и локальная оценка против эталона.
#   sh tools/robustness.sh каталог_с_pdf эталон.json
DIR="$1"; GOLD="$2"; PY="${PY:-.venv/bin/python}"
for f in "$DIR"/*.pdf; do
  n=$(basename "$f" .pdf)
  t0=$(date +%s)
  "$PY" solve.py "$f" "$DIR/$n.json" 2>/dev/null
  t1=$(date +%s)
  printf "%-12s %4ss  " "$n" "$((t1 - t0))"
  "$PY" tools/local_score.py "$DIR/$n.json" "$GOLD" | tr '\n' ' ' | sed 's/  */ /g'
  echo
done
