# Сметчик: PDF рабочей документации → answer.json

Разбор рабочей документации в PDF: материалы по спецификации и работы по ведомости объёмов работ.
Без LLM и без сети: локальный OCR (RapidOCR на ONNX Runtime + Tesseract), модели лежат в `models/`.

## Установка

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Что ещё нужно из окружения:

- Python 3.11–3.12.
- Tesseract 5 (бинарник): `brew install tesseract` / `apt install tesseract-ocr`. Языковые модели не нужны: они в `models/tessdata/` (tessdata_best `rus`, `eng`, `osd`).
- Модели RapidOCR (детектор PP-OCRv6, распознавание PP-OCRv5 eslav/cyrillic) — в `models/rapidocr/`, скачивать ничего не нужно.

## Запуск

```bash
.venv/bin/python solve.py документ.pdf answer.json
```

## Время и ресурсы

- Прогон на выданном документе: … с на Apple M5 Pro (CPU, без GPU).
- Сеть и LLM: не используются. Документ не покидает машину.

## Проверка

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q                       # тесты; прогон документа — если он лежит в ./документы
.venv/bin/python tools/local_score.py ответ.json эталон.json -v   # локальная оценка по правилам API
```
