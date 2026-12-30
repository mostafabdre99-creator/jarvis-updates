"""المتصفح المفتوح: أي موقع أمام المستخدم؟ وإعادة استخدام تبويبه بدل فتح تبويب جديد كل مرة.

لا نقرأ محتوى الصفحات، بل عنوان التبويب وشريط العنوان فقط.
"""
from __future__ import annotations

import logging
import re
import sys
import time
from urllib.parse import urlsplit

from . import web
from .text import normalize

log = logging.getLogger("jarvis.tabs")
EXES = {"brave": "brave", "chrome": "chrome", "msedge": "edge", "firefox": "firefox"}
_SUFFIX = re.compile(r"\s+[-–—]\s+(?:Brave|Google Chrome|Microsoft\S* Edge|Mozilla Firefox)(?:\s.*)?$")
# عناوين صفحات لا يظهر فيها اسم الموقع بالإنجليزية كما نعرفه
_TITLES = {"x": ["/ x"], "maps": ["google maps", "خرائط google"], "google": ["google search", "بحث google"], "wikipedia": ["wikipedia", "ويكيبيديا"],
           "whatsapp": ["whatsapp"], "translate": ["google translate", "ترجمة google"], "drive": ["google drive"], "calendar": ["google calendar", "تقويم google"],
           "amazon": ["amazon.eg", "امازون"], "steam store": ["steam"], "watch it": ["watch it"]}


def site_of_title(title: str) -> str | None:
    """اسم الموقع من عنوان النافذة: "cats - YouTube - Brave" -> youtube"""
    page = re.sub(r"^\(\d+\+?\)\s*", "", _SUFFIX.sub("", title).strip().lower())
    last = re.split(r"\s[-–—|•]\s", page)[-1].strip()
    for key in web.SITES:
        for mark in _TITLES.get(key, [key]):
            if last == mark or page == mark or (mark in ("/ x", "google maps", "amazon.eg", "steam") and mark in page):
                return key
            if normalize(last) == normalize(mark):
                return key
    return None


def site_of_url(url: str) -> str | None:
    host = _host(url)
    best = None
    for key, s in web.SITES.items():
        parts = urlsplit(s["url"])
        if host == parts.netloc.removeprefix("www.") and (parts.path in ("", "/") or parts.path in url):
            if best is None or len(parts.path) > len(urlsplit(web.SITES[best]["url"]).path):
                best = key
    return best


def _host(url: str) -> str:
    return urlsplit(url if "://" in url else "https://" + url).netloc.lower().removeprefix("www.")


def current_site() -> str | None:
    """الموقع المفتوح أمام المستخدم الآن، إن كان المتصفح هو النافذة الأمامية (نافذتنا لا تُحسب)."""
    if sys.platform != "win32":
        return None
    from . import win
    for w in win.windows():
        if w.minimized or w.exe in ("jarvis", "textinputhost") or (w.exe == "explorer" and w.title == "Program Manager"):
            continue
        return site_of_title(w.title) if w.exe in EXES else None
    return None


def _address_bar(auto, root):
    """خانة العنوان: أول خانة كتابة في واجهة المتصفح نفسه، لا داخل الصفحة."""
    stack = [(root, 0)]
    while stack:
        c, depth = stack.pop(0)
        for child in c.GetChildren():
            kind = child.ControlTypeName
            if kind == "EditControl":
                return child
            if kind != "DocumentControl" and depth < 12:
                stack.append((child, depth + 1))
    return None


def _tabs(root):
    out, stack = [], [(root, 0)]
    while stack:
        c, depth = stack.pop(0)
        for child in c.GetChildren():
            kind = child.ControlTypeName
            if kind == "TabItemControl":
                out.append(child)
            elif kind != "DocumentControl" and depth < 12:
                stack.append((child, depth + 1))
    return out


def reuse(site: str, url: str, browser: str | None, navigate: bool) -> bool:
    """يذهب إلى تبويب الموقع إن كان مفتوحًا، ويفتح فيه الرابط. False = لا يوجد، أو لم نتأكد، فيُفتح تبويب جديد."""
    if sys.platform != "win32":
        return False
    from . import uia
    return uia.run(_reuse, site, url, browser, navigate)


def _reuse(site: str, url: str, browser: str | None, navigate: bool) -> bool:
    import uiautomation as auto

    from . import win
    started = time.monotonic()
    auto.SetGlobalSearchTimeout(1)
    wins = [w for w in win.windows() if w.exe in EXES and browser in (None, EXES[w.exe])]
    # 1) الموقع هو التبويب الظاهر في نافذة ما
    for w in wins:
        if site_of_title(w.title) == site:
            return _go(auto, win, w.hwnd, site, url, navigate, started)
    # 2) الموقع في تبويب خلفي
    for w in wins:
        if time.monotonic() - started > 2.5:
            break
        for tab in _tabs(auto.ControlFromHandle(w.hwnd)):
            if site_of_title(tab.Name.split(" - Memory usage")[0]) == site:
                if not win.focus(w.hwnd):
                    return False
                try:
                    tab.GetSelectionItemPattern().Select()
                except Exception:
                    tab.Click(simulateMove=False, waitTime=0)
                time.sleep(0.12)
                return _go(auto, win, w.hwnd, site, url, navigate, started)
    return False


def _go(auto, win, hwnd: int, site: str, url: str, navigate: bool, started: float) -> bool:
    if time.monotonic() - started > 12 or not win.focus(hwnd):   # تأخرنا: فُتح تبويب جديد بالفعل
        log.info("لم أستطع إظهار نافذة المتصفح")
        return False
    if not navigate:
        return True
    win.press("ctrl+l")
    time.sleep(0.08)
    bar = auto.GetFocusedControl()
    # لا نكتب حرفًا إلا بعد التأكد أن المؤشر في شريط العنوان، وأن الصفحة هي الموقع المطلوب فعلًا
    if win.foreground() != hwnd or bar is None or bar.ControlTypeName != "EditControl":
        return False
    try:
        shown = bar.GetValuePattern().Value
    except Exception:
        shown = ""
    if shown and site_of_url(shown) != site:
        log.info("التبويب المفتوح ليس الموقع المطلوب")
        win.press("escape")
        return False
    win.type_text(url)
    win.press("delete")   # يحذف الإكمال التلقائي، وإلا فتح المتصفح رابطًا قديمًا يشبهه
    win.press("enter")
    return True
