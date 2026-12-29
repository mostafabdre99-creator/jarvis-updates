import json
import logging

import httpx
import pytest

from backend.config import RedactingFormatter, Settings, static_issues
from backend.conversation import Conversation
from backend.db import DB
from backend.errors import ServiceError, with_retry
from backend.groq_client import clean_transcript
from backend.registry import Registry, ToolContext
from backend.text import SentenceSplitter, WakeWord, is_echo, parse_yes_no
from backend.vad import FRAME_BYTES, Segmenter

SPEECH, SILENCE = b"\x00\x20" * (FRAME_BYTES // 2), bytes(FRAME_BYTES)


def split(text, step=3):
    s = SentenceSplitter()
    out = [p for i in range(0, len(text), step) for p in s.feed(text[i:i + step])]
    return out + s.flush()


def test_sentences():
    assert split("مرحبًا سيدي. الحرارة 3.5 درجات؟ نعم!") == ["مرحبًا سيدي.", "الحرارة 3.5 درجات؟", "نعم!"]
    assert split("Dr. Smith is here. Good.") == ["Dr. Smith is here.", "Good."]
    assert split("**مهم** 😀 انتبه.") == ["مهم انتبه."]
    first = split("هذه جملة افتتاحية طويلة بعض الشيء كي نبدأ، ثم نكمل بقية الكلام هنا.")
    assert len(first) == 2 and first[0].endswith("،")


@pytest.mark.parametrize("text,called,rest", [
    ("جارفيس، كم الساعة؟", True, "كم الساعة؟"), ("يا جارفيس كم الساعة", True, "كم الساعة"),
    ("Hey Jarvis, what time is it?", True, "what time is it?"), ("كم الساعة يا جارفس؟", True, "كم الساعة"),
    ("Jarvis.", True, ""), ("ذهبت إلى السوق اليوم", False, None), ("service is down", False, None),
])
def test_wake_word(text, called, rest):
    got, remaining = WakeWord("Jarvis").match(text)
    assert got is called
    if called:
        assert remaining == rest


def test_yes_no():
    for t in ("نعم", "نعم، موافق", "أيوه يا جارفيس", "yes, go ahead", "Go ahead."):
        assert parse_yes_no(t) is True, t
    for t in ("لا", "لا، إلغاء", "no", "cancel"):
        assert parse_yes_no(t) is False, t
    for t in ("نعم احذف كل شيء عندك الآن", "لا أعرف", "هل أمضي", "ماذا قلت؟", ""):
        assert parse_yes_no(t) is None, t


def test_echo():
    assert is_echo("الساعة الآن السادسة", "الساعة الآن السادسة مساءً، سيدي.")
    assert not is_echo("توقف من فضلك الآن", "الساعة السادسة مساءً، سيدي.")


def test_segmenter():
    seg = Segmenter(lambda f: 1.0 if f[1] else 0.0)
    kinds = [k for f in [SILENCE] * 5 + [SPEECH] * 10 + [SILENCE] * 10 + [SPEECH] * 5 + [SILENCE] * 20 for k, _ in seg.push(f)]
    assert kinds == ["start", "pause", "resume", "end"]
    assert [k for f in [SPEECH] * 3 + [SILENCE] * 20 for k, _ in seg.push(f)] == ["start", "drop"]
    assert [k for f in [SPEECH] * 4 + [SILENCE] * 20 for k, _ in seg.push(f, strict=True)] == []


def test_transcript_filters():
    assert clean_transcript({"text": "x", "segments": [{"text": "ضوضاء", "no_speech_prob": 0.9, "avg_logprob": -1}]}) == ""
    assert clean_transcript({"text": "اشتركوا في القناة"}) == ""
    assert clean_transcript({"text": " كم الساعة؟ "}) == "كم الساعة؟"


def test_logs_hide_keys():
    f = RedactingFormatter("%(message)s", ["gsk_abc"])
    assert "gsk_abc" not in f.format(logging.LogRecord("x", 20, "", 0, "Bearer %s", ("gsk_abc",), None))
    assert "gsk_abc" not in repr(Settings(groq_api_key="gsk_abc"))


def test_config_issues():
    keys = {i["key"] for i in static_issues(Settings(fish_tts_model="s9", timezone="Mars/Base"))}
    assert keys == {"GROQ_API_KEY", "FISH_API_KEY", "FISH_VOICE_MODEL_ID", "FISH_TTS_MODEL", "USER_TIMEZONE"}


async def test_retry_is_bounded():
    calls = []

    async def fail(status):
        calls.append(status)
        raise ServiceError("Groq", "x", status)
    with pytest.raises(ServiceError):
        await with_retry(lambda: fail(503), attempts=3, base=0.001)
    assert len(calls) == 3
    with pytest.raises(ServiceError):
        await with_retry(lambda: fail(402), base=0.001)
    assert len(calls) == 4


# ---------- الأدوات ----------
@pytest.fixture
async def ctx(tmp_path):
    async with httpx.AsyncClient() as http:
        yield ToolContext(Settings(default_city="Alexandria"), DB(tmp_path / "t.db"), http)


@pytest.fixture(scope="module")
def reg():
    return Registry.discover()


async def call(reg, ctx, tool_name, /, **args):
    return await reg.execute(tool_name, json.dumps(args), ctx)


async def test_all_tools_registered(reg):
    assert set(reg.tools) == {"get_time", "get_weather", "reminders", "notes", "todos", "open_item",
                              "system_status", "media_control", "memory"}


async def test_delete_requires_approval(reg, ctx):
    nid = (await call(reg, ctx, "notes", action="add", text="مهمة"))["result"]["id"]
    asked = []

    async def answer(q, value):
        asked.append(q)
        return value
    assert (await call(reg, ctx, "notes", action="delete", id=nid))["status"] == "not_approved"  # لا واجهة = لا موافقة
    ctx.confirm = lambda q: answer(q, False)
    assert (await call(reg, ctx, "notes", action="delete_all"))["status"] == "not_approved"
    assert ctx.db.one("SELECT COUNT(*) n FROM notes")["n"] == 1
    ctx.confirm = lambda q: answer(q, True)
    assert (await call(reg, ctx, "notes", action="delete", id=nid))["ok"]
    assert ctx.db.one("SELECT COUNT(*) n FROM notes")["n"] == 0
    assert "مهمة" in asked[1]


async def test_every_delete_is_guarded(reg, ctx):
    ctx.db.run("INSERT INTO reminders(content,due,kind) VALUES('x',9999999999,'timer')")
    await call(reg, ctx, "memory", action="save", content="اسمي أحمد")
    await call(reg, ctx, "todos", action="add", text="x")
    for name, action in (("memory", "delete"), ("memory", "delete_all"), ("todos", "delete"), ("todos", "delete_all"), ("reminders", "cancel")):
        assert (await call(reg, ctx, name, action=action, id=1)).get("status") == "not_approved", (name, action)


@pytest.mark.parametrize("text", ["كلمة المرور هي 1234", "my password is x", "بطاقتي 4111 1111 1111 1111", "٤١١١١١١١١١١١١١١١", "gsk_abcdefghijklmnop"])
async def test_memory_refuses_secrets(reg, ctx, text):
    assert not (await call(reg, ctx, "memory", action="save", content=text))["ok"]
    assert ctx.db.all("SELECT * FROM memories") == []


async def test_memory_survives_restart(reg, ctx, tmp_path):
    await call(reg, ctx, "memory", action="save", content="اسم المستخدم أحمد")
    convo = Conversation(Settings(), DB(tmp_path / "t.db"))
    assert "اسم المستخدم أحمد" in convo.system_prompt()
    assert "{ASSISTANT_NAME}" not in convo.system_prompt()


async def test_bad_arguments(reg, ctx):
    assert not (await reg.execute("nope", "{}", ctx))["ok"]
    assert not (await reg.execute("notes", "{bad", ctx))["ok"]
    assert not (await call(reg, ctx, "notes", action="drop"))["ok"]
    assert not (await call(reg, ctx, "open_item", name="C:/evil.exe"))["ok"]
    assert not (await call(reg, ctx, "reminders", action="add", text="x", at="2020-01-01T10:00"))["ok"]


async def test_launcher_opens_only_allowlisted(reg, ctx, monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda u: opened.append(u) or True)
    assert (await call(reg, ctx, "open_item", name="youtube", search="a&b=c"))["ok"]
    assert opened == ["https://www.youtube.com/results?search_query=a%26b%3Dc"]


async def test_time_and_status(reg, ctx):
    assert (await call(reg, ctx, "get_time"))["result"]["timezone"] == "Africa/Cairo"
    assert 0 <= (await call(reg, ctx, "system_status"))["result"]["memory_pct"] <= 100


async def test_weather_parsing(reg, ctx):
    def handler(req):
        if "geocoding" in req.url.host:
            return httpx.Response(200, json={"results": [{"name": "Alexandria", "country": "Egypt", "latitude": 31.2, "longitude": 29.9}]})
        return httpx.Response(200, json={
            "current": {"temperature_2m": 18, "apparent_temperature": 17, "relative_humidity_2m": 60, "wind_speed_10m": 12, "weather_code": 2},
            "daily": {"time": ["2026-12-29"], "weather_code": [61], "temperature_2m_max": [19], "temperature_2m_min": [11], "precipitation_probability_max": [70]}})
    ctx.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    r = (await call(reg, ctx, "get_weather"))["result"]
    assert r["now"]["condition"] == "غائم جزئيًا" and r["daily"][0]["rain_chance_pct"] == 70


async def test_conversation_compacts():
    class Groq:
        async def complete(self, messages):
            return "ملخص"
    c = Conversation(Settings(), DB(":memory:"))
    for i in range(12):
        c.messages += [{"role": "user", "content": "س" * 600}, {"role": "assistant", "content": "ج" * 600}]
    await c.compact(Groq())
    assert c.summary == "ملخص" and len(c.messages) <= 8 and c.messages[0]["role"] == "user"
