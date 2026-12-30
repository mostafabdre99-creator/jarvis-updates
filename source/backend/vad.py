"""كشف بداية الكلام ونهايته من إطارات 32 مللي ثانية (16kHz, PCM16)."""
from __future__ import annotations

import logging
import math
from array import array
from collections import deque
from typing import Callable

log = logging.getLogger("jarvis.vad")
FRAME_BYTES = 1024
FRAME_MS = 32


class EnergyVAD:
    """بديل بسيط إن تعذر تحميل Silero: يقارن الطاقة بمستوى ضوضاء متكيف."""

    def __init__(self) -> None:
        self.noise = 150.0

    def __call__(self, frame: bytes) -> float:
        a = array("h", frame)
        rms = math.sqrt(sum(x * x for x in a) / len(a))
        self.noise += (rms - self.noise) * (0.05 if rms < self.noise * 2 else 0.002)
        return max(0.0, min(1.0, (rms / max(self.noise, 60.0) - 1.5) / 4))

    def reset(self) -> None:
        pass


def load_vad() -> Callable[[bytes], float]:
    try:
        from pysilero_vad import SileroVoiceActivityDetector
        return SileroVoiceActivityDetector()
    except Exception as e:
        log.warning("تعذر تحميل Silero VAD (%s). سنستخدم كاشف الطاقة.", type(e).__name__)
        return EnergyVAD()


class Segmenter:
    """يحوّل الإطارات إلى أحداث: start, pause, resume, end, drop.

    pause يأتي بعد صمت قصير كي يبدأ تحويل الكلام إلى نص مبكرًا، قبل أن نتأكد من نهايته.
    """

    START_FRAMES = 3
    STRICT_FRAMES = 6      # أثناء كلام المساعد نطلب دليلًا أقوى حتى لا يقاطع نفسه
    PAUSE_FRAMES = 5       # ~160ms: نبدأ التحويل مبكرًا
    END_FRAMES = 17        # ~544ms: الحد الأقصى للانتظار
    QUICK_FRAMES = 9       # ~288ms: يكفي إن كانت الجملة مكتملة المعنى
    MIN_VOICED = 5
    PREROLL = 16
    MAX_FRAMES = 940       # ~30s

    def __init__(self, vad: Callable[[bytes], float]):
        self.vad = vad
        self.pre: deque[bytes] = deque(maxlen=self.PREROLL)
        self._tail = b""
        self.reset()

    def reset(self) -> None:
        self.frames: list[bytes] = []
        self.in_speech = False
        self.run = self.voiced = self.silence = 0
        self.paused = self.pause_sent = False
        self.pre.clear()

    def finish(self) -> bytes | None:
        """ينهي المقطع الآن، دون انتظار بقية الصمت."""
        if not self.in_speech or not self.paused or self.silence < self.QUICK_FRAMES:
            return None
        pcm, silence = b"".join(self.frames), self.silence
        self.reset()
        self.last_silence_ms = silence * FRAME_MS
        return pcm

    @property
    def silence_ms(self) -> int:
        return self.silence * FRAME_MS

    def push(self, data: bytes, strict: bool = False) -> list[tuple[str, bytes]]:
        data = self._tail + data
        events: list[tuple[str, bytes]] = []
        n = len(data) // FRAME_BYTES * FRAME_BYTES
        self._tail = data[n:]
        for i in range(0, n, FRAME_BYTES):
            self._frame(data[i:i + FRAME_BYTES], strict, events)
        return events

    def _frame(self, frame: bytes, strict: bool, events: list) -> None:
        p = self.vad(frame)
        if not self.in_speech:
            self.pre.append(frame)
            if p >= (0.8 if strict else 0.5):
                self.run += 1
            elif p < 0.35 or strict:
                self.run = 0
            if self.run >= (self.STRICT_FRAMES if strict else self.START_FRAMES):
                self.in_speech = True
                self.frames = list(self.pre)
                self.voiced, self.silence = self.run, 0
                self.paused = self.pause_sent = False
                events.append(("start", b""))
            return

        self.frames.append(frame)
        if p >= 0.35:
            self.voiced += 1
            self.silence = 0
            if self.paused:
                self.paused = False
                events.append(("resume", b""))
        else:
            self.silence += 1
            if self.silence == self.PAUSE_FRAMES and not self.pause_sent and self.voiced >= self.MIN_VOICED:
                self.paused = self.pause_sent = True  # تحويل مبكر واحد فقط لكل جملة، توفيرًا للطلبات
                events.append(("pause", b"".join(self.frames)))
        if self.silence >= self.END_FRAMES or len(self.frames) >= self.MAX_FRAMES:
            pcm, voiced = b"".join(self.frames), self.voiced
            silence = self.silence
            self.reset()
            self.last_silence_ms = silence * FRAME_MS
            events.append(("end", pcm) if voiced >= self.MIN_VOICED else ("drop", b""))

    last_silence_ms = 0
