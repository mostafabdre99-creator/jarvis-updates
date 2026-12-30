"""محادثة دون شاشة ولا ميكروفون: نفس العقل والأدوات والموافقات، لمن يكتب من Telegram."""
from __future__ import annotations

import json
import logging
import uuid

from . import quick
from .errors import ServiceError
from .registry import ToolContext
from .text import language_of

log = logging.getLogger("jarvis.agent")
MAX_ROUNDS = 6


async def ask(core, convo, text: str, confirm, hidden: frozenset[str] = frozenset()) -> str:
    language = language_of(text)
    ctx = ToolContext(core.settings, core.db, core.http, confirm, convo.reset, core.apps, core.files, core.groq, None, core.mind, language)
    skill = core.mind.skill(text)
    steps = skill.steps if skill else quick.match_all(core.mind.apply(text), core.knows_app) or quick.match_all(text, core.knows_app)
    if steps and not any(q.tool in hidden for q in steps):
        replies = []
        for q in steps:
            r = await core.registry.execute(q.tool, json.dumps(q.args), ctx)
            if not r["ok"]:
                replies.append(r["error"])
                break
            tool = core.registry.tools[q.tool]
            replies.append((q.reply(r["result"]) if q.reply else tool.say(q.args, r["result"], language == "ar")) or "تم.")
        reply = " ".join(replies)
        convo.messages += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
        return reply
    convo.messages.append({"role": "user", "content": text})
    for round_ in range(MAX_ROUNDS):
        tools = [t for t in core.registry.schemas(core.settings) if t["function"]["name"] not in hidden] if round_ < MAX_ROUNDS - 1 else None
        reply, calls = "", []
        async for ev in core.groq.chat(convo.build(), tools):
            reply += ev.text
            calls = ev.tool_calls or calls
        if not calls:
            if not reply.strip():
                raise ServiceError("Groq", "وصل رد فارغ. أعد المحاولة.")
            convo.messages.append({"role": "assistant", "content": reply.strip()})
            await convo.compact(core.groq)
            return reply.strip()
        for i, c in enumerate(calls):
            c.id = c.id or f"call_{uuid.uuid4().hex[:8]}_{i}"
        results, said = [], []
        for c in calls:
            r = {"ok": False, "error": "غير متاح من الهاتف."} if c.name in hidden else await core.registry.execute(c.name, c.arguments, ctx)
            log.info("أداة %s: %s", c.name, "نجحت" if r["ok"] else r.get("error"))
            results.append(r)
            try:
                args, tool = json.loads(c.arguments or "{}"), core.registry.tools[c.name]
                more = args.pop("more_steps", False)
                said.append(tool.say(args, r["result"], language == "ar") if r["ok"] and tool.say and not more else None)
            except (ValueError, KeyError, TypeError, AttributeError):
                said.append(None)
        convo.messages.append({"role": "assistant", "content": reply, "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments or "{}"},
             **({"extra_content": c.extra} if c.extra else {})} for c in calls]})
        convo.messages += [{"role": "tool", "tool_call_id": c.id, "name": c.name, "content": json.dumps(r, ensure_ascii=False)[:6000]}
                           for c, r in zip(calls, results)]
        if said and all(said):
            convo.messages.append({"role": "assistant", "content": " ".join(said)})
            return " ".join(said)
    return "لم أصل إلى نتيجة. جرب صياغة أخرى."
