import json
import logging

from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
import pytest

from backend import apps, quick, web
from backend.config import RedactingFormatter, Settings, static_issues
from backend.conversation import Conversation
from backend.db import DB
from backend.errors import ServiceError, with_retry
from backend.groq_client import clean_transcript
from backend.fileindex import FileIndex
from backend.names import rank
from backend.registry import Registry, ToolContext
from backend.text import SentenceSplitter, WakeWord, is_echo, parse_yes_no
from backend.voiceprint import Voiceprint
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
                              "system_status", "media_control", "memory",
                              "web_search", "daily_brief", "pilot", "calendar_events", "add_calendar_event", "read_mail", "draft_mail", "move_file", "set_brightness", "clean_temp_files", "startup_apps", "set_startup_app",
                              "app_usage", "look_at_screen", "look_through_camera", "camera", "find_files", "open_number", "close_app", "power", "read_clipboard"}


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
    assert "اسم المستخدم أحمد" in convo.context()
    assert "{ASSISTANT_NAME}" not in convo.system_prompt()


async def test_bad_arguments(reg, ctx):
    assert not (await reg.execute("nope", "{}", ctx))["ok"]
    assert not (await reg.execute("notes", "{bad", ctx))["ok"]
    assert not (await call(reg, ctx, "notes", action="drop"))["ok"]
    assert not (await call(reg, ctx, "open_item", name="C:/evil.exe"))["ok"]
    assert not (await call(reg, ctx, "reminders", action="add", text="x", at="2020-01-01T10:00"))["ok"]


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


# ---------- 1.3 ----------
INSTALLED = {"ماين كرافت", "discord"}.__contains__


@pytest.mark.parametrize("text,tool,args", [
    ("كم الساعة؟", "get_time", {}), ("الساعة كام دلوقتي", "get_time", {}), ("What time is it?", "get_time", {}),
    ("النهارده إيه؟", "get_time", {}), ("البطارية كام؟", "system_status", {}),
    ("علّي الصوت شوية", "media_control", {"action": "volume_up"}), ("اخفض الصوت من فضلك", "media_control", {"action": "volume_down"}),
    ("خلي الصوت ٥٠", "media_control", {"action": "set_volume", "value": 50}), ("set volume to 30 percent", "media_control", {"action": "set_volume", "value": 30}),
    ("اكتم الصوت", "media_control", {"action": "mute"}), ("الأغنية اللي بعدها", "media_control", {"action": "next"}),
    ("افتح يوتيوب", "open_item", {"name": "يوتيوب", "site": True}), ("open Chrome please", "open_item", {"name": "chrome"}),
    ("افتح ماين كرافت", "open_item", {"name": "ماين كرافت"}), ("دور على سماعات في بريف", "open_item", {"name": "google", "search": "سماعات", "browser": "brave"}),
    ("افتح التاني", "open_number", {"number": 2}),
    ("مؤقت 5 دقائق", "reminders", {"action": "add", "text": "انتهى مؤقت 5 دقائق", "in_seconds": 300}),
])
def test_quick_commands(text, tool, args):
    q = quick.match(text, INSTALLED)
    assert q and (q.tool, q.args) == (tool, args)


@pytest.mark.parametrize("text", [
    "افتح يوتيوب وشغل أغنية", "كم الساعة في لندن؟", "لا تفتح يوتيوب", "افتح سبوتيفاي", "خلي الصوت 500",
    "ما رأيك في الصوت", "افتح الباب", "احذف كل الملاحظات", "why is the volume up", "فكرني الساعة خمسة",
])
def test_quick_leaves_the_rest_to_the_model(text):
    assert quick.match(text, INSTALLED) is None


def test_spoken_time():
    at = lambda h, m: quick.spoken_time(datetime(2026, 1, 1, h, m))
    assert at(19, 5) == "الساعة السابعة و5 دقائق مساءً"
    assert at(11, 45) == "الساعة الثانية عشرة إلا ربعًا صباحًا"
    assert at(0, 0) == "الساعة الثانية عشرة تمامًا صباحًا" and at(13, 30) == "الساعة الواحدة والنصف مساءً"


def test_several_quick_commands_in_one_sentence():
    q = quick.match_all("افتح بريف ودوّر على سعر الدولار ووطّي الصوت", INSTALLED)
    assert [(x.tool, x.args) for x in q] == [("open_item", {"name": "google", "search": "سعر الدولار", "browser": "brave"}),
                                             ("media_control", {"action": "volume_down"})]
    assert quick.match_all("افتح يوتيوب واحذف الملاحظات", INSTALLED) is None


