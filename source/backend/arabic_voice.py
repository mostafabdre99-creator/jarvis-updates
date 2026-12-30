"""صوت عربي يعمل على الجهاز نفسه: لا إنترنت ولا حدود. نحو عُشر ثانية إلى نصف ثانية للجملة.

الخطوات: تشكيل الكلمات (بدونه النطق غير مفهوم) ← رموز النطق من eSpeak NG ← نموذج Piper.
"""
from __future__ import annotations

import ctypes
import json
import logging
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np

log = logging.getLogger("jarvis.voice")
DIR = Path(__file__).resolve().parent.parent / "models" / "voice-ar"
RATE = 24000
MARKS = "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652"
DIGITS = set("0123456789٠١٢٣٤٥٦٧٨٩")
# ما يخطئ المشكّل في نطقه من كلام كل يوم
SAY = {"دلوقتي": "دِلْوَقْتي", "مش": "مِش", "باشا": "باشا", "بكرة": "بُكْرَة", "بكره": "بُكْرَة", "إيه": "إيه", "ليه": "ليه", "كده": "كِدَه", "عايز": "عايِز",
       "ده": "دَه", "دي": "دي", "اللي": "إللي", "يا": "يا", "لسه": "لِسَّه", "برضه": "بَرْضُه", "عشان": "عَشان", "فين": "فين", "إزاي": "إزّاي", "تمام": "تَمام",
       "حاضر": "حاضِر", "أيوه": "أَيْوَه", "سيدي": "سَيِّدي", "بريف": "بْريف", "جارفيس": "جارْفيس"}
SPEED = {"calm": 1.12, "normal": 1.0, "fast": 0.85}
_loaded = None


class _Voice:
    def __init__(self) -> None:
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads, o.log_severity_level = 2, 3
        load = lambda n: ort.InferenceSession(str(DIR / n), o, providers=["CPUExecutionProvider"])
        self.speaker, self.marker = load("voice.onnx"), load("tashkeel.onnx")
        cfg = json.loads((DIR / "voice.json").read_text(encoding="utf8"))
        self.ids, self.rate = cfg["phoneme_id_map"], cfg["audio"]["sample_rate"]
        maps = json.loads((DIR / "tashkeel.json").read_text(encoding="utf8"))
        self.letters, self.hints = maps["input"], maps["hint"]
        self.marks = {i: "" if c == "_" else c for c, i in maps["target"].items()}
        if sys.platform == "win32":
            lib = ctypes.CDLL(str(DIR / "espeak-ng.dll"))
        else:   # للتطوير والاختبار فقط
            import espeakng_loader
            lib = ctypes.CDLL(espeakng_loader.get_library_path())
        lib.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        lib.espeak_TextToPhonemes.argtypes = [ctypes.POINTER(ctypes.c_char_p), ctypes.c_int, ctypes.c_int]
        lib.espeak_TextToPhonemes.restype = ctypes.c_char_p
        # المسار قد يحوي حروفًا عربية في اسم المستخدم، وهي مكتبة لا تفهم إلا ترميز النظام
        if lib.espeak_Initialize(2, 0, str(DIR).encode("mbcs" if sys.platform == "win32" else "utf8"), 0x8000) < 0 or lib.espeak_SetVoiceByName(b"ar"):
            raise RuntimeError("espeak")
        self.lib = lib

    def tashkeel(self, text: str) -> str:
        chars = [" " if c.isspace() else c for c in text if c not in MARKS]
        ids = [self.letters["#"] if c in DIGITS and "#" in self.letters else self.letters.get(c) for c in chars]
        known = [i for i in ids if i is not None]
        if not known:
            return text
        none = self.hints.get("", self.hints.get("_", 0))
        out = self.marker.run(None, {"char_inputs": np.array([known], np.int64), "diac_inputs": np.full((1, len(known)), none, np.int64),
                                     "input_lengths": np.array([len(known)], np.int64)})[0].flatten()
        marks = iter(self.marks.get(int(i), "") for i in out)
        marked = "".join(c + (next(marks, "") if i is not None else "") for c, i in zip(chars, ids))
        return " ".join(self._word(w) for w in marked.split())

    @staticmethod
    def _word(word: str) -> str:
        m = re.match(rf"^(\W*)([\w{MARKS}]+)(.*)$", word)
        if not m:
            return word
        before, core, after = m.groups()
        bare = re.sub(f"[{MARKS}]", "", core)
        if bare in SAY:
            return before + SAY[bare] + after
        # لا إعراب في الكلام اليومي: «الصوت» لا «الصوتَ»
        if len(bare) > 2:
            core = re.sub("[\u064b-\u0650\u0652]+(ا?)$", r"\1", core)
        return before + core + after

    def phonemes(self, text: str) -> str:
        out = ""
        for part, stop in re.findall(r"([^.!?؟،,؛;:\n…]+)([.!?؟،,؛;:\n…]*)", text):
            ptr = ctypes.c_char_p(part.strip().encode())
            while ptr.value:
                out += (self.lib.espeak_TextToPhonemes(ctypes.byref(ptr), 1, 2) or b"").decode("utf8", "ignore")
            out += "? " if stop[:1] in "?؟" and stop else "." if stop[:1] in ".!…\n" and stop else ", " if stop else ""
        return unicodedata.normalize("NFD", re.sub(r"\([a-z-]+\)", "", out).strip())

    def speak(self, text: str, speed: str) -> bytes:
        if not re.search(r"[^\W_]", text):
            return b""
        ids = [1, 0]
        for p in self.phonemes(self.tashkeel(text)):
            if p in self.ids:
                ids += [*self.ids[p], 0]
        if len(ids) < 4:
            return b""
        ids.append(2)
        wave = self.speaker.run(None, {"input": np.array([ids], np.int64), "input_lengths": np.array([len(ids)], np.int64),
                                       "scales": np.array([0.5, SPEED.get(speed, 1.0), 0.6], np.float32)})[0].flatten()
        n = int(len(wave) * RATE / self.rate)
        wave = np.interp(np.arange(n) * self.rate / RATE, np.arange(len(wave)), wave)
        return (wave / max(0.05, float(np.abs(wave).max())) * 26000).astype("<i2").tobytes()


def ready() -> bool:
    """يحمّل النموذج مرة واحدة. False إن كانت ملفاته ناقصة أو لم تعمل على هذا الجهاز."""
    global _loaded
    if _loaded is None:
        try:
            _loaded = _Voice()
        except Exception as e:
            log.warning("الصوت العربي المحلي: %s: %s", type(e).__name__, str(e)[:120])
            _loaded = False
    return bool(_loaded)


def synth(text: str, speed: str = "normal") -> bytes:
    return _loaded.speak(text, speed) if ready() else b""
