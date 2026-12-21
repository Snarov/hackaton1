# Сметчик: PDF рабочей документации → answer.json

Разбор рабочей документации в PDF (скан без текстового слоя): материалы по спецификации и работы
по ведомости объёмов работ, у каждой строки — номер страницы PDF.
Без LLM и без сети: локальный OCR (RapidOCR на ONNX Runtime + Tesseract), модели уже лежат в `models/`.
Как устроено — в [SOLUTION.md](SOLUTION.md).

## Быстрый старт

Скачали папку — дальше четыре шага в терминале (macOS или Linux).

**1. Перейдите в папку проекта**

```bash
cd ~/Downloads/smetchik-vok-main        # путь к скачанной папке
```

**2. Поставьте Tesseract и uv** (один раз на машину; uv сам скачает нужный Python 3.12)

```bash
brew install tesseract uv               # macOS
```

```bash
sudo apt install tesseract-ocr          # Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**3. Создайте окружение и поставьте зависимости** (2–3 минуты)

```bash
uv venv --python 3.12 --seed --clear .venv && .venv/bin/pip install -r requirements.txt
```

**4. Запустите**

Веб-интерфейс — откроется браузер, туда перетаскиваете PDF:

```bash
.venv/bin/python ui.py
```

Или из командной строки — PDF на входе, `answer.json` на выходе:

```bash
.venv/bin/python solve.py документ.pdf answer.json
```

### Если что-то не так

| Ошибка | Что сделать |
|---|---|
| `command not found: uv` или `brew` | macOS без Homebrew: `curl -LsSf https://astral.sh/uv/install.sh \| sh`, затем откройте новый терминал; Tesseract — с [brew.sh](https://brew.sh) |
| `command not found: python3.12` | Не нужен: окружение создаёт uv (шаг 3) |
| `No module named 'cv2'` (или другой модуль) | Шаг 3 не прошёл до конца — повторите его целиком |
| `tesseract is not installed` | Шаг 2: `brew install tesseract` / `sudo apt install tesseract-ocr` |
| Порт 8765 занят | `.venv/bin/python ui.py --port 9000` |

Без uv тоже можно, если есть Python 3.11–3.12 (у onnxruntime/opencv для 3.13+ может не быть сборок;
системный `python3` бывает новее — проверьте `python3 --version`):

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

## Командная строка

```bash
.venv/bin/python solve.py документ.pdf answer.json
```

Рядом с ответом пишется `answer.report.json` — что не удалось прочитать (такие строки в ответ не
подставляются).

То же в Docker, без сети:

```bash
docker build -t smetchik .
docker run --rm --network none -v "$PWD/data:/data" smetchik /data/документ.pdf /data/answer.json
```

## Веб-интерфейс

Для проверки результата глазами: загрузить PDF, посмотреть материалы и работы рядом с листом,
откуда взята каждая строка, и скачать `answer.json`. Конвейер тот же, что у `solve.py`.

```bash
.venv/bin/python ui.py                 # откроет браузер на http://127.0.0.1:8765
.venv/bin/python ui.py --port 9000     # другой порт
.venv/bin/python ui.py --no-browser    # не открывать браузер
```

1. Перетащите PDF в окно или нажмите «Выбрать файл». Идёт разбор (~20 с на 9 листов), виден ход по листам.
2. Вкладки «Материалы», «Работы», «Не прочитано»; поиск по наименованию, марке, единице.
3. Щелчок по строке — справа открывается лист, строка-источник подсвечена в таблице. Над листом —
   номера листов: синие — ведомость объёмов работ, фиолетовые — спецификация.
4. Строки, разложенные из двойного значения («шт./м² 8/2»), помечены «из одной строки документа».
5. «Скачать answer.json» — ответ в формате задания; «Новый документ» — загрузить следующий.

Сервер слушает только 127.0.0.1, документ не покидает машину. Документы обрабатываются по одному:
следующий ждёт в очереди, видно, сколько впереди. Результаты хранятся в памяти сервера — после
перезапуска файл нужно загрузить заново. Остановить — Ctrl+C.

## Время и ресурсы

- Прогон на выданном документе (9 листов): ~22 с на Apple M5 Pro (CPU, без GPU), пик памяти ~2,6 ГБ.
  В Docker (linux/arm64 в виртуальной машине Docker Desktop на той же машине) ~95 с — виртуализация
  замедляет вычисления примерно вчетверо; вывод побайтно тот же.
- Сеть и LLM: не используются (сеть нужна только при установке зависимостей). Документ не покидает
  машину. Повторный запуск даёт тот же результат.
- Модели: RapidOCR (детектор PP-OCRv6 small, распознаватель PP-OCRv5 eslav) — в `models/rapidocr/`,
  Tesseract `eng` (запасной путь для чисел) — в `models/tessdata/`. Скачивать ничего не нужно,
  переменные окружения не нужны.

## Проверка

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q                                      # тесты; прогон документа — если он лежит в ./документы
.venv/bin/python tools/local_score.py ответ.json эталон.json -v    # локальная оценка по правилам API
.venv/bin/python tools/distort.py документ.pdf каталог/            # искажённые копии скана
sh tools/robustness.sh каталог/ эталон.json                        # прогон и оценка по каждой копии
```
