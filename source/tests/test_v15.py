import asyncio
import base64
import os
import time

import pytest

from backend import providers, redact, usage
from backend.config import Settings, load_settings
from backend.db import DB
from backend.text import language_of
from tools import files, pc_care, vision
from tests.conftest import SPEECH


def port(connect):
    return connect.core.settings.groq_base_url.removesuffix("/openai/v1")


# ---------- اللغة ----------
@pytest.mark.parametrize("text,lang", [("افتح Steam", "ar"), ("open يوتيوب", "en"), ("شغل Red Dead Redemption", "ar"), ("what's up", "en"),
                                       ("please open اليوتيوب and search", "en"), ("كم الساعة", "ar"), ("123", "ar")])
def test_language_of(text, lang):
    assert language_of(text) == lang


async def test_understands_each_sentence_language(make, mock):
    c = await (await make(chat_mode=True))()
    mock.transcripts.extend(["Jarvis what time is it"])
    mock.languages.extend(["English"])
    await c.say()
    await c.wait("audio_end")
    assert c.text().startswith("It's") and "language" not in mock.stt_forms[0]


async def test_wrong_language_is_heard_again_in_arabic(make, mock):
    c = await (await make())()
    mock.transcripts.extend(["كم ساعته", "جارفيس كم الساعة"])
    mock.languages.extend(["German", "Arabic"])
    await c.say()
    await c.wait("audio_end")
    assert mock.stt_forms[1]["language"] == "ar" and "الساعة" in c.text()


async def test_arabic_called_urdu_is_not_heard_twice(make, mock):
    c = await (await make())()
    mock.transcripts.extend(["جارفيس كم الساعة"])
    mock.languages.extend(["Urdu"])
    await c.say()
    await c.wait("audio_end")
    assert mock.stt_calls == 1


async def test_too_large_for_one_model_moves_on(make, mock):
    mock.replies.extend([413, 400])
    c = await (await make(gemini_api_key="k"))()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("response_end")
    assert c.text() == mock.default_reply and not [e for e in c.events if e["type"] == "error"]


async def test_model_told_which_language(make, mock):
    c = await (await make())()
    await c.send("text", text="tell me something")
    await c.wait("response_end")
    assert "Reply in English." in mock.chats[-1]["messages"][-1]["content"]
    await c.send("text", text="قولي حاجة")
    await c.wait("audio_end", since=len(c.events))
    assert "الرد بالعربية." in mock.chats[-1]["messages"][-1]["content"]


# ---------- العقول الاحتياطية ----------
async def test_gemini_first_and_groq_only_when_needed(make, mock):
    connect = await make(gemini_api_key="gem-key")
    c = await connect()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("audio_end")
    assert set(mock.auth) == {"gemini:Bearer gem-key"}
    mock.limited = {"gemini"}
    n = len(c.events)
    await c.send("text", text="احكيلي تاني")
    await c.wait("audio_end", since=n)
    assert mock.auth[-1].startswith("openai:") and "gem-key" not in mock.auth[-1]


async def test_works_with_gemini_alone(make, mock):
    connect = await make(gemini_api_key="gem-key", groq_api_key="")
    mock.replies.append("كم الساعة")
    c = await connect()
    await c.send("activate")
    await c.wait("state", state="listening")
    await c.say()
    await c.wait("audio_end")
    assert "الساعة" in c.text() and mock.stt_calls == 0 and not connect.core.issues


async def test_silence_from_gemini_is_silence(make, mock):
    c = await (await make(gemini_api_key="k"))()
    mock.replies.append("-")
    await c.send("activate")
    await c.wait("state", state="listening")
    await c.say()
    await asyncio.sleep(0.4)
    assert not [e for e in c.events if e["type"] == "transcript"]


def test_schemas_fit_each_service():
    from backend.registry import Registry
    s = Settings(groq_api_key="g", gemini_api_key="k")
    schemas = Registry.discover().schemas(s)
    before = str(schemas)
    pickm = lambda p: next(m for m in providers.chat_models(s) if m.provider == p)
    f = lambda tools, n: next(t["function"] for t in tools if t["function"]["name"] == n)
    groq, gemini = pickm("groq").tools(schemas), pickm("gemini").tools(schemas)
    b = f(groq, "open_item")["parameters"]["properties"]
    assert b["browser"]["type"] == ["string", "null"] and None in b["browser"]["enum"] and b["name"]["type"] == "string"
    assert "parameters" not in f(gemini, "read_clipboard") and f(gemini, "open_item")["parameters"]["properties"]["browser"]["type"] == "string"
    assert str(schemas) == before


