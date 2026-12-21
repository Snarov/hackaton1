"""Small local cross-layout evaluation. No OCR labels are imported by solve.py."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np


def page(tables, font, noisy=False):
    image = Image.new("L", (1690, 2050), 255)
    pen = ImageDraw.Draw(image)
    for top, widths, rows, count in tables:
        x0 = (image.width-sum(widths))//2
        # Optional tall caption. It is followed by a blank spacer row.
        y = top
        for i in range(count):
            height = 340 if i == 0 and len(rows) > 1 and not any(rows[1]) else 85
            x = x0
            for j, width in enumerate(widths):
                pen.rectangle((x,y,x+width,y+height), outline=24, width=2)
                if i < len(rows):
                    pen.text((x+12,y+height//2-20), rows[i][j], font=font, fill=16)
                x += width
            y += height
    if noisy:
        im = image.rotate(-2.4, resample=Image.Resampling.BILINEAR, fillcolor=255)
        im = im.filter(ImageFilter.GaussianBlur(.65))
        data = np.asarray(im) + np.random.default_rng(71).normal(0, 13, im.size[::-1])
        image = Image.fromarray(np.clip(data, 0, 255).astype(np.uint8))
    return image.convert("RGB")


def fixtures(target, font):
    # A quantity column in front of unit, a second form with the mark on the right,
    # consecutive sheets with missing headers and non-tabular negative controls.
    w = [110, 690, 260, 200, 250]
    h = ["№", "Наименование работ", "Объем", "Ед. изм.", "Примечание"]
    body = [["1","Установка решеток","18","шт.",""], ["2","Демонтаж щитов","47","шт.",""]]
    m = [120,700,160,245,220]
    head = ["Поз.", "Наименование", "Ед.", "Тип, марка", "Кол-во"]
    spec = [["1","Клапан обратный","шт.","К-12","27"], ["2","Фильтр","шт.","Ф-5","13"]]
    work_table = (75,w,[h,*body],14)
    mat_table = (120,m,[head,*spec],15)
    work_truth = [("works","Установка решеток","шт",18), ("works","Демонтаж щитов","шт",47)]
    mat_truth = [("materials","Клапан обратный","шт",27), ("materials","Фильтр","шт",13)]
    wrapped = [["1","Кронштейн для монтажа оборудования,","шт.","К-25","13"],
               ["","из нержавеющей стали","","А",""],
               ["2","Крышка","шт.","","38"],
               ["","Следующий раздел","","",""]]
    tables = [
        ("work", [work_table], work_truth),
        ("work_noise", [work_table], work_truth),
        ("spec", [mat_table], mat_truth),
        ("continuation", [(120,m,[["3","Короб","шт.","П-8","52"]],15)],
         [("materials","Короб","шт",52)]),
        ("spec_noise", [mat_table], mat_truth),
        ("stacked", [(110,w,[h,*body],8), (1090,m,[head,*spec],7)], work_truth+mat_truth),
        ("short", [(275,w,[h,*body],3)], work_truth),
        ("unrelated", [(125,[140,670,200,250],[["№","Сотрудник","Год","Кабинет"],
                        ["1","Алексей","2001","128"]],12)], []),
        ("high_header", [(105,m,[head, [""]*5, *spec],14)], mat_truth),
        ("wrap", [(105,m,[head, *wrapped],14)],
         [("materials","Кронштейн для монтажа оборудования, из нержавеющей стали","шт",13),
          ("materials","Крышка","шт",38)]),
    ]
    pages = [page(t, font, "noise" in label) for label,t,_ in tables]
    pages[0].save(target, resolution=200, save_all=True, append_images=pages[1:])
    return tables


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", default="solve.py")
    ap.add_argument("--out", type=Path, default=Path("out/stress"))
    ap.add_argument("--font", default="arial.ttf")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--report-only", action="store_true",
                    help="Measure another solver even when some cases fail")
    args = ap.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    target = args.out/"cases.pdf"
    cases = fixtures(target, ImageFont.truetype(args.font, 28))
    cmd = [sys.executable, args.solver, str(target), "--out", str(args.out)]
    if args.fast:
        cmd.append("--fast")
    subprocess.run(cmd, check=True)
    ans = json.loads((args.out/"answer.json").read_text(encoding="utf8"))
    report = {}
    for i, (label, _, expected) in enumerate(cases,1):
        found = Counter((k,r["name"],r["unit"],r["qty"]) for k in ans for r in ans[k] if r["page"]==i)
        truth = Counter(expected)
        report[label] = dict(matched=(truth & found).total(), expected=len(expected),
                             extra=(found-truth).total(), exact=found==truth)
    print(json.dumps(report, indent=2))
    (args.out/"check.json").write_text(json.dumps(report,indent=2), encoding="utf8")
    if not args.report_only and not all(case["exact"] for case in report.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
