import time
from datetime import datetime

from backend.registry import ToolError, tool


def _find(ctx, id):
    row = ctx.db.one("SELECT * FROM reminders WHERE id=? AND delivered=0", id) if id else None
    if not row:
        raise ToolError("لم أجد هذا المؤقت أو التذكير. اعرض القائمة أولًا لمعرفة id.")
    return row


def _confirm(ctx, args):
    if args["action"] == "cancel":
        return f"سيُلغى التذكير: {_find(ctx, args.get('id'))['content']}. هل أمضي؟"
    return None


@tool("reminders", "Timers (in_seconds) and reminders (at).",
      {"action": {"type": "string", "enum": ["add", "list", "cancel"]},
       "text": {"type": "string", "description": "in the user's language"},
       "in_seconds": {"type": "integer"},
       "at": {"type": "string", "description": "local YYYY-MM-DDTHH:MM"},
       "id": {"type": "integer"}},
      ["action"], confirm=_confirm,
      say=lambda a, r, ar: (f"تمام، سأذكرك الساعة {r['due'][11:16]}." if ar else f"Done, I'll remind you at {r['due'][11:16]}.") if a["action"] == "add" else None)
def reminders(ctx, action, text="", in_seconds=None, at="", id=None):
    tz = ctx.settings.tz
    if action == "add":
        if in_seconds is not None:
            if in_seconds < 1:
                raise ToolError("المدة يجب أن تكون ثانية واحدة على الأقل.")
            due, kind = time.time() + in_seconds, "timer"
        elif at:
            try:
                when = datetime.fromisoformat(at)
            except ValueError:
                raise ToolError("صيغة الموعد غير صحيحة. استخدم YYYY-MM-DDTHH:MM.")
            due, kind = (when if when.tzinfo else when.replace(tzinfo=tz)).timestamp(), "reminder"
            if due <= time.time():
                raise ToolError("هذا الموعد مضى بالفعل.")
        else:
            raise ToolError("حدد in_seconds أو at.")
        cur = ctx.db.run("INSERT INTO reminders(content,due,kind) VALUES(?,?,?)", text or "انتهى المؤقت", due, kind)
        return {"id": cur.lastrowid, "due": datetime.fromtimestamp(due, tz).strftime("%Y-%m-%d %H:%M:%S")}
    if action == "list":
        return [{"id": r["id"], "text": r["content"], "due": datetime.fromtimestamp(r["due"], tz).strftime("%Y-%m-%d %H:%M"),
                 "seconds_left": max(0, int(r["due"] - time.time()))}
                for r in ctx.db.all("SELECT * FROM reminders WHERE delivered=0 ORDER BY due")]
    row = _find(ctx, id)
    ctx.db.run("DELETE FROM reminders WHERE id=?", id)
    return {"cancelled": row["content"]}