@pytest.mark.parametrize("said,name", [("ماين كرافت", "Minecraft Launcher"), ("جي تي اي", "Grand Theft Auto V"), ("كاونتر سترايك", "Counter-Strike 2"),
                                       ("زومبويد", "Project Zomboid"), ("سايبر بانك", "Cyberpunk 2077"), ("روكيت ليج", "Rocket League"), ("minecraft", "Minecraft Launcher")])
def test_arabic_names_match_english(said, name):
    games = ["Minecraft Launcher", "Grand Theft Auto V", "Counter-Strike 2", "Project Zomboid", "Cyberpunk 2077", "Rocket League", "Fortnite", "VALORANT", "Discord"]
    score, i = rank(said, games)[0]
    assert games[i] == name and score >= 0.85


def test_unrelated_words_match_nothing():
    for w in ("الباب", "الموضوع", "الدرج", "يوتيوب"):
        assert not [s for s, _ in rank(w, ["Minecraft Launcher", "Fortnite", "Discord", "Steam"]) if s >= 0.85]


def test_steam_epic_and_loose_games(tmp_path):
    steam, lib = tmp_path / "Steam", tmp_path / "D"
    (steam / "steamapps").mkdir(parents=True)
    (lib / "steamapps").mkdir(parents=True)
    (steam / "steamapps/libraryfolders.vdf").write_text(f'"0" {{ "path" "{lib}" }}')
    (lib / "steamapps/appmanifest_108600.acf").write_text('"appid" "108600"\n"name" "Project Zomboid"')
    (lib / "steamapps/appmanifest_228980.acf").write_text('"appid" "228980"\n"name" "Steamworks Common Redistributables"')
    assert [(a.name, a.target) for a in apps.parse_steam(steam)] == [("Project Zomboid", "steam://rungameid/108600")]
    epic = tmp_path / "epic"
    epic.mkdir()
    (epic / "a.item").write_text(json.dumps({"DisplayName": "Fortnite", "CatalogNamespace": "fn", "CatalogItemId": "4fe", "AppName": "Fortnite"}))
    (epic / "b.item").write_text(json.dumps({"DisplayName": "Bad", "CatalogNamespace": "x&y", "CatalogItemId": "1", "AppName": "z"}))
    assert [a.target for a in apps.parse_epic(epic)] == ["com.epicgames.launcher://apps/fn%3A4fe%3AFortnite?action=launch&silent=true"]
    game = tmp_path / "F/Games/Hollow Knight"
    game.mkdir(parents=True)
    (game / "hollow_knight.exe").write_bytes(b"x" * 500)
    (game / "UnityCrashHandler64.exe").write_bytes(b"x" * 900)
    (game / "unins000.exe").write_bytes(b"x" * 900)
    assert [(a.name, Path(a.target).name, a.loose) for a in apps.loose_games(tmp_path / "F", 1e18)] == [("Hollow Knight", "hollow_knight.exe", True)]


class FakeApps:
    def __init__(self, *found):
        self.found = [apps.App(*f) for f in found]

    def find(self, q):
        return [(s, self.found[i]) for s, i in rank(q, [a.name for a in self.found])]


async def test_open_apps_sites_and_ambiguity(reg, ctx, monkeypatch):
    ran, urls = [], []
    monkeypatch.setattr(apps, "launch", ran.append)
    monkeypatch.setattr(web, "open_url", lambda u, b=None: urls.append((u, b)) or "brave")
    ctx.apps = FakeApps(("Minecraft Launcher", "mc", "start"), ("Need for Speed Heat", "h", "steam"), ("Need for Speed Unbound", "u", "steam"), ("Old Game", "D:/g/old.exe", "loose"))
    assert (await call(reg, ctx, "open_item", name="ماين كرافت"))["ok"] and ran == ["mc"]
    r = (await call(reg, ctx, "open_item", name="Need for Speed"))["result"]
    assert len(r["choices"]) == 2 and ran == ["mc"]
    assert (await call(reg, ctx, "open_number", number=2))["ok"] and ran[-1] in ("h", "u")
    assert (await call(reg, ctx, "open_item", name="Old Game"))["status"] == "not_approved" and len(ran) == 2
    await call(reg, ctx, "open_item", name="يوتيوب", site=True, browser="brave")
    await call(reg, ctx, "open_item", name="evil.example/steal?x=1", site=True)
    assert urls[0] == ("https://www.youtube.com", "brave") and urls[1][0].startswith("https://www.google.com/search?q=evil.example%2F")
    assert not (await call(reg, ctx, "open_item", name="لعبة غير موجودة إطلاقا"))["ok"]


