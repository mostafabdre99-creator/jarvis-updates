"""صيغ الكلام اليومي: المعروف يُنفذ فورًا دون نموذج، وما عداه لا يُفهم أمرًا بالخطأ."""
import pytest

from backend import quick
from backend.db import DB
from backend.learning import Learning
from backend.names import rank

APPS = ["Steam", "Notepad", "Discord", "Brave", "Spotify", "Planet Zoo 2", "Grand Theft Auto V", "Calculator", "Google Chrome", "Settings", "Task Manager", "File Explorer", "Paint"]


def known(name):
    found = rank(name, APPS)
    return bool(found) and found[0][0] >= 0.85


def run(text):
    return quick.match_all(text, known, is_open=known) or Learning(DB(":memory:"), known).compile(text, strict=True)


@pytest.mark.parametrize("text", ["افتح ستيم",
    "افتحلي ستيم",
    "ممكن تفتح ستيم",
    "افتح لي برنامج ستيم لو سمحت",
    "عايزك تفتحلي النوت باد",
    "افتح النوتباد",
    "افتح المفكرة",
    "شغللي لعبة بلانت زو",
    "شغل جاتا",
    "هات يوتيوب",
    "وريني يوتيوب",
    "ادخل على يوتيوب",
    "روح على يوتيوب",
    "افتح يوتيوب على بريف",
    "افتح موقع فيسبوك",
    "اقفل ستيم",
    "اقفللي ستيم",
    "اقفل الصفحة دي",
    "اقفل يوتيوب خالص",
    "سكر ديسكورد",
    "طلعني من ستيم",
    "اخرج من ستيم",
    "وطي الصوت شوية",
    "وطّي الصوت حبة",
    "علي الصوت شوية",
    "عليلي الصوت",
    "وطيلي الصوت",
    "الصوت عالي",
    "خلي الصوت خمسين",
    "خلي الصوت 50",
    "خلي الصوت على النص",
    "علي الصوت على الآخر",
    "اكتم الصوت",
    "اسكت الصوت",
    "شغل الصوت",
    "رجع الصوت",
    "وقف الأغنية",
    "كمل الأغنية",
    "هات الأغنية اللي بعدها",
    "هات اللي قبلها",
    "دور على عمرو دياب في يوتيوب",
    "شغل عمرو دياب على يوتيوب",
    "شغل أغنية تملي معاك على يوتيوب",
    "ابحثلي عن سعر الدولار في جوجل",
    "سيرش على ماين كرافت في يوتيوب",
    "افتح يوتيوب ودور على ماين كرافت",
    "افتح ستيم واقفل ديسكورد",
    "اقفل ستيم وافتح ديسكورد",
    "الساعة كام دلوقتي",
    "الساعه كام",
    "النهارده ايه",
    "زود الإضاءة",
    "وطي الإضاءة شوية",
    "افتح الإعدادات",
    "افتح مدير المهام",
    "يا جارفيس افتح ستيم",
    "طب افتح ستيم كده",
    "يلا افتح ستيم بقى",
    "افتح ستيم بسرعة",
    "ممكن لو سمحت تفتحلي ستيم",
    "بقولك ايه افتح ستيم",
    "open steam for me",
    "could you please open discord",
    "close steam please",
    "set the volume to 30",
    "play next song"])
def test_instant(text):
    assert run(text)


@pytest.mark.parametrize("text,tool,args", [
    ("خلي الصوت على النص", "media_control", {"action": "set_volume", "value": 50}), ("شغل الصوت", "media_control", {"action": "unmute"}), ("اسكت الصوت", "media_control", {"action": "mute"}),
    ("وريني يوتيوب", "open_item", {"name": "يوتيوب", "site": True}), ("طلعني من ستيم", "close_app", {"name": "ستيم"}), ("اقفل الصفحة دي", "close_app", {"name": "tab"}),
    ("شغل عمرو دياب على يوتيوب", "open_item", {"name": "يوتيوب", "search": "عمرو دياب"}), ("يلا افتح ستيم بقى", "open_item", {"name": "ستيم"})])
def test_meaning(text, tool, args):
    (q,) = run(text)
    assert q.tool == tool and q.args.items() >= args.items()


@pytest.mark.parametrize("text", ["ايه رأيك في ستيم","هات لي معلومات عن مصر","روح نام","وريني الجو","اطلع من دماغي","شغل دماغك","افتح لي قلبك","اقفل بقك","علي صاحبي جاي","اقفل","افتح","خلي بالك","خلي الجهاز ينام","احذف ستيم","ستيم بطيء ليه","دور على شغل","هات","هاتلي اخر الاخبار","افتح ملف الميزانية","اقفل الجهاز","اقفل النور","رجع الملف","قلل الكلام","اخرج من الموضوع","شغل اخر فيديو نزله ميسي","ادخل على حسابي","go to sleep","show me the weather","ستيم اقفل ولا افتح"])
def test_not_a_command(text):
    assert not run(text)
