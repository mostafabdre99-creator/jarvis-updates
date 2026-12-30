"""العناية بالجهاز: السطوع، والملفات المؤقتة، وبرامج بدء التشغيل، ومدة الاستخدام."""
import ctypes
import os
import stat
import sys
import time
from datetime import date, timedelta
from pathlib import Path

from backend.names import rank
from backend.registry import ToolError, tool
from tools.computer import run

DAY = 86400


def _windows_only():
    if sys.platform != "win32":
        raise ToolError("هذا متاح على Windows فقط.")


# ---------- السطوع ----------
def _monitors():
    """شاشات سطح المكتب عبر DDC/CI: (المقبض، الأدنى، الحالي، الأقصى)."""
    from ctypes import wintypes
    user, dx = ctypes.WinDLL("user32"), ctypes.WinDLL("dxva2")

    class Physical(ctypes.Structure):
        _fields_ = [("handle", wintypes.HANDLE), ("name", wintypes.WCHAR * 128)]
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.c_void_p, wintypes.LPARAM)

    def each(h, *_):
        n = wintypes.DWORD()
        if dx.GetNumberOfPhysicalMonitorsFromHMONITOR(wintypes.HANDLE(h), ctypes.byref(n)) and n.value:
            arr = (Physical * n.value)()
            if dx.GetPhysicalMonitorsFromHMONITOR(wintypes.HANDLE(h), n, arr):
                for p in arr:
                    lo, cur, hi = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
                    if dx.GetMonitorBrightness(wintypes.HANDLE(p.handle), ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)) and hi.value > lo.value:
                        found.append((p.handle, lo.value, cur.value, hi.value))
        return True
    user.EnumDisplayMonitors(None, None, proto(each), 0)
    return dx, found


_WMI = "$m=Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop; Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness -Arguments @{Timeout=1;Brightness=%d} | Out-Null"
_WMI_GET = "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop).CurrentBrightness"
_ps = lambda script: run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script])


def _target(now, action, value):
    return max(0, min(100, {"set": value, "up": now + 20, "down": now - 20}[action]))


@tool("set_brightness", "Screen brightness: set to a percent, or up/down.",
      {"action": {"type": "string", "enum": ["set", "up", "down"]}, "value": {"type": "integer", "description": "0-100 for set"}}, ["action"], timeout=25,
      say=lambda a, r, ar: f"السطوع الآن {r['brightness']} بالمئة." if ar else f"Brightness is {r['brightness']} percent.")
def set_brightness(ctx, action, value=50):
    _windows_only()
    from ctypes import wintypes
    dx, screens = _monitors()
    if screens:
        level = 0
        for h, lo, cur, hi in screens:
            level = _target(round((cur - lo) * 100 / (hi - lo)), action, value)
            dx.SetMonitorBrightness(wintypes.HANDLE(h), wintypes.DWORD(lo + round((hi - lo) * level / 100)))
        return {"brightness": level}
    try:   # شاشة محمول
        now = int(_ps(_WMI_GET).split()[0]) if action != "set" else 0
        level = _target(now, action, value)
        _ps(_WMI % level)
        return {"brightness": level}
    except (ToolError, ValueError, IndexError):
        raise ToolError("شاشتك لا تسمح بالتحكم في السطوع من البرامج. جرب تفعيل DDC/CI من قائمة الشاشة نفسها.")


# ---------- الملفات المؤقتة ----------
def temp_dirs():
    found = [os.environ.get("TEMP"), os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Temp")] if sys.platform == "win32" else [os.environ.get("TMPDIR")]
    return [Path(d) for d in dict.fromkeys(x for x in found if x) if Path(d).is_dir()]


def old_files(roots, now=None):
    """ملفات عادية لم تُمس منذ يوم. لا نتبع الروابط، ولا نخرج من المجلد."""
    limit = (now or time.time()) - DAY
    for root in roots:
        for folder, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(folder, d)) and not os.path.isjunction(os.path.join(folder, d))]
            for name in files:
                path = os.path.join(folder, name)
                try:
                    info = os.lstat(path)
                except OSError:
                    continue
                if stat.S_ISREG(info.st_mode) and max(info.st_mtime, info.st_ctime) < limit:
                    yield path, info.st_size


_plan: list[tuple[str, int]] = []