async def test_file_index_search_and_open(reg, ctx, tmp_path, monkeypatch):
    import tools.files as f
    root = tmp_path / "drive"
    (root / "شغل/node_modules").mkdir(parents=True)
    for n in ("شغل/تقرير الميزانية 2026.pdf", "ميزانية البيت.xlsx", "budget_final.docx", "setup.exe", "شغل/node_modules/ميزانية.js", "script.bat"):
        (root / n).write_text("x")
    idx = ctx.files = FileIndex(tmp_path / "home")
    monkeypatch.setattr(idx, "refresh_recent", lambda: None)
    idx.build([root])
    opened = []
    monkeypatch.setattr(f, "open_path", lambda p: opened.append(p.name))
    monkeypatch.setattr(apps, "launch", lambda t: opened.append(Path(t).name))
    r = (await call(reg, ctx, "find_files", query="الميزانيه"))["result"]["list"]
    assert {x["name"] for x in r} == {"تقرير الميزانية 2026.pdf", "ميزانية البيت.xlsx"}
    assert (await call(reg, ctx, "find_files", query="بادجت", kind="document"))["result"]["list"][0]["name"] == "budget_final.docx"
    assert (await call(reg, ctx, "find_files", query="budget", open=True))["result"] == {"opened": "budget_final.docx"}
    await call(reg, ctx, "find_files", query="setup", open=True)
    assert opened == ["budget_final.docx"] and (await call(reg, ctx, "open_number", number=1))["status"] == "not_approved"
    await call(reg, ctx, "find_files", query="script")
    assert not (await call(reg, ctx, "open_number", number=1))["ok"] and not (await call(reg, ctx, "open_number", number=9))["ok"]
    assert opened == ["budget_final.docx"]


async def test_power_needs_approval(reg, ctx, monkeypatch):
    import tools.computer as c
    ran = []
    monkeypatch.setattr(c, "run", lambda cmd: ran.append(cmd) or "")
    for action in ("shutdown", "restart", "sleep"):
        assert (await call(reg, ctx, "power", action=action))["status"] == "not_approved"
    assert not ran
    assert (await call(reg, ctx, "power", action="lock"))["ok"] and len(ran) == 1


async def test_web_search_and_brief(reg, ctx):
    seen = []

    def handler(req):
        host = req.url.host
        if host == "api.groq.com":
            seen.append(json.loads(req.content))
            return httpx.Response(200, json={"choices": [{"message": {"content": "فاز الأهلي【2†L6-L10】، حسب موقع كذا."}}]})
        if "bbci" in host:
            return httpx.Response(200, content="<rss><channel><title>x</title><item><title>خبر أول</title></item><item><title>خبر ثان</title></item></channel></rss>".encode())
        return httpx.Response(500)
    ctx.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    r = await call(reg, ctx, "web_search", query="من فاز؟")
    assert r["result"]["answer"] == "فاز الأهلي، حسب موقع كذا." and seen[0]["tools"] == [{"type": "browser_search"}]
    await call(reg, ctx, "todos", action="add", text="راجع العقد")
    b = (await call(reg, ctx, "daily_brief"))["result"]     # الطقس متعطل، والباقي يصل
    assert b["open_todos"] == ["راجع العقد"] and b["headlines"]["titles"] == ["خبر أول", "خبر ثان"] and "لا تستجيب" in b["weather"]


def test_voiceprint_saved_and_deleted(tmp_path):
    v = Voiceprint(tmp_path)
    rng = np.random.default_rng(0)
    voice = (np.sin(np.cumsum(np.full(32000, 0.05))) * 6000 + rng.normal(0, 300, 32000)).astype(np.int16).tobytes()
    assert v.score(voice) is None and v.embed(bytes(3200)) is None
    v.save([v.embed(voice)] * 4)
    again = Voiceprint(tmp_path)
    assert again.score(voice) > 0.95
    again.delete()
    assert Voiceprint(tmp_path).profile is None
