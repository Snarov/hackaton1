# Сметчик: PDF рабочей документации → answer.json

Разбор рабочей документации в PDF (скан без текстового слоя): материалы по спецификации и работы
по ведомости объёмов работ, у каждой строки — номер страницы PDF.
Без LLM и без сети: локальный OCR (RapidOCR на ONNX Runtime + Tesseract), модели лежат в `models/`.
Как устроено — в [SOLUTION.md](SOLUTION.md).

## Установка

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Что ещё нужно из окружения:

- Python 3.11–3.12 (у колёс onnxruntime/opencv для 3.13+ может не быть сборок).
- Tesseract 5 — только бинарник: `brew install tesseract` / `apt install tesseract-ocr`.
  Языковые модели не нужны: они в `models/tessdata/` (tessdata_best `rus`, `eng`, `osd`).
- Модели RapidOCR (детектор PP-OCRv6 small, распознаватель PP-OCRv5 eslav) — в `models/rapidocr/`,
  скачивать ничего не нужно. Переменные окружения не нужны.

## Запуск

Одна команда: PDF на входе, `answer.json` на выходе.

```bash
.venv/bin/python solve.py документ.pdf answer.json
```

Рядом с ответом пишется `answer.report.json` — что не удалось прочитать (такие строки в ответ не
подставляются). С `SMETCHIK_DEBUG=каталог` в каталог сохраняются выпрямленные листы, найденные сетки
и распознанные таблицы (`python tools/show_tables.py каталог`).

То же в Docker, без сети:

```bash
docker build -t smetchik .
docker run --rm --network none -v "$PWD/data:/data" smetchik /data/документ.pdf /data/answer.json
```

## Время и ресурсы

- Прогон на выданном документе (9 листов): ~22 с на Apple M5 Pro (CPU, без GPU), пик памяти ~2,6 ГБ.
  В Docker (linux/arm64 в виртуальной машине Docker Desktop на той же машине) ~95 с — виртуализация
  замедляет вычисления примерно вчетверо; вывод побайтно тот же.
- Сеть и LLM: не используются. Документ не покидает машину. Повторный запуск даёт тот же результат.

## Проверка

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q                                      # тесты; прогон документа — если он лежит в ./документы
.venv/bin/python tools/local_score.py ответ.json эталон.json -v    # локальная оценка по правилам API
.venv/bin/python tools/distort.py документ.pdf каталог/            # искажённые копии скана
sh tools/robustness.sh каталог/ эталон.json                        # прогон и оценка по каждой копии
```
