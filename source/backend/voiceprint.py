"""بصمة صوت المستخدم: يميز صاحب الجهاز من غيره، وكل شيء يبقى على الجهاز.

النموذج: CAM++ من 3D-Speaker (Apache 2.0). هذه وسيلة راحة لتجاهل الأصوات الأخرى، وليست قفلًا أمنيًا:
تسجيل لصوتك أو تقليد متقن قد يخدعها.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("jarvis.voiceprint")
MODEL = Path(__file__).resolve().parent.parent / "models" / "speaker" / "campplus.onnx"
SAMPLES_NEEDED = 4
LEVELS = {"off": None, "lenient": 0.28, "normal": 0.38, "strict": 0.50}

FRAME, HOP, FFT, MELS = 400, 160, 512, 80


def _mel_bank() -> np.ndarray:
    mel = lambda f: 1127.0 * np.log(1 + np.asarray(f, float) / 700)
    lo, hi = mel(20.0), mel(8000.0)
    edges = lo + (hi - lo) * np.arange(MELS + 2) / (MELS + 1)
    m = mel(np.arange(FFT // 2) * 16000 / FFT)
    l, c, r = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    return np.maximum(0, np.minimum((m - l) / (c - l), (r - m) / (r - c)))


_BANK = _mel_bank()
_WINDOW = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(FRAME) / (FRAME - 1))) ** 0.85


def fbank(x: np.ndarray) -> np.ndarray:
    """مطابق لـ kaldi fbank بالإعدادات التي دُرّب عليها النموذج. x بين -1 و1."""
    n = 1 + (len(x) - FRAME) // HOP
    if n < 1:
        return np.zeros((0, MELS), np.float32)
    f = np.lib.stride_tricks.sliding_window_view(x.astype(np.float64), FRAME)[::HOP][:n]
    f = f - f.mean(1, keepdims=True)
    f = np.concatenate([f[:, :1] * (1 - 0.97), f[:, 1:] - 0.97 * f[:, :-1]], 1) * _WINDOW
    power = np.abs(np.fft.rfft(f, FFT)[:, :FFT // 2]) ** 2
    return np.log(np.maximum(power @ _BANK.T, np.finfo(np.float32).eps)).astype(np.float32)


def trim(pcm: bytes) -> np.ndarray:
    """يحذف الصمت من الطرفين والفواصل الطويلة."""
    x = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    n = len(x) // 320
    if n < 5:
        return x[:0]
    rms = np.sqrt((x[:n * 320].reshape(n, 320) ** 2).mean(1))
    keep = rms > max(0.0015, np.percentile(rms, 95) * 0.08)
    keep = np.convolve(keep, np.ones(5), "same") > 0
    return x[:n * 320].reshape(n, 320)[keep].ravel()


class Voiceprint:
    def __init__(self, home: Path, model: Path = MODEL):
        import onnxruntime as ort

        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 2
        opt.log_severity_level = 3
        self.net = ort.InferenceSession(str(model), opt, providers=["CPUExecutionProvider"])
        self.file = home / "voiceprint.npy"
        self.profile: np.ndarray | None = None
        try:
            saved = np.load(self.file, allow_pickle=False)
            if saved.ndim == 2 and saved.shape[1] == 192:
                self.profile = saved
        except (OSError, ValueError):
            pass

    def embed(self, pcm: bytes) -> np.ndarray | None:
        x = trim(pcm)
        if len(x) < 5000:  # أقل من ثلث ثانية كلام: لا يكفي للحكم
            return None
        if len(x) < 24000:  # الكلام القصير يُكرَّر حتى ثانية ونصف
            x = np.tile(x, int(np.ceil(24000 / len(x))))[:max(24000, len(x))]
        f = fbank(x[-160000:])
        e = self.net.run(None, {"x": (f - f.mean(0))[None]})[0][0]
        return e / (np.linalg.norm(e) + 1e-9)

    def score(self, pcm: bytes) -> float | None:
        """تشابه من -1 إلى 1 مع صاحب الجهاز، أو None إن تعذر الحكم."""
        if self.profile is None:
            return None
        e = self.embed(pcm)
        if e is None:
            return None
        center = self.profile.mean(0)
        center /= np.linalg.norm(center)
        # الوسط يمثل الصوت عمومًا، وأقرب تسجيل يمثل النداء القصير نفسه
        return float(max(e @ center, (self.profile @ e).max()))

    def save(self, embeddings: list[np.ndarray]) -> None:
        self.profile = np.stack(embeddings).astype(np.float32)
        self.file.parent.mkdir(parents=True, exist_ok=True)
        np.save(self.file, self.profile)

    def delete(self) -> None:
        self.profile = None
        self.file.unlink(missing_ok=True)


def load_voiceprint(home: Path) -> Voiceprint | None:
    try:
        return Voiceprint(home)
    except Exception as e:
        log.warning("تعذر تحميل بصمة الصوت (%s).", type(e).__name__)
        return None
