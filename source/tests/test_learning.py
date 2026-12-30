"""التعلم: التصحيح، والمهارات، والخبرة. وأهم ما فيه ألا يتعلم خطأً."""
import json

import pytest

from backend.db import DB
from backend.learning import Learning
from backend.text import normalize

APPS = {"steam", "ستيم", "notepad", "نوت باد", "النوت باد", "spotify", "سبوتيفاي", "discord", "ديسكورد"}


@pytest.fixture
def mind():
    knows = lambda n: normalize(n) in {normalize(a) for a in APPS}
    from backend import web
    return Learning(DB(":memory:"), knows, lambda n: knows(n) or normalize(n) in web.SITE_NAMES or normalize(n) in web.BROWSER_NAMES)


def plan(steps):
    return [(q.tool, q.args.get("name") or q.args.get("action")) for q in steps or []]


@pytest.mark.parametrize("text,name,steps", [
    ("لما أقول وضع اللعب، اقفل بريف ووطي الصوت وافتح ستيم", "وضع اللعب", [("close_app", "بريف"), ("media_control", "volume_down"), ("open_item", "ستيم")]),
    ("لما أقولك وضع اللعب تقفل بريف وتوطي الصوت وتفتح ستيم", "وضع اللعب", [("close_app", "بريف"), ("media_control", "volume_down"), ("open_item", "ستيم")]),
    ("من النهاردة لما أقول شغل المذاكرة افتح يوتيوب وبعدين اقفل ديسكورد", "شغل المذاكره", [("open_item", "يوتيوب"), ("close_app", "ديسكورد")]),
    ("كل ما أقول تصبح على خير اكتم الصوت", "تصبح علي خير", [("media_control", "mute")]),
    ("when I say game mode close brave and open steam", "game mode", [("close_app", "brave"), ("open_item", "steam")]),
    ("لما أقول هدوء خلي الصوت على 20", "هدوء", [("media_control", "set_volume")])])
def test_teaching_in_one_sentence(mind, text, name, steps):
    p = mind.understand(text)
    assert p and p.kind == "teach" and p.name == name and plan(p.steps) == steps


@pytest.mark.parametrize("text", ["لما أقول وضع اللعب احذف الملاحظات", "لما أقول نام اقفل الجهاز وامسح الملفات", "لما الجو يبقى حلو افتح ستيم", "لما أقول لأحمد افتكرني", "إيه رأيك في ستيم"])
def test_unclear_or_unsafe_lessons_are_left_to_the_model(mind, text):
    assert mind.understand(text) is None


def test_skill_runs_by_name_even_if_slightly_misheard(mind):
    p = mind.understand("لما أقول وضع اللعب افتح ستيم واقفل بريف")
    assert mind.add_skill(p.name, p.steps) is None
    for said in ("وضع اللعب", "شغل وضع اللعب", "وضع اللعبة", "وضع اللعب."):
        assert plan(mind.understand(said).steps) == [("open_item", "ستيم"), ("close_app", "بريف")]
    for other in ("وضع", "اقفل وضع اللعب", "إيه وضع اللعب ده", "افتح ستيم"):
        assert mind.understand(other) is None
    assert mind.add_skill("افتح يوتيوب", p.steps) and mind.add_skill("ستيم", p.steps)      # لا يحل محل أمر معروف


def test_correction_is_applied_and_remembered(mind):
    mind.note("افتح not bad", [])
    p = mind.understand("لأ، قصدي نوت باد")
    assert p.kind == "fix" and plan(p.steps) == [("open_item", "نوت باد")] and p.learned == ("not bad", "نوت باد")
    mind.add_alias(*p.learned)
    assert plan(mind.understand("افتح not bad").steps) == [("open_item", "نوت باد")]
    assert plan(mind.understand("اقفل not bad").steps) == [("close_app", "نوت باد")]
    assert mind.understand("this is not bad at all") is None      # خارج الأوامر لا يغير شيئًا
    assert "نوت باد" in mind.words() and "not bad = نوت باد" in mind.context()


