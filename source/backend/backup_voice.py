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


def _loud(pcm: bytes):
    import numpy as np
    return np.flatnonzero(np.abs(np.frombuffer(pcm, "<i2").astype(np.int32)) > QUIET)


def _from_first_sound(pcm: bytes) -> bytes:
    loud = _loud(pcm)
    return pcm[max(0, int(loud[0]) - SAMPLE_RATE // 40) * 2:] if len(loud) else b""


def trim(pcm: bytes, start: bool = True) -> bytes:
    """يحذف الصمت حول الجملة؛ الخدمة تضيف نحو ثانية تُسمع كأنها تأخير."""
    loud = _loud(pcm)
    if not len(loud):
        return b""
    first = max(0, int(loud[0]) - SAMPLE_RATE // 40) if start else 0
    return pcm[first * 2:(int(loud[-1]) + SAMPLE_RATE // 6) * 2]


FRAME, SAMPLES = 144, 576   # إطار MP3 واحد من هذه الخدمة: 48 كيلوبت، 24 كيلوهرتز
FIRST = 14                  # إطارات قبل أول صوت، نحو ثلث ثانية
HEDGE = 2.0                 # إن لم يصل شيء خلالها نفتح محاولة ثانية بالتوازي


async def _mp3(text: str):
    import edge_tts
    async for chunk in edge_tts.Communicate(text, VOICES["ar" if is_arabic(text) else "en"], rate="+4%").stream():
        if chunk["type"] == "audio" and chunk["data"]:
            yield chunk["data"]


async def _first_of_two(text: str):
    """اتصال واحد عالق كان يعني 8 ثوانٍ من الصمت. نبدأ آخر، ونكمل مع من يصل أولًا."""
    queue: asyncio.Queue = asyncio.Queue()

    async def pull(n: int) -> None:
        try:
            async for data in _mp3(text):
                queue.put_nowait((n, data))
            queue.put_nowait((n, None))
        except Exception as e:
            queue.put_nowait((n, e))
    jobs, winner, failed = {0: asyncio.create_task(pull(0))}, None, 0
    try:
        while True:
            try:
                n, data = await asyncio.wait_for(queue.get(), HEDGE if len(jobs) == 1 and winner is None else 6)
            except asyncio.TimeoutError:
                if winner is None and len(jobs) == 1:
                    jobs[1] = asyncio.create_task(pull(1))
                    continue
                raise
            if winner is None and isinstance(data, Exception):
                failed += 1
                if failed == 2:
                    raise data
                if len(jobs) == 1:
                    jobs[1] = asyncio.create_task(pull(1))
                continue
            if winner is None:
                winner = n
                for k, job in jobs.items():
                    if k != n:
                        job.cancel()
            if n != winner:
                continue
            if data is None:
                return
            if isinstance(data, Exception):
                raise data
            yield data
    finally:
        for job in jobs.values():
            job.cancel()


async def fetch(text: str) -> bytes:
    """نص -> MP3 كاملًا"""
    try:
        return b"".join([d async for d in _first_of_two(text)])
    except Exception as e:
        log.warning("الصوت الاحتياطي: %s", type(e).__name__)
        raise ServiceError("الصوت الاحتياطي", "تعذر تشغيل الصوت الآن.") from e


async def speak(text: str):
    """يعطي PCM فور وصوله، دون انتظار نهاية الجملة."""
    mp3, sent, begun = b"", 0, False
    try:
        async for data in _first_of_two(text):
            mp3 += data
            frames = len(mp3) // FRAME
            if frames * SAMPLES - sent < FIRST * SAMPLES:
                continue
            pcm = await asyncio.to_thread(decode, mp3[:frames * FRAME])
            end = max(sent, len(pcm) // 2 - 2 * SAMPLES)   # آخر إطارين يكتملان بما بعدهما
            part = pcm[sent * 2:end * 2]
            if len(loud := _loud(part)):   # صمت في آخر المقطع قد يكون نهاية الجملة: نؤجله حتى نعرف
                end = min(end, sent + int(loud[-1]) + SAMPLE_RATE // 10)
                part = pcm[sent * 2:end * 2]
            elif begun:
                continue
            if not begun:
                part = _from_first_sound(part)
                if not part:
                    sent = end
                    continue
                begun = True
            sent = end
            yield part
        rest = await asyncio.to_thread(decode, mp3) if mp3 else b""
        tail = trim(rest[sent * 2:], start=not begun)
        if tail:
            yield tail
    except ServiceError:
        raise
    except Exception as e:
        log.warning("الصوت الاحتياطي: %s", type(e).__name__)
        raise ServiceError("الصوت الاحتياطي", "تعذر تشغيل الصوت الآن.") from e
