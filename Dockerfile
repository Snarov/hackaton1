FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    XDG_CACHE_HOME=/app/.cache \
    HF_HOME=/app/.cache/hf \
    PADDLE_PDX_CACHE_HOME=/app/.cache/paddlex

WORKDIR /app

COPY requirements.txt ./
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl libgomp1 libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

COPY scripts ./scripts
RUN chmod +x scripts/download_models.sh && ./scripts/download_models.sh

COPY smetchik ./smetchik
COPY solve.py ./

ENTRYPOINT ["python", "-m", "smetchik"]