@pytest.mark.parametrize("before,said", [("افتح يوتيوب", "لا قصدي ستيم"), ("افتح ستيم", "لا مش ده قصدي سبوتيفاي"), ("افتحه", "قصدي ستيم"), ("الجو عامل ايه", "لا قصدي ستيم")])
def test_change_of_mind_teaches_nothing(mind, before, said):
    mind.note(before, [])
    p = mind.understand(said)
    assert plan(p.steps)[0][0] == "open_item" and p.learned is None


def test_correction_needs_a_recent_command(mind):
    assert mind.understand("قصدي ستيم") is None
    mind.note("افتح ستريم", [])
    mind.last.at -= 200
    assert mind.understand("قصدي ستيم") is None


def test_direct_meaning(mind):
    p = mind.understand("لما أقول ستريم قصدي ستيم")
    assert p.kind == "teach_alias" and p.learned == ("ستريم", "ستيم")


def test_experience_needs_two_times_and_a_refusal_erases_it(mind):
    text, calls = "عايز ألعب اللعبة بتاعتي", [("open_item", {"name": "Steam"})]
    mind.note(text, calls, by_model=True)
    assert mind.understand(text) is None
    mind.note(text, calls, by_model=True)
    p = mind.understand(text)
    assert p.kind == "habit" and p.steps[0].args == {"name": "Steam"}
    mind.note(text, calls)
    assert mind.understand("لا مش ده") is None and mind.understand(text) is None
    for vague in ("افتحه تاني لو سمحت", "شغل اللي فات ده"):
        mind.note(vague, calls, by_model=True), mind.note(vague, calls, by_model=True)
        assert mind.understand(vague) is None
    for _ in range(2):
        mind.note("اقفل الجهاز خالص", [("power", {"action": "shutdown"})], by_model=True)
    assert mind.understand("اقفل الجهاز خالص") is None


async def test_teach_then_run_by_voice_without_the_model(make, mock, monkeypatch):
    connect = await make()
    ran = []

    async def execute(name, raw, ctx):
        ran.append((name, json.loads(raw)))
        return {"ok": name != "close_app", "error": "لا أرى نافذة", "result": {"opened": "Steam", "volume_pct": 20}}
    monkeypatch.setattr(connect.core.registry, "execute", execute)
    monkeypatch.setattr(connect.core.mind, "knows_app", lambda n: normalize(n) in ("ستيم", "steam"))
    c = await connect()
    await c.send("text", text="لما أقول وضع اللعب، اقفل بريف وخلي الصوت 20 وافتح ستيم")
    await c.wait("state", state="idle", since=3)
    assert "اتعلمتها" in c.text() and not ran
    n = len(c.events)
    await c.send("text", text="وضع اللعب")
    await c.wait("response_end", since=n)
    assert [x[0] for x in ran] == ["close_app", "media_control", "open_item"] and "وضع اللعب جاهز" in c.text() and not mock.chats


async def test_model_can_teach_and_facts_are_listed_and_removed(make, mock):
    mock.replies.append(("tool", "skills", {"action": "teach", "name": "وقت الشغل", "steps": "اكتم الصوت\nافتح يوتيوب"}))
    connect = await make()
    c = await connect()
    await c.send("text", text="عايزك تتعلم وضع جديد اسمه وقت الشغل يكتم الصوت ويفتح يوتيوب")
    await c.wait("state", state="idle", since=3)
    mind = connect.core.mind
    assert plan(mind.understand("وقت الشغل").steps) == [("media_control", "mute"), ("open_item", "يوتيوب")]
    row = mind.listing()[0]
    assert row["detail"] == "أكتم الصوت، أفتح يوتيوب" and mind.remove("skill", row["id"]) and not mind.listing()
