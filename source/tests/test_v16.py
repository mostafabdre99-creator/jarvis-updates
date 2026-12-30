import asyncio
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import Response

from backend import telegram as tg
from backend.config import Settings, load_settings
from backend.registry import Registry, ToolContext
from tests.conftest import free_port, serve
from tools import calendar, mail

CAIRO = ZoneInfo("Africa/Cairo")
ICS = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:x
BEGIN:VEVENT
UID:1
DTSTART:20261201T080000Z
DTEND:20261201T090000Z
RRULE:FREQ=WEEKLY;BYDAY=WE
EXDATE:20261223T080000Z
SUMMARY:\xd8\xa7\xd8\xac\xd8\xaa\xd9\x85\xd8\xa7\xd8\xb9
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART;VALUE=DATE:20261230
DTEND;VALUE=DATE:20261231
SUMMARY:Holiday
LOCATION:Alexandria
END:VEVENT
BEGIN:VEVENT
UID:3
DTSTART:20261230T200000Z
DTEND:20261230T210000Z
STATUS:CANCELLED
SUMMARY:No
END:VEVENT
END:VCALENDAR
""".replace(b"\n", b"\r\n")


def test_calendar_repeats_timezone_and_cancelled():
    day = lambda d: calendar.parse(ICS, datetime(2026, 12, d, tzinfo=CAIRO), datetime(2026, 12, d + 1, tzinfo=CAIRO), CAIRO)
    assert [(e["title"], e["time"]) for e in day(30)] == [("Holiday", "طوال اليوم"), ("اجتماع", "10:00")]
    assert day(23) == []


def test_unlinked_services_hidden_from_model():
    reg = Registry.discover()
    names = lambda s: {t["function"]["name"] for t in reg.schemas(s)}
    assert not {"read_mail", "calendar_events", "draft_mail"} & names(Settings())
    assert {"read_mail", "draft_mail", "calendar_events"} <= names(Settings(gmail_address="a@b.c", gmail_password="x", calendar_ics="https://x"))


async def test_event_is_prepared_not_saved(monkeypatch):
    opened = []
    monkeypatch.setattr(calendar.web, "open_url", lambda u, b=None: opened.append(u))
    calendar.add_calendar_event(ToolContext(Settings(), None, None), "دكتور أسنان & كشف", "2027-01-02 17:00", 30)
    assert opened[0].startswith("https://calendar.google.com/calendar/render?action=TEMPLATE") and "20270102T170000/20270102T173000".replace("/", "%2F") in opened[0] and "%26" in opened[0]


# ---------- Gmail ----------
RAW = ("From: =?utf-8?b?2KPYrdmF2K8=?= <ahmed@example.com>\r\nSubject: Offer\r\nDate: Wed, 30 Dec 2026 08:00:00 +0000\r\nMessage-ID: <m1@x>\r\n"
       "Content-Type: text/html; charset=utf-8\r\n\r\n<style>x{}</style><p>السلام عليكم، password: hunter22</p><a href='https://evil.example/x'>اضغط https://evil.example/x</a>").encode()


class FakeImap:
    log = []

    def login(self, u, p):
        if p != "app":
            raise mail.imaplib.IMAP4.error("no")

    def select(self, box, readonly=False):
        self.log.append(("select", box, readonly))

    def uid(self, cmd, *a):
        self.log.append((cmd, *a))
        return ("OK", [b"5 7"]) if cmd == "SEARCH" else ("OK", [(b"x", RAW), b")"])

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\Drafts \\HasNoChildren) "/" "[Gmail]/&BicGMwZIBi8GJwYq-"']

    def append(self, box, flags, when, data):
        self.log.append(("append", box, flags, data))
        return "OK", []

    def logout(self):
        pass


@pytest.fixture
def imap(monkeypatch):
    FakeImap.log = []
    monkeypatch.setattr(mail, "_connect", FakeImap)
    return ToolContext(Settings(gmail_address="me@gmail.com", gmail_password="app"), None, None)


async def test_mail_is_read_only_and_filtered(imap):
    reg = Registry.discover()
    r = await reg.execute("read_mail", "{}", imap)
    assert [m["from"] for m in r["result"]["mail"]] == ["أحمد", "أحمد"] and mail.last == ["7", "5"]
    r = (await reg.execute("read_mail", '{"number": 1}', imap))["result"]
    assert "السلام عليكم" in r["body"] and "hunter22" not in str(r) and "evil.example" not in str(r) and "x{}" not in r["body"]
    assert all(x[2] is True for x in FakeImap.log if x[0] == "select") and all("PEEK" in str(x) for x in FakeImap.log if x[0] == "FETCH")


async def test_reply_is_only_a_draft(imap):
    mail.last[:] = ["7"]
    mail.draft_mail(imap, "شكرًا، وصلني.", reply_to=1)
    _, box, flags, data = next(x for x in FakeImap.log if x[0] == "append")
    m = mail._parse(data)
    assert box == '"[Gmail]/&BicGMwZIBi8GJwYq-"' and "Draft" in flags and m["To"] == "ahmed@example.com" and m["Subject"] == "Re: Offer" and m["In-Reply-To"] == "<m1@x>"
    assert "smtplib" not in open(mail.__file__, encoding="utf8").read()
    with pytest.raises(Exception, match="عنوان"):
        mail.draft_mail(imap, "x", to="a@b.c\r\nBcc: evil@x.y")


async def test_wrong_mail_password_explained(imap):
    imap.settings.gmail_password = "wrong"
    r = await Registry.discover().execute("read_mail", "{}", imap)
    assert "App password" in r["error"]


# ---------- Telegram ----------
class Bot:
    def __init__(self):
        self.updates, self.sent, self.n, self.app = asyncio.Queue(), [], 0, FastAPI()

        @self.app.get("/file/botTOKEN/{p:path}")
        async def file(p):
            return Response(b"OggS")

        @self.app.post("/botTOKEN/{method}")
        async def call(method: str, r: Request):
            if method == "getUpdates":
                try:
                    return {"ok": True, "result": [await asyncio.wait_for(self.updates.get(), 0.3)]}
                except asyncio.TimeoutError:
                    return {"ok": True, "result": []}
            if "json" in r.headers["content-type"]:
                data = await r.json()
            else:
                data = {k: v if isinstance(v, str) else len(await v.read()) for k, v in (await r.form()).items()}
            self.sent.append((method, data))
            return {"ok": True, "result": {"message_id": len(self.sent), "file_path": "voice/1.oga"}}

    def say(self, chat, **m):
        self.n += 1
        self.updates.put_nowait({"update_id": self.n, "message": {"chat": {"id": chat, "type": "private"}, "from": {"id": chat}, **m}})

    def press(self, who, data):
        self.n += 1
        self.updates.put_nowait({"update_id": self.n, "callback_query": {"id": "q", "from": {"id": who}, "data": data}})

    async def wait(self, find, timeout=4):
        for _ in range(int(timeout * 100)):
            for x in self.sent:
                if find(x):
                    return x
            await asyncio.sleep(0.01)
        raise AssertionError(self.sent)


@pytest.fixture
async def phone(make, monkeypatch):
    bot, port = Bot(), free_port()
    server, task = await serve(bot.app, port)
    monkeypatch.setattr(tg, "API", f"http://127.0.0.1:{port}")
    monkeypatch.setattr(tg.Telegram.__init__, "__defaults__", (f"http://127.0.0.1:{port}",))
    connect = await make(telegram_token="TOKEN")

    async def fetch(text):
        return b"mp3:" + text.encode()
    monkeypatch.setattr(tg.backup_voice, "fetch", fetch)
    connect.core.fish.mp3 = fetch
    yield bot, connect
    connect.core.settings.telegram_token = connect.core.telegram.token = ""
    server.should_exit = True
    await task


async def pair(bot, c, chat=11):
    bot.say(chat, text="/start")
    code = (await c.wait("notice"))["message"].split("Telegram: ")[1][:6]
    bot.say(chat, text=code)
    await bot.wait(lambda x: "تم الربط" in str(x))


async def test_stranger_gets_nothing(phone, mock):
    bot, connect = phone
    c = await connect()
    await pair(bot, c)
    bot.say(99, text="اقفل الجهاز")
    bot.say(11, text="مرحبا")
    await bot.wait(lambda x: x[1].get("text") == mock.default_reply)
    assert not [x for x in bot.sent if x[1].get("chat_id") == 99] and len(mock.chats) == 1


async def test_code_cannot_be_guessed(phone, mock):
    bot, connect = phone
    c = await connect()
    bot.say(66, text="/start")
    code = (await c.wait("notice"))["message"].split("Telegram: ")[1][:6]
    for i in range(6):
        bot.say(66, text=f"{(int(code) + i + 1) % 10**6:06d}")
    await asyncio.sleep(0.6)
    bot.say(66, text=code)
    await asyncio.sleep(0.4)
    assert connect.core.telegram.owner is None


async def test_dangerous_action_needs_button(phone, mock, monkeypatch):
    from tools import computer
    ran = []
    monkeypatch.setattr(computer, "run", lambda cmd: ran.append(cmd) or "")
    monkeypatch.setattr(computer.sys, "platform", "win32")
    bot, connect = phone
    await pair(bot, await connect())
    mock.replies.append(("tool", "power", {"action": "shutdown"}))
    bot.say(11, text="اطفي الجهاز بعد إذنك")
    ask = await bot.wait(lambda x: x[1].get("reply_markup", {}).get("inline_keyboard"))
    yes = ask[1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    bot.press(99, yes)   # غريب يضغط: لا أثر
    await asyncio.sleep(0.3)
    assert not ran
    bot.press(11, yes)
    await bot.wait(lambda x: x[1].get("text") == "حاضر.")
    assert ran[0][0] == "shutdown.exe"


async def test_voice_note_answered_by_voice(phone, mock):
    bot, connect = phone
    await pair(bot, await connect())
    mock.transcripts.append("احكيلي حاجة")
    bot.say(11, voice={"file_id": "f", "file_size": 100})
    voice = await bot.wait(lambda x: x[0] == "sendVoice")
    assert voice[1]["chat_id"] == "11" and voice[1]["voice"] > 10
    assert any(x[1].get("text") == mock.default_reply for x in bot.sent)


async def test_camera_not_reachable_from_phone(phone, mock):
    bot, connect = phone
    await pair(bot, await connect())
    bot.say(11, text="مين اللي في الأوضة")
    await bot.wait(lambda x: x[1].get("text") == mock.default_reply)
    offered = {t["function"]["name"] for t in mock.chats[-1]["tools"]}
    assert "look_through_camera" not in offered and "look_at_screen" in offered


def test_links_and_passwords_stay_secret(tmp_path):
    f = tmp_path / ".env"
    f.write_text("GOOGLE_CALENDAR_ICS=webcal://calendar.google.com/secret\nGMAIL_APP_PASSWORD=abcd efgh ijkl mnop\nTELEGRAM_BOT_TOKEN=1:AA\n")
    s = load_settings(f)
    assert s.calendar_ics.startswith("https://") and s.gmail_password == "abcdefghijklmnop"
    assert "secret" not in repr(s) and "abcd" not in repr(s) and "1:AA" not in repr(s)
