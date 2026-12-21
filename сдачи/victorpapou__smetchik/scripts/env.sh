#!/bin/sh
# shellcheck disable=SC1091
export PROJECT_ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
export PIP_CACHE_DIR="$PROJECT_ROOT/.cache/pip"
export UV_CACHE_DIR="$PROJECT_ROOT/.cache/uv"
export UV_PYTHON_INSTALL_DIR="$PROJECT_ROOT/.cache/python"
export PADDLE_PDX_CACHE_HOME="$PROJECT_ROOT/.cache/paddlex"
export HF_HOME="$PROJECT_ROOT/.cache/hf"
export XDG_CACHE_HOME="$PROJECT_ROOT/.cache/xdg"
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
