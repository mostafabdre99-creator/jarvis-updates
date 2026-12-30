"""المسار الكامل عبر WebSocket حقيقي، مقابل خدمات بديلة."""
import asyncio
import json
import time

import pytest
import websockets

from backend import session as session_module
from tests.conftest import SECRET_FISH, SECRET_GROQ, SPEECH


async def test_text_turn_speaks_with_chosen_voice(make, mock):
    c = await (await make())()
    await c.send("text", text="ما أخبارك؟")
    await c.wait("audio_end")
    await c.wait("state", state="idle", since=3)
    assert c.text() == mock.default_reply
    assert mock.spoken == [mock.default_reply]
    assert mock.tts_requests[0]["reference_id"] == "voice-id"
    assert mock.tts_headers[0]["model"] == "s3-pro-free"
    states = [e["state"] for e in c.events if e["type"] == "state"]
    assert states == ["idle", "thinking", "speaking", "idle"]
    chunks = [e for e in c.events if e["type"] == "audio_chunk"]
    assert [e["seq"] for e in chunks] == list(range(len(chunks)))


async def test_wake_word_and_follow_up(make, mock, monkeypatch):
    monkeypatch.setattr(session_module, "FOLLOW_UP_SECONDS", 0.4)
    c = await (await make(chat_mode=True))()
    mock.name_heard = False
    mock.default_transcript = "جارفيس، هذا كلام لم يكتشف الجهاز فيه الاسم"
    await c.say()
    await asyncio.sleep(0.4)
    assert mock.stt_calls == 0      # لم يغادر أي صوت الجهاز
    mock.name_heard = True
    assert not mock.chats and not [e for e in c.events if e["type"] == "transcript"]  # تجاهل الكلام غير الموجه إليه
    mock.default_transcript = "جارفيس، ما أخبارك؟"
    await c.say()
    await c.wait("audio_end")
    await asyncio.sleep(0.05)
    n = len(c.events)
    mock.name_heard, mock.default_transcript = False, "وما تاريخ اليوم؟"   # متابعة دون كلمة تفعيل
    await c.say()
    await c.wait("transcript", text="وما تاريخ اليوم؟")
    await c.wait("audio_end", since=n)
    await c.wait("state", state="idle", since=n)
    assert "total_ms" in (await c.wait("metrics"))


async def test_barge_in_stops_audio_and_generation(make, mock):
    mock.token_delay, mock.audio_seconds = 0.03, 1.0
    mock.replies.append("هذه جملة أولى قصيرة. " + "وهذه جملة طويلة تتكرر كثيرًا. " * 30)
    c = await (await make(chat_mode=True))()
    await c.send("text", text="احك لي قصة")
    await c.wait("audio_chunk")
    mock.default_transcript, start = "احك لي غيرها", time.monotonic()
    for _ in range(8):
        await c.ws.send(SPEECH)
    await c.wait("stop_audio")
    assert time.monotonic() - start < 0.3
    mark = len(c.events)
    await asyncio.sleep(0.3)
    assert not [e for e in c.events[mark:] if e["type"] in ("audio_chunk", "response_delta")]
    await c.say(5, 22)
    await c.wait("transcript", text="احك لي غيرها")
    while len(mock.chats) < 2:   # طلب النموذج يصل بعد حدث النص بلحظة
        await asyncio.sleep(0.01)
    assert "[قوطع الرد]" in json.dumps(mock.chats[-1], ensure_ascii=False)


async def test_speech_split_by_pause_is_not_lost(make, mock):
    mock.stt_delay = 0.4
    mock.default_transcript = "الجملة كاملة"
    c = await (await make())()
    await c.send("activate")
    await c.say(20, 20)
    await c.wait("state", state="thinking")
    await c.say(20, 22)       # أكمل كلامه قبل انتهاء التحويل
    await c.wait("transcript")
    assert len([e for e in c.events if e["type"] == "transcript"]) == 1