def _clean_question(ctx, args):
    _plan[:] = old_files(temp_dirs())
    if not _plan:
        return None
    return f"سأحذف نهائيًا {len(_plan)} ملفًا مؤقتًا أقدم من يوم، بحجم {_size(sum(s for _, s in _plan))}. هل أمضي؟"


def _size(n):
    return f"{n / 1024 ** 3:.1f} جيجا" if n >= 1024 ** 3 else f"{max(1, round(n / 1024 ** 2))} ميجا"


@tool("clean_temp_files", "Free disk space by deleting temporary files older than a day.", confirm=_clean_question, timeout=180,
      say=lambda a, r, ar: (f"وفرت {r['freed']}." if r["files"] else "لا توجد ملفات مؤقتة قديمة.") if ar else (f"Freed {r['freed_mb']} megabytes." if r["files"] else "There are no old temporary files."))
def clean_temp_files(ctx):
    freed = count = 0
    plan, _plan[:] = list(_plan), []   # ما وافق عليه المستخدم فقط
    for path, size in plan:
        try:
            os.unlink(path)
            freed, count = freed + size, count + 1
        except OSError:
            pass  # ملف مستخدم الآن
    return {"files": count, "freed": _size(freed), "freed_mb": round(freed / 1024 ** 2)}


# ---------- برامج بدء التشغيل ----------
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def _startup():
    import winreg
    out = []
    for hive, mine in ((winreg.HKEY_CURRENT_USER, True), (winreg.HKEY_LOCAL_MACHINE, False)):
        try:
            with winreg.OpenKey(hive, _RUN) as k:
                names = [winreg.EnumValue(k, i)[0] for i in range(winreg.QueryInfoKey(k)[1])]
        except OSError:
            continue
        for name in names:
            on = True
            try:
                with winreg.OpenKey(hive, _APPROVED) as a:
                    on = not winreg.QueryValueEx(a, name)[0][0] & 1   # بايت أول فردي = موقوف
            except OSError:
                pass
            out.append({"name": name, "enabled": on, "mine": mine})
    return out


def _find_startup(name):
    _windows_only()
    items = _startup()
    found = rank(name, [i["name"] for i in items])
    if not found or found[0][0] < 0.7:
        raise ToolError(f"لا يوجد برنامج باسم {name} في بدء التشغيل.")
    item = items[found[0][1]]
    if not item["mine"]:
        raise ToolError(f"{item['name']} مضبوط لكل المستخدمين. غيّره من Task Manager، قسم Startup apps.")
    return item


@tool("startup_apps", "List apps that start with Windows and whether each is on.")
def startup_apps(ctx):
    _windows_only()
    return {"apps": [{"name": i["name"], "on": i["enabled"]} for i in _startup()]}


@tool("set_startup_app", "Turn an app's start-with-Windows on or off.", {"name": {"type": "string"}, "on": {"type": "boolean"}}, ["name", "on"],
      confirm=lambda ctx, a: f"{'سأجعل' if a['on'] else 'سأمنع'} {_find_startup(a['name'])['name']} {'يعمل' if a['on'] else 'من العمل'} تلقائيًا مع Windows. هل أمضي؟",
      say=lambda a, r, ar: "تم." if ar else "Done.")
def set_startup_app(ctx, name, on):
    import winreg
    item = _find_startup(name)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _APPROVED) as a:
        winreg.SetValueEx(a, item["name"], 0, winreg.REG_BINARY, bytes([2 if on else 3]) + bytes(11))
    return {"name": item["name"], "on": on}


# ---------- مدة الاستخدام ----------
@tool("app_usage", "How long the user spent in each app on a day.", {"day": {"type": "string", "description": "today, yesterday or YYYY-MM-DD"}})
def app_usage(ctx, day="today"):
    _windows_only()
    when = {"today": date.today(), "yesterday": date.today() - timedelta(1)}.get(day)
    try:
        when = when or date.fromisoformat(day)
    except ValueError:
        raise ToolError("التاريخ بصيغة YYYY-MM-DD.")
    rows = ctx.db.all("SELECT app, seconds FROM app_usage WHERE day=? ORDER BY seconds DESC LIMIT 8", when.isoformat())
    if not rows:
        raise ToolError("لا يوجد تسجيل لهذا اليوم. بدأت أسجل من وقت تثبيت هذه النسخة.")
    return {"day": when.isoformat(), "apps": [{"app": r["app"], "minutes": round(r["seconds"] / 60)} for r in rows]}
