"""صوت المساعد: صوت واحد ثابت يعمل على الجهاز (device_voice). ومن أراد اللهجة المصرية يختار صوت Microsoft من الإنترنت.

خدمة Microsoft قد تقبل الاتصال ولا ترسل صوتًا لساعات. عندها ننتقل إلى صوت الجهاز ونبقى عليه مدة، فلا تتبدل الأصوات من جملة لأخرى.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor

from . import device_voice
from .errors import ServiceError
from .text import is_arabic

log = logging.getLogger("jarvis.voice")
SAMPLE_RATE = 24000
VOICES = {"male": {"ar": "ar-EG-ShakirNeural", "en": "en-GB-RyanNeural"}, "female": {"ar": "ar-EG-SalmaNeural", "en": "en-GB-SoniaNeural"}}
SPEEDS = {"calm": "-4%", "normal": "+4%", "fast": "+18%"}
_local = ThreadPoolExecutor(1, thread_name_prefix="voice")
style = {"name": device_voice.DEFAULT, "speed": "normal"}   # من الإعدادات، يضبطها Core عند البدء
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
HEDGE = 1.4                 # إن لم يصل شيء خلالها نفتح محاولة ثانية بالتوازي

GIVE_UP = 4.0
SPARE_AFTER = 1.4           # بعدها يبدأ صوت آخر معه، ونأخذ الأسبق بدل الصمت
STAY = 1800.0               # بعد تعطل الخدمة نبقى على صوت الجهاز نصف ساعة


async def _mp3(text: str):
    import edge_tts
    async for chunk in edge_tts.Communicate(text, VOICES["female" if style["name"][0] == "F" else "male"]["ar" if is_arabic(text) else "en"], rate=SPEEDS[style["speed"]]).stream():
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
                n, data = await asyncio.wait_for(queue.get(), HEDGE if len(jobs) == 1 and winner is None else GIVE_UP if winner is None else 4)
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
        log.warning("صوت Microsoft: %s", type(e).__name__)
        raise ServiceError("الصوت", "تعذر تشغيل الصوت الآن.") from e


async def edge(text: str):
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
        log.warning("صوت Microsoft: %s", type(e).__name__)
        raise ServiceError("الصوت", "تعذر تشغيل الصوت الآن.") from e


class Voice:
    def __init__(self, settings, http, phrases=None):
        self.s, self.http, self.phrases = settings, http, phrases
        self.fails, self.edge_after = 0, 0.0
        style["name"] = settings.voice_name if settings.voice_name in device_voice.NAMES else device_voice.DEFAULT
        style["speed"] = settings.voice_speed if settings.voice_speed in SPEEDS else "normal"

    @property
    def good(self) -> bool:
        """هل نتكلم الآن بصوت Microsoft؟"""
        return self.s.voice_source == "auto" and time.monotonic() >= self.edge_after

    def _edge_failed(self) -> None:
        self.fails += 1
        self.edge_after = time.monotonic() + STAY

    def _saved(self, text: str, source: str) -> bytes | None:
        return self.phrases.get(text, source) if self.phrases else None

    def _save(self, text: str, source: str, pcm: bytes) -> None:
        if self.phrases:
            self.phrases.put(text, source, pcm)

    async def speak(self, text: str, on_source=lambda s: None):
        """PCM متدفق. يرمي ServiceError فقط إن تعذرت كل الأصوات."""
        online = self.good
        if saved := self._saved(text, "microsoft" if online else "device"):
            on_source("cache")
            yield saved
            return
        if not online:
            pcm = await self._device(text)
            if pcm:
                on_source("device")
                yield pcm
                return
            if not re.search(r"[^\W_]", text):   # رموز فقط: لا شيء يُقال
                return
        stream, parts = edge(text), []
        first = asyncio.create_task(anext(stream, b""))
        try:
            await asyncio.wait({first}, timeout=SPARE_AFTER)
            if online and (not first.done() or first.exception()):
                pcm = await self._device(text)
                if pcm and (not first.done() or first.exception()):
                    self._edge_failed()
                    on_source("device")
                    yield pcm
                    return
            if head := await first:
                on_source("microsoft")
                parts.append(head)
                yield head
            async for pcm in stream:
                parts.append(pcm)
                yield pcm
            self.fails = 0
            self._save(text, "microsoft", b"".join(parts))
        except ServiceError:
            self._edge_failed()
            if not parts:   # وإلا فقد قيل معظم الجملة؛ إعادتها بصوت آخر أسوأ
                raise
        finally:
            first.cancel()

    async def _device(self, text: str, name: str = "") -> bytes:
        try:
            pcm = trim(await asyncio.get_running_loop().run_in_executor(_local, device_voice.synth, text, name or style["name"], style["speed"]))
        except Exception as e:
            log.warning("صوت الجهاز: %s", type(e).__name__)
            return b""
        if not name:
            self._save(text, "device", pcm)
        return pcm

    async def preview(self, name: str) -> bytes:
        return await self._device("أهلًا يا باشا، أنا جارفيس. تحب أساعدك في إيه؟", name)

    async def prepare(self) -> None:
        """يحمّل الصوت قبل الحاجة إليه."""
        ok = await asyncio.get_running_loop().run_in_executor(_local, device_voice.ready)
        log.info("صوت الجهاز: %s", "جاهز" if ok else "غير متاح")