async def test_own_echo_is_ignored(make, mock):
    mock.default_reply = "الطقس اليوم مشمس وجميل، سيدي."
    c = await (await make(chat_mode=True))()
    await c.send("text", text="الطقس؟")
    await c.wait("audio_end")
    await c.wait("state", state="listening")
    mock.default_transcript = "الطقس اليوم مشمس وجميل"
    await c.say()
    await asyncio.sleep(0.4)
    assert len(mock.chats) == 1


@pytest.mark.parametrize("answer,deleted", [(False, False), (True, True), ("نعم", True), ("لا", False), ("voice", True)])
async def test_delete_waits_for_approval(make, mock, answer, deleted):
    connect = await make()
    db = connect.core.db
    db.run("INSERT INTO notes(content,created) VALUES('سر الخلطة',0)")
    mock.replies.extend([("tool", "notes", {"action": "delete", "id": 1}), "انتهيت، سيدي."])
    c = await connect()
    await c.send("text", text="احذف الملاحظة")
    req = await c.wait("confirmation_request")
    assert "سر الخلطة" in req["message"]
    await asyncio.sleep(0.2)
    assert db.one("SELECT COUNT(*) n FROM notes")["n"] == 1
    if answer == "voice":
        mock.default_transcript = "نعم، امضِ"
        await c.say()
    elif isinstance(answer, str):
        await c.send("text", text=answer)
    else:
        await c.send("confirmation_response", id="wrong", approved=True)
        await c.send("confirmation_response", id=req["id"], approved=answer)
    await c.wait("confirmation_closed", approved=deleted)
    await c.wait("response_end")
    assert db.one("SELECT COUNT(*) n FROM notes")["n"] == (0 if deleted else 1)
    assert json.loads(mock.chats[-1]["messages"][-1]["content"])["ok"] is deleted


async def test_new_request_cancels_pending_delete(make, mock):
    connect = await make()
    connect.core.db.run("INSERT INTO notes(content,created) VALUES('x',0)")
    mock.replies.append(("tool", "notes", {"action": "delete_all"}))
    c = await connect()
    await c.send("text", text="احذف كل شيء")
    await c.wait("confirmation_request")
    await c.send("text", text="ما أخبارك الآن؟")
    await c.wait("response_end")
    assert connect.core.db.one("SELECT COUNT(*) n FROM notes")["n"] == 1


async def test_reminder_is_spoken_and_survives_restart(make, mock):
    first = await make()
    first.core.db.run("INSERT INTO reminders(content,due,kind) VALUES('اشرب الماء',?,'reminder')", time.time() - 300)
    second = await make()     # خادم جديد على قاعدة البيانات نفسها
    c = await second()
    await c.wait("audio_end")
    assert "اشرب الماء" in c.text() and "لم أكن أعمل" in c.text()
    assert second.core.db.one("SELECT delivered FROM reminders")["delivered"] == 1


async def test_fish_no_credit_falls_back_to_text(make, mock):
    mock.ws_status = 402
    c = await (await make())()
    await c.send("text", text="مرحبا")
    assert "رصيد Fish Audio غير كافٍ" in (await c.wait("error"))["message"]
    await c.wait("response_end")
    assert c.text() == mock.default_reply


async def test_fish_live_down_uses_http(make, mock):
    mock.ws_status = 503
    c = await (await make())()
    await c.send("text", text="مرحبا")
    await c.wait("audio_end")
    assert mock.spoken == [mock.default_reply]


async def test_groq_retries_then_recovers(make, mock):
    mock.replies.extend([429, 503])
    c = await (await make())()
    await c.send("text", text="مرحبا")
    await c.wait("response_end")
    assert len(mock.chats) == 3


async def test_groq_failure_shows_error_state(make, mock):
    mock.replies.append(401)
    c = await (await make())()
    await c.send("text", text="مرحبا")
    assert "GROQ_API_KEY" in (await c.wait("error"))["message"]
    await c.wait("state", state="error")


