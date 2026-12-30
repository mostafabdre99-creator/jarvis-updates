"""الصوت لا يصمت ولا يتأخر: Microsoft، ثم Windows، ثم Gemini، والمحفوظ قبلها كلها."""
import asyncio
import time
from pathlib import Path

import pytest

from backend import voice
from backend.errors import ServiceError

REAL_EDGE = voice.edge
THREE = "الجملة الأولى هنا. والجملة الثانية هنا. والجملة الثالثة هنا."


async def ask(c, text="احكيلي حاجة"):
    n, t = len(c.events), time.monotonic()
    await c.send("text", text=text)
    await c.wait("audio_chunk", since=n)
    waited = time.monotonic() - t
    await c.wait("audio_end", since=n)
    await c.wait("state", state="idle", since=n)
    return waited


async def test_first_sentence_alone_then_joined(make, mock):
    mock.default_reply = THREE + " والجملة الرابعة هنا."
    c = await (await make())()
    await ask(c)
    assert mock.spoken[0] == "الجملة الأولى هنا." and " ".join(mock.spoken) == mock.default_reply
    assert len(mock.spoken) < 4   # طلبات أقل على الخدمة


async def test_dead_service_moves_to_windows_and_is_not_retried_at_once(make, mock):
    mock.edge_down, mock.default_reply = True, THREE
    connect = await make()
    c = await connect()
    await ask(c)
    assert sorted(" ".join(mock.windows).split()) == sorted(THREE.split())
    tried = len(mock.spoken)
    await ask(c, "احكيلي تاني")
    assert len(mock.spoken) == tried and not connect.core.voice.good
    connect.core.voice.edge_after, mock.edge_down = 0, False
    mock.default_reply = "رجع الصوت الأول."
    await ask(c, "احكيلي كمان")
    assert mock.spoken[-1] == "رجع الصوت الأول."


async def test_gemini_voice_when_windows_has_no_arabic(make, mock):
    mock.edge_down, mock.windows_voice = True, False
    c = await (await make(gemini_api_key="k"))()
    await ask(c)
    assert mock.gemini_said == [mock.default_reply]


async def test_all_voices_down_still_answers_in_text_once(make, mock):
    mock.edge_down, mock.windows_voice = True, False
    c = await (await make())()
    for _ in range(2):
        n = len(c.events)
        await c.send("text", text="احكيلي حاجة")
        await c.wait("response_end", since=n)
        await c.wait("state", state="idle", since=n)
    assert c.text() == mock.default_reply * 2 and len([e for e in c.events if e["type"] == "error"]) == 1


async def test_short_lines_need_no_service_second_time(make, mock):
    c = await (await make())()
    await ask(c)
    mock.edge_down, mock.windows_voice = True, False
    assert await ask(c) < 0.4 and len(mock.spoken) == 1


# ---------- البث المتدرج من Microsoft ----------
MP3 = (Path(__file__).parent / "tone.mp3").read_bytes()


def _serve(monkeypatch, *plans):
    """كل خطة لمحاولة: ثوانٍ قبل أول بايت، أو خطأ."""
    plans, opened = list(plans), []

    async def mp3(text):
        plan = plans.pop(0)
        opened.append(plan)
        if isinstance(plan, Exception):
            raise plan
        await asyncio.sleep(plan)
        for i in range(0, len(MP3), 720):
            yield MP3[i:i + 720]
            await asyncio.sleep(0.01)
    monkeypatch.setattr(voice, "_mp3", mp3)
    return opened


async def _collect():
    started, parts, first = time.monotonic(), [], None
    async for p in REAL_EDGE("جملة"):
        first = first or time.monotonic() - started
        parts.append(p)
    return first, parts


async def test_voice_starts_before_sentence_is_complete(monkeypatch):
    _serve(monkeypatch, 0)
    first, parts = await _collect()
    assert len(parts) > 2 and first < 0.35
    assert abs(len(b"".join(parts)) / 48000 - 1.2) < 0.25        # بلا صمت البداية والنهاية


async def test_stuck_or_failed_connection_is_replaced(monkeypatch):
    monkeypatch.setattr(voice, "HEDGE", 0.2)
    opened = _serve(monkeypatch, 30, 0)
    first, _ = await _collect()
    assert first < 0.8 and len(opened) == 2
    _serve(monkeypatch, OSError("x"), 0)
    assert (await _collect())[1]
    _serve(monkeypatch, OSError("x"), OSError("y"))
    with pytest.raises(ServiceError):
        await _collect()
