"""ما يتعلمه جارفيس من صاحبه، ويبقى على الجهاز:

- alias: سمع كذا والمقصود كذا، من تصحيح صريح ("لا، قصدي نوت باد").
- skill: أمر جديد باسم يختاره المستخدم ("لما أقول وضع اللعب، اقفل بريف وافتح ستيم").
- habit: جملة فهمها النموذج مرتين بنفس النتيجة، فتُنفذ بعدها فورًا دون الرجوع إليه.

كل ما يُحفظ خطوات من أدوات معروفة وآمنة، تمر عند التنفيذ بقواعد الموافقة نفسها. لا كود ولا أوامر نظام.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Callable

from . import quick, web
from .text import normalize

SAFE = {"open_item", "close_app", "media_control", "set_brightness", "reminders"}
HABIT = SAFE - {"reminders"}
MAX_STEPS = 8
FRESH = 90          # ثوانٍ يبقى فيها الأمر السابق قابلًا للتصحيح
SURE_AFTER = 2      # مرات قبل أن تصير الجملة فورية

_BASE = ("افتح", "شغل", "اقفل", "قفل", "اغلق", "دور", "ابحث", "وطي", "علي", "اكتم", "كتم", "وقف", "كمل", "خلي", "اخفض", "ارفع", "زود", "قلل", "رجع")
_VERB = {}
for _v in _BASE:
    _stem = _v[1:] if _v[0] == "ا" else _v
    for _form in (_v, "ت" + _stem, "ي" + _stem, "ا" + _stem):
        for _tail in ("", "لي"):
            _VERB[_form + _tail] = {"قفل": "اقفل", "اغلق": "اقفل", "كتم": "اكتم"}.get(_v, _v)
_VERB |= {v: v for v in ("open", "close", "launch", "start", "play", "mute", "set", "turn", "search")}
_GLUE = {"وبعدين", "بعدين", "ثم", "وبعدها", "كمان", "وكمان", "برضه", "and", "then", "انت", "بقي", "يبقي", "تبقي", "عايزك", "عاوزك", "على", "طول", "ليا", "تعمل", "اعمل", "حالا", "فورا"}
_LEVEL = re.compile(r"(?:ال)?(?:صوت|سطوع|اضاءه|نور)")
_TEACH = re.compile(r"^(?:(?:من النهارده|من دلوقتي|بعد كده|اتعلم|اتعلم ان|خلي بالك|اسمع|بص|remember|learn) )*(?:لما|اما|كل ما|اول ما|لو|when|whenever|if) (?:انا )?(?:اقول|اقولك|اقوللك|اقول لك|بقول|قلت|قلتلك|i say|i tell you)(?: كلمه| جمله)? (.+)$")
_MEANS = re.compile(r"^(.+?) (?:(?:يبقي|ف|فانا|انا|تبقي) )?(?:قصدي|اقصد|بقصد|معناها|معناه|يعني|i mean|means) (?:علي )?(.+)$")
_NO = r"(?:لا|لاء|لأ|غلط|مش كده|مش ده|مش دي|مش دا|لا مش ده|no|nope|wrong)"
_FIX = re.compile(rf"^(?:{_NO} )*(?:انا )?(?:كان |كنت )?(?:قصدي|اقصد|بقصد|i mean|i meant)(?: علي| اقولك)? (.+)$|^(?:{_NO} )+(?:انا )?(?:قلت|قلتلك|بقول|بقولك|i said) (.+)$")
_REFUSED = re.compile(rf"^{_NO}(?: |$)")
_VAGUE = re.compile(r"(?:^| )(?:ده|دي|دا|دول|هو|هي|هنا|هناك|تاني|التاني|التانيه|الاول|الاولي|التالت|الاخير|نفسه|نفسها|برضه|كمان|it|this|that|one|again)(?: |$)|(?:^| )(?:افتح|شغل|اقفل|قفل|هات)(?:ه|ها|هم)(?: |$)")
_NOUN = re.compile(r"^(?:افتح|شغل|اقفل|قفل|اغلق|open|launch|start|close|quit) (?:(?:ال)?(?:برنامج|لعبه|موقع|تطبيق|app|game) )?(.+)$")


@dataclass
class Turn:
    text: str
    calls: list[tuple[str, dict]] = field(default_factory=list)
    at: float = 0.0


@dataclass
class Plan:
    """ما فهمناه مما تعلمناه: خطوات جاهزة، أو درس جديد يُحفظ."""
    kind: str                       # skill | habit | alias | fix | teach | teach_alias
    steps: list[quick.Quick]
    name: str = ""
    learned: tuple[str, str] | None = None


class Learning:
    def __init__(self, db, knows_app: Callable[[str], bool], exact: Callable[[str], bool] = lambda n: False):
        self.db, self.knows_app, self.exact = db, knows_app, exact
        self.last: Turn | None = None

    # ---------- المخزون ----------
    def all(self, kind: str) -> dict[str, dict]:
        return {r["key"]: r for r in self.db.all("SELECT * FROM learned WHERE kind=? ORDER BY id", kind)}

    def save(self, kind: str, key: str, value: str, label: str = "") -> None:
        self.db.run("INSERT INTO learned(kind,key,value,label,seen,created) VALUES(?,?,?,?,1,?) "
                    "ON CONFLICT(kind,key) DO UPDATE SET value=excluded.value, label=excluded.label, seen=1", kind, key[:120], value, label[:120], time.time())

    def forget(self, kind: str, key: str) -> bool:
        return self.db.run("DELETE FROM learned WHERE kind=? AND key=?", kind, key).rowcount > 0

    # ---------- من جملة إلى خطوات ----------
    def compile(self, text: str, strict: bool = False) -> list[quick.Quick] | None:
        """"تقفل بريف وتوطي الصوت وتفتح ستيم" -> خطوات. None إن لم تُفهم كلها. strict: لا نقبل إغلاق اسم لا نعرفه."""
        words, parts = normalize(self.apply(text)).split(), []
        for i, w in enumerate(words):
            bare = w[1:] if w[0] == "و" and w[1:] in _VERB else w
            verb = _VERB.get(bare)
            if verb == "علي" and not (i + 1 < len(words) and _LEVEL.match(words[i + 1]) and (bare != w or not parts)):
                verb = None   # "على" حرف جر، إلا في "علّي الصوت"
            if verb and not (parts and len(parts[-1]) == 1):
                parts.append([verb])
            elif w in _GLUE and (not parts or i + 1 < len(words)):
                continue
            elif parts:
                parts[-1].append(w)
            else:
                return None
        if not parts or len(parts) > MAX_STEPS:
            return None
        out: list[quick.Quick] = []
        for p in parts:
            got = quick.match_all(" ".join(p), self.knows_app, is_open=lambda n: len(n.split()) <= 4)
            if not got or any(q.tool not in SAFE or strict and q.tool == "close_app" and q.args["name"] != "tab" and not self.known(q.args["name"]) for q in got):
                return None
            out += got
        return out

    def apply(self, text: str) -> str:
        """يضع المقصود مكان ما اعتاد أن يسمعه خطأ."""
        plain = normalize(text)
        for heard, row in sorted(self.all("alias").items(), key=lambda x: -len(x[0])):
            plain = re.sub(rf"(?<!\w){re.escape(heard)}(?!\w)", lambda _m, v=row["value"]: normalize(v), plain)
        return plain

    @staticmethod
    def _object(turn: Turn) -> str:
        """الاسم الذي سمعناه في الأمر السابق."""
        plain = quick._direct(normalize(turn.text))
        if m := _NOUN.match(plain):
            return re.sub(rf"{quick._TAIL}$", "", m[1]).strip()
        for name, args in turn.calls:
            said = normalize(str(args.get("name", "")))
            if name in ("open_item", "close_app") and said and f" {said} " in f" {plain} ":
                return said
        return ""

    # ---------- قبل النموذج ----------
    def understand(self, text: str) -> Plan | None:
        plain = normalize(text)
        if not plain:
            return None
        if m := _TEACH.match(plain):
            return self._teach(m[1])
        turn = self.last if self.last and time.monotonic() - self.last.at < FRESH else None
        if turn and (m := _FIX.match(plain)):
            return self._fix(turn, m[1] or m[2])
        if turn and _REFUSED.match(plain):
            self.forget("habit", normalize(turn.text))
        if skill := self.skill(plain):
            return skill
        if (fixed := self.apply(text)) != plain and (steps := self.compile(fixed)):
            return Plan("alias", steps)
        if row := self.all("habit").get(plain):
            if row["seen"] >= SURE_AFTER:
                return Plan("habit", _load(row["value"]))
        return None

    def skill(self, text: str) -> Plan | None:
        plain = normalize(text)
        skills = self.all("skill")
        said = re.sub(r"^(?:(?:شغل|شغلي|ابدا|فعل|نفذ|اعمل|run|start|activate) )", "", plain)
        for key, row in skills.items():
            if key in (plain, said) or len(key) >= 6 and SequenceMatcher(None, key, said).ratio() >= 0.88:
                return Plan("skill", _load(row["value"]), row["label"] or key)
        return None

    def _teach(self, rest: str) -> Plan | None:
        if m := _MEANS.match(rest):
            means = re.sub(r"^(?:افتح|شغل) ", "", m[2])
            if self.known(means) and not self.exact(m[1]):
                return Plan("teach_alias", [], m[1], (m[1], means))
        words = rest.split()
        for k in range(1, min(6, len(words))):
            first = words[k][1:] if words[k][0] == "و" and words[k][1:] in _VERB else words[k]
            if (first in _VERB or words[k] in _GLUE) and (steps := self.compile(" ".join(words[k:]), strict=True)):
                return Plan("teach", steps, " ".join(words[:k]))
        return None

    def _fix(self, turn: Turn, meant: str) -> Plan | None:
        self.forget("habit", normalize(turn.text))
        meant = re.sub(rf"(?: {_NO}.*| مش .*)$", "", meant)      # "قصدي ستيم مش ستريم"
        heard, closing = self._object(turn), any(n == "close_app" for n, _ in turn.calls) or re.match(r"(?:اقفل|قفل|اغلق|close)", quick._direct(normalize(turn.text)))
        steps = self.compile(meant) or (self.compile(f"{'اقفل' if closing else 'افتح'} {meant}") if self.known(meant) else None)
        if not steps:
            return None      # نترك الجملة للنموذج: عنده السياق
        right = str(steps[0].args.get("name", "")) if len(steps) == 1 and steps[0].tool in ("open_item", "close_app") and "search" not in steps[0].args else ""
        # لا نتعلم إلا من اسم لم نعرفه. "افتح يوتيوب... لا قصدي ستيم" تغيير رأي لا خطأ سمع
        ok = right and 3 <= len(heard) <= 40 and normalize(right) != heard and not self.exact(heard) and not _VAGUE.search(heard)
        return Plan("fix", steps, right, (heard, right) if ok else None)

    def known(self, name: str) -> bool:
        key = normalize(name)
        return key in web.SITE_NAMES or key in web.BROWSER_NAMES or self.knows_app(name)

    # ---------- بعد التنفيذ ----------
    def note(self, text: str, calls: list[tuple[str, dict]], by_model: bool = False) -> None:
        """يتذكر آخر أمر ليُصحَّح إن لزم. وما فهمه النموذج بنجاح يُعد خبرة."""
        self.last = Turn(text, calls, time.monotonic())
        plain = normalize(text)
        if not by_model or not calls or not 2 <= len(plain.split()) <= 9 or _VAGUE.search(plain) or any(n not in HABIT for n, _ in calls):
            return
        value = json.dumps([[n, a] for n, a in calls], ensure_ascii=False, sort_keys=True)
        old = self.all("habit").get(plain)
        if old and old["value"] == value:
            self.db.run("UPDATE learned SET seen=seen+1 WHERE id=?", old["id"])
        else:
            self.save("habit", plain, value)
            self.db.run("DELETE FROM learned WHERE kind='habit' AND id NOT IN (SELECT id FROM learned WHERE kind='habit' ORDER BY id DESC LIMIT 300)")

    def add_skill(self, name: str, steps: list[quick.Quick]) -> str | None:
        """يعيد سبب الرفض، أو None إن حُفظت."""
        key = normalize(name)
        if not 2 <= len(key) <= 60:
            return "اسم المهارة قصير أو طويل جدًا."
        if quick.match_all(name, self.knows_app) or self.exact(name):
            return f"«{name}» أمر أعرفه بالفعل. اختر اسمًا آخر."
        self.save("skill", key, json.dumps([[q.tool, q.args] for q in steps], ensure_ascii=False), name)
        return None

    def add_alias(self, heard: str, means: str) -> None:
        self.save("alias", normalize(heard), means)

    # ---------- للعرض ----------
    def context(self) -> str:
        out = []
        if skills := self.all("skill"):
            out.append("مهارات علّمها لك (تُنفذ بقول اسمها): " + "، ".join(r["label"] for r in list(skills.values())[-20:]))
        if aliases := self.all("alias"):
            out.append("كلمات تُسمع خطأ: " + "، ".join(f"{k} = {r['value']}" for k, r in list(aliases.items())[-20:]))
        return "\n".join(out)

    def words(self) -> str:
        """لنموذج السمع: أسماء المهارات وما أخطأ فيه من قبل."""
        return "".join(f"{w}، " for w in dict.fromkeys([r["label"] for r in self.all("skill").values()][-12:] + [r["value"] for r in self.all("alias").values()][-12:]))

    def listing(self) -> list[dict]:
        out = [{"kind": "skill", "id": r["id"], "title": r["label"], "detail": describe(_load(r["value"]))} for r in self.all("skill").values()]
        out += [{"kind": "alias", "id": r["id"], "title": f"«{r['key']}»", "detail": f"يقصد بها {r['value']}"} for r in self.all("alias").values()]
        out += [{"kind": "fact", "id": r["id"], "title": r["content"], "detail": ""} for r in self.db.all("SELECT id, content FROM memories ORDER BY id")]
        out += [{"kind": "habit", "id": r["id"], "title": f"«{r['key']}»", "detail": describe(_load(r["value"]))} for r in self.all("habit").values() if r["seen"] >= SURE_AFTER]
        return out

    def remove(self, kind: str, id: int) -> bool:
        if kind == "fact":
            return self.db.run("DELETE FROM memories WHERE id=?", id).rowcount > 0
        return self.db.run("DELETE FROM learned WHERE kind=? AND id=?", kind, id).rowcount > 0


def _load(value: str) -> list[quick.Quick]:
    return [quick.Quick(n, a) for n, a in json.loads(value) if n in SAFE]


_MEDIA = {"volume_up": "أرفع الصوت", "volume_down": "أخفض الصوت", "mute": "أكتم الصوت", "unmute": "أعيد الصوت", "next": "التالي", "previous": "السابق", "play_pause": "أشغل أو أوقف الوسائط"}


def describe(steps: list[quick.Quick]) -> str:
    out = []
    for q in steps:
        a = q.args
        if q.tool == "open_item":
            out.append(f"أبحث عن {a['search']} في {a['name']}" if a.get("search") else f"أفتح {a['name']}")
        elif q.tool == "close_app":
            out.append("أقفل الصفحة" if a["name"] == "tab" else f"أقفل {a['name']}")
        elif q.tool == "media_control":
            out.append(f"الصوت {a['value']}%" if a["action"] == "set_volume" else _MEDIA.get(a["action"], a["action"]))
        elif q.tool == "set_brightness":
            out.append(f"السطوع {a['value']}%" if a["action"] == "set" else "أزود السطوع" if a["action"] == "up" else "أقلل السطوع")
        else:
            out.append(str(a.get("text", q.tool)))
    return "، ".join(out)
