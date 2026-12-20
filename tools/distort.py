"""Искажённые копии скана для проверки устойчивости: наклон, шум, размытие, JPEG, низкое
разрешение, бледная печать, лист вверх ногами. Номера листов сохраняются — эталон тот же.

  python tools/distort.py документ.pdf каталог/      → каталог/<вариант>.pdf
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image

DPI = 300


def pages(pdf_path: str) -> list[tuple[np.ndarray, tuple[float, float]]]:
    pdf = pdfium.PdfDocument(pdf_path)
    out = [(np.asarray(p.render(scale=DPI / 72, grayscale=True).to_pil().convert("L")), p.get_size()) for p in pdf]
    pdf.close()
    return out


def rotate(img: np.ndarray, deg: float) -> np.ndarray:
    h, w = img.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR, borderValue=255)


def noise_blur(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    x = cv2.GaussianBlur(img, (3, 3), 0.9).astype(np.float32)
    x += rng.normal(0, 18, x.shape)
    return np.clip(x, 0, 255).astype(np.uint8)


def jpeg(img: np.ndarray, q: int = 25) -> np.ndarray:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    return cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)


def low_dpi(img: np.ndarray, dpi: int = 150) -> np.ndarray:
    h, w = img.shape
    small = cv2.resize(img, (int(w * dpi / DPI), int(h * dpi / DPI)), interpolation=cv2.INTER_AREA)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def faded(img: np.ndarray) -> np.ndarray:
    x = img.astype(np.float32)
    return np.clip(255 - (255 - x) * 0.45 + 0, 0, 255).astype(np.uint8)


def variants(rng: np.random.Generator):
    yield "tilt+1.5", lambda i, im: rotate(im, 1.5)
    yield "tilt-2", lambda i, im: rotate(im, -2.0)
    yield "noise_blur", lambda i, im: noise_blur(im, rng)
    yield "jpeg25", lambda i, im: jpeg(im, 25)
    yield "dpi150", lambda i, im: low_dpi(im, 150)
    yield "faded", lambda i, im: faded(im)
    yield "upside_down", lambda i, im: np.ascontiguousarray(im[::-1, ::-1])
    yield "combo", lambda i, im: jpeg(noise_blur(rotate(low_dpi(im, 200), 0.8 * (-1) ** i), rng), 40)


def save_pdf(imgs: list[np.ndarray], sizes, path: Path) -> None:
    pil = [Image.fromarray(im) for im in imgs]
    pil[0].save(path, save_all=True, append_images=pil[1:], resolution=DPI)


def main() -> int:
    src, dst = sys.argv[1], Path(sys.argv[2])
    dst.mkdir(parents=True, exist_ok=True)
    pg = pages(src)
    for name, fn in variants(np.random.default_rng(0)):
        save_pdf([fn(i, im) for i, (im, _) in enumerate(pg)], [s for _, s in pg], dst / f"{name}.pdf")
        print(dst / f"{name}.pdf")
    return 0


if __name__ == "__main__":
    sys.exit(main())
