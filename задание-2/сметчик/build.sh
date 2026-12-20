#!/usr/bin/env bash
# Сборка сайта второго задания «Сметчик»: страница и архив для участников -> deploy/task2-site/ (не в git).
#
#   задание-2/сметчик/build.sh [ОБЕЗЛИЧЕННЫЙ.pdf]
#
# PDF по умолчанию — ~/.cache/tender-autoresearch/public/vok_masked_v2.pdf: обезличенный скан ВОК
# (задание-2/mask_pdf.py) плюс закрашенная адресная привязка участка на листе 2. Исходники и эталон в архив не идут.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
PDF=${1:-$HOME/.cache/tender-autoresearch/public/vok_masked_v2.pdf}
OUT=$ROOT/deploy/task2-site
ZIP=zadanie-2-smetchik.zip
[ -s "$PDF" ] || { echo "нет PDF $PDF" >&2; exit 1; }
st=$(mktemp -d); trap 'rm -rf "$st"' EXIT
d=$st/сметчик
mkdir -p "$d/документы"
cp -r "$HERE/архив/." "$d/"
cp "$PDF" "$d/документы/ВОК_рабочая_документация.pdf"
mkdir -p "$OUT"
rm -f "$OUT/$ZIP"
# zip средствами Python: имена в UTF-8 (флаг 0x800 — распаковщики видят кириллицу), порядок и время фиксированы
python3 - "$st" "$OUT/$ZIP" <<'PY'
import sys, zipfile
from pathlib import Path
src, out = Path(sys.argv[1]), sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for f in sorted(p for p in src.rglob("*") if p.is_file()):
        info = zipfile.ZipInfo(str(f.relative_to(src)), date_time=(2026, 12, 20, 0, 0, 0))
        info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
        z.writestr(info, f.read_bytes())
PY
cp "$HERE/сайт/index.html" "$OUT/index.html"
echo "собрано в $OUT:"; ls -la "$OUT"; python3 -m zipfile -l "$OUT/$ZIP"
