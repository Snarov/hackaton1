# Воспроизводимый запуск без сети: всё нужное (модели OCR) уже лежит в репозитории.
#   docker build -t smetchik .
#   docker run --rm --network none -v "$PWD/data:/data" smetchik /data/документ.pdf /data/answer.json
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr libglib2.0-0 libgomp1 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY smetchik/ smetchik/
COPY models/ models/
COPY solve.py .

ENTRYPOINT ["python", "solve.py"]
