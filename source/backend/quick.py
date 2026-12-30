"""أوامر فورية تُنفَّذ دون نموذج لغوي: الوقت والصوت والوسائط وفتح البرامج.

القاعدة: الجملة كلها يجب أن تطابق النمط. أي شيء إضافي يذهب إلى النموذج، فلا نفهم نصف الطلب.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from . import web
from .text import language_of, normalize

HOURS = ["الثانية عشرة", "الواحدة", "الثانية", "الثالثة", "الرابعة", "الخامسة", "السادسة", "السابعة", "الثامنة", "التاسعة", "العاشرة", "الحادية عشرة"]
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]

_OPEN = r"(?:افتح|افتحي|افتحلي|افتح لي|شغل|شغلي|شغل لي|open|launch|start)"
_SEARCH = r"(?:دور|دورلي|دور لي|ابحث|ابحثلي|ابحث لي|سيرش|هات|هاتلي|search|look)"
_WEB = {"النت", "الانترنت", "المتصفح", "the web", "the internet"}
_ORDINALS = {"الاول": 1, "الاولي": 1, "اول واحد": 1, "التاني": 2, "الثاني": 2, "التانيه": 2, "الثانيه": 2, "التالت": 3, "الثالث": 3, "الرابع": 4, "الخامس": 5, "السادس": 6, "السابع": 7, "التامن": 8, "الثامن": 8}
_TAIL = r"(?: (?:الان|دلوقتي|حالا|بسرعه|بقي|كده|خالص|حبه|علي طول|for me|من فضلك|لو سمحت|شويه|قليلا|please|now|a bit|a little))*"
_VOL = r"(?:ال)?صوت"


@dataclass
class Quick:
    tool: str
    args: dict
    reply: Callable[[dict], str] | None = None   # None = جملة الأداة نفسها


def spoken_time(now: datetime) -> str:
    h, m = now.hour, now.minute
    if m == 45:
        base, h = "إلا ربعًا", (h + 1) % 24
    else:
        base = {0: "تمامًا", 15: "والربع", 20: "والثلث", 30: "والنصف", 1: "ودقيقة", 2: "ودقيقتان"}.get(
            m, f"و{m} دقائق" if 3 <= m <= 10 else f"و{m} دقيقة")
    return f"الساعة {HOURS[h % 12]} {base} {'صباحًا' if now.hour < 12 else 'مساءً'}"


def _time(ar: bool):
    def reply(r):
        now = datetime.strptime(f"{r['date']} {r['time_24h']}", "%Y-%m-%d %H:%M")
        return spoken_time(now) + "." if ar else f"It's {now.hour % 12 or 12}:{now.minute:02d} {'AM' if now.hour < 12 else 'PM'}."
    return reply


def _date(ar: bool):
    def reply(r):
        d = datetime.strptime(r["date"], "%Y-%m-%d")
        return f"اليوم {r['weekday']}، {d.day} {MONTHS[d.month - 1]} {d.year}." if ar else f"Today is {d:%A, %B} {d.day}, {d.year}."
    return reply


def _battery(ar: bool):
    def reply(r):
        b = r["battery"]
        if isinstance(b, str):
            return "لا توجد بطارية في هذا الجهاز." if ar else "This machine has no battery."
        if ar:
            return f"البطارية {b['pct']} بالمئة{'، وهي تُشحن' if b['charging'] else ''}."
        return f"Battery is at {b['pct']} percent{', charging' if b['charging'] else ''}."
    return reply


def _web_search(query: str, place: str) -> Quick:
    if place in web.SITE_NAMES:
        return Quick("open_item", {"name": place, "search": query})
    browser = web.BROWSER_NAMES.get(place)
    return Quick("open_item", {"name": "google", "search": query, **({"browser": browser} if browser else {})})


_JOIN = re.compile(r"\s*(?:،|,)?\s+(?:ثم|وبعدين|وبعدها|و(?=(?:افتح|شغل|وطي|علي|اخفض|ارفع|زود|اكتم|كتم|دور|ابحث|قفل|خلي|هات|وقف)))\s*")


_LEAD = re.compile(r"^(?:(?:طيب|طب|يلا|بقولك ايه|بقولك|يا جارفيس|جارفيس|اسمع|hey jarvis|jarvis|معلش|من فضلك|لو سمحت|ممكن|تقدر|عايزك|عاوزك|عايز|عاوز|عايزه|انا عايز|انا عايزك|ياريت|can you|could you|please|i want you to)\s+)+")
_VERBS = {"تفتح": "افتح", "تفتحلي": "افتح", "افتحلي": "افتح", "افتحها": None, "تشغل": "شغل", "تشغلي": "شغل", "تشغللي": "شغل", "شغللي": "شغل", "تقفل": "اقفل", "تقفلي": "اقفل", "اقفلي": "اقفل",
          "تدور": "دور", "تدورلي": "دور", "تبحث": "ابحث", "تبحثلي": "ابحث", "توطي": "وطي", "تعلي": "علي", "توقف": "وقف", "تكتم": "اكتم", "تكمل": "كمل"}


_NUMBERS = {"عشره": 10, "عشرين": 20, "تلاتين": 30, "ثلاثين": 30, "اربعين": 40, "خمسين": 50, "النص": 50, "نص": 50, "ستين": 60, "سبعين": 70, "تمانين": 80, "ثمانين": 80, "تسعين": 90, "ميه": 100, "الميه": 100, "الاخر": 100, "اخره": 100}


def canon(plain: str, known: Callable[[str], bool]) -> str:
    """يرد الصيغ الدارجة إلى صيغة واحدة: "وريني يوتيوب" و"خش على يوتيوب" هما "افتح يوتيوب"."""
    t = re.sub(r"(?: (?:يا (?:جارفيس|باشا|معلم|ريس|صاحبي|حبيبي)|jarvis))+$", "", plain)
    t = re.sub(r"^(افتح|شغل|اقفل|قفل|دور|ابحث|هات|وطي|علي|زود) لي ", r"\1 ", t)
    if m := re.match(r"^(?:ادخل|ادخلي|خش|خشلي|روح|روحلي|وديني|اطلع|go|take me) (?:علي|ل|to) (.+)$|^(?:هات|هاتلي|وريني|اعرض|show me) (.+)$", t):
        name = re.sub(rf"{_TAIL}$", "", m[1] or m[2])
        if name in web.SITE_NAMES or known(name):
            return f"افتح {name}"
    t = re.sub(r"^(?:اخرج|اطلع|طلعني|اخرجني|exit from|get out of) (?:من|بره)? ?", "اقفل ", t) if re.match(r"^(?:اخرج|اطلع|طلعني|اخرجني) (?:من|بره) |^(?:exit from|get out of) ", t) else t
    t = re.sub(rf"^(?:اسكت|سكت|طفي|اطفي|اقفل) {_VOL}$", "اكتم الصوت", t)
    t = re.sub(rf"^(?:شغل|افتح) {_VOL}$", "رجع الصوت", t)
    t = re.sub(r"^play (next|previous)", r"\1", t)
    if m := re.match(rf"^(.*(?:{_VOL}|سطوع|اضاءه).*?)(?: علي)? ({'|'.join(_NUMBERS)})(?: (?:في الميه|بالميه))?$", t):
        t = f"{'خلي الصوت' if re.search(_VOL, m[1]) else 'خلي السطوع'} {_NUMBERS[m[2]]}"
    if m := re.match(r"^(?:شغل|play) (?:لي )?(.+) (?:علي|في|on) (يوتيوب|youtube|سبوتيفاي|spotify)$", t):
        t = f"دور علي {m[1]} في {m[2]}"
    return t


def _direct(plain: str) -> str:
    """يحذف كلام المجاملة من أول الأمر، ويرد الفعل إلى صيغة الأمر. إن لم يبق فعل نعرفه أعاد الجملة كما هي."""
    rest = _LEAD.sub("", plain)
    verb, _, tail = rest.partition(" ")
    if verb == "افتحلي" or (rest != plain and _VERBS.get(verb)):
        return f"{_VERBS[verb]} {tail}".strip()
    if rest != plain and re.match(rf"(?:{_OPEN}|{_SEARCH}|اقفل|قفل|اغلق|وطي|علي|اكتم|وقف|خلي|زود|قلل|كمل|رجع|ادخل|خش|روح|وريني|اخرج|اطلع|طلعني|close|mute|turn|set|next|play|pause|show|go)(?= |$)", rest):
        return rest
    return plain


_NEW_TAB = re.compile(r" (?:في|ب|علي|in)? ?(?:a )?(?:(?:صفحه|تبويب|تاب|نافذه) (?:جديده|جديد|تانيه|تاني)|new (?:tab|page))(?= |$)")
_HERE = re.compile(r" (?:هنا|في نفس (?:الصفحه|المكان|التبويب|الموقع)|في (?:الصفحه|الموقع) (?:دي|ده|دا)|here|on this (?:page|site))(?= |$)")


def match_all(text: str, find_app: Callable[[str], bool] = lambda n: False, here: Callable[[], str | None] = lambda: None,
              is_open: Callable[[str], bool] = lambda n: False) -> list[Quick] | None:
    """أمر واحد أو عدة أوامر: "افتح بريف ودور على كذا ووطي الصوت". كلها مفهومة، أو نترك الجملة للنموذج.

    here: الموقع المفتوح أمام المستخدم الآن. "ابحث عن كذا" دون مكان تعني البحث فيه.
    """
    plain = normalize(text)
    if (direct := _direct(plain)) != plain:   # "ممكن تفتحلي يوتيوب" هي "افتح يوتيوب"
        return match_all(direct, find_app, here, is_open)
    if (better := canon(plain, find_app)) != plain:
        return match_all(better, find_app, here, is_open)
    if re.fullmatch(rf"(?:اقفل|قفل|اغلق|سكر|close) (?:(?:ال)?(?:صفحه|تبويب|تاب)|(?:the |this )?(?:tab|page))(?: (?:دي|ده|دا))?{_TAIL}", plain):
        return [Quick("close_app", {"name": "tab"})]
    if _NEW_TAB.search(plain):
        out = match_all(_NEW_TAB.sub("", plain), find_app)
        for q in out or []:
            if q.tool == "open_item":
                q.args["new_tab"] = True
        return out if out and any(q.tool == "open_item" for q in out) else None
    if m := re.fullmatch(rf"{_SEARCH}(?: لي)? (?:علي|عن|for) (.+)", _HERE.sub("", plain)):
        if not match(plain, find_app) and not _JOIN.search(plain) and not re.search(r" (?:ملف|فولدر|مجلد) | (?:الجهاز|جهازي|الكمبيوتر|ملفاتي)$|^(?:ملف|فولدر|مجلد) ", f" {m[1]}"):
            site = here()
            if site and "search" in web.SITES.get(site, {}):
                return [Quick("open_item", {"name": site, "search": m[1]})]
    if one := match(text, find_app):
        return [one]
    if m := re.fullmatch(rf"(?:اقفل|قفل|اقفلي|اقفل لي|اغلق|سكر|close|exit|quit) (?:(?:ال)?(?:برنامج|لعبه|موقع|تطبيق|صفحه) )?(.+?){_TAIL}", plain):
        page = m[1] in ("الصفحه", "التبويب", "التاب", "الصفحه دي", "التاب ده", "tab", "the tab", "this tab", "the page", "this page")
        if page or is_open(m[1]):
            return [Quick("close_app", {"name": "tab" if page else m[1]})]
    parts = [p for p in _JOIN.split(normalize(text)) if p.strip()]
    if not 2 <= len(parts) <= 4:
        return None
    out: list[Quick] = []
    for p in parts:
        q = match(p, find_app)
        if not q and out and out[-1].tool == "open_item" and "search" not in out[-1].args:
            # "افتح يوتيوب ودور على كذا": البحث يكون في ما فُتح للتو
            name = out[-1].args["name"]
            m = re.fullmatch(rf"{_SEARCH} (?:فيه |فيها )?(?:علي|عن|for)?\s*(.+)", p)
            if m and (name in web.SITE_NAMES or name in web.BROWSER_NAMES):
                q = _web_search(m[1], name)
                out.pop()
        if not q:
            return None
        out.append(q)
    return out


def match(text: str, find_app: Callable[[str], bool] = lambda n: False) -> Quick | None:
    ar = language_of(text) == "ar"
    t = normalize(text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")).replace("'", ""))
    say = lambda a, e: (lambda r: a if ar else e)
    full = lambda pattern: re.fullmatch(f"(?:{pattern}){_TAIL}", t)

    if full(r"(?:هي )?(?:الساعه (?:كام|كم)|(?:كم|كام) الساعه|what time is it|whats the time|the time|time)"):
        return Quick("get_time", {}, _time(ar))
    if full(r"(?:ما |ايه |كم )?(?:هو )?(?:التاريخ|تاريخ (?:اليوم|النهارده))(?: كام| ايه)?|النهارده (?:كام|ايه)|whats the date(?: today)?|what day is it|whats todays date"):
        return Quick("get_time", {}, _date(ar))
    if full(r"(?:البطاريه (?:كام|كم)|(?:كم|كام) (?:نسبه )?(?:البطاريه|الشحن)|الشحن كام|(?:whats the )?battery(?: level)?)"):
        return Quick("system_status", {}, _battery(ar))

    if m := re.fullmatch(rf"(?:خلي|خل|اضبط|ظبط|حط|اجعل|ارفع|اخفض|وطي|علي|set)(?: مستوي)? (?:{_VOL}|(?:the )?volume)(?: (?:علي|الي|ل|to|at))? ?(\d{{1,3}})(?: (?:في الميه|بالميه|بالمئه|بالمايه|percent))?{_TAIL}", t):
        level = int(m[1])
        if level <= 100:
            return Quick("media_control", {"action": "set_volume", "value": level}, say(f"الصوت الآن {level} بالمئة.", f"Volume set to {level} percent."))
    light = r"(?:ال)?(?:سطوع|اضاءه|اضائه|نور)(?: (?:ال)?شاشه)?|(?:the )?(?:screen )?brightness"
    if m := re.fullmatch(rf"(?:خلي|خل|اضبط|ظبط|حط|اجعل|ارفع|اخفض|وطي|علي|زود|قلل|set) (?:{light})(?: (?:علي|الي|ل|to|at))? ?(\d{{1,3}})(?: (?:في الميه|بالميه|بالمئه|percent))?{_TAIL}", t):
        if int(m[1]) <= 100:
            return Quick("set_brightness", {"action": "set", "value": int(m[1])}, None)
    if m := re.fullmatch(rf"(?:(علي|عل|ارفع|زود|زد)|(وطي|اخفض|خفض|قلل|نزل)) (?:{light}){_TAIL}|(?:brightness (?:(up)|(down)))", t):
        return Quick("set_brightness", {"action": "up" if m[1] or m[3] else "down"}, None)
    if m := full(r"(?:(?:ايه|ما|وش) (?:اللي |الذي |هو )?(?:علي|في) (?:ال)?(?:شاشه|شاشتي)|(?:بص|شوف|انظر) (?:علي|الي) (?:ال)?(?:شاشه|شاشتي)|whats on (?:my|the) screen|look at (?:my|the) screen)"):
        return Quick("look_at_screen", {"question": text}, None)
    if m := full(r"(?:(?P<on>افتح|شغل|open|turn on|start)|(?P<off>اقفل|قفل|اغلق|اطفي|طفي|close|turn off|stop)) (?:ال)?(?:كاميرا|كاميره|the camera|camera)"):
        return Quick("camera", {"on": bool(m["on"])}, None)
    simple = [
        (rf"(?:علي|عل|ارفع|زود|زد|اعلي) (?:درجه |مستوي )?(?:{_VOL}|شويه|كمان|كمان شويه|اكتر)|{_VOL} (?:واطي|منخفض)|(?:خلي )?{_VOL} اعلي|(?:volume up|louder|turn (?:it|the volume) up|raise the volume)", "volume_up", "رفعت الصوت.", "Volume up."),
        (rf"(?:وطي|اخفض|خفض|قلل|نزل|اوطي) (?:درجه |مستوي )?(?:{_VOL}|شويه|كمان|كمان شويه|اكتر)|{_VOL} (?:عالي|مرتفع)(?: (?:اوي|جدا))?|(?:خلي )?{_VOL} اوطي|(?:volume down|quieter|turn (?:it|the volume) down|lower the volume)", "volume_down", "خفضت الصوت.", "Volume down."),
        (rf"(?:اكتم|كتم) {_VOL}|mute(?: the sound)?", "mute", "كتمت الصوت.", "Muted."),
        (rf"(?:رجع|الغ كتم|الغي كتم|الغاء كتم) {_VOL}|unmute(?: the sound)?", "unmute", "عاد الصوت.", "Unmuted."),
        (r"(?:(?:شغل |هات |شغلي |هاتلي )?(?:الاغنيه |المقطع |الفيديو )?)(?:التاليه|التالي|اللي بعدها|اللي بعده|اللي بعديه)|(?:غير|اقلب|عدي) (?:الاغنيه|الفيديو|المقطع)|(?:next|skip)(?: song| track)?", "next", "التالي.", "Next."),
        (r"(?:(?:شغل |هات |رجع )?(?:الاغنيه |المقطع |الفيديو )?)(?:السابقه|السابق|اللي قبلها|اللي قبله|اللي فاتت|اللي فات)|previous(?: song| track)?", "previous", "السابق.", "Previous."),
        (r"(?:وقف|اوقف|كمل|شغل|كملي|وقفلي) (?:الاغنيه|الموسيقي|الفيديو|الاغاني|المزيكا|المقطع|الفيلم|المسلسل|التشغيل)|وقف|وقفه|وقفها|كمل|كمله|كملها|كمل تشغيل|ستوب|(?:pause|play|resume)(?: the)?(?: music| song| video)?", "play_pause", "حاضر.", "Done."),
    ]
    for pattern, action, a, e in simple:
        if full(pattern):
            return Quick("media_control", {"action": action}, say(a, e))

    if m := re.fullmatch(rf"{_OPEN}(?: رقم| (?:ال)?نتيجه)? (\d|{'|'.join(_ORDINALS)}){_TAIL}|(?:رقم )?({'|'.join(_ORDINALS)})", t):
        word = m[1] or m[2]
        return Quick("open_number", {"number": int(word) if word.isdigit() else _ORDINALS[word]})

    # بحث في المتصفح: "دور على كذا في يوتيوب" أو "دور في بريف على كذا"
    place = rf"(?:{'|'.join(sorted(map(re.escape, [*web.SITE_NAMES, *web.BROWSER_NAMES, *_WEB]), key=len, reverse=True))})"
    m = re.fullmatch(rf"{_SEARCH} (?:علي|عن|for)?\s*(?P<q>.+?) (?:علي|في|من|on|in) (?P<p>{place}){_TAIL}", t) or \
        re.fullmatch(rf"{_SEARCH} (?:علي|في|on) (?P<p>{place}) (?:علي|عن|for) (?P<q>.+?)", t)
    if m:
        return _web_search(m["q"], m["p"])
    if m := re.fullmatch(rf"{_SEARCH}(?: (?:علي|عن|for))? (?:(ملف|فولدر|مجلد|صوره|فيديو|اغنيه) )?(.+?) (?:علي|في|on|in) (?:الجهاز|جهازي|الكمبيوتر|ملفاتي|الهارد|my (?:pc|computer|files)){_TAIL}", t):
        kind = {"ملف": None, None: None, "فولدر": "folder", "مجلد": "folder", "صوره": "image", "فيديو": "video", "اغنيه": "audio"}[m[1]]
        return Quick("find_files", {"query": m[2], **({"kind": kind} if kind else {})}, None)

    if m := re.fullmatch(rf"{_OPEN}(?: (?P<k>موقع|برنامج|تطبيق|لعبه|صفحه))? (?P<n>.+?)(?: (?:علي|في|من|on|in|with) (?P<b>{'|'.join(map(re.escape, web.BROWSER_NAMES))}))?{_TAIL}", t):
        name, kind = m["n"], m["k"]
        browser = web.BROWSER_NAMES.get(m["b"] or "")
        if name in web.SITE_NAMES and kind not in ("برنامج", "تطبيق", "لعبه"):
            return Quick("open_item", {"name": name, "site": True, **({"browser": browser} if browser else {})})
        if browser or kind in ("موقع", "صفحه"):
            return Quick("open_item", {"name": name, "site": True, **({"browser": browser} if browser else {})})
        if name in web.BROWSER_NAMES or find_app(name):
            return Quick("open_item", {"name": name})
    if m := re.fullmatch(rf"(?:(?:اضبط|اعمل|شغل|حط|set) )?(?:مؤقت|موقت|تايمر|a timer for|timer for)(?: (?:ل|لمده))? ?(\d{{1,3}}) (ثانيه|ثواني|ثوان|دقيقه|دقايق|دقائق|ساعه|ساعات|seconds?|minutes?|hours?){_TAIL}", t):
        n, unit = int(m[1]), m[2]
        mult = 1 if unit.startswith(("ثا", "ثو", "sec")) else 3600 if unit.startswith(("سا", "ho")) else 60
        if n:
            return Quick("reminders", {"action": "add", "text": f"انتهى مؤقت {n} {unit}" if ar else f"your {n} {unit} timer is up", "in_seconds": n * mult},
                         say(f"بدأ المؤقت، {n} {unit}.", f"Timer started, {n} {unit}."))
    return None
