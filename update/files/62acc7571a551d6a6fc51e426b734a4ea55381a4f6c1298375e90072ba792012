"""مدة استخدام البرامج. يُحفظ اسم البرنامج وثوانيه على هذا الجهاز فقط، دون عناوين النوافذ."""
from __future__ import annotations

import asyncio
import logging
import sys
from datetime import date

from .db import DB

log = logging.getLogger("jarvis.usage")
EVERY, IDLE = 5, 120
IGNORE = {"", "lockapp", "searchhost", "shellexperiencehost", "startmenuexperiencehost", "applicationframehost", "textinputhost", "logonui"}
NAMES = {"msedge": "Microsoft Edge", "chrome": "Google Chrome", "brave": "Brave", "code": "VS Code", "explorer": "File Explorer", "winword": "Word",
         "excel": "Excel", "powerpnt": "PowerPoint", "afterfx": "After Effects", "obs64": "OBS Studio", "vlc": "VLC", "jarvis": "Jarvis"}


def front_app() -> str | None:
    """البرنامج الأمامي، أو None إن كان المستخدم بعيدًا عن الجهاز."""
    import ctypes
    from ctypes import wintypes

    from . import win

    class LastInput(ctypes.Structure):
        _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]
    info = LastInput(ctypes.sizeof(LastInput))
    if win.user32.GetLastInputInfo(ctypes.byref(info)) and ((win.kernel32.GetTickCount() - info.time) & 0xFFFFFFFF) > IDLE * 1000:
        return None
    hwnd = win.foreground()
    exe = win.exe_of(hwnd) if hwnd else ""
    return None if exe in IGNORE else NAMES.get(exe, exe.replace("_", " ").title())


def record(db: DB, app: str, seconds: int = EVERY, day: str | None = None) -> None:
    db.run("INSERT INTO app_usage VALUES(?,?,?) ON CONFLICT(day,app) DO UPDATE SET seconds=seconds+excluded.seconds",
           day or date.today().isoformat(), app, seconds)


async def track(db: DB) -> None:
    if sys.platform != "win32":
        return
    db.run("DELETE FROM app_usage WHERE day < date('now','-60 day')")
    while True:
        await asyncio.sleep(EVERY)
        try:
            if app := front_app():
                record(db, app)
        except Exception:
            log.debug("تعذر تسجيل الاستخدام", exc_info=True)