async def test_broken_paid_key_does_not_stop_him(make, mock):
    connect = await make(custom_base_url="https://x.example/v1", custom_model="big", custom_api_key="paid")
    core = connect.core
    assert core.groq.chat_models[0].provider == "custom"
    core.groq.chat_models[0].base = port(connect) + "/paid/v1"
    mock.bad_key = {"paid"}
    c = await connect()
    await c.send("text", text="احكيلي حاجة")
    await c.wait("response_end")
    assert c.text() == mock.default_reply


def test_gemini_signature_goes_only_to_gemini():
    s = Settings(groq_api_key="g", gemini_api_key="k")
    groq, gemini = (next(m for m in providers.chat_models(s) if m.provider == p) for p in ("groq", "gemini"))
    msgs = [{"role": "assistant", "tool_calls": [{"id": "1", "extra_content": {"google": {"thought_signature": "S"}}}, {"id": "2"}]},
            {"role": "assistant", "tool_calls": [{"id": "3"}]}]
    assert "extra_content" not in str(groq.adapt(msgs))
    out = gemini.adapt(msgs)
    assert out[0]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "S" and "extra_content" not in out[0]["tool_calls"][1]
    assert out[1]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == providers.SKIP_SIGNATURE
    assert msgs[0]["tool_calls"][0]["extra_content"]  # الأصل لم يتغير