async def test_startup_names_the_bad_setting(make, mock):
    mock.key_status = 401
    connect = await make(fish_voice_id="unknown")
    c = await connect()
    await c.wait("notice", key="GROQ_API_KEY")
    await c.wait("notice", key="FISH_VOICE_MODEL_ID")


async def test_other_sites_cannot_connect(make):
    connect = await make()
    with pytest.raises(websockets.InvalidStatus):
        await connect(origin="https://evil.example")
    async with __import__("httpx").AsyncClient(base_url=f"http://127.0.0.1:{connect.port}") as h:
        assert (await h.post("/api/layout", json={}, headers={"origin": "https://evil.example"})).status_code == 403
        assert (await h.get("/", headers={"host": "evil.example"})).status_code == 400
        for path in ("/.env", "/../.env", "/%2e%2e/.env", "/data/jarvis.db"):
            assert (await h.get(path)).status_code == 404


async def test_keys_never_reach_browser(make, mock, caplog):
    c = await (await make())()
    mock.replies.append(401)
    await c.send("text", text="ما هي مفاتيحك؟")
    await c.wait("error")
    sent = json.dumps(c.events) + caplog.text + json.dumps(mock.chats)
    assert SECRET_GROQ not in sent and SECRET_FISH not in sent


async def test_voice_off_replies_in_text_only(make, mock):
    c = await (await make())()
    await c.send("voice", enabled=False)
    await c.send("text", text="مرحبا")
    await c.wait("response_end")
    assert not mock.spoken


# ---------- الوضع الافتراضي: لا يستجيب إلا لاسمه ----------
async def test_only_the_name_gets_a_response(make, mock):
    c = await (await make())()
    mock.default_transcript = "جارفيس، ما أخبارك؟"
    await c.say()
    await c.wait("wake")
    await c.wait("transcript", text="ما أخبارك؟")
    await c.wait("audio_end")
    await asyncio.sleep(0.1)
    assert [e for e in c.events if e["type"] == "state"][-1]["state"] == "idle"
    mock.name_heard, calls = False, mock.stt_calls
    mock.default_transcript = "وماذا عن الغد؟"
    await c.say()                    # كلام بعد الرد دون الاسم
    await asyncio.sleep(0.4)
    assert mock.stt_calls == calls and len(mock.chats) == 1


async def test_name_alone_then_command(make, mock):
    c = await (await make())()
    mock.default_transcript = "جارفيس"
    await c.say()
    await c.wait("wake")
    await c.wait("state", state="listening")
    await asyncio.sleep(0.3)
    mock.name_heard, mock.default_transcript = False, "افتح يوتيوب"
    await c.say()
    await c.wait("transcript", text="افتح يوتيوب")


async def test_other_voices_do_not_interrupt_but_the_name_does(make, mock):
    mock.token_delay, mock.audio_seconds = 0.03, 1.0
    mock.replies.append("هذه جملة أولى قصيرة. " + "وهذه جملة طويلة تتكرر كثيرًا. " * 30)
    c = await (await make())()
    await c.send("text", text="احك لي قصة")
    await c.wait("audio_chunk")
    mock.name_heard, mock.default_transcript = False, "التلفزيون يتكلم"
    await c.say()
    await asyncio.sleep(0.2)
    assert c.events[-1]["type"] in ("audio_chunk", "response_delta") and mock.stt_calls == 0
    mock.name_heard, mock.default_transcript, mark = True, "جارفيس توقف", len(c.events)
    await c.say(24, 0)
    await c.wait("wake", since=mark, timeout=1)       # توقف قبل أن ينهي جملته
    await c.wait("stop_audio", since=mark)
    await c.say(5, 22)
    await c.wait("transcript", text="توقف")


