"""الصوت لا يصمت ولا يتأخر ولا يتبدل من جملة لأخرى."""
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


async def test_dead_service_moves_to_the_device_and_is_not_retried_at_once(make, mock):
    mock.edge_down, mock.default_reply = True, THREE
    connect = await make()
    c = await connect()
    await ask(c)
    assert sorted(" ".join(t for t, _ in mock.device).split()) == sorted(THREE.split())
    tried = len(mock.spoken)
    await ask(c, "احكيلي تاني")
    assert len(mock.spoken) == tried and not connect.core.voice.good
    connect.core.voice.edge_after, mock.edge_down = 0, False
    mock.default_reply = "رجع الصوت الأول."
    await ask(c, "احكيلي كمان")
    assert mock.spoken[-1] == "رجع الصوت الأول."


async def test_all_voices_down_still_answers_in_text_once(make, mock):
    mock.edge_down, mock.device_voice = True, False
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
    mock.edge_down, mock.device_voice = True, False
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


async def test_slow_gemini_hearing_is_overtaken_by_whisper(make, mock, monkeypatch):
    """عند المستخدم أخذ Gemini عشرين ثانية ليسمع. البديل يبدأ معه، ثم يصبح هو الأول."""
    import asyncio
    import time
    from backend import groq_client
    monkeypatch.setattr(groq_client, "EARS_PATIENCE", 0.2)
    connect = await make(gemini_api_key="gg")
    c = await connect()
    g = connect.core.groq
    asked = []

    async def slow(wav, prompt, model):
        asked.append(model.id)
        await asyncio.sleep(5)
    monkeypatch.setattr(g, "_hear_with_gemini", slow)
    mock.default_transcript = "افتح يوتيوب"
    mock.stt_delay = 0.4
    for limit in (1.0, 0.55):
        t = time.perf_counter()
        assert await g.transcribe(b"\0\0" * 8000) == "افتح يوتيوب"
        assert time.perf_counter() - t < limit
    assert len(asked) == 1      # الثانية لم تنتظره أصلًا


async def test_slow_thinking_moves_to_another_service(make, mock, monkeypatch):
    import asyncio
    import time
    from backend import groq_client
    monkeypatch.setattr(groq_client, "CHAT_PATIENCE", 0.2)
    connect = await make(gemini_api_key="gg")
    g = connect.core.groq
    send = g.http.send

    async def lag(req, **kw):
        if "/gemini/" in str(req.url) and req.url.path.endswith("completions"):
            await asyncio.sleep(5)
        return await send(req, **kw)
    monkeypatch.setattr(g.http, "send", lag)
    t = time.perf_counter()
    assert "".join([e.text async for e in g.chat([{"role": "user", "content": "مرحبا"}])])
    assert time.perf_counter() - t < 2 and g.last_model.provider == "groq"


async def test_silent_microsoft_voice_does_not_hold_the_reply(make, mock, monkeypatch):
    import asyncio
    import time
    from backend import voice
    monkeypatch.setattr(voice, "SPARE_AFTER", 0.2)
    connect = await make()

    async def stuck(text):
        await asyncio.sleep(5)
        yield b"\1\1"
    monkeypatch.setattr(voice, "edge", stuck)
    t, names = time.perf_counter(), []
    assert [p async for p in connect.core.voice.speak("جملة جديدة لم تُحفظ", names.append)]
    assert time.perf_counter() - t < 1.5 and names == ["device"] and not connect.core.voice.good


async def test_settings_volume_and_clear_need_our_page(make, mock, monkeypatch):
    import httpx
    from backend import app as app_module
    monkeypatch.setattr(app_module, "set_volume", lambda level=None: 40 if level is None else level)
    core = (await make()).core
    core.conversation.messages.append({"role": "user", "content": "سر"})
    app = app_module.create_app(core.settings) if not hasattr(core, "app") else core.app
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://127.0.0.1") as h:
        ours = {"origin": "http://127.0.0.1"}
        assert (await h.post("/api/volume", json={}, headers=ours)).json() == {"level": 40}
        assert (await h.post("/api/volume", json={"level": 70}, headers=ours)).json() == {"level": 70}
        assert (await h.post("/api/volume", json={"level": 700}, headers=ours)).status_code == 422
        for url in ("/api/volume", "/api/clear"):
            assert (await h.post(url, json={}, headers={"origin": "https://evil.example"})).status_code == 403
        app.state.core.conversation.messages.append({"role": "user", "content": "سر"})
        assert (await h.post("/api/clear", headers=ours)).status_code == 200 and not app.state.core.conversation.messages


async def test_one_fixed_voice_for_everything(make, mock):
    """العربي والإنجليزي والمحفوظ والمذكّر: صوت واحد، ولا طلب إلى الإنترنت."""
    connect = await make(voice_source="local", voice_name="M2")
    c = await connect()
    for reply in (THREE, "Certainly sir, it is open."):
        mock.default_reply = reply
        await ask(c, "احكيلي " + reply[:5])
    assert not mock.spoken and {n for _, n in mock.device} == {"M2"}
    count = len(mock.device)
    await ask(c, "احكيلي كمان")
    assert len(mock.device) == count      # المحفوظ بنفس الصوت
    assert connect.core.phrases.get("Certainly sir, it is open.", "microsoft") is None


async def test_failed_service_keeps_the_device_voice_for_long(make, mock):
    mock.edge_down, mock.default_reply = True, "جملة أولى جديدة."
    connect = await make()
    c = await connect()
    await ask(c)
    assert connect.core.voice.edge_after - time.monotonic() > 1500


def test_device_voice_speaks_both_languages():
    from backend import device_voice as v
    engine = v._Voice()
    for text in ("فتحت لك يوتيوب، والصوت 50 في المية.", "I opened Steam and lowered the volume."):
        pcm = engine.speak(text, "M5", "normal")
        assert 1.2 < len(pcm) / 48000 < 6 and pcm == engine.speak(text, "M5", "normal")
    assert engine.speak("...", "M5", "normal") == engine.speak("", "M5", "normal") == b""
    assert len(engine.speak("كلمة طويلة للتجربة هنا", "M5", "fast")) < len(engine.speak("كلمة طويلة للتجربة هنا", "M5", "calm"))


async def test_daily_limit_is_not_retried_every_few_seconds():
    import httpx
    from backend.groq_client import GroqClient
    make_error = lambda body: GroqClient._error(None, httpx.Response(429, text=body), "Gemini").retry_after
    assert make_error('[{"error":{"message":"q","details":[{"quotaId":"GenerateRequestsPerDayPerProjectPerModel-FreeTier"},{"retryDelay": "31s"}]}}]') == 3600
    assert make_error('[{"error":{"message":"q","details":[{"retryDelay": "31s"}]}}]') == 32
