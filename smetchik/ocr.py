from __future__ import annotations

from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

from .types import Token


def _tokens_from_arrays(boxes, texts, scores) -> list[Token]:
    result: list[Token] = []
    if boxes is None or texts is None:
        return result
    for box, text, score in zip(boxes, texts, scores or []):
        arr = np.asarray(box, dtype=float)
        if arr.ndim == 1 and len(arr) == 4:
            x1, y1, x2, y2 = arr
        else:
            x1, x2 = float(arr[:, 0].min()), float(arr[:, 0].max())
            y1, y2 = float(arr[:, 1].min()), float(arr[:, 1].max())
        result.append(Token(str(text), float(score), float(x1), float(y1), float(x2), float(y2)))
    return result


class RapidEngine:
    name = "rapid"

    def __init__(self, models_dir: str | Path, threads: int = 4):
        from rapidocr import EngineType, LangDet, LangRec, ModelType, OCRVersion, RapidOCR

        root = Path(models_dir).resolve()
        params = {
            "Global.model_root_dir": str(root),
            "Global.use_cls": False,
            "Global.text_score": 0.35,
            "Global.log_level": "error",
            "Global.max_side_len": 1800,
            "EngineConfig.onnxruntime.intra_op_num_threads": threads,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            "Det.engine_type": EngineType.ONNXRUNTIME,
            "Det.ocr_version": OCRVersion.PPOCRV5,
            "Det.model_type": ModelType.SERVER,
            "Det.lang_type": LangDet.CH,
            "Det.model_path": str(root / "ch_PP-OCRv5_det_server.onnx"),
            "Rec.engine_type": EngineType.ONNXRUNTIME,
            "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Rec.model_type": ModelType.MOBILE,
            "Rec.lang_type": LangRec.ESLAV,
            "Rec.model_path": str(root / "eslav_PP-OCRv5_rec_mobile.onnx"),
            "Rec.rec_batch_num": 8,
        }
        self._engine = RapidOCR(params=params)

    def ocr_page(self, image: np.ndarray) -> list[Token]:
        result = self._engine(image)
        return _tokens_from_arrays(result.boxes, result.txts, result.scores)

    def classification_probe(self, image: np.ndarray, max_side: int = 1000) -> list[Token]:
        scale = max_side / max(image.shape[:2])
        if scale < 1:
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        return self.ocr_page(image)

    def orientation_probe(self, image: np.ndarray) -> list[Token]:
        return self.ocr_page(image)

    def recognize_boxes(self, image: np.ndarray, tokens: Iterable[Token], padding: int = 8) -> list[tuple[str, float]]:
        from rapidocr.ch_ppocr_rec.typings import TextRecInput

        tokens = list(tokens)
        if not tokens:
            return []
        crops: list[np.ndarray] = []
        height, width = image.shape[:2]
        for token in tokens:
            x1 = max(0, int(token.x1) - padding)
            y1 = max(0, int(token.y1) - padding)
            x2 = min(width, int(token.x2) + padding)
            y2 = min(height, int(token.y2) + padding)
            crop = image[y1:y2, x1:x2]
            if crop.size == 0:
                crop = np.full((8, 8, 3), 255, dtype=np.uint8)
            crops.append(crop)
        recognizer = self._engine._load_rec_model()
        output = recognizer(TextRecInput(img=crops))
        return [(str(text), float(score)) for text, score in zip(output.txts or [], output.scores or [])]


class PaddleEngine:
    name = "paddle"

    def __init__(self, models_dir: str | Path):
        from paddleocr import PaddleOCR

        root = Path(models_dir).resolve()
        self._engine = PaddleOCR(
            text_detection_model_name="PP-OCRv5_server_det",
            text_recognition_model_name="eslav_PP-OCRv5_mobile_rec",
            text_detection_model_dir=str(root / "paddle" / "det"),
            text_recognition_model_dir=str(root / "paddle" / "rec"),
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            device="cpu",
            enable_mkldnn=False,
            cpu_threads=1,
        )

    def ocr_page(self, image: np.ndarray) -> list[Token]:
        results = self._engine.predict(image)
        if not results:
            return []
        result = results[0]
        boxes = []
        for box in result.get("rec_boxes", []):
            arr = np.asarray(box, dtype=float)
            boxes.append(arr)
        return _tokens_from_arrays(boxes, result.get("rec_texts", []), result.get("rec_scores", []))

    def orientation_probe(self, image: np.ndarray) -> list[Token]:
        return self.ocr_page(image)

    def classification_probe(self, image: np.ndarray, max_side: int = 1000) -> list[Token]:
        scale = max_side / max(image.shape[:2])
        if scale < 1:
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        return self.ocr_page(image)

    def recognize_boxes(self, image: np.ndarray, tokens: Iterable[Token], padding: int = 8) -> list[tuple[str, float]]:
        # PaddleOCR does not expose a stable batched recognition-only public API.
        # This optional backend therefore re-runs detection on small crops.
        output: list[tuple[str, float]] = []
        height, width = image.shape[:2]
        for token in tokens:
            x1 = max(0, int(token.x1) - padding)
            y1 = max(0, int(token.y1) - padding)
            x2 = min(width, int(token.x2) + padding)
            y2 = min(height, int(token.y2) + padding)
            crop = image[y1:y2, x1:x2]
            res = self._engine.predict(crop)
            if res and res[0].get("rec_texts"):
                texts = res[0]["rec_texts"]
                scores = res[0]["rec_scores"]
                best = max(range(len(texts)), key=lambda i: float(scores[i]))
                output.append((str(texts[best]), float(scores[best])))
            else:
                output.append(("", 0.0))
        return output


def create_engine(name: str, project_root: str | Path, threads: int = 4):
    root = Path(project_root).resolve()
    if name == "rapid":
        return RapidEngine(root / "models" / "rapidocr", threads=threads)
    if name == "paddle":
        return PaddleEngine(root / "models")
    raise ValueError(f"unknown OCR engine: {name}")
