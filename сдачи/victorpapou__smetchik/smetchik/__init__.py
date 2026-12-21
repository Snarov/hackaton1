"""Deterministic scan-to-estimate extraction pipeline."""

from __future__ import annotations

import os
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_CACHE = _PROJECT_ROOT / ".cache"

# Keep every optional model/cache artifact inside the project even when the
# caller forgot to source scripts/env.sh.  Explicitly exported values win.
os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(_CACHE / "paddlex"))
os.environ.setdefault("HF_HOME", str(_CACHE / "hf"))
os.environ.setdefault("XDG_CACHE_HOME", str(_CACHE / "xdg"))
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
