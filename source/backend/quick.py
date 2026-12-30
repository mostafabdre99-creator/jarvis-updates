"""أوامر فورية تُنفَّذ دون نموذج لغوي: الوقت والصوت والوسائط وفتح البرامج.

القاعدة: الجملة كلها يجب أن تطابق النمط. أي شيء إضافي يذهب إلى النموذج، فلا نفهم نصف الطلب.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from .text import is_arabic, normalize

HOURS = ["الثانية عشرة", "الواحدة", "الثانية", "الثالثة", "الرابعة", "الخامسة", "السادسة", "السابعة", "الثامنة", "التاسعة", "العاشرة", "الحادية عشرة"]
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]

ALIASES = {
    "youtube": "يوتيوب|اليوتيوب", "google": "جوجل|قوقل", "gmail": "جيميل|الجيميل|الايميل|البريد", "whatsapp": "واتساب|الواتساب|واتس|الواتس",
    "maps": "الخرائط|خرائط جوجل|الخريطه|google maps", "wikipedia": "ويكيبيديا", "github": "جيت هاب|جيتهاب", "claude": "كلود",
    "notepad": "المفكره|نوت باد|نوتباد", "calculator": "الاله الحاسبه|الحاسبه|اله حاسبه|the calculator", "files": "الملفات|مستكشف الملفات|file explorer|explorer",
    "paint": "الرسام|بينت", "chrome": "كروم|جوجل كروم|google chrome|المتصفح", "edge": "ايدج", "settings": "الاعدادات|اعدادات الجهاز|اعدادات ويندوز",
    "task manager": "مدير المهام|التاسك مانجر", "spotify": "سبوتيفاي",
}
_NAMES = {normalize(n): key for key, names in ALIASES.items() for n in [key, *names.split("|")]}

_TAIL = r"(?: (?:الان|دلوقتي|حالا|من فضلك|لو سمحت|شويه|قليلا|please|now|a bit|a little))*"
_VOL = r"(?:ال)?صوت"


@dataclass
class Quick:
    tool: str
    args: dict
    reply: Callable[[dict], str]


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


def match(text: str, allowed: set[str]) -> Quick | None:
    ar = is_arabic(text)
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
    simple = [
        (rf"(?:علي|عل|ارفع|زود|زد) {_VOL}|(?:volume up|louder|turn (?:it|the volume) up|raise the volume)", "volume_up", "رفعت الصوت.", "Volume up."),
        (rf"(?:وطي|اخفض|خفض|قلل|نزل) {_VOL}|(?:volume down|quieter|turn (?:it|the volume) down|lower the volume)", "volume_down", "خفضت الصوت.", "Volume down."),
        (rf"(?:اكتم|كتم) {_VOL}|mute(?: the sound)?", "mute", "كتمت الصوت.", "Muted."),
        (rf"(?:رجع|الغ كتم|الغي كتم|الغاء كتم) {_VOL}|unmute(?: the sound)?", "unmute", "عاد الصوت.", "Unmuted."),
        (r"(?:(?:شغل |هات )?(?:الاغنيه|المقطع|الفيديو) )?(?:التاليه|التالي|اللي بعدها|اللي بعده)|(?:next|skip)(?: song| track)?", "next", "التالي.", "Next."),
        (r"(?:(?:شغل |هات )?(?:الاغنيه|المقطع|الفيديو) )?(?:السابقه|السابق|اللي قبلها|اللي قبله)|previous(?: song| track)?", "previous", "السابق.", "Previous."),
        (r"(?:وقف|اوقف|كمل|شغل) (?:الاغنيه|الموسيقي|الفيديو|الاغاني|المزيكا)|(?:pause|play|resume)(?: the)?(?: music| song| video)?", "play_pause", "حاضر.", "Done."),
    ]
    for pattern, action, a, e in simple:
        if full(pattern):
            return Quick("media_control", {"action": action}, say(a, e))

    if m := re.fullmatch(rf"(?:افتح|افتحلي|افتح لي|شغل|شغلي|open|launch|start)(?: (?:موقع|برنامج|تطبيق))? (.+?){_TAIL}", t):
        name = _NAMES.get(m[1])
        if name in allowed:
            return Quick("open_item", {"name": name}, say("فتحته.", "Opened."))
    if m := re.fullmatch(rf"(?:(?:اضبط|اعمل|شغل|حط|set) )?(?:مؤقت|موقت|تايمر|a timer for|timer for)(?: (?:ل|لمده))? ?(\d{{1,3}}) (ثانيه|ثواني|ثوان|دقيقه|دقايق|دقائق|ساعه|ساعات|seconds?|minutes?|hours?){_TAIL}", t):
        n, unit = int(m[1]), m[2]
        mult = 1 if unit.startswith(("ثا", "ثو", "sec")) else 3600 if unit.startswith(("سا", "ho")) else 60
        if n:
            return Quick("reminders", {"action": "add", "text": f"انتهى مؤقت {n} {unit}" if ar else f"your {n} {unit} timer is up", "in_seconds": n * mult},
                         say(f"بدأ المؤقت، {n} {unit}.", f"Timer started, {n} {unit}."))
    return None
