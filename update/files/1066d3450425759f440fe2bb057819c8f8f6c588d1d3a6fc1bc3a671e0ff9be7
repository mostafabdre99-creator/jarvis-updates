"""التعرف على كلمة "جارفيس" على الجهاز نفسه، دون إرسال أي صوت.

السمات من نموذج Google speech_embedding بصيغة ONNX كما نشره openWakeWord (Apache 2.0)،
والمصنّف الصغير فوقها (jarvis.npz) مدرَّب لهذا المشروع.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("jarvis.wake")
DIR = Path(__file__).resolve().parent.parent / "models" / "wake"
MEL_WINDOW, STEP, STACK = 76, 8, 8   # 76 إطارًا لكل بصمة، وكل 80 مللي ثانية، و8 بصمات لكل قرار
LEAD = 14400                          # هدوء يسبق المقطع كي تكتمل أول نافذة


class WakeModel:
    def __init__(self, folder: Path = DIR):
        import onnxruntime as ort

        opt = ort.SessionOptions()
        opt.intra_op_num_threads = opt.inter_op_num_threads = 1
        opt.log_severity_level = 3
        self.mel = ort.InferenceSession(str(folder / "melspectrogram.onnx"), opt, providers=["CPUExecutionProvider"])
        self.emb = ort.InferenceSession(str(folder / "embedding_model.onnx"), opt, providers=["CPUExecutionProvider"])
        self.net = None
        weights = folder / "jarvis.npz"
        if weights.exists():
            w = np.load(weights)
            self.net = [(w[f"w{i}"], w[f"b{i}"]) for i in range(int(w["layers"]))]
            self.mean, self.std, self.threshold = w["mean"], w["std"], float(w["threshold"])

    def embeddings(self, audio: np.ndarray) -> np.ndarray:
        """بصمة كل 80 مللي ثانية: (عدد، 96). الصوت int16 بتردد 16kHz."""
        mel = self.mel.run(None, {self.mel.get_inputs()[0].name: audio.astype(np.float32)[None]})[0]
        mel = mel.reshape(-1, 32) / 10 + 2
        starts = range(0, len(mel) - MEL_WINDOW + 1, STEP)
        if not len(starts):
            return np.zeros((0, 96), np.float32)
        batch = np.stack([mel[s:s + MEL_WINDOW] for s in starts])[..., None].astype(np.float32)
        return self.emb.run(None, {self.emb.get_inputs()[0].name: batch})[0].reshape(-1, 96)

    @staticmethod
    def windows(emb: np.ndarray) -> np.ndarray:
        n = len(emb) - STACK + 1
        return np.stack([emb[i:i + STACK].ravel() for i in range(n)]) if n > 0 else np.zeros((0, STACK * 96), np.float32)

    def classify(self, x: np.ndarray) -> np.ndarray:
        h = (x - self.mean) / self.std
        for i, (w, b) in enumerate(self.net):
            h = h @ w + b
            if i < len(self.net) - 1:
                h = np.maximum(h, 0)
        return 1 / (1 + np.exp(-np.clip(h[:, 0], -30, 30)))

    def score(self, pcm: bytes) -> tuple[float, int]:
        """(أعلى احتمال لوجود "جارفيس"، وموضع نهايته بالعينات)."""
        audio = np.frombuffer(pcm, dtype=np.int16)
        rng = np.random.default_rng(0)
        lead = rng.normal(0, 12, LEAD).astype(np.int16)
        x = self.windows(self.embeddings(np.concatenate([lead, audio, lead[:3200]])))
        if not len(x):
            return 0.0, 0
        p = self.classify(x)
        if len(p) > 1:
            p = (p[:-1] + p[1:]) / 2  # نطلب اتفاق نافذتين متتاليتين
        i = int(p.argmax())
        end = (i + STACK - 1) * STEP * 160 + MEL_WINDOW * 160 + 240 - LEAD
        return float(p[i]), max(0, min(end, len(audio)))


def load_wake_model() -> WakeModel | None:
    try:
        model = WakeModel()
        if model.net is not None:
            return model
        log.warning("ملف jarvis.npz غير موجود.")
    except Exception as e:
        log.warning("تعذر تحميل كاشف الاسم المحلي (%s).", type(e).__name__)
    return None
