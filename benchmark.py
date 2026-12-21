"""Exact single-line OCR benchmark, independent of private PDFs."""
import argparse
import json
import re
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ocr import Recognizer
from weights import MODELS


def generate(fonts):
    rng = np.random.default_rng(37)
    groups = {
        "qty": ["8", "13", "902", "10,5", "0,087", "2.061", "7/11", "-/3,7", "105,08", "0.009",
                "7,16", "11,003", "1/0,58", "36/-", "89", "0,6", "5", "1500", "18,2", "0,042"],
        "unit": ["м", "м²", "м³", "км", "шт.", "кг", "шт./м²", "км.тр", "км.каб", "компл."],
        "mark": ["ТК-14Б", "ГОСТ 1234-56", "ТУ 27.14-013", "АВВГ 3х16", "Ф25", "ПНД 40х2,4"],
        "name": ["Устройство основания", "Блок бетонный", "Монтаж опор на высоте 8 м",
                 "Укладка защитной ленты", "Крышка сборная", "Проверка изоляции"],
    }
    for font_path in fonts:
        font = ImageFont.truetype(font_path, 28)
        for group, labels in groups.items():
            for label in labels:
                left, top, right, bottom = font.getbbox(label)
                im = Image.new("L", (right - left + 10, 36), 255)
                ImageDraw.Draw(im).text((5 - left, (36 - bottom - top) // 2), label, font=font, fill=12)
                src = np.array(im)
                yield group, label, "clean", src
                smaller = cv2.resize(src, None, fx=.62, fy=.62, interpolation=cv2.INTER_AREA)
                blurred = cv2.GaussianBlur(smaller, (3, 3), .65)
                noisy = np.clip(blurred + rng.normal(0, 11, blurred.shape), 0, 255).astype(np.uint8)
                yield group, label, "noisy", noisy


def normalized(value):
    return re.sub(r"\s+", "", value.casefold()).replace(",", ".").replace("²", "2").replace("³", "3")


def run(fonts, models, repeats):
    data = list(generate(fonts))
    images = [item[-1] for item in data]
    report = {"fonts": fonts, "count": len(images), "repeats": repeats, "models": {}}
    outputs = {}
    for key in models:
        rec = Recognizer(key)
        rec(images[:8])
        times = []
        for _ in range(repeats):
            start = time.perf_counter()
            predictions = rec(images)
            times.append(time.perf_counter() - start)
        outputs[key] = [normalized(t) for t, _ in predictions]
        stats = {"median_ms_per_line": round(float(np.median(times)) * 1000 / len(images), 2)}
        for (group, label, variant, _), text in zip(data, outputs[key]):
            for field in (group, variant):
                hits = stats.setdefault(field, [0, 0])
                hits[0] += int(text == normalized(label))
                hits[1] += 1
        report["models"][key] = stats
        print(key, stats, flush=True)
    for i, a in enumerate(models):
        for b in models[i + 1:]:
            agree = [x == normalized(label) for (g, label, _, _), x, y
                     in zip(data, outputs[a], outputs[b]) if g == "qty" and x == y and x]
            report.setdefault("qty_agreement", {})[a + "+" + b] = [sum(agree), len(agree)]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fonts", nargs="+", default=["arial.ttf", "times.ttf", "ariali.ttf"])
    parser.add_argument("--models", nargs="+", default=list(MODELS), choices=MODELS)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path, default=Path("out/benchmark.json"))
    args = parser.parse_args()
    report = run(args.fonts, args.models, args.repeats)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
