"""فتح البرامج والألعاب والمواقع، وإغلاق النوافذ.

النموذج يعطي اسمًا فقط. البرامج من الفهرس المحلي، والمواقع من config/launcher.json، وما عداها يفتح نتائج بحث لا رابطًا.
"""
import sys

from backend import apps as apps_module
from backend import results, tabs, web
from backend.names import rank
from backend.registry import ToolError, tool
from backend.text import normalize

SURE, CLOSE = 0.85, 0.05


def pick(ctx, name):
    """(برنامج واحد مؤكد، أو None) و(قائمة المرشحين إن التبس الأمر)."""
    found = ctx.apps.find(name) if ctx.apps else []
    if not found:
        return None, []
    top = found[0][0]
    near = [a for s, a in found if s >= max(0.7, top - CLOSE)]
    if top >= SURE and (len(near) == 1 or top >= 0.995 or top - found[1][0] >= CLOSE):
        return found[0][1], []
    if top >= SURE:   # أكثر من واحد يشبه الاسم: ما اعتاد فتحه أولى من سؤاله كل مرة
        counts = sorted(((apps_module.used(ctx.db, a.target), i) for i, a in enumerate(near)), reverse=True)
        if counts[0][0] > counts[1][0]:
            return near[counts[0][1]], []
    return None, near[:4]


def visit(site, url, browser, new_tab, navigate=True):
    """يستخدم تبويب الموقع المفتوح إن وُجد، وإلا يفتح تبويبًا جديدًا."""
    if not new_tab:
        try:
            if tabs.reuse(site, url, browser, navigate):
                return True
        except Exception:
            tabs.log.warning("تعذر استخدام التبويب المفتوح، أفتح تبويبًا جديدًا", exc_info=True)
    web.open_url(url, browser)
    return False


def _confirm(ctx, args):
    if args.get("site") or args.get("search"):
        return None
    app, _ = pick(ctx, args["name"])
    if app and app.loose and not apps_module.trusted(ctx.db, app.target):
        return f"{app.name} ملف تشغيل غير مثبت كبرنامج، ومكانه {app.target}. هل أشغله؟"
    return None


def _say(args, r, ar):
    if "choices" in r:
        names = [c["name"] for c in r["choices"]]
        return ("تقصد " + "، أم ".join(names) + "؟") if ar else "Did you mean " + ", or ".join(names) + "?"
    if r.get("searched"):
        return "فتحت لك نتائج البحث." if ar else "Here are the results."
    return f"فتحت {r['opened']}." if ar else f"Opening {r['opened']}."


@tool("open_item", "Open an installed app or game, a website, or show search results in the browser. Speech-to-text may misspell names: pass the real "
      "English name when you recognise it (ماين كرفت -> Minecraft).",
      {"name": {"type": "string", "description": "app, game or site name"},
       "site": {"type": "boolean", "description": "true for a website"},
       "new_tab": {"type": "boolean", "description": "true only if the user asked for a new tab or page"},
       "search": {"type": "string", "description": "text to search on that site, or on Google if name is a browser"},
       "browser": {"type": "string", "enum": ["brave", "chrome", "edge", "firefox"], "description": "only if the user named one"}},
      ["name"], confirm=_confirm, say=_say)
def open_item(ctx, name, site=False, search="", browser=None, new_tab=False):
    key = normalize(name)
    known, as_browser = web.SITE_NAMES.get(key), web.BROWSER_NAMES.get(key)
    if search:
        target = known if known and "search" in web.SITES[known] else None
        url = web.search_url(search if target or not known or as_browser else f"{name} {search}", target)
        same = visit(target or "google", url, browser or as_browser, new_tab)
        return {"searched": search, "on": target or "google", "same_tab": same}
    app, choices = (None, []) if site else pick(ctx, name)
    if known and (site or not app):
        same = visit(known, web.SITES[known]["url"], browser, new_tab, navigate=False)
        return {"opened": name, "kind": "site", "same_tab": same}
    if as_browser and web.open_browser(as_browser):
        return {"opened": name, "kind": "app"}
    if app:
        try:
            apps_module.launch(app.target)
            apps_module.note_use(ctx.db, app.target)
            if app.loose:
                apps_module.trust(ctx.db, app.target)   # وافق عليه الآن، فلا نسأل عنه كل مرة
        except OSError:
            raise ToolError(f"تعذر تشغيل {app.name}.")
        return {"opened": app.name, "kind": "app"}
    if choices:
        return {"choices": results.show([results.Item(a.name, "app", a.target, loose=a.loose) for a in choices])}
    if site or browser:
        web.open_url(web.search_url(name), browser)
        return {"searched": name, "on": "google", "note": "الموقع غير معروف، ففُتحت نتائج البحث عنه."}
    raise ToolError(f"لم أجد برنامجًا أو لعبة باسم {name} على هذا الجهاز.")


PAGE = {normalize(x) for x in ("tab", "page", "الصفحة", "صفحة", "التبويب", "التاب", "الصفحة دي", "الموقع")}
_OURS = ("explorer", "jarvis", "textinputhost", "applicationframehost")


def _windows():
    from backend import win
    return [w for w in win.windows() if w.exe not in _OURS or w.title not in ("Program Manager", "Jarvis")]


def find_window(name, wins=None):
    """(النافذة، هل المقصود صفحة داخل متصفح؟) أو None."""
    wins = _windows() if wins is None else wins
    key = normalize(name)
    browsers = [w for w in wins if w.exe in tabs.EXES and not w.minimized]
    if key in PAGE:
        return (browsers[0], True) if browsers else None
    if site := web.SITE_NAMES.get(key):
        if w := next((w for w in browsers if tabs.site_of_title(w.title) == site), None):
            return w, True
    best = {}
    for source in ("title", "exe"):
        for score, i in rank(name, [getattr(w, source) for w in wins]):
            if score >= 0.8 and score > best.get(i, (0, ""))[0]:
                best[i] = score, source
    if not best:
        return None
    i = max(best, key=lambda k: best[k][0])
    asked_browser = web.BROWSER_NAMES.get(key) is not None
    return wins[i], wins[i].exe in tabs.EXES and not asked_browser


@tool("close_app", "Close a running app or game politely, or a website's tab, or the current browser tab (name='tab').", {"name": {"type": "string"}}, ["name"],
      say=lambda a, r, ar: f"أغلقت {r['closed']}." if ar else f"Closed {r['closed']}.")
def close_app(ctx, name):
    if sys.platform != "win32":
        raise ToolError("إغلاق البرامج متاح على Windows فقط.")
    from backend import win
    found = find_window(name)
    site = web.SITE_NAMES.get(normalize(name))
    if not found and site and tabs.reuse(site, web.SITES[site]["url"], None, False):
        found = find_window(name)   # كان في تبويب خلفي، وصار أمامنا
    if not found:
        raise ToolError(f"لا أرى نافذة مفتوحة باسم {name}.")
    w, page = found
    if page:   # صفحة واحدة، لا المتصفح كله بكل ما فيه
        if not win.focus(w.hwnd) or win.title(w.hwnd) != w.title:
            raise ToolError("لم أستطع الوصول إلى الصفحة لأغلقها.")
        win.press("ctrl+w")
        return {"closed": name if normalize(name) not in PAGE else "الصفحة" if ctx.language == "ar" else "the page"}
    win.user32.PostMessageW(w.hwnd, 0x0010, 0, 0)  # WM_CLOSE: كأن المستخدم ضغط ×
    return {"closed": name if len(name) < 40 else w.title[:40]}
