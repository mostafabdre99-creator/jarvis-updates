from backend.learning import describe
from backend.registry import ToolError, tool
from backend.text import normalize


def _confirm(ctx, args):
    return f"سأنسى مهارة «{args.get('name', '')}». هل أمضي؟" if args["action"] == "forget" else None


def _say(a, r, ar):
    if a["action"] != "teach":
        return None
    return f"اتعلمتها. لما تقول {r['name']}، {r['does']}." if ar else f"Learned. When you say {r['name']}, I'll do it."


@tool("skills", "Skills the user taught you: a named shortcut that runs several simple commands. Use teach when he asks you to learn a new command, mode or routine.",
      {"action": {"type": "string", "enum": ["teach", "list", "forget"]},
       "name": {"type": "string", "description": "what he will say to run it, in his words"},
       "steps": {"type": "string", "description": "one command per line, each exactly like: افتح Steam / اقفل Brave / خلي الصوت 30 / وطي الصوت / اكتم الصوت / دور على X في YouTube / وقف الموسيقى"}},
      ["action"], confirm=_confirm, say=_say)
def skills(ctx, action, name="", steps=""):
    mind = ctx.mind
    if action == "list":
        return [{"name": r["title"], "does": r["detail"]} for r in mind.listing() if r["kind"] == "skill"] or {"note": "لم يعلمك أي مهارة بعد."}
    if not name.strip():
        raise ToolError("اسم المهارة مطلوب.")
    if action == "forget":
        if not mind.forget("skill", normalize(name)):
            raise ToolError(f"لا أعرف مهارة باسم {name}.")
        return {"forgotten": name}
    plan = []
    for line in filter(None, (x.strip(" -•\t") for x in steps.splitlines())):
        got = mind.compile(line)
        if not got:
            raise ToolError(f"لم أفهم هذه الخطوة: {line}. المتاح: فتح وإغلاق البرامج والمواقع المعروفة، والبحث، والصوت، والسطوع، والوسائط.")
        plan += got
    if not plan:
        raise ToolError("اذكر ما تفعله المهارة.")
    if problem := mind.add_skill(name, plan[:8]):
        raise ToolError(problem)
    return {"name": name, "does": describe(plan[:8])}
