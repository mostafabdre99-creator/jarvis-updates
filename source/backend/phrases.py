"""ردود قصيرة ثابتة محفوظة بصوت المستخدم المختار، تُشغَّل فورًا دون انتظار الإنترنت."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import random
from pathlib import Path

from .config import Settings
from .fish_client import FishClient, SpeechStream

log = logging.getLogger("jarvis.phrases")
FILLERS = {"ar": ("لحظة.", "ثواني.", "أشوف لك حالًا."), "en": ("One moment.", "Let me see.")}
COMMON = ("رفعت الصوت.", "خفضت الصوت.", "كتمت الصوت.", "عاد الصوت.", "حاضر.", "تم.", "التالي.", "السابق.", "سجلتها.", "فتحت لك نتائج البحث.",
          "فتحت يوتيوب.", "فتحت بريف.", "لحظة، أبحث لك.")
LIMIT = 400


class Phrases:
    def __init__(self, s: Settings, fish: FishClient, home: Path):
        self.s, self.fish, self.dir = s, fish, home / "voice-cache"
        self.warming = False

    def _file(self, text: str) -> Path:
        key = f"{self.s.fish_voice_id}|{self.s.fish_tts_model}|{text}"
        return self.dir / f"{hashlib.sha256(key.encode()).hexdigest()[:32]}.pcm"

    def get(self, text: str) -> bytes | None:
        try:
            return self._file(text).read_bytes() or None
        except OSError:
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

    async def warm(self, busy) -> None:
        """يولّد الردود الشائعة مرة واحدة لكل صوت، في أوقات الفراغ."""
        for text in (*FILLERS["ar"], *COMMON, *FILLERS["en"]):
            if self.get(text):
                continue
            while busy():
                await asyncio.sleep(1)
            chunks: list[bytes] = []

            async def keep(pcm: bytes) -> None:
                chunks.append(pcm)
            stream = SpeechStream(self.fish, keep)
            stream.say(text)
            await stream.finish()
            if stream.error:
                return  # نحاول في التشغيل القادم
            self.put(text, b"".join(chunks))
            await asyncio.sleep(0.5)
