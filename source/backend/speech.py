"""نطق رد كامل: الجملة الأولى فورًا، وما بعدها يُولَّد أثناء تشغيلها، بالترتيب ودون فجوات."""
from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

from .errors import ServiceError
from .voice import Voice

log = logging.getLogger("jarvis.voice")
AHEAD = 2        # مقاطع تُولَّد مسبقًا
JOIN = 280       # بعد أول جملة نضم الجمل القصيرة في طلب واحد: طلبات أقل، ونبرة متصلة


class _Part:
    def __init__(self, voice: Voice, text: str, started: Callable[[str], None]):
        self.text = text
        self.chunks: asyncio.Queue[bytes | ServiceError | None] = asyncio.Queue()

        async def run() -> None:
            try:
                async for pcm in voice.speak(text, started):
                    self.chunks.put_nowait(pcm)
                self.chunks.put_nowait(None)
            except ServiceError as e:
                self.chunks.put_nowait(e)
        self.task = asyncio.create_task(run())


class Speaker:
    """say لكل جملة ثم finish، أو cancel في أي وقت."""

    def __init__(self, voice: Voice, on_audio: Callable[[bytes], Awaitable[None]]):
        self.voice, self.on_audio = voice, on_audio
        self.waiting: list[str] = []
        self.parts: list[_Part] = []
        self.current = 0
        self.got_audio = False
        self.source = ""
        self.error: ServiceError | None = None
        self._finished = False
        self._more = asyncio.Event()
        self._task = asyncio.create_task(self._run())

    def say(self, sentence: str) -> None:
        if not self._finished and sentence.strip():
            self.waiting.append(sentence.strip())
            self._feed()
            self._more.set()

    def end(self) -> None:
        self._finished = True
        self._more.set()

    async def finish(self) -> None:
        """ينتظر آخر مقطع. الخطأ إن وُجد يبقى في self.error."""
        self.end()
        await asyncio.wait({self._task})

    async def cancel(self) -> None:
        self._finished = True
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)

    def _started(self, source: str) -> None:
        self.source = self.source or source

    def _feed(self) -> None:
        while self.waiting and len(self.parts) < self.current + AHEAD:
            text = self.waiting.pop(0)
            while self.parts and self.waiting and len(text) + len(self.waiting[0]) < JOIN:
                text += " " + self.waiting.pop(0)
            self.parts.append(_Part(self.voice, text, self._started))

    async def _run(self) -> None:
        try:
            while True:
                while self.current >= len(self.parts):
                    if self._finished and not self.waiting:
                        return
                    self._more.clear()
                    await self._more.wait()
                    self._feed()
                part = self.parts[self.current]
                while (item := await part.chunks.get()) is not None:
                    if isinstance(item, ServiceError):
                        self.error = item
                        return
                    self.got_audio = True
                    await self.on_audio(item)
                self.current += 1
                self._feed()
        finally:
            for p in self.parts:
                p.task.cancel()
