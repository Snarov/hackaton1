"""Конвейер разбора. Пока заглушка: рендер страниц; этапы добавляются по плану."""
from __future__ import annotations

import numpy as np
import pypdfium2 as pdfium

DPI = 300


def render_pages(pdf_path: str, dpi: int = DPI) -> list[np.ndarray]:
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        return [np.asarray(page.render(scale=dpi / 72, grayscale=True).to_pil().convert("L"))
                for page in pdf]
    finally:
        pdf.close()


def run(pdf_path: str) -> dict:
    pages = render_pages(pdf_path)
    _ = pages
    return {"materials": [], "works": []}
