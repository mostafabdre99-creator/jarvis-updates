"""قياس السرعة من جهاز المستخدم نفسه: التفكير والسمع والصوت."""
from __future__ import annotations

import asyncio
import logging
import time

from . import device_voice, voice
from .errors import ServiceError
from .text import is_arabic

log = logging.getLogger("jarvis.speed")
LIMIT = 12
LINE = "أنا جاهز يا سيدي."


async def _timed(coro) -> tuple[float | None, object]:
    started = time.perf_counter()
    try:
        async with asyncio.timeout(LIMIT):
            out = await coro
            return time.perf_counter() - started, out
    except (ServiceError, TimeoutError):
        return None, None


async def _think(core, model) -> bool:
    async for ev in core.groq.chat([{"role": "user", "content": "قل: تمام"}], max_tokens=60, models=[model]):
        if ev.text.strip():
            return True
    raise ServiceError("", "")


async def _say() -> bytes:
    first, out = None, b""
    async for pcm in voice.edge(LINE):
        out += pcm
    if not out:
        raise ServiceError("", "")
    return out


async def run(core) -> tuple[list[dict], str]:
    rows: list[dict] = []

    def add(kind: str, name: str, seconds: float | None) -> None:
        rows.append({"kind": kind, "name": name, "seconds": None if seconds is None else round(seconds, 2)})
        log.info("السرعة: %s %s = %s", kind, name, "لم يرد" if seconds is None else f"{seconds:.2f} ث")
    t, sound = await _timed(asyncio.to_thread(device_voice.synth, LINE))
    add("الصوت", "صوت الجهاز", t if sound else None)
    t, online = await _timed(_say())
    add("الصوت", "Microsoft", t)
    if t is not None:
        core.voice.fails, core.voice.edge_after = 0, 0.0
    sound = sound or online
    seen = set()
    for m in list(core.groq.chat_models):
        if m.provider not in seen:
            seen.add(m.provider)
            add("التفكير", m.id.split("/")[-1], (await _timed(_think(core, m)))[0])
    if sound:   # نسمعه صوته نفسه: قياس حقيقي للسمع والفهم معًا
        import numpy as np
        x = np.frombuffer(sound, "<i2")
        pcm = np.interp(np.arange(0, len(x), 1.5), np.arange(len(x)), x).astype("<i2").tobytes()
        t, text = await _timed(core.groq.transcribe(pcm))
        add("السمع", (core.groq.ears[0].id if core.groq.ears else "whisper"), t if text and is_arabic(str(text)) else None)
    broken = [r["kind"] for r in rows if r["seconds"] is None]
    if not broken:
        return rows, "كل شيء يعمل."
    return rows, f"لم يرد: {'، '.join(dict.fromkeys(broken))}. التفاصيل أمامك."
