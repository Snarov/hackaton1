from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pymupdf


def iter_render_pdf(pdf_path: str | Path, dpi: int = 300, out_dir: str | Path | None = None):
    """Yield PDF pages as BGR images without keeping the whole document in memory."""
    output = Path(out_dir) if out_dir else None
    if output:
        output.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(pdf_path) as doc:
        for index, page in enumerate(doc, 1):
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            if pix.n == 4:
                arr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
            elif pix.n == 1:
                arr = cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
            else:
                arr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
            if output:
                cv2.imwrite(str(output / f"page_{index:02d}.png"), arr)
            yield arr


def render_pdf(pdf_path: str | Path, dpi: int = 300, out_dir: str | Path | None = None) -> list[np.ndarray]:
    """Render every PDF page to a BGR image at a fixed DPI."""
    return list(iter_render_pdf(pdf_path, dpi=dpi, out_dir=out_dir))
