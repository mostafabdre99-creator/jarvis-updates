import re
import time

from backend.registry import ToolError, tool

SECRET_WORDS = re.compile(
    r"كلم[ةه] (?:ال)?(?:سر|مرور)|الرقم السري|باسورد|password|passcode|\bpin\b|\bcvv\b|\biban\b|آيبان|ايبان|"
    r"api[ _-]?key|secret key|private key|حساب(?:ي)? (?:ال)?بنكي|رقم (?:ال)?(?:بطاق|حساب|فيزا)|credit card|bank account", re.I)
IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b")
KEY = re.compile(r"\b(?:sk|gsk|ghp|pk|ek)[-_][A-Za-z0-9_-]{12,}")


def _luhn(digits: str) -> bool:
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def looks_secret(text: str) -> bool:
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    cards = re.findall(r"(?:\d[ -]?){13,19}", text)
    return bool(SECRET_WORDS.search(text) or IBAN.search(text.replace(" ", "")) or KEY.search(text)
                or any(_luhn(re.sub(r"\D", "", c)) for c in cards))


def _find(ctx, id):
    row = ctx.db.one("SELECT * FROM memories WHERE id=?", id) if id else None
    if not row:
        raise ToolError("لم أجد هذه المعلومة. اعرض القائمة أولًا لمعرفة id.")
    return row


def _confirm(ctx, args):
    if args["action"] == "delete":
        return f"سأنسى هذه المعلومة: {_find(ctx, args.get('id'))['content']}. هل أمضي؟"
    if args["action"] == "delete_all":
        return "سأنسى كل ما أعرفه عنك وكل ما علمتني إياه، ومعه المحادثة الحالية. هل أمضي؟"
    return None


@tool("memory", "Permanent facts about the user.",
      {"action": {"type": "string", "enum": ["save", "list", "delete", "delete_all"]},
       "content": {"type": "string", "description": "one short standalone sentence"},
       "category": {"type": "string", "enum": ["name", "preference", "project", "general"]},
       "id": {"type": "integer"}}, ["action"], confirm=_confirm)
def memory(ctx, action, content="", category="general", id=None):
    if action == "save":
        content = content.strip()
        if not content:
            raise ToolError("المعلومة فارغة.")
        if looks_secret(content):
            raise ToolError("لا أحفظ كلمات المرور أو البيانات المالية.")
        if ctx.db.one("SELECT id FROM memories WHERE content=?", content):
            return {"saved": content, "note": "محفوظة من قبل"}
        ctx.db.run("INSERT INTO memories(content,category,created) VALUES(?,?,?)", content[:500], category, time.time())
        return {"saved": content[:500]}
    if action == "list":
        return ctx.db.all("SELECT id, content, category FROM memories ORDER BY id")
    if action == "delete":
        row = _find(ctx, id)
        ctx.db.run("DELETE FROM memories WHERE id=?", id)
        return {"forgotten": row["content"]}
    count = ctx.db.run("DELETE FROM memories").rowcount
    ctx.db.run("DELETE FROM learned")
    ctx.forget_conversation()
    return {"forgotten_count": count}
