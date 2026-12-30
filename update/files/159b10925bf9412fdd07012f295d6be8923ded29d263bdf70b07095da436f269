"""نطق رد كامل: صوت جارفيس من Fish أولًا، وبحد أقصى للانتظار، ثم الصوت الاحتياطي.

القاعدة: لا يصل صوت متأخر أبدًا. إن لم يبدأ Fish في الموعد يُلغى طلبه، ويُقال الرد كله بالاحتياطي.
كل جملة طلب مستقل، فنعرف أين توقفنا إن انقطع الصوت في المنتصف.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Awaitable, Callable

from . import backup_voice
from .errors import ServiceError
from .fish_client import SAMPLE_RATE, FishClient, SpeechStream

log = logging.getLogger("jarvis.voice")
START_WAIT = 1.5      # أقصى انتظار لأول صوت
GAP_WAIT = 1.0        # أقصى صمت بين الجمل بعد أن يبدأ الكلام
AHEAD = 2             # جمل تُولَّد مسبقًا؛ Fish يسمح بخمسة طلبات متزامنة
MISSES = 2            # تأخران متتاليان = نبدأ بالاحتياطي مباشرة
RETRY_AFTER = 300.0   # بين قياس وآخر في الخلفية. المستخدم نفسه لا ينتظر تجربة جديدة أبدًا
_closing: set[asyncio.Task] = set()


class Health:
    """هل يرد Fish في الوقت المناسب؟ يُحدَّث من الردود ومن التوليد الخلفي."""

    def __init__(self) -> None:
        self.misses, self.good, self.last_ms, self.probe_at = 0, True, None, 0.0

    @property
    def probe_due(self) -> bool:
        return not self.good and time.monotonic() >= self.probe_at

    def hit(self, seconds: float) -> None:
        self.last_ms = round(seconds * 1000)
        if seconds > START_WAIT:
            return self.miss(certain=True)
        if not self.good:
            log.info("عاد صوت Fish سريعًا (%d مللي ثانية)", self.last_ms)
        self.misses, self.good = 0, True

    def miss(self, certain: bool = False) -> None:
        self.misses += 1
        if certain or self.misses >= MISSES:
            if self.good:
                log.info("Fish بطيء الآن، نستخدم الصوت الاحتياطي مؤقتًا")
            self.good, self.probe_at = False, time.monotonic() + RETRY_AFTER


class _Part:
    """جملة واحدة ومصدر صوتها."""

    def __init__(self, text: str):
        self.text = text
        self.chunks: asyncio.Queue[bytes | ServiceError | None] = asyncio.Queue()
        self.stream: SpeechStream | None = None
        self.task: asyncio.Task | None = None
        self.asked = 0.0

    def start_fish(self, fish: FishClient, warm: SpeechStream | None) -> None:
        async def put(pcm: bytes) -> None:
            self.chunks.put_nowait(pcm)
        if warm:
            warm.on_audio, self.stream = put, warm
        else:
            self.stream = SpeechStream(fish, put)
        self.asked = time.monotonic()
        self.stream.say(self.text)

        async def run(stream=self.stream) -> None:
            await stream.finish()
            self.chunks.put_nowait(stream.error or None)
        self.task = asyncio.create_task(run())

    def start_backup(self) -> None:
        self.chunks = asyncio.Queue()

        async def run(chunks=self.chunks) -> None:
            try:
                async for pcm in backup_voice.speak(self.text):
                    chunks.put_nowait(pcm)
                chunks.put_nowait(None)
            except ServiceError as e:
                chunks.put_nowait(e)
        self.task = asyncio.create_task(run())

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
        if self.stream:
            stream, self.stream = self.stream, None
            await stream.cancel()


class Speaker:
    """نفس واجهة SpeechStream: say ثم finish، أو cancel."""

    def __init__(self, fish: FishClient, health: Health, on_audio: Callable[[bytes], Awaitable[None]],
                 fish_ok: bool = True, backup_ok: bool = True, warm: SpeechStream | None = None):
        self.fish, self.health, self.on_audio, self.backup_ok = fish, health, on_audio, backup_ok
        self.source = "fish" if fish_ok and (health.good or not backup_ok) else "backup"
        self.warm = warm if self.source == "fish" else None
        self._unused = None if self.warm else warm
        self.parts: list[_Part] = []
        self.current = 0
        self.got_audio = False
        self.error: ServiceError | None = None
        self.notice: ServiceError | None = None   # خطأ من Fish يستحق إخبار المستخدم به رغم أن الاحتياطي عمل
        self.switched = False
        self.play_until = 0.0
        self.first_say = 0.0
        self._finished = False
        self._more = asyncio.Event()
        self._task = asyncio.create_task(self._run())

    def say(self, sentence: str) -> None:
        if self._finished or not sentence.strip():
            return
        self.first_say = self.first_say or time.monotonic()
        self.parts.append(_Part(sentence.strip()))
        self._feed()
        self._more.set()

    def end(self) -> None:
        self._finished = True
        self._more.set()

    async def finish(self) -> None:
        self.end()
        await asyncio.wait({self._task})

    async def cancel(self) -> None:
        self._finished = True
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        self._stop_all()

    def _stop_all(self) -> None:
        """يغلق كل الاتصالات في الخلفية. إغلاق اتصال بطيء يأخذ وقتًا، ولا يجوز أن ينتظره المستخدم."""
        extra = [s for s in (self.warm, self._unused) if s]
        self.warm = self._unused = None
        for job in (*(p.stop() for p in self.parts), *(s.cancel() for s in extra)):
            task = asyncio.create_task(job)
            _closing.add(task)
            task.add_done_callback(_closing.discard)

    def _feed(self) -> None:
        for p in self.parts[self.current:self.current + AHEAD]:
            if p.task:
                continue
            if self.source == "fish":
                warm, self.warm = self.warm, None
                p.start_fish(self.fish, warm if warm and warm.usable else None)
            else:
                p.start_backup()

    async def _emit(self, pcm: bytes) -> None:
        now = time.monotonic()
        self.got_audio = True
        self.play_until = max(now, self.play_until) + len(pcm) / 2 / SAMPLE_RATE
        await self.on_audio(pcm)

    def _left(self) -> float | None:
        """كم ننتظر Fish قبل أن نتخلى عنه؟ لا حد إن لم يوجد بديل."""
        if self.source != "fish" or not self.backup_ok:
            return None
        end = self.play_until + GAP_WAIT if self.got_audio else self.first_say + START_WAIT
        return max(0.0, end - time.monotonic())

    def _switch(self, error: ServiceError | None) -> None:
        self.source, self.switched = "backup", True
        self.notice = self.notice or error
        self._stop_all()
        self.parts[self.current:] = [_Part(p.text) for p in self.parts[self.current:]]
        self._feed()

    async def _run(self) -> None:
        try:
            while True:
                while self.current >= len(self.parts):
                    if self._finished:
                        return
                    self._more.clear()
                    await self._more.wait()
                self._feed()
                if not await self._play():
                    return
                self.current += 1
        finally:
            if self._finished or self.error:
                self._stop_all()

    async def _play(self) -> bool:
        """يشغل الجملة الحالية كاملة. False = تعذر الصوت كله."""
        started = False
        while True:
            part = self.parts[self.current]
            try:
                item = await asyncio.wait_for(part.chunks.get(), self._left())
            except asyncio.TimeoutError:
                self.health.miss()
                log.info("تأخر صوت Fish، أكمل بالاحتياطي")
                self._switch(None)
                continue
            if isinstance(item, ServiceError):
                if self.source == "fish" and self.backup_ok:
                    self.health.miss()
                    self._switch(item)
                    continue
                self.error = self.notice or item
                return False
            if item is None:
                return True
            if not started and self.source == "fish" and not self.got_audio:
                self.health.hit(time.monotonic() - part.asked)
            started = True
            await self._emit(item)