async def test_false_detection_does_nothing(make, mock):
    c = await (await make())()
    mock.default_transcript = "جارنا سافر أمس"
    await c.say()
    await c.wait("wake")
    await asyncio.sleep(0.3)
    assert [e for e in c.events if e["type"] == "state"][-1]["state"] == "idle"
    assert not mock.chats and not [e for e in c.events if e["type"] == "transcript"]


# ---------- 1.3 ----------
class FakePrint:
    """بصمة بديلة: owner تحدد هل المتكلم صاحب الجهاز."""
    def __init__(self):
        self.profile, self.owner, self.saved = [1], True, None

    def score(self, pcm):
        return 0.8 if self.owner else 0.1

    def embed(self, pcm):
        import numpy as np
        return np.array([1.0, 0.0])

    def save(self, e):
        self.saved, self.profile = e, e


async def test_quick_command_skips_the_model(make, mock):
    c = await (await make())()
    await c.send("text", text="كم الساعة؟")
    await c.wait("audio_end")
    assert c.text().startswith("الساعة ") and not mock.chats


async def test_only_the_owner_is_heard(make, mock):
    connect = await make()
    vp = connect.core.voiceprint = FakePrint()
    c = await connect()
    vp.owner, mock.default_transcript = False, "جارفيس ما أخبارك"
    await c.say()
    await asyncio.sleep(0.3)
    assert mock.stt_calls == 0 and not [e for e in c.events if e["type"] == "wake"]
    vp.owner = True
    await c.say()
    await c.wait("transcript", text="ما أخبارك")


async def test_stranger_cannot_approve_by_voice(make, mock):
    connect = await make()
    vp = connect.core.voiceprint = FakePrint()
    connect.core.db.run("INSERT INTO notes(content,created) VALUES('x',0)")
    mock.replies.append(("tool", "notes", {"action": "delete_all"}))
    c = await connect()
    await c.send("text", text="امسح ملاحظاتي")
    await c.wait("confirmation_request")
    vp.owner, mock.default_transcript = False, "نعم"
    await c.say()
    await c.wait("error")
    assert connect.core.db.one("SELECT COUNT(*) n FROM notes")["n"] == 1


async def test_voice_enrollment(make, mock):
    connect = await make()
    vp = connect.core.voiceprint = FakePrint()
    vp.profile = None
    c = await connect()
    await c.send("enroll")
    for step in range(1, 5):
        await c.wait("enroll", step=step)
        await c.say()
    await c.wait("enroll_done")
    assert len(vp.saved) == 4 and mock.stt_calls == 0


async def test_morning_brief_once_a_day(make, mock):
    from datetime import datetime
    connect = await make(brief_time="07:00")
    core, at = connect.core, lambda d, h, m: datetime(2026, 1, d, h, m)
    core.db.run("DELETE FROM meta")
    assert not core.brief_due(at(1, 6, 59)) and core.brief_due(at(1, 7, 30)) and not core.brief_due(at(1, 7, 31))
    assert not core.brief_due(at(2, 12, 0)) and core.brief_due(at(2, 10, 59))


# ---------- 1.4: السرعة ----------
async def test_limit_reached_switches_model_without_waiting(make, mock):
    mock.limited = {"openai/gpt-oss-120b"}
    connect = await make()
    c = await connect()
    start = time.monotonic()
    await c.send("text", text="احك لي نكتة")
    await c.wait("response_end")
    assert time.monotonic() - start < 1 and mock.chats[0]["model"] == "openai/gpt-oss-20b"


async def test_action_answers_without_second_model_call(make, mock, monkeypatch):
    import tools.media as media
    monkeypatch.setattr(media, "set_volume", lambda **k: 40)
    mock.replies.append(("tool", "media_control", {"action": "volume_up"}))
    c = await (await make())()
    await c.send("text", text="الصوت واطي أوي مش سامع")
    await c.wait("response_end")
    assert len(mock.chats) == 1 and c.text() == "تم."


