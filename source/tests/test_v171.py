"""ما كشفه استخدام حقيقي: أوامر قصيرة يجب ألا تنتظر النموذج، وإغلاق صفحة لا يغلق المتصفح."""
import time
from collections import namedtuple

import pytest

from backend import apps, quick
from backend.db import DB
from backend.text import parse_yes_no
from tools import open_item

W = namedtuple("W", "hwnd title exe minimized")
WINS = [W(1, "قطط - YouTube - Brave", "brave", False), W(2, "Planet Zoo 2", "planetzoo", False), W(3, "Epic Games Launcher", "epicgameslauncher", False)]


@pytest.mark.parametrize("name,hwnd,page", [("يوتيوب", 1, True), ("youtube", 1, True), ("tab", 1, True), ("الصفحة", 1, True), ("بريف", 1, False),
                                            ("Planet Zoo", 2, False), ("Epic Games Launcher", 3, False), ("قطط", 1, True)])
def test_closing_a_page_is_not_closing_the_browser(name, hwnd, page):
    w, p = open_item.find_window(name, WINS)
    assert (w.hwnd, p) == (hwnd, page)


def test_unknown_window_is_not_guessed():
    assert open_item.find_window("فوتوشوب", WINS) is None and open_item.find_window("tab", WINS[1:]) is None


def one(text, **k):
    r = quick.match_all(text, **k)
    return r and (r[0].tool, r[0].args)


def test_instant_close_only_for_open_things():
    is_open = lambda n: n in ("planet zoo", "يوتيوب")
    assert one("اقفل يوتيوب", is_open=is_open) == ("close_app", {"name": "يوتيوب"})
    assert one("قفل لعبة Planet Zoo", is_open=is_open) == ("close_app", {"name": "planet zoo"})
    assert one("اقفل الصفحة") == ("close_app", {"name": "tab"})
    assert one("اقفل الجهاز", is_open=is_open) is None and one("اقفل النور", is_open=is_open) is None


@pytest.mark.parametrize("text,action", [("وطي شوية", "volume_down"), ("علي الصوت شوية", "volume_up"), ("الصوت عالي أوي", "volume_down"), ("شغل اللي بعده", "next"),
                                         ("الفيديو اللي بعده", "next"), ("وقف الفيديو", "play_pause"), ("وقفه", "play_pause"), ("هات اللي قبله", "previous")])
def test_more_ways_to_say_it(text, action):
    assert one(text) == ("media_control", {"action": action})


def test_not_too_eager():
    for t in ("الصوت واطي أوي مش سامع", "وقف جنبي وقالي", "كمل الحكاية", "علي صاحبي عامل ايه"):
        assert one(t) is None, t


def test_yes_in_other_words():
    for t in ("شغلها", "أيوه شغله", "افتحها يلا"):
        assert parse_yes_no(t) is True, t
    for t in ("لا تشغله", "شغل يوتيوب"):
        assert parse_yes_no(t) is not True, t


async def test_unclear_answer_keeps_question_open(make, mock):
    connect = await make()
    connect.core.db.run("INSERT INTO notes(content,created) VALUES('x',0)")
    mock.replies.append(("tool", "notes", {"action": "delete_all"}))
    c = await connect()
    await c.send("text", text="احذف كل شيء")
    ask = await c.wait("confirmation_request")
    await c.send("text", text="اممم")
    await c.wait("error")
    assert connect.core.db.all("SELECT * FROM notes") and not [e for e in c.events if e["type"] == "confirmation_closed"]
    await c.send("confirmation_response", id=ask["id"], approved=False)
    await c.wait("confirmation_closed")
    assert connect.core.db.all("SELECT * FROM notes")


def test_approved_program_is_remembered_until_it_changes(tmp_path):
    db, exe = DB(":memory:"), tmp_path / "game.exe"
    exe.write_bytes(b"1")
    assert not apps.trusted(db, str(exe))
    apps.trust(db, str(exe))
    assert apps.trusted(db, str(exe).upper()) is False or apps.trusted(db, str(exe))
    assert apps.trusted(db, str(exe))
    exe.write_bytes(b"changed")
    assert not apps.trusted(db, str(exe))


async def test_stop_while_speaking_means_be_quiet(make, mock):
    connect = await make()
    mock.audio_seconds = 3
    c = await connect()
    c.auto_playback = False
    await c.send("text", text="احكيلي حاجة")
    await c.wait("state", state="speaking")
    n = len(c.events)
    await c.send("text", text="وقف")
    await c.wait("state", state="idle", since=n)
    assert not [e for e in c.events[n:] if e["type"] == "tool_call"]


async def test_daily_limit_says_when_and_how(make, mock):
    mock.stt_limited = True
    c = await (await make())()
    await c.send("activate")
    await c.wait("state", state="listening")
    await c.say()
    m = (await c.wait("error"))["message"]
    assert "10 دقيقة" in m and "Gemini" in m


async def test_no_guessing_when_hearing_is_nearly_used_up(make, mock):
    mock.hearing_left = 12
    mock.default_transcript = "كم الساعة"
    connect = await make()
    c = await connect()
    for expected in (1, 2):
        n = len(c.events)
        await c.send("activate")
        await c.wait("state", state="listening", since=n)
        await c.say()
        await c.wait("audio_end", since=n)
        await c.wait("state", state="idle", since=n)
        assert mock.stt_calls == expected
    assert not connect.core.groq.spare_hearing
