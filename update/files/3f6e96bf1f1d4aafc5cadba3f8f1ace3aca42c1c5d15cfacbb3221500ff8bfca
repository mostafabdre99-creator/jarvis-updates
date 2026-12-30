import time

from backend.registry import ToolError, tool

LABEL = {"notes": "الملاحظة", "todos": "المهمة"}
LABEL_ALL = {"notes": "كل الملاحظات", "todos": "كل المهام"}


def _find(ctx, table, id):
    row = ctx.db.one(f"SELECT * FROM {table} WHERE id=?", id) if id else None
    if not row:
        raise ToolError(f"لم أجد {LABEL[table]}. اعرض القائمة أولًا لمعرفة id.")
    return row


def _confirm_for(table):
    def confirm(ctx, args):
        if args["action"] == "delete":
            return f"ستُحذف {LABEL[table]}: {_find(ctx, table, args.get('id'))['content'][:120]}. هل أمضي؟"
        if args["action"] == "delete_all":
            count = ctx.db.one(f"SELECT COUNT(*) n FROM {table}")["n"]
            return f"ستُحذف {LABEL_ALL[table]}، وعددها {count}. هل أمضي؟"
        return None
    return confirm


def _say(args, result, ar):
    if args["action"] == "add":
        return "سجلتها." if ar else "Noted."
    if args["action"] == "complete":
        return f"تمت: {result['completed']}." if ar else "Marked as done."
    return None


def _common(ctx, table, action, text, id):
    if action == "add":
        if not text.strip():
            raise ToolError("النص فارغ.")
        cur = ctx.db.run(f"INSERT INTO {table}(content,created) VALUES(?,?)", text.strip(), time.time())
        return {"id": cur.lastrowid, "saved": text.strip()}
    if action == "delete":
        row = _find(ctx, table, id)
        ctx.db.run(f"DELETE FROM {table} WHERE id=?", id)
        return {"deleted": row["content"]}
    if action == "delete_all":
        return {"deleted_count": ctx.db.run(f"DELETE FROM {table}").rowcount}
    raise ToolError("إجراء غير معروف.")


@tool("notes", "User notes.",
      {"action": {"type": "string", "enum": ["add", "list", "delete", "delete_all"]},
       "text": {"type": "string", "description": "note text, or search word for list"},
       "id": {"type": "integer"}}, ["action"], confirm=_confirm_for("notes"), say=_say)
def notes(ctx, action, text="", id=None):
    if action == "list":
        return ctx.db.all("SELECT id, content FROM notes WHERE content LIKE ? ORDER BY id DESC LIMIT 30", f"%{text}%")
    return _common(ctx, "notes", action, text, id)


@tool("todos", "User to-do list.",
      {"action": {"type": "string", "enum": ["add", "list", "complete", "delete", "delete_all"]},
       "text": {"type": "string"}, "id": {"type": "integer"},
       "include_done": {"type": "boolean"}}, ["action"], confirm=_confirm_for("todos"), say=_say)
def todos(ctx, action, text="", id=None, include_done=False):
    if action == "list":
        rows = ctx.db.all("SELECT id, content, done FROM todos WHERE done=0 OR ? ORDER BY id", int(include_done))
        return [{**r, "done": bool(r["done"])} for r in rows]
    if action == "complete":
        row = _find(ctx, "todos", id)
        ctx.db.run("UPDATE todos SET done=1 WHERE id=?", id)
        return {"completed": row["content"]}
    return _common(ctx, "todos", action, text, id)
