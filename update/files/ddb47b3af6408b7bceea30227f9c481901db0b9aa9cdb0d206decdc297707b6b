"""مطابقة الأسماء المنطوقة بالعربية مع أسماء البرامج والملفات الإنجليزية: "ماين كرافت" = Minecraft.

الفكرة: نحوّل الاسمين إلى هيكل من السواكن المتقاربة نطقًا، ثم نقارن.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from functools import lru_cache

from .text import normalize

ALIASES = {
    "جي تي اي": "gta|grand theft auto", "جاتا": "gta|grand theft auto", "حرامي السيارات": "gta|grand theft auto", "فيفا": "fifa|ea sports fc|fc",
    "بيس": "pes|efootball|pro evolution soccer", "ببجي": "pubg", "بابجي": "pubg", "كول اوف ديوتي": "call of duty", "كاونتر": "counter strike",
    "سي اس": "counter strike", "ليج": "league of legends", "وورد": "word", "ورد": "word", "اكسل": "excel", "باوربوينت": "powerpoint",
    "فوتوشوب": "photoshop", "ديسكورد": "discord", "ستيم": "steam", "تيليجرام": "telegram", "تليجرام": "telegram", "بريف": "brave", "زوم": "zoom",
    "في ال سي": "vlc", "اوبس": "obs studio|obs", "في اس كود": "visual studio code", "كاب كات": "capcut", "بريمير": "premiere", "افتر افكتس": "after effects",
    "ريد ديد": "red dead", "ويتشر": "witcher", "ذا ويتشر": "witcher", "وين رار": "winrar", "وينرار": "winrar", "سي دي": "cd",
    "المفكره": "notepad", "الحاسبه": "calculator", "الاله الحاسبه": "calculator", "الرسام": "paint", "الاعدادات": "settings", "كروم": "google chrome|chrome",
    "ايدج": "microsoft edge|edge", "المتصفح": "brave|google chrome|microsoft edge", "مدير المهام": "task manager", "الملفات": "file explorer|explorer",
}
_AR = {"ب": "b", "پ": "b", "ت": "t", "ط": "t", "ث": "s", "ج": "g", "چ": "g", "خ": "k", "د": "d", "ض": "d", "ذ": "z", "ز": "z", "ظ": "z", "ر": "r",
       "س": "s", "ص": "s", "ش": "s", "غ": "g", "گ": "g", "ف": "f", "ڤ": "f", "ق": "k", "ك": "k", "ل": "l", "م": "m", "ن": "n"}
_EN = {"b": "b", "p": "b", "t": "t", "d": "d", "j": "g", "g": "g", "f": "f", "v": "f", "k": "k", "q": "k", "l": "l", "m": "m", "n": "n", "r": "r",
       "s": "s", "z": "z"}
_NOISE = {"the", "launcher", "game", "app", "x64", "64", "bit", "لعبه", "لعبة", "اللعبه", "برنامج", "البرنامج", "تطبيق", "التطبيق", "بتاع", "بتاعت", "بتاعه"}


@lru_cache(maxsize=20000)
def skeleton(text: str) -> str:
    t = normalize(text)
    t = re.sub(r"\bال(?=[\u0600-\u06ff]{3})", "", t)
    for a, b in (("ght", "t"), ("ph", "f"), ("ck", "k"), ("sch", "s"), ("sh", "s"), ("ch", "s"), ("th", "s"), ("تش", "s"), ("كس", "ks"), ("x", "ks")):
        t = t.replace(a, b)
    t = re.sub(r"\bkn", "n", re.sub(r"\bwr", "r", t))  # knight, wrath
    t = re.sub(r"c(?=[eiy])", "s", t).replace("c", "k")
    out = ""
    for ch in t:
        s = _AR.get(ch) or _EN.get(ch) or (ch if ch.isdigit() else "")
        if s and not out.endswith(s):
            out += s
    return out


@lru_cache(maxsize=20000)
def words(text: str) -> tuple[str, ...]:
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return tuple(w for w in normalize(text.replace("_", " ")).split() if w not in _NOISE)


def similarity(query: str, name: str) -> float:
    """من 0 إلى 1. فوق 0.85 مطابقة واثقة، وبين 0.7 و0.85 تستحق السؤال."""
    q, n = words(query), words(name)
    if not q or not n:
        return 0.0
    qs, ns = " ".join(q), " ".join(n)
    if qs == ns or qs.replace(" ", "") == ns.replace(" ", ""):
        return 1.0
    if set(q) <= set(n):
        return 0.90 + 0.08 * len(q) / len(n)
    best = SequenceMatcher(None, qs, ns).ratio() * 0.88
    a = skeleton(qs)
    if len(a) >= 3:
        for size in range(1, len(n) + 1):
            for i in range(len(n) - size + 1):
                b = skeleton(" ".join(n[i:i + size]))
                if len(b) < 3:
                    continue
                whole = 0.04 * size / len(n)
                best = max(best, 0.92 + whole if a == b else SequenceMatcher(None, a, b).ratio() * (0.86 + whole))
    return best


def rank(query: str, names: list[str]) -> list[tuple[float, int]]:
    """(الدرجة، الموضع) من الأفضل إلى الأسوأ، مع مراعاة الأسماء الدارجة."""
    q = " ".join(words(query))
    options = [query, *ALIASES.get(q, "").split("|")] if q in ALIASES else [query]
    scored = [(max(similarity(o, n) for o in options if o), i) for i, n in enumerate(names)]
    return sorted((s for s in scored if s[0] >= 0.62), key=lambda s: (-s[0], len(names[s[1]])))
