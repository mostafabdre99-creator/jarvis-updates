"""الصوت لا يتأخر أبدًا: حد أقصى لانتظار Fish، ثم الاحتياطي."""
import asyncio
import time
from pathlib import Path

import pytest

from backend import backup_voice
from backend.errors import ServiceError
from backend.speech import Health

THREE = "الجملة الأولى هنا. والجملة الثانية هنا. والجملة الثالثة هنا."


async def test_slow_fish_replaced_by_backup(make, mock):
    mock.tts_delay = 4
    mock.default_reply = THREE
    c = await (await make())()
    t = time.monotonic()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_chunk", timeout=3)
    assert time.monotonic() - t < 2.3
    await c.wait("audio_end")
    assert mock.backup == ["الجملة الأولى هنا.", "والجملة الثانية هنا.", "والجملة الثالثة هنا."]
    n = sum(e["type"] == "audio_chunk" for e in c.events)
    await asyncio.sleep(3.5)  # صوت Fish المتأخر لا يصل أبدًا
    assert sum(e["type"] == "audio_chunk" for e in c.events) == n == 3
    assert not [e for e in c.events if e["type"] == "error"]


async def test_after_slowness_backup_starts_at_once(make, mock):
    connect = await make()
    connect.core.health.miss(certain=True)
    c = await connect()
    t = time.monotonic()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_chunk")
    assert time.monotonic() - t < 0.7 and mock.backup and not mock.spoken


async def test_fast_fish_keeps_jarvis_voice(make, mock):
    mock.default_reply = THREE
    c = await (await make())()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_end")
    assert mock.spoken == ["الجملة الأولى هنا.", "والجملة الثانية هنا.", "والجملة الثالثة هنا."] and not mock.backup


async def test_stall_in_the_middle_resumes_from_same_sentence(make, mock):
    mock.default_reply = THREE
    mock.slow_text = "الثالثة"
    c = await (await make())()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_end", timeout=6)
    assert mock.backup == ["والجملة الثالثة هنا."]


async def test_no_credit_uses_backup_and_says_so(make, mock):
    mock.ws_status = 402
    c = await (await make())()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_end")
    e = await c.wait("error")
    assert "الاحتياطي" in e["message"] and "رصيد" in e["message"]


async def test_both_voices_down_still_answers_in_text(make, mock):
    mock.ws_status, mock.backup_down = 402, True
    c = await (await make())()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("error")
    assert c.text() == mock.default_reply


async def test_works_without_fish_key(make, mock):
    c = await (await make(fish_api_key="", fish_voice_id=""))()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_end")
    assert mock.backup


async def test_switches_to_faster_free_model(make, mock):
    connect = await make()
    core = connect.core
    core.health.miss(certain=True)
    await core.phrases._try_other(lambda: False)
    assert core.fish.model == "s2.1-pro-free" and core.health.good
    core.health.miss(certain=True)
    core.phrases.next_try, mock.tts_delay = 0, 2
    await core.phrases._try_other(lambda: False)
    assert core.fish.model == "s2.1-pro-free"  # الآخر بطيء أيضًا: نبقى مكاننا


async def test_background_measures_speed_and_saves_wanted_lines(make, mock):
    connect = await make()
    p = connect.core.phrases
    p.wanted = ["فتحت ستيم."]
    assert await p._make("فتحت ستيم.") and p.get("فتحت ستيم.")
    assert connect.core.health.good
    mock.tts_delay = 2
    task = asyncio.create_task(p._make("فتحت لعبة."))
    await asyncio.sleep(1.8)
    assert not connect.core.health.good
    await task
    assert p.get("فتحت لعبة.")  # البطء لا يمنع حفظها لتُشغَّل فورًا لاحقًا


# ---------- الصوت الاحتياطي نفسه ----------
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
    monkeypatch.setattr(backup_voice, "_mp3", mp3)
    return opened


async def _collect():
    started, parts, first = time.monotonic(), [], None
    async for p in backup_voice.speak("جملة"):
        first = first or time.monotonic() - started
        parts.append(p)
    return first, parts


async def test_backup_starts_before_sentence_is_complete(monkeypatch):
    _serve(monkeypatch, 0)
    first, parts = await _collect()
    assert len(parts) > 2 and first < 0.35
    assert abs(len(b"".join(parts)) / 48000 - 1.2) < 0.25        # بلا صمت البداية والنهاية


async def test_stuck_or_failed_connection_is_replaced(monkeypatch):
    monkeypatch.setattr(backup_voice, "HEDGE", 0.2)
    opened = _serve(monkeypatch, 30, 0)
    first, _ = await _collect()
    assert first < 0.8 and len(opened) == 2
    _serve(monkeypatch, OSError("x"), 0)
    assert (await _collect())[1]
    _serve(monkeypatch, OSError("x"), OSError("y"))
    with pytest.raises(ServiceError):
        await _collect()


def test_user_never_waits_for_a_new_trial():
    h = Health()
    h.miss(certain=True)
    h.probe_at = 0
    assert h.probe_due and not h.good
    h.hit(0.4)
    assert h.good
