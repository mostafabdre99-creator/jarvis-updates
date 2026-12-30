"""Pilot: يعمل بيد المستخدم داخل البرامج والمواقع. القواعد والموافقات في backend/pilot.py."""
import sys

from backend import pilot as engine
from backend import providers
from backend.errors import ServiceError
from backend.registry import ToolError, tool


@tool("pilot", "Operate apps and websites for the user with the real mouse and keyboard: press a button, fill a field, write in an open app, change a setting, "
      "go through several screens. Only when no other tool does it. Not for opening apps, searching sites, volume or files.",
      {"request": {"type": "string", "description": "the full request, in the user's words"}}, ["request"], timeout=900,
      notice=("حاضر، هتحكم في الجهاز. دوس Esc مرتين لو عايزني أقف.", "Taking over. Press Escape twice to stop me."),
      say=lambda a, r, ar: r.get("done") or r.get("said"))
async def pilot(ctx, request):
    if sys.platform != "win32":
        raise ToolError("هذا متاح على Windows فقط.")
    from backend.desktop import Desktop
    models = providers.pilot_models(ctx.settings, ctx.brain.chat_models)

    async def think(messages):
        return "".join([e.text async for e in ctx.brain.chat(messages, max_tokens=700, models=models)])
    try:
        r = await engine.run(Desktop(), think, ctx, request)
    except ServiceError as e:
        raise ToolError(e.message)
    if "stopped" in r:
        raise ToolError(r["stopped"])
    return r
