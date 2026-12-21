#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p models/rapidocr models/paddle/det models/paddle/rec

fetch() {
  url="$1"
  out="$2"
  if [ -s "$out" ]; then
    echo "already present: $out"
  else
    echo "download: $out"
    mkdir -p "$(dirname "$out")"
    if command -v curl >/dev/null 2>&1; then
      curl -fL --retry 3 --connect-timeout 20 -o "$out.tmp" "$url"
    else
      python3 - "$url" "$out.tmp" <<'PYEOF'
import sys
import urllib.request
urllib.request.urlretrieve(sys.argv[1], sys.argv[2])
PYEOF
    fi
    mv "$out.tmp" "$out"
  fi
}

# ONNX copies used by the default RapidOCR backend.
fetch "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/det/ch_PP-OCRv5_det_server.onnx" "models/rapidocr/ch_PP-OCRv5_det_server.onnx"
fetch "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/eslav_PP-OCRv5_rec_mobile.onnx" "models/rapidocr/eslav_PP-OCRv5_rec_mobile.onnx"

# Native Paddle inference copies used by the optional PaddleOCR backend.
base_det="https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/paddle/PP-OCRv5/det/ch_PP-OCRv5_det_server"
base_rec="https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/paddle/PP-OCRv5/rec/eslav_PP-OCRv5_rec_mobile"
for f in inference.json inference.yml inference.pdiparams; do
  fetch "$base_det/$f" "models/paddle/det/$f"
  fetch "$base_rec/$f" "models/paddle/rec/$f"
done
fetch "$base_rec/ppocrv5_eslav_dict.txt" "models/paddle/rec/ppocrv5_eslav_dict.txt"

echo "Models are ready under $ROOT/models"
