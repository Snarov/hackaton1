"""Локальные движки OCR. Модели берутся только из каталога models/, сеть не используется."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
TESSDATA = MODELS / "tessdata"
RAPID = MODELS / "rapidocr"


@lru_cache(maxsize=None)
def rapid_engine(rec_model: str = "eslav_PP-OCRv5_rec_mobile.onnx"):
    from rapidocr import LangRec, OCRVersion, RapidOCR

    paths = {
        "det": RAPID / "PP-OCRv6_det_small.onnx",
        "cls": RAPID / "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
        "rec": RAPID / rec_model,
    }
    missing = [str(p) for p in paths.values() if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"нет моделей OCR: {missing}")
    return RapidOCR(params={
        "Global.log_level": "error",
        "EngineConfig.onnxruntime.intra_op_num_threads": 4,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        "Det.model_path": str(paths["det"]),
        "Cls.model_path": str(paths["cls"]),
        "Rec.model_path": str(paths["rec"]),
        "Rec.lang_type": LangRec.ESLAV,
        "Rec.ocr_version": OCRVersion.PPOCRV5,
    })


def rapid(img: np.ndarray, det: bool, cls: bool, rec: bool):
    """Единственная точка вызова RapidOCR. Флаги передаются всегда: движок запоминает их
    между вызовами, и без явной передачи результат зависел бы от предыдущего вызова."""
    if img.ndim == 2:
        img = np.stack([img] * 3, axis=-1)
    return rapid_engine()(img, use_det=det, use_cls=cls, use_rec=rec)


def rapid_ocr(img: np.ndarray):
    """Возвращает [(box(4x2), text, score)]."""
    r = rapid(img, det=True, cls=True, rec=True)
    if r.boxes is None:
        return []
    return [(np.asarray(b), t, float(s)) for b, t, s in zip(r.boxes, r.txts, r.scores)]


def tesseract(img, lang: str = "rus", psm: int = 7, whitelist: str | None = None) -> str:
    import pytesseract

    os.environ["TESSDATA_PREFIX"] = str(TESSDATA)
    cfg = f"--psm {psm} --oem 1"
    if whitelist:
        cfg += f" -c tessedit_char_whitelist={whitelist}"
    return pytesseract.image_to_string(img, lang=lang, config=cfg).strip()
