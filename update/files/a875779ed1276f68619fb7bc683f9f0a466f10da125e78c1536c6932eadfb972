"""هل المستخدم داخل لعبة الآن؟ عندها لا يظهر شيء فوقها، ويبقى جارفيس يسمع ويرد."""
from __future__ import annotations

import logging
import sys

log = logging.getLogger("jarvis.games")
_FOLDERS = ("\\steamapps\\common\\", "\\epic games\\", "\\riot games\\", "\\xboxgames\\", "\\ea games\\", "\\ubisoft game launcher\\games\\", "\\gog games\\", "\\rockstar games\\", "\\curseforge\\")
_NOT_GAMES = ("\\launcher\\", "wallpaper_engine", "\\epic games\\directxredist")
# ملء الشاشة فيها فيديو أو عرض، لا لعبة
_VIEWERS = {"brave", "chrome", "msedge", "firefox", "opera", "vlc", "mpc-hc64", "mpc-be64", "potplayermini64", "explorer", "powerpnt", "photos", "jarvis",
            "applicationframehost", "video.ui", "stremio", "spotify", "claude", "discord", "obs64", "code", "searchhost", "lockapp"}


def is_game(path: str, fills: bool, known: set[str]) -> bool:
    low = path.lower()
    exe = low.rsplit("\\", 1)[-1].removesuffix(".exe")
    if any(x in low for x in _NOT_GAMES):
        return False
    if any(x in low for x in _FOLDERS) or low.rsplit("\\", 1)[0] in known:
        return True
    return fills and bool(exe) and exe not in _VIEWERS


def playing(apps=None) -> bool:
    if sys.platform != "win32":
        return False
    try:
        from . import win
        if win.exclusive_fullscreen():
            return True
        front = win.foreground()
        if not front:
            return False
        known = {a.target.lower().rsplit("\\", 1)[0] for a in getattr(apps, "apps", []) if a.source == "loose"}
        return is_game(win.path_of(front), win.fills_screen(front), known)
    except Exception:
        log.warning("تعذرت معرفة إن كانت لعبة تعمل", exc_info=True)
        return False
