"""صوت احتياطي مجاني (أصوات Microsoft Edge العصبية) حين يتأخر Fish Audio أو يتعذر.

لا يحتاج مفتاحًا. نص الجملة وحده يُرسل إلى Microsoft.
"""
from __future__ import annotations

import asyncio
import logging

from .errors import ServiceError
from .fish_client import SAMPLE_RATE
from .text import is_arabic

log = logging.getLogger("jarvis.voice")
VOICES = {"ar": "ar-EG-ShakirNeural", "en": "en-GB-RyanNeural"}
QUIET = 330          # نحو 1% من أعلى قيمة


def decode(mp3: bytes) -> bytes:
    import miniaudio
    return miniaudio.decode(mp3, miniaudio.SampleFormat.SIGNED16, 1, SAMPLE_RATE).samples.tobytes()


def trim(pcm: bytes) -> bytes:
    """يحذف الصمت حول الجملة؛ الخدمة تضيف نحو ثانية تُسمع كأنها تأخير."""
    import numpy as np
    x = np.frombuffer(pcm, "<i2")
    loud = np.flatnonzero(np.abs(x.astype(np.int32)) > QUIET)
    if not len(loud):
        return pcm
    return x[max(0, loud[0] - SAMPLE_RATE // 40): loud[-1] + SAMPLE_RATE // 6].tobytes()


async def fetch(text: str) -> bytes:
    """نص -> MP3"""
    import edge_tts
    mp3 = b""

    async def stream() -> None:
        nonlocal mp3
        async for chunk in edge_tts.Communicate(text, VOICES["ar" if is_arabic(text) else "en"], rate="+4%").stream():
            if chunk["type"] == "audio":
                mp3 += chunk["data"]
    try:
        await asyncio.wait_for(stream(), 8 if len(text) < 300 else 25)
        return mp3
    except Exception as e:
        log.warning("الصوت الاحتياطي: %s", type(e).__name__)
        raise ServiceError("الصوت الاحتياطي", "تعذر تشغيل الصوت الآن.") from e


async def synth(text: str) -> bytes:
    """جملة -> PCM بمعدل 24 كيلوهرتز."""
    mp3 = await fetch(text)
    try:
        return await asyncio.to_thread(lambda: trim(decode(mp3)))
    except Exception as e:
        raise ServiceError("الصوت الاحتياطي", "تعذر تشغيل الصوت الآن.") from e
