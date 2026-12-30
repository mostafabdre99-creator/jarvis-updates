"""الجمل القصيرة محفوظة على الجهاز بعد أول مرة، فتُقال فورًا ودون إنترنت."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import random
from pathlib import Path

from . import voice as voice_module
from .errors import ServiceError

log = logging.getLogger("jarvis.phrases")
FILLERS = {"ar": ("لحظة.", "ثواني.", "أشوف لك حالًا."), "en": ("One moment.", "Let me see.")}
COMMON = ("رفعت الصوت.", "خفضت الصوت.", "كتمت الصوت.", "عاد الصوت.", "حاضر.", "تم.", "التالي.", "السابق.", "سجلتها.", "فتحت لك نتائج البحث.",
          "فتحت يوتيوب.", "فتحت بريف.", "لحظة، أبحث لك.", "أغلقت الصفحة.", "أغلقت يوتيوب.", "ثانية، أبص على الشاشة.")
LIMIT = 1500
LONGEST = 80


class Phrases:
    def __init__(self, home: Path):
        self.dir = home / "voice-cache"

    def _file(self, text: str) -> Path:
        style = voice_module.style
        key = f"ms1|{style['gender']}|{style['speed']}|{text}"
        return self.dir / f"{hashlib.sha256(key.encode()).hexdigest()[:32]}.pcm"

    def get(self, text: str) -> bytes | None:
        if len(text) > LONGEST:
            return None
        try:
            return self._file(text).read_bytes() or None
        except OSError:
            return None

    def put(self, text: str, pcm: bytes) -> None:
        if len(text) > LONGEST or not 4000 < len(pcm) < 600_000:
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

    async def warm(self, voice, busy, gap: float = 6.0) -> None:
        """يحفظ الردود الشائعة في أوقات الفراغ، على مهل كي لا تُثقل الخدمة علينا وقت الحاجة."""
        for text in (*FILLERS["ar"], *COMMON, *FILLERS["en"]):
            while self.get(text) is None:
                if busy() or not voice.good:
                    await asyncio.sleep(2)
                    continue
                try:
                    self.put(text, b"".join([p async for p in voice_module.edge(text)]))
                    if self.get(text) is None:
                        break
                except ServiceError:
                    voice._edge_failed()
                await asyncio.sleep(gap)
