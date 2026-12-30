"""المواقع المعروفة، وفتحها في المتصفح المختار."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from urllib.parse import quote

from .config import ROOT
from .text import normalize

CONFIG = json.loads((ROOT / "config" / "launcher.json").read_text(encoding="utf-8"))
SITES: dict[str, dict] = CONFIG["sites"]
DEFAULT = CONFIG.get("browser", "brave")
SITE_NAMES = {normalize(n): key for key, s in SITES.items() for n in [key, *filter(None, s.get("names", "").split("|"))]}
BROWSER_NAMES = {normalize(n): b for b, names in {
    "brave": "brave|بريف|برايف|البريف|brief", "chrome": "chrome|google chrome|كروم|جوجل كروم", "edge": "edge|microsoft edge|ايدج", "firefox": "firefox|فايرفوكس"}.items()
    for n in names.split("|")}
_WIN = {"brave": r"BraveSoftware\Brave-Browser\Application\brave.exe", "chrome": r"Google\Chrome\Application\chrome.exe",
        "edge": r"Microsoft\Edge\Application\msedge.exe", "firefox": r"Mozilla Firefox\firefox.exe"}


def browser_path(name: str) -> str | None:
    if sys.platform == "win32":
        for base in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData", "ProgramW6432"):
            if root := os.environ.get(base):
                p = Path(root) / _WIN[name]
                if p.is_file():
                    return str(p)
        return None
    return shutil.which({"brave": "brave-browser", "chrome": "google-chrome", "edge": "microsoft-edge"}.get(name, name))


def open_url(url: str, browser: str | None = None) -> str:
    """يفتح الرابط، ويعيد اسم المتصفح الذي استُخدم فعلًا."""
    if not url.startswith("https://"):
        raise ValueError("https only")
    name = browser if browser in _WIN else DEFAULT
    if exe := browser_path(name):
        subprocess.Popen([exe, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return name
    webbrowser.open(url)
    return "default"


def open_browser(name: str) -> bool:
    exe = browser_path(name)
    if exe:
        subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return bool(exe)


def search_url(query: str, site: str | None = None) -> str:
    template = SITES.get(site or "google", {}).get("search") or SITES["google"]["search"]
    return template.replace("{q}", quote(query, safe=""))
