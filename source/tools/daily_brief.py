import asyncio
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

import httpx

from backend.registry import ToolError, tool
from tools import calendar, mail
from tools.weather import get_weather

FEED = "https://feeds.bbci.co.uk/arabic/rss.xml"


async def headlines(http, count=4):
    r = await http.get(FEED, timeout=8, follow_redirects=True)
    r.raise_for_status()
    if len(r.content) > 2_000_000 or b"<!ENTITY" in r.content:
        raise ValueError("feed")
    titles = [(i.findtext("title") or "").strip() for i in ET.fromstring(r.content).iter("item")]
    return [t[:200] for t in titles if t][:count]


@tool("daily_brief", "Data for a morning/day summary. Use for 'صباح الخير' or a summary request.",
      timeout=60)
async def daily_brief(ctx):
    now = datetime.now(ctx.settings.tz)
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    out = {"now": f"{now:%Y-%m-%d %H:%M}"}
    try:
        w = await get_weather(ctx, days=1)
        out["weather"] = {"place": w["place"], "now": w["now"], "today": w["daily"][0]}
    except ToolError as e:
        out["weather"] = str(e)
    out["open_todos"] = [r["content"] for r in ctx.db.all("SELECT content FROM todos WHERE done=0 ORDER BY id LIMIT 10")]
    out["reminders_today"] = [
        {"text": r["content"], "at": datetime.fromtimestamp(r["due"], ctx.settings.tz).strftime("%H:%M")}
        for r in ctx.db.all("SELECT * FROM reminders WHERE delivered=0 AND due BETWEEN ? AND ? ORDER BY due", time.time(), midnight)]
    if ctx.settings.calendar_ics:
        try:
            out["calendar_today"] = await calendar.events(ctx, now.date())
        except ToolError as e:
            out["calendar_today"] = str(e)
    if mail.needs(ctx.settings):
        try:
            out["unread_mail"] = [f"{m['from']}: {m['subject']}" for m in await asyncio.to_thread(mail.recent, ctx.settings, True, "", 5)]
        except ToolError as e:
            out["unread_mail"] = str(e)
    try:
        out["headlines"] = {"source": "بي بي سي عربي", "titles": await headlines(ctx.http)}
    except (httpx.HTTPError, ET.ParseError, ValueError):
        out["headlines"] = "تعذر جلب الأخبار."
    out["style"] = "لخصها في أربع إلى ست جمل منطوقة: الطقس، ثم المواعيد والمهام، ثم البريد المهم، ثم أهم عنوانين. لا تذكر ما هو فارغ إلا بإيجاز."
    return out
