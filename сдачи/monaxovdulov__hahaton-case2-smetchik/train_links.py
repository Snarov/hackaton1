"""Train on rendered artificial line breaks. Runs locally, separate from inference."""
import argparse
import json
from pathlib import Path
import random
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from grid import pages
from links import MODEL, features
from tables import line_fill, make_crops

TERMS = ("клапан", "сборный", "подвес", "квадратный", "оцинкованный", "крепление",
         "размером", "фланец", "сталь", "патрубок", "шкаф", "светлый", "поворотный",
         "переходной", "изолированный", "в комплекте", "для крепления", "из стали",
         "D50", "А-01", "80 мм", "12 В", "ГОСТ", "IP65", "М12", "220 В")


def example(font, width, rng):
    """Construct two physically adjacent lines with a known document boundary."""
    join = rng.random() < .5
    def phrase(length):
        words = [rng.choice(TERMS).capitalize()]
        while True:
            t = " ".join([*words, rng.choice(TERMS)])
            if font.getlength(t) > length:
                return " ".join(words)
            words = [t]
    line = phrase(width*rng.uniform(.82, .975) if join else width*rng.uniform(.27, .96))
    other = phrase(width*rng.uniform(.3, .98))
    if rng.random() < (.78 if join else .09):
        other = other[0].lower()+other[1:]
    if rng.random() < (.34 if join else .045):
        line += rng.choice([",", "-", "/"])
    return line, other, rng.random() < (.3 if join else .04), join


def artificial_file(path, fonts, seed, count):
    rng = random.Random(seed)
    images, labels = [], []
    for i in range(count):
        width = rng.randrange(420, 820)
        font = ImageFont.truetype(fonts[i % len(fonts)], rng.randrange(18, 28))
        paper = Image.new("L", (width+220, 1300), 255)
        pen = ImageDraw.Draw(paper)
        group = []
        for y in range(0, 1300, 100):
            a, b, mark, join = example(font, width, rng)
            for j, text in enumerate((a,b)):
                top = y+45*j
                pen.rectangle((10,top,10+width,top+45), outline=30)
                pen.text((18,top+5), text, font=font, fill=rng.randrange(0, 80))
                pen.text((width+18,top+5), "ГОСТ" if j and mark else "", font=font,fill=15)
            group.append((width, y, a, b, mark, join))
        labels.append(group)
        images.append(paper.convert("RGB"))
    images[0].save(path, resolution=200, save_all=True, append_images=images[1:])
    for image in images:
        image.close()
    return labels


def dataset(fonts, seed, count):
    x,y = [], []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"training.pdf"
        labels = artificial_file(path, fonts, seed, count)
        for index, raster in pages(path):
            for width, top, a, b, mark, join in labels[index-1]:
                fill = [line_fill(make_crops(raster[t+3:t+42,13:width+7]),width)
                        for t in (top, top+45)]
                x.append(features(*fill,a,b,mark))
                y.append(int(join))
    return np.asarray(x), np.asarray(y)


def fit(x, y):
    # Deterministic Newton steps on a regularized logistic loss.
    w = np.zeros(x.shape[1])
    reg = np.eye(len(w)) * .1
    reg[0,0] = 0
    for _ in range(20):
        p = 1 / (1+np.exp(-x@w))
        gradient = x.T @ (p-y) + reg@w
        hessian = (x.T * (p*(1-p))) @ x + reg
        w -= np.linalg.solve(hessian, gradient)
    return w.round(6).tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-fonts", nargs="+", default=["arial.ttf","calibri.ttf","times.ttf"])
    ap.add_argument("--test-font", default="verdana.ttf")
    ap.add_argument("--out", type=Path, default=MODEL)
    args = ap.parse_args()
    x,y = dataset(args.train_fonts, 43, 90)
    w = fit(x,y)
    model = {"weights": w, "threshold": .85}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(model,indent=2)+"\n",encoding="utf8")
    tx,ty = dataset([args.test_font], 811, 20)
    predicted = 1/(1+np.exp(-tx@w)) >= model["threshold"]
    print("Train pairs", len(x), "test", len(tx), "positive", int(ty.sum()))
    print("Correct merges", int((predicted & (ty==1)).sum()), "wrong merges",
          int((predicted & (ty==0)).sum()), "missed", int((~predicted & (ty==1)).sum()))


if __name__ == "__main__":
    main()