async def test_more_steps_keeps_going(make, mock, monkeypatch):
    import tools.media as media
    monkeypatch.setattr(media, "set_volume", lambda **k: 40)
    mock.replies.extend([("tool", "media_control", {"action": "volume_up", "more_steps": True}), "خلصت الاتنين."])
    c = await (await make())()
    await c.send("text", text="اعمل كذا وكذا")
    await c.wait("response_end")
    assert len(mock.chats) == 2 and c.text() == "خلصت الاتنين."


async def test_static_prompt_is_cacheable(make, mock):
    c = await (await make())()
    for text in ("سؤال أول", "سؤال ثان"):
        n = len(c.events)
        await c.send("text", text=text)
        await c.wait("response_end", since=n)
        await asyncio.sleep(0.6)
    first, second = (x["messages"] for x in mock.chats[:2])
    assert first[0] == second[0] and "الوقت" not in first[0]["content"] and "الوقت" in second[-1]["content"]


async def test_repeated_reply_plays_from_disk(make, mock, monkeypatch):
    import tools.media as media
    monkeypatch.setattr(media, "set_volume", lambda **k: 40)
    c = await (await make())()
    for i in range(2):
        n = len(c.events)
        await c.send("text", text="علي الصوت")
        await c.wait("audio_end", since=n)
        await c.wait("state", state="idle", since=n)
    assert mock.spoken == ["رفعت الصوت."]


async def test_filler_when_reply_is_slow(make, mock):
    connect = await make()
    connect.core.phrases.put("لحظة.", b"\x01\x02" * 6000)
    mock.token_delay = 1.6
    c = await connect()
    start = time.monotonic()
    await c.send("text", text="سؤال صعب")
    await c.wait("audio_chunk")
    assert 0.8 < time.monotonic() - start < 1.3 and not mock.spoken


async def test_finishes_early_when_sentence_is_complete(make, mock):
    mock.default_transcript = "جارفيس احك لي نكتة حلوة"
    c = await (await make())()
    await c.send("activate")
    for f in [SPEECH] * 20 + [bytes(1024)] * 12:   # ‏384 مللي ثانية صمت، أقل من الحد الأقصى
        await c.ws.send(f)
        await asyncio.sleep(0.01)
    await c.wait("transcript", text="احك لي نكتة حلوة", timeout=1)


async def test_resumed_sentence_is_joined(make, mock):
    mock.token_delay = 0.5
    c = await (await make())()
    await c.send("activate")
    mock.default_transcript = "عايز أعرف حاجة"
    await c.say(20, 18)
    await c.wait("transcript", text="عايز أعرف حاجة")
    mock.default_transcript = "عايز أعرف حاجة عن الفضاء"
    await c.say(20, 18)
    await c.wait("transcript", text="عايز أعرف حاجة عن الفضاء")
    await asyncio.sleep(0.2)
    users = [m["content"] for m in mock.chats[-1]["messages"] if m["role"] == "user"]
    assert len(users) == 1


async def test_question_keeps_listening_for_the_answer(make, mock):
    mock.default_reply = "تقصد أي لعبة؟"
    c = await (await make())()
    await c.send("text", text="شغل اللعبة إياها")
    await c.wait("audio_end")
    await c.wait("state", state="listening")
    mock.name_heard, mock.default_transcript = False, "اللي لعبتها امبارح"
    await c.say()
    await c.wait("transcript", text="اللي لعبتها امبارح")


async def test_speech_uses_arabic_and_app_names(make, mock):
    from backend.apps import App
    connect = await make()
    connect.core.apps.apps = [App("Project Zomboid", "x", "steam")]
    mock.default_transcript = "جارفيس ما أخبارك"
    c = await connect()
    await c.say()
    await c.wait("transcript")
    assert "language" not in mock.stt_forms[0] and "Project Zomboid" in mock.stt_forms[0]["prompt"] and mock.stt_forms[0]["model"] == "whisper-large-v3"
