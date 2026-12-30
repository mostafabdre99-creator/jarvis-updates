"""صوت المساعد: أصوات Microsoft Edge العصبية، مجانية وبلا مفتاح. نص الجملة وحده يُرسل.

الخدمة أحيانًا تقبل الاتصال ولا ترسل صوتًا، لدقائق أو ساعات. لذلك: صوت عربي يعمل على الجهاز نفسه، وصوت Windows
للإنجليزية، ثم صوت Gemini. المهم ألا يصمت.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from . import arabic_voice, local_voice
from .errors import ServiceError
from .text import is_arabic

log = logging.getLogger("jarvis.voice")
SAMPLE_RATE = 24000
VOICES = {"male": {"ar": "ar-EG-ShakirNeural", "en": "en-GB-RyanNeural"}, "female": {"ar": "ar-EG-SalmaNeural", "en": "en-GB-SoniaNeural"}}
SPEEDS = {"calm": "-4%", "normal": "+4%", "fast": "+18%"}
_local = ThreadPoolExecutor(1, thread_name_prefix="voice-ar")   # المكتبة لا تعمل من خيطين معًا
style = {"gender": "male", "speed": "normal"}   # من الإعدادات، يضبطها Core عند البدء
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
RATE_LIMITED = 600.0


async def _mp3(text: str):
    import edge_tts
    async for chunk in edge_tts.Communicate(text, VOICES[style["gender"]]["ar" if is_arabic(text) else "en"], rate=SPEEDS[style["speed"]]).stream():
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
    """يختار مصدر الصوت لكل جملة، ويتذكر ما تعطل حتى لا ينتظره المستخدم مرتين."""

    def __init__(self, settings, http, phrases=None):
        self.s, self.http, self.phrases = settings, http, phrases
        self.fails, self.edge_after, self.gemini_after = 0, 0.0, 0.0
        style["gender"] = settings.voice_gender if settings.voice_gender in VOICES else "male"
        style["speed"] = settings.voice_speed if settings.voice_speed in SPEEDS else "normal"

    @property
    def good(self) -> bool:
        return self.s.voice_source != "local" and time.monotonic() >= self.edge_after

    def _edge_failed(self) -> None:
        self.fails += 1
        self.edge_after = time.monotonic() + min(1800, 60 * 2 ** min(self.fails - 1, 6))   # نعطي الخدمة وقتًا بدل أن نزيد الضغط عليها

    async def speak(self, text: str, on_source=lambda s: None):
        """PCM متدفق. يرمي ServiceError فقط إن تعذرت كل الأصوات."""
        if self.s.voice_source != "local" and self.phrases and (saved := self.phrases.get(text)):
            on_source("cache")
            yield saved
            return
        spare: asyncio.Task | None = None
        if self.good:
            stream, parts = edge(text), []
            first = asyncio.create_task(anext(stream, b""))
            try:
                await asyncio.wait({first}, timeout=SPARE_AFTER)
                if not first.done() or first.exception():
                    spare = asyncio.create_task(self._spare(text))
                    waiting = {t for t in (first, spare) if not t.done()}
                    while waiting and not any(t.done() and not t.exception() for t in (first, spare)):
                        waiting = (await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED))[1]
                if first.done() and not first.exception():
                    on_source("microsoft")
                    if first.result():
                        parts.append(first.result())
                        yield first.result()
                    async for pcm in stream:
                        parts.append(pcm)
                        yield pcm
                    self.fails = 0
                    if self.phrases:
                        self.phrases.put(text, b"".join(parts))
                    return
                self._edge_failed()
            except ServiceError:
                self._edge_failed()
                if parts:
                    return   # قيل معظم الجملة؛ إعادتها من أولها بصوت آخر أسوأ
            finally:
                first.cancel()
                if spare and (parts or not spare.done()):
                    spare.cancel()
        name, pcm = await (spare or self._spare(text))
        on_source(name)
        yield pcm

    async def _spare(self, text: str) -> tuple[str, bytes]:
        if is_arabic(text):
            try:
                if pcm := trim(await asyncio.get_running_loop().run_in_executor(_local, arabic_voice.synth, text, style["speed"])):
                    return "local", pcm
            except Exception as e:
                log.warning("الصوت العربي المحلي: %s", type(e).__name__)
        try:
            return "windows", trim(await asyncio.wait_for(local_voice.synth(text, "ar" if is_arabic(text) else "en"), 10))
        except (ServiceError, asyncio.TimeoutError):
            return "gemini", trim(await self._gemini(text))

    async def prepare(self) -> None:
        """يحمّل الصوت المحلي قبل الحاجة إليه."""
        ok = await asyncio.get_running_loop().run_in_executor(_local, arabic_voice.ready)
        log.info("الصوت العربي على الجهاز: %s", "جاهز" if ok else "غير متاح")

    async def _gemini(self, text: str) -> bytes:
        failed = ServiceError("الصوت", "تعذر تشغيل الصوت الآن.")
        if not self.s.gemini_api_key or time.monotonic() < self.gemini_after:
            raise failed
        name = "Charon" if style["gender"] == "male" else "Aoede"
        url = self.s.gemini_base_url.removesuffix("/openai") + "/models/gemini-2.5-flash-preview-tts:generateContent"
        try:
            r = await self.http.post(url, headers={"x-goog-api-key": self.s.gemini_api_key}, timeout=15, json={
                "contents": [{"parts": [{"text": text}]}], "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": name}}}}})
            if r.status_code != 200:
                log.info("صوت Gemini: %s", r.status_code)
                self.gemini_after = time.monotonic() + RATE_LIMITED
                raise failed
            return base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        except (httpx.HTTPError, KeyError, IndexError, ValueError):
            self.gemini_after = time.monotonic() + 60
            raise failed from None
