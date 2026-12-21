"""CPU-only recognition of single lines, batched by width."""
import cv2
import numpy as np
import onnxruntime as ort
import yaml

from weights import verified_paths

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)


class Recognizer:
    def __init__(self, key, threads=2):
        model, cfg = verified_paths(key)
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
        opts.use_deterministic_compute = True
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(str(model), opts, providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0].name
        symbols = yaml.safe_load(cfg.read_text(encoding="utf-8"))["PostProcess"]["character_dict"]
        self.alphabet = ["", *symbols, " "]

    def __call__(self, images):
        results = [None] * len(images)
        widths = [min(3200, max(8, round(im.shape[1] * 48 / im.shape[0]))) for im in images]
        order = sorted(range(len(images)), key=widths.__getitem__)
        start = 0
        while start < len(order):
            end = start + 1
            while end < min(start + 8, len(order)):
                width = widths[order[end]]
                if width * (end-start+1) > 6000 or width > max(768, 2*widths[order[start]]):
                    break
                end += 1
            batch = order[start:end]
            start = end
            size = max(96, ((widths[batch[-1]] + 31) // 32) * 32)
            x = np.zeros((len(batch), 3, 48, size), dtype=np.float32)
            for j, i in enumerate(batch):
                gray = cv2.resize(images[i], (widths[i], 48))
                x[j, :, :, :widths[i]] = gray.astype(np.float32) / 127.5 - 1
            scores = self.session.run(None, {self.input: x})[0]
            if scores.shape[-1] != len(self.alphabet):
                raise ValueError((scores.shape, len(self.alphabet)))
            for i, matrix in zip(batch, scores):
                ids = matrix.argmax(axis=1)
                keep = (ids != 0) & np.r_[True, ids[1:] != ids[:-1]]
                text = "".join(self.alphabet[n] for n in ids[keep]).strip()
                conf = float(matrix.max(axis=1)[keep].mean()) if text else 0.
                results[i] = (text, round(conf, 4))
        return results
