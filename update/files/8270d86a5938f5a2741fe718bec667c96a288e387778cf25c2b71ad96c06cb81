"""أدوات النص: تقسيم الجمل، كلمة التفعيل، نعم/لا، وكشف صدى المساعد."""
from __future__ import annotations

import re

_END = ".!?؟…\n"
_SOFT = "،,;؛:"
_MARKDOWN = re.compile(r"[*_`#>|~]+|\[([^\]]*)\]\([^)]*\)")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]")
_ABBREV = re.compile(r"(?:^|\s)(?:[A-Za-z]|Dr|Mr|Mrs|Ms|St|vs|etc|e\.g|i\.e|د|أ|م)\.$")


def speakable(text: str) -> str:
    text = _MARKDOWN.sub(lambda m: m.group(1) or "", text)
    return re.sub(r"\s+", " ", _EMOJI.sub("", text)).strip()


class SentenceSplitter:
    """يستقبل النص متدفقًا ويعيد الجمل فور اكتمالها.

    الجملة الأولى يجوز قطعها عند فاصلة إن طالت، ليبدأ الصوت أسرع.
    """

    FIRST_SOFT = 35
    HARD_MAX = 260

    def __init__(self) -> None:
        self.buf = ""
        self.count = 0

    def _cut(self) -> int:
        b = self.buf
        for i, ch in enumerate(b):
            if ch in _END:
                if ch == "\n":
                    return i + 1
                if i + 1 >= len(b):
                    return 0  # ننتظر الحرف التالي: قد تكون 3.5 أو علامة مكررة
                if b[i + 1] in _END and b[i + 1] != "\n":
                    continue
                if not b[i + 1].isspace() and b[i + 1] not in "\"'»)":
                    continue
                if ch == "." and _ABBREV.search(b[: i + 1]):
                    continue
                return i + 1
            if ch in _SOFT and i + 1 < len(b) and b[i + 1].isspace():
                if (self.count == 0 and i >= self.FIRST_SOFT) or i >= self.HARD_MAX:
                    return i + 1
        return 0

    def feed(self, text: str) -> list[str]:
        self.buf += text
        out = []
        while cut := self._cut():
            piece, self.buf = speakable(self.buf[:cut]), self.buf[cut:]
            if re.search(r"\w", piece):
                out.append(piece)
                self.count += 1
        return out

    def flush(self) -> list[str]:
        piece, self.buf = speakable(self.buf), ""
        return [piece] if re.search(r"\w", piece) else []


def normalize(text: str) -> str:
    text = re.sub(r"[\u064B-\u0652\u0640]", "", text.lower())
    text = re.sub("[أإآ]", "ا", text).replace("ى", "ي").replace("ة", "ه").replace("ڤ", "ف").replace("چ", "ج")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text)).strip()


def _distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


class WakeWord:
    """يبحث عن اسم المساعد في أول الجملة أو آخرها، بتسامح مع اختلاف إملاء Whisper."""

    JARVIS = ("جارفيس", "جارفس", "جارفيز", "غارفيس", "چارفيس", "jarvis", "jarvas", "jervis")

    def __init__(self, name: str):
        base = self.JARVIS if normalize(name) in ("jarvis", "جارفيس") else (name,)
        self.names = {normalize(n) for n in base}

    def _is(self, token: str) -> bool:
        if token.startswith("يا") and len(token) > 5:
            token = token[2:]
        return any(token == n or (len(n) > 5 and len(token) > 4 and token[0] == n[0] and _distance(token, n) <= 1)
                   for n in self.names)

    def _loose(self, token: str) -> bool:
        token = token[2:] if token.startswith("يا") and len(token) > 6 else token
        return len(token) >= 4 and token[0] in "جغشزقكچjgczs" and any(len(n) > 5 and _distance(token, n) <= 2 for n in self.names)

    def match(self, text: str, heard: bool = False) -> tuple[bool, str]:
        """يعيد (هل نودي الاسم، بقية الكلام بدونه). heard: سمعه الكاشف المحلي، فنتسامح أكثر في الإملاء."""
        text = re.sub(r"\b(جار|غار|jar)[\s-]+(فيس|فيز|vis|vice)\b", r"\1\2", text, flags=re.I)  # Whisper يفصل الاسم أحيانًا
        tokens = text.split()
        norm = [normalize(t).replace(" ", "") for t in tokens]
        near = [i for i in range(len(tokens)) if i < 3 or i >= len(tokens) - 2]
        for i in near:
            if self._is(norm[i]) or (heard and self._loose(norm[i])):
                start = i - 1 if i and norm[i - 1] in ("يا", "hey", "ok", "okay", "hi", "هاي") else i
                rest = " ".join(tokens[:start] + tokens[i + 1:]).lstrip(" ،,.!؟?-").rstrip(" ،,-")
                return True, rest
        return False, text


_YES = set("شغل شغله شغلها افتح افتحه افتحها يلا كمل اعملها اعمله احذفه احذفها امسح امسحه امسحها ابعت ابعته ابعتها ارسل ارسلها نعم ايوه ايوا اه اجل موافق تمام امض امضي نفذ اكيد ماشي اوكي احذف yes yeah yep ok okay sure confirm approve proceed do it go ahead".split())
_NO = set("لا لأ الغ الغي الغاء توقف ارفض مرفوض بلاش no nope cancel stop dont do not deny".split())
_FILLER = set("يا سيدي جارفيس jarvis please من فضلك لو سمحت طبعا".split())


def parse_yes_no(text: str) -> bool | None:
    """موافقة أو رفض صريح فقط: كل كلمة يجب أن تكون من القائمة، وإلا فالنتيجة None."""
    words = [w for w in normalize(text).split() if w not in _FILLER]
    if not words or len(words) > 4:
        return None
    no = {normalize(w) for w in _NO}
    if all(w in no for w in words) and set(words) != {"do"}:
        return False
    if all(w in _YES for w in words) and set(words) - {"do", "it", "go"}:
        return True
    return None


def is_echo(heard: str, spoken: str) -> bool:
    """هل ما سمعناه هو صوت المساعد نفسه وقد التقطه الميكروفون؟"""
    words = normalize(heard).split()
    if len(words) < 3:
        return False
    said = set(normalize(spoken).split())
    return sum(w in said for w in words) / len(words) >= 0.8


def is_arabic(text: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF]", text))


def language_of(text: str) -> str:
    """لغة الجملة كلها: "افتح Steam" عربية، و"open يوتيوب" إنجليزية. عند الخلط يحكم أول الكلام ثم الأغلب."""
    words = re.findall(r"[\u0600-\u06FF]+|[A-Za-z]+", text)
    arabic = [w for w in words if is_arabic(w)]
    if not arabic:
        return "en" if words else "ar"
    return "ar" if words[0] in arabic or len(arabic) * 2 > len(words) else "en"


_OPEN_ENDED = set("و في فى علي على من عن الي إلى الى مع ثم او أو ان إن أن لو اللي عشان علشان بس يا ال يعني زي كمان اسمه اسمها بتاع the a an to and or of in on for with that".split())


def sounds_finished(text: str) -> bool:
    """هل تبدو الجملة مكتملة؟ آخر كلمة ليست أداة ربط تنتظر ما بعدها."""
    words = normalize(text).split()
    return len(words) >= 2 and words[-1] not in {normalize(w) for w in _OPEN_ENDED} and not text.rstrip().endswith(("،", ",", "...", "…"))
