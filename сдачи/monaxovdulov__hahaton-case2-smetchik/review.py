"""Render private local evidence for rejected rows. Never alters the output."""
import argparse
from base64 import b64encode
from html import escape
import json
from pathlib import Path

import cv2
import numpy as np

from grid import pages


def encode(image):
    return b64encode(cv2.imencode(".png", image)[1]).decode("ascii")


def show(cell):
    return " ".join(s for s, _ in cell["lines"]) or "∅"


def build(path, out):
    logs = [json.loads(s) for s in (out / "audit.jsonl").read_text(encoding="utf8").splitlines()]
    html = ["""<!doctype html><html lang="ru"><meta charset="utf-8">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
    <title>Сметчик · Проверка</title><style>
    body{margin:4vw auto;max-width:1160px;padding:0 3vw;background:#f2f5f6;color:#122d38;font:17px/1.55 system-ui}
    article{padding:1.2em;margin:1.3em 0;border:1px solid #d8e0e4;border-radius:14px;background:white}
    h1,h2{line-height:1.2}h2{font-size:20px;margin:0 0 1em;color:#934303}
    img{max-width:100%;border:1px solid #adb9be}
    table{border-collapse:collapse;margin-top:1em;width:100%}
    th,td{padding:.45em;text-align:left;border-bottom:1px solid #e4eaed}
    </style><h1>Строки для проверки</h1>
    <p>Эти строки не вошли в ответ. На изображении показан фрагмент исходного скана.
    Символ ∅ означает, что OCR не вернул текст. Файл содержит данные документа.</p>"""]
    reasons = {"quantity": "количество", "unit": "единица измерения",
               "name": "название", "missing_parent": "нет родительской работы"}
    total = 0
    for (page, image), log in zip(pages(path), logs, strict=True):
        h, w = image.shape
        mat = cv2.getRotationMatrix2D((w/2, h/2), log["angle"], 1.)
        aligned = cv2.warpAffine(image, mat, (w,h), borderValue=255)
        pending = [(i, table, r) for i, table in enumerate(log.get("tables", [log]), 1)
                   for r in table.get("rows", []) if r["status"].startswith("review_")]
        for index, table, row in pending:
            image = np.rot90(aligned, table["turns_ccw"])
            total += 1
            cells = row["cells"]
            x, y, right, bottom = zip(*(c["box"] for c in cells))
            crop = image[max(0,min(y)-6):max(bottom)+6, min(x):max(right)+1]
            reason = reasons[row["status"][7:]]
            html.append(f'<article><h2>Страница {page} · таблица {index} · строка сетки {row["row"]} · {reason}</h2>'
                        f'<img alt="Строка на скане" src="data:image/png;base64,{encode(crop)}">'
                        '<table><tr><th>Поле</th><th>Первое чтение</th><th>PP-OCRv5 East Slavic</th></tr>')
            for key,label in [("unit", "Единица"), ("qty", "Количество")]:
                text = show(cells[table["columns"][key]])
                other = row.get("second", {}).get(key, [""])[0] or "∅"
                html.append(f'<tr><td>{label}</td><td>{escape(text)}</td><td>{escape(other)}</td></tr>')
            html.append("</table></article>")
    html.append("</html>")
    (out / "review.html").write_text("\n".join(html), encoding="utf8")
    print("Rows for review", total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--out", type=Path, default=Path("out/run"))
    args = parser.parse_args()
    build(args.pdf, args.out)
