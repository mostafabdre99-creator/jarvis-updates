"""قياس السرعة من جهاز المستخدم نفسه: كل عقل، وكل صوت. الأسرع يصير الأول."""
from __future__ import annotations

import asyncio
import json
import logging
import time

from . import backup_voice
from .errors import ServiceError
from .fish_client import FREE, SpeechStream
from .speech import START_WAIT

log = logging.getLogger("jarvis.speed")
LIMIT = 12
LINE = "أنا جاهز يا سيدي."


async def _brain(core, model) -> float | None:
    started = time.perf_counter()
    try:
        async with asyncio.timeout(LIMIT):
            async for ev in core.groq.chat([{"role": "user", "content": "قل: تمام"}], max_tokens=60, models=[model]):
                if ev.text.strip():
                    return time.perf_counter() - started
    except (ServiceError, TimeoutError):
        pass
    return None


async def _fish(core, model: str) -> float | None:
    first: list[float] = []
    started = time.perf_counter()

    async def heard(_: bytes) -> None:
        first.append(time.perf_counter() - started)
    old, core.fish.model = core.fish.model, model
    stream = SpeechStream(core.fish, heard)
    try:
        await asyncio.sleep(0)   # يقرأ المسار اسم النموذج عند بدئه
        stream.say(LINE)
        end = time.perf_counter() + LIMIT
        while not first and time.perf_counter() < end and not stream.error:
            await asyncio.sleep(0.02)
    finally:
        core.fish.model = old
        await stream.cancel()
    return first[0] if first else None


async def _backup() -> float | None:
    started = time.perf_counter()
    try:
        async for _ in backup_voice.speak(LINE):
            return time.perf_counter() - started
    except ServiceError:
        pass
    return None


async def run(core) -> tuple[list[dict], str]:
    rows = []

    def add(kind: str, name: str, seconds: float | None) -> None:
        rows.append({"kind": kind, "name": name, "seconds": None if seconds is None else round(seconds, 2)})
        log.info("السرعة: %s %s = %s", kind, name, "لم يرد" if seconds is None else f"{seconds:.2f} ث")
    first_of: dict[str, tuple[float, object]] = {}
    seen = set()
    for m in list(core.groq.chat_models):
        if m.provider in seen:
            continue
        seen.add(m.provider)
        t = await _brain(core, m)
        add("التفكير", m.id.split("/")[-1], t)
        if t is not None:
            first_of[m.provider] = (t, m)
    if len(first_of) > 1:
        now = core.groq.chat_models[0].provider
        best = min(first_of, key=lambda p: first_of[p][0])
        # لا نبدّل الأساسي إلا لفارق واضح
        if now not in first_of or first_of[best][0] < first_of[now][0] * 0.7:
            core.set_first_brain(best)
    voice = None
    if core.settings.tts_configured:
        options = FREE if core.settings.fish_tts_model in FREE else (core.settings.fish_tts_model,)
        for name in options:
            t = await _fish(core, name)
            add("صوت جارفيس", name, t)
            if t is not None and (voice is None or t < voice[0]):
                voice = (t, name)
        if voice:
            core.fish.model = voice[1]
            core.health.hit(voice[0])
        else:
            core.health.miss(certain=True)
    if core.settings.backup_voice:
        add("الصوت الاحتياطي", "Microsoft", await _backup())
    if voice and voice[0] <= START_WAIT:
        summary = f"صوت جارفيس سريع الآن، يبدأ بعد {voice[0]:.1f} ثانية."
    else:
        summary = "صوت جارفيس بطيء الآن، فسأستخدم الصوت الاحتياطي حتى يتحسن."
    return rows, summary


def load_order(db) -> str:
    row = db.one("SELECT value FROM meta WHERE key='first_brain'")
    return json.loads(row["value"]) if row else ""
