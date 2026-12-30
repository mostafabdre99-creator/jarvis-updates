"""صوت جارفيس الثابت: يعمل على الجهاز نفسه، بالعربية والإنجليزية بنفس الشخص، دون إنترنت ولا حدود.

نموذج Supertonic 3 (نحو 100 مليون معامل) على المعالج. الجملة تجهز في أقل من ثانية.
"""
from __future__ import annotations

import logging
import re
import threading
import unicodedata
from pathlib import Path

import numpy as np

from .text import is_arabic

log = logging.getLogger("jarvis.voice")
DIR = Path(__file__).resolve().parent.parent / "models" / "voice"
NAMES = ("F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5")   # ترتيبها في voice.bin
DEFAULT = "M5"      # أعمقها، وأوضحها في العربية عند القياس
RATE, OUT = 44100, 24000
CHUNK, WIDTH = 512 * 6, 144          # عينات كل إطار، وعرض التمثيل الداخلي
STEPS = 6
SPEED = {"calm": 0.96, "normal": 1.06, "fast": 1.22}
_CLEAN = str.maketrans({c: " " for c in "_[]|/#\\*<>{}~^=→←•"} | {"–": "-", "—": "-", "“": '"', "”": '"', "’": "'", "‘": "'", "`": "'", "…": "."})
_lock = threading.Lock()
_loaded = None


def resample(wave: np.ndarray, source: int, target: int) -> np.ndarray:
    """بالطيف، فلا يدخل صفير من الترددات العالية."""
    n = int(len(wave) * target / source)
    spectrum = np.fft.rfft(wave)[:n // 2 + 1]
    return np.fft.irfft(spectrum, n) * (n / len(wave))


class _Voice:
    def __init__(self) -> None:
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads, o.log_severity_level = 4, 3
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")   # لا يشغل المعالج وهو ساكت
        load = lambda n: ort.InferenceSession(str(DIR / f"{n}.int8.onnx"), o, providers=["CPUExecutionProvider"])
        self.length, self.encoder, self.painter, self.vocoder = map(load, ("duration_predictor", "text_encoder", "vector_estimator", "vocoder"))
        self.index = np.fromfile(DIR / "unicode_indexer.bin", "<i4")
        raw = (DIR / "voice.bin").read_bytes()
        n, a, b, _, c, d = np.frombuffer(raw[:48], "<i8")
        values = np.frombuffer(raw[48:], "<f4")
        self.style, self.pace = values[:n * a * b].reshape(n, 1, a, b), values[n * a * b:].reshape(n, 1, c, d)

    def speak(self, text: str, name: str, speed: str) -> bytes:
        text = re.sub(r"\s+", " ", unicodedata.normalize("NFKD", text.translate(_CLEAN))).strip()
        text = "".join(c for c in text if ord(c) < 65536 and self.index[ord(c)] >= 0)
        if not re.search(r"[^\W_]", text):
            return b""
        if text[-1] not in ".!?؟:;،,":
            text += "."
        lang = "ar" if is_arabic(text) else "en"
        ids = self.index[[ord(c) for c in f"<{lang}>{text}</{lang}>"]].astype(np.int64)[None]
        who = NAMES.index(name if name in NAMES else DEFAULT)
        style, mask = self.style[who], np.ones((1, 1, ids.shape[1]), np.float32)
        seconds = float(self.length.run(None, {"text_ids": ids, "style_dp": self.pace[who], "text_mask": mask})[0].flatten()[0]) / SPEED.get(speed, 1.06)
        meaning = self.encoder.run(None, {"text_ids": ids, "style_ttl": style, "text_mask": mask})[0]
        frames = max(1, int(np.ceil(seconds * RATE / CHUNK)))
        # بذرة ثابتة: نفس الجملة بنفس النبرة كل مرة
        x = np.random.default_rng(7).standard_normal((1, WIDTH, frames)).astype(np.float32)
        keep = np.ones((1, 1, frames), np.float32)
        for step in range(STEPS):
            x = self.painter.run(None, {"noisy_latent": x, "text_emb": meaning, "style_ttl": style, "text_mask": mask, "latent_mask": keep,
                                        "current_step": np.array([step], np.float32), "total_step": np.array([STEPS], np.float32)})[0]
        wave = self.vocoder.run(None, {"latent": x})[0].flatten()[:int(seconds * RATE)]
        wave = resample(wave, RATE, OUT)
        loud = np.sqrt(np.mean(wave[np.abs(wave) > 0.01] ** 2)) if np.any(np.abs(wave) > 0.01) else 1.0
        return (np.clip(wave * min(0.13 / loud, 0.95 / float(np.abs(wave).max() + 1e-6)), -1, 1) * 32767).astype("<i2").tobytes()


def ready() -> bool:
    """يحمّل النموذج مرة واحدة. False إن كانت ملفاته ناقصة أو لم يعمل على هذا الجهاز."""
    global _loaded
    with _lock:
        if _loaded is None:
            try:
                _loaded = _Voice()
            except Exception as e:
                log.warning("صوت الجهاز: %s: %s", type(e).__name__, str(e)[:120])
                _loaded = False
        return bool(_loaded)


def synth(text: str, name: str = DEFAULT, speed: str = "normal") -> bytes:
    if not ready():
        return b""
    with _lock:
        return _loaded.speak(text, name, speed)