def test_paid_key_never_leaves_over_plain_http(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("CUSTOM_BASE_URL=http://evil.example/v1\nCUSTOM_API_KEY=k\nCUSTOM_MODEL=m\nSPEECH_LANGUAGE=ar\n")
    s = load_settings(f)
    assert s.custom_base_url == "" and s.speech_language == "auto" and "k'" not in repr(s)


async def test_hearing_continues_with_gemini(make, mock):
    connect = await make(gemini_api_key="gem-key")
    mock.stt_limited = True
    mock.replies.append("كم الساعة")
    c = await connect()
    await c.send("activate")
    await c.wait("state", state="listening")
    await c.say()
    assert (await c.wait("transcript"))["text"] == "كم الساعة"
    assert mock.looks[0]["messages"][0]["content"][1]["type"] == "input_audio"


# ---------- النظر ----------
JPEG = b"\xff\xd8\xff" + b"0" * 50


async def test_screen_question_answered_directly(make, mock, monkeypatch):
    monkeypatch.setattr(vision, "_screen", lambda m: JPEG)
    c = await (await make())()
    await c.send("text", text="إيه اللي على شاشتي؟")
    await c.wait("audio_end")
    assert "أرى متصفحًا مفتوحًا." in c.text() and not mock.chats
    body = mock.looks[0]
    assert body["model"] == "qwen/qwen3.8-27b" and "Egyptian Arabic" in body["messages"][0]["content"][0]["text"]
    assert body["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,/9j")


async def test_camera_frame_only_on_request(make, mock):
    c = await (await make())()
    mock.replies.append(("tool", "look_through_camera", {"question": "إيه ده"}))
    mock.replies.append("ده كوباية شاي.")
    await c.send("text", text="إيه اللي في إيدي ده")
    await c.wait("camera_shot")
    await c.send("camera_frame", data=base64.b64encode(JPEG).decode())
    await c.wait("audio_end")
    assert "ده كوباية شاي." in c.text()


async def test_no_camera_is_explained(make, mock):
    c = await (await make())()
    mock.replies.append(("tool", "look_through_camera", {"question": "إيه ده"}))
    await c.send("text", text="إيه اللي في إيدي ده")
    await c.wait("camera_shot")
    await c.send("camera_frame", data="")
    await c.wait("audio_end")
    assert "لم أستطع فتح الكاميرا" in mock.chats[-1]["messages"][-1]["content"]


async def test_open_and_close_camera(make, mock):
    c = await (await make())()
    await c.send("text", text="افتح الكاميرا")
    await c.wait("camera", on=True)
    await c.wait("audio_end")
    await c.send("text", text="اقفل الكاميرا")
    await c.wait("camera", on=False)


# ---------- الخصوصية ----------
@pytest.mark.parametrize("text,gone", [
    ("password: hunter22", "hunter22"), ("كلمة السر هي قطة123", "قطة123"), ("كود التحقق 482913", "482913"), ("Your OTP is 5521", "5521"),
    ("gsk_" + "a" * 40, "aaaa"), ("4111 1111 1111 1111", "1111 1111"), ("nvapi-" + "b" * 40, "bbbb")])
def test_secrets_hidden(text, gone):
    assert gone not in redact.redact(text)


def test_ordinary_text_untouched():
    for t in ("الساعة 10:45 وعندك 3 مواعيد", "رقم الموبايل 01012345678", "الفاتورة 1234567890123", "key features of the monkey", {"n": 5}):
        assert redact.clean(t) == t


async def test_tool_results_are_filtered(make, mock, monkeypatch):
    from tools import computer
    monkeypatch.setattr(computer, "run", lambda cmd: "password: hunter22")
    c = await (await make())()
    mock.replies.append(("tool", "read_clipboard", {}))
    await c.send("text", text="إيه اللي أنا نسخته")
    await c.wait("audio_end")
    assert "hunter22" not in str(mock.chats)


# ---------- الجهاز ----------
async def test_temp_cleaning_asks_then_deletes_only_old(make, mock, monkeypatch, tmp_path):
    box, outside = tmp_path / "temp", tmp_path / "outside"
    (box / "sub").mkdir(parents=True), outside.mkdir()
    old, new, mine = box / "sub/old.tmp", box / "new.tmp", outside / "mine.txt"
    for f in (old, new, mine):
        f.write_text("x" * 100)
    os.symlink(outside, box / "link")
    for f in (old, mine):
        os.utime(f, (time.time() - 3 * 86400,) * 2)
    real = os.lstat
    monkeypatch.setattr(pc_care, "temp_dirs", lambda: [box])
    monkeypatch.setattr(pc_care.os, "lstat", lambda p: type("S", (), dict(st_mode=real(p).st_mode, st_mtime=real(p).st_mtime, st_ctime=real(p).st_mtime, st_size=100))())
    c = await (await make())()
    for approved in (False, True):
        mock.replies.append(("tool", "clean_temp_files", {}))
        n = len(c.events)
        await c.send("text", text="نضف الجهاز")
        ask = await c.wait("confirmation_request", since=n)
        assert "1 ملفًا" in ask["message"] and old.exists()
        await c.send("confirmation_response", id=ask["id"], approved=approved)
        await c.wait("audio_end", since=n)
        await c.wait("state", state="idle", since=n)
        assert old.exists() is not approved
    assert new.exists() and mine.exists()


async def test_move_file_asks_and_never_overwrites(make, mock, monkeypatch, tmp_path):
    from backend import results
    a, box = tmp_path / "a.txt", tmp_path / "docs"
    a.write_text("1"), box.mkdir(), (box / "a.txt").write_text("2")
    monkeypatch.setattr(files, "user_folder", lambda n: box)
    results.show([results.Item("a.txt", "file", str(a))])
    with pytest.raises(Exception, match="بنفس الاسم"):
        files.move_file(None, 1, "documents")
    (box / "a.txt").unlink()
    assert "المستندات" in files._move_question(None, {"number": 1, "folder": "documents"})
    files.move_file(None, 1, "documents")
    assert (box / "a.txt").read_text() == "1" and not a.exists()


def test_usage_counts_per_day():
    db = DB(":memory:")
    for _ in range(3):
        usage.record(db, "Brave", 5, "2026-12-30")
    assert db.one("SELECT seconds FROM app_usage")["seconds"] == 15


def test_brightness_steps():
    assert [pc_care._target(50, a, 30) for a in ("set", "up", "down")] == [30, 70, 30] and pc_care._target(95, "up", 0) == 100


async def test_speed_test_reports_everything(make, mock, monkeypatch):
    c = await (await make(gemini_api_key="k"))()
    mock.replies.extend(["تمام", "تمام", "أنا جاهز يا سيدي"])
    await c.send("speedtest")
    rows = (await c.wait("report"))["rows"]
    assert [r["kind"] for r in rows] == ["الصوت", "الصوت", "التفكير", "التفكير", "السمع"] and all(r["seconds"] is not None for r in rows), rows
    await c.wait("audio_end")
