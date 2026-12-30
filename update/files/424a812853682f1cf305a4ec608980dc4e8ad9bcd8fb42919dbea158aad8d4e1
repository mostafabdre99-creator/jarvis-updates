"""ردود قصيرة ثابتة محفوظة بصوت المستخدم المختار، تُشغَّل فورًا دون انتظار الإنترنت."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import random
import time
from pathlib import Path

from .config import Settings
from .fish_client import FREE, FishClient, SpeechStream

log = logging.getLogger("jarvis.phrases")
FILLERS = {"ar": ("لحظة.", "ثواني.", "أشوف لك حالًا."), "en": ("One moment.", "Let me see.")}
COMMON = ("رفعت الصوت.", "خفضت الصوت.", "كتمت الصوت.", "عاد الصوت.", "حاضر.", "تم.", "التالي.", "السابق.", "سجلتها.", "فتحت لك نتائج البحث.",
          "فتحت يوتيوب.", "فتحت بريف.", "لحظة، أبحث لك.")
LIMIT = 1500
DAILY = 200          # جمل تُولَّد في الخلفية في كل تشغيل
START_LIMIT = 1.5
PROBE = "أنا جاهز."


class Phrases:
    def __init__(self, s: Settings, fish: FishClient, home: Path, health=None):
        self.s, self.fish, self.dir = s, fish, home / "voice-cache"
        self.health = health
        self.wanted: list[str] = []
        self.next_try = 0.0

    def _file(self, text: str, model: str = "") -> Path:
        key = f"{self.s.fish_voice_id}|{model or self.fish.model}|{text}"
        return self.dir / f"{hashlib.sha256(key.encode()).hexdigest()[:32]}.pcm"

    def get(self, text: str) -> bytes | None:
        for model in dict.fromkeys((self.fish.model, *FREE)):  # نفس الصوت، من أي نموذج
            try:
                return self._file(text, model).read_bytes() or None
            except OSError:
                pass
        return None

    def put(self, text: str, pcm: bytes) -> None:
        if len(text) > 80 or not 4000 < len(pcm) < 600_000:
            return
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            files = sorted(self.dir.glob("*.pcm"), key=lambda p: p.stat().st_mtime)
            for old in files[:max(0, len(files) - LIMIT)]:
                old.unlink()
            tmp = self._file(text).with_suffix(".tmp")
            tmp.write_bytes(pcm)
            tmp.replace(self._file(text))
        except OSError:
            pass

    def filler(self, language: str) -> bytes | None:
        ready = [p for t in FILLERS[language] if (p := self.get(t))]
        return random.choice(ready) if ready else None

    def want(self, text: str) -> None:
        """جملة قيلت بالاحتياطي وتستحق الحفظ بصوت جارفيس."""
        if len(text) <= 80 and text not in self.wanted and len(self.wanted) < 60:
            self.wanted.append(text)

    async def _make(self, text: str) -> bool:
        chunks: list[bytes] = []
        asked, first = time.monotonic(), None

        async def keep(pcm: bytes) -> None:
            nonlocal first
            if first is None:
                first = time.monotonic() - asked
                if self.health:
                    self.health.hit(first)  # هذا هو قياسنا لسرعة Fish، دون أن ينتظر المستخدم
            chunks.append(pcm)
        stream = SpeechStream(self.fish, keep)
        stream.say(text)

        async def late() -> None:
            await asyncio.sleep(START_LIMIT)
            if first is None and self.health:
                self.health.miss(certain=True)
        watch = asyncio.create_task(late())
        try:
            await asyncio.wait_for(stream.finish(), 240)
        except asyncio.TimeoutError:
            return False
        finally:
            watch.cancel()
            await stream.cancel()
        if stream.error or not chunks:
            return False
        log.info("حفظت جملة بصوت جارفيس: أول صوت بعد %d مللي ثانية، والكل %d", first * 1000, (time.monotonic() - asked) * 1000)
        self.put(text, b"".join(chunks))
        return True

    async def _try_other(self, busy) -> None:
        """Fish المجاني بطيء: نقيس النموذج المجاني الآخر بنفس الصوت، ونبقى على الأسرع."""
        if time.monotonic() < self.next_try:
            return
        self.next_try = time.monotonic() + 900
        old = self.fish.model
        self.fish.model = FREE[1 - FREE.index(old)]
        while busy():
            await asyncio.sleep(1)
        ok = await self._make(PROBE)
        if ok and self.health.good:
            log.info("انتقلنا إلى %s لأنه أسرع الآن", self.fish.model)
        else:
            self.fish.model = old

    async def run(self, busy, ready) -> None:
        """يولّد الردود الشائعة والمطلوبة في أوقات الفراغ، بسقف يومي كي لا يستهلك الرصيد."""
        self.wanted += [t for t in (*FILLERS["ar"], *COMMON, *FILLERS["en"]) if t not in self.wanted]
        made = 0
        while True:
            text = next((t for t in self.wanted if not self.get(t)), None)
            if text is None or made >= DAILY or not ready():
                self.wanted = [t for t in self.wanted if not self.get(t)]
                # حتى دون جمل ناقصة: إن كان Fish بطيئًا نعيد قياسه من حين إلى آخر
                await asyncio.sleep(5)
                if text is None and ready() and self.health and self.health.misses and self.health.good and not busy():
                    await self._make(PROBE)
                continue
            while busy():
                await asyncio.sleep(1)
            self.wanted.remove(text)
            if await self._make(text):
                made += 1
                if self.health and not self.health.good and self.fish.model in FREE:
                    await self._try_other(busy)
                await asyncio.sleep(0.5)
            else:
                self.wanted.append(text)
                await asyncio.sleep(120)
