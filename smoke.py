"""Build two unrelated synthetic forms as scanned PDF pages and score exact fields."""
import argparse
import json
from pathlib import Path
from collections import Counter

from PIL import Image, ImageDraw, ImageFont

from solve import solve


def render(widths, rows, font):
    im = Image.new("RGB", (sum(widths) + 100, 1050), "white")
    draw = ImageDraw.Draw(im)
    for i in range(12):
        top = 45 + 80 * i
        x = 50
        for j, width in enumerate(widths):
            draw.rectangle((x, top, x + width, top + 80), outline="black", width=2)
            s = rows[i][j] if i < len(rows) else ""
            draw.text((x + 14, top + 20), s, fill="black", font=font)
            x += width
    return im


def check(font, out):
    out.mkdir(exist_ok=True, parents=True)
    face = ImageFont.truetype(font, 27)
    spec = render([110, 600, 280, 180, 240], [
        ["Поз.", "Наименование", "Тип, марка", "Ед.", "Количество"],
        ["1", "Секция длиной 12 м", "А-18", "шт.", "8"],
        ["2", "Песок", "", "кг", "152"],
    ], face).transpose(Image.Transpose.ROTATE_270)
    works = render([110, 660, 190, 240], [
        ["№", "Наименование работ", "Ед.", "Количество"],
        ["1", "Окраска поверхности", "", ""],
        ["", "- вручную", "м2", "17"],
        ["2", "Доставка груза", "км", "15,7"],
        ["3", "Потребное количество", "", ""],
        ["", "- эмаль", "кг", "22"],
    ], face)
    path = out / "synthetic.pdf"
    spec.save(path, resolution=200, save_all=True, append_images=[works])
    solve(path, out)
    expected = Counter([
        ("materials", 1, "Секция длиной 12 м", "шт", 8),
        ("materials", 1, "Песок", "кг", 152),
        ("works", 2, "Окраска поверхности вручную", "м2", 17),
        ("works", 2, "Доставка груза", "км", 15.7),
    ])
    actual = json.loads((out / "answer.json").read_text(encoding="utf8"))
    found = Counter((kind, r["page"], r["name"], r["unit"], r["qty"])
                    for kind, rows in actual.items() for r in rows)
    print("Exact matches", (found & expected).total(), "of", expected.total())
    print("Missing", list((expected - found).elements()), "Unexpected", list((found - expected).elements()))
    return found == expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", default="arial.ttf")
    args = parser.parse_args()
    raise SystemExit(0 if check(args.font, Path("out/smoke")) else 1)
