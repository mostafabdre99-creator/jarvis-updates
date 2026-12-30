from datetime import datetime
from zoneinfo import ZoneInfo

from backend.registry import ToolError, tool

DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


@tool("get_time", "Current time/date, optionally in another timezone.",
      {"timezone": {"type": "string", "description": "IANA name, omit for local"}})
def get_time(ctx, timezone: str = ""):
    try:
        tz = ZoneInfo(timezone) if timezone else ctx.settings.tz
    except Exception:
        raise ToolError(f"المنطقة الزمنية {timezone} غير معروفة.")
    now = datetime.now(tz)
    return {"time_24h": f"{now:%H:%M}", "time_12h": f"{now:%I:%M %p}", "date": f"{now:%Y-%m-%d}",
            "weekday": DAYS[now.weekday()], "timezone": str(tz)}
