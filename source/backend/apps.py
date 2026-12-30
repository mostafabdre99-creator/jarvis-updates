"""فهرس البرامج والألعاب المثبتة: قائمة Start، وسطح المكتب، وSteam، وEpic، ومجلدات الألعاب على كل الأقراص.

لا يُشغَّل إلا ما في هذا الفهرس. النموذج يعطي اسمًا فقط، ولا يستطيع تمرير مسار أو أمر.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .names import rank

log = logging.getLogger("jarvis.apps")
SKIP = re.compile(r"uninstall|unins\d|remove|readme|read me|manual|documentation|\bhelp\b|website|web site|release notes|license|changelog|"
                  r"redistributable|\bsdk\b|repair|crash|report|updater?\b|إزالة|الغاء تثبيت", re.I)
LOOSE_SKIP = re.compile(r"unins|setup|install|crash|report|redist|vc_?red|dxsetup|dotnet|helper|update|patch|config|settings|server|editor|"
                        r"launcherhelper|cef|webhelper|benchmark|tool|7z|python|node|java|ffmpeg|prereq|easyanticheat|battleye|be(service|client)", re.I)


@dataclass(frozen=True)
class App:
    name: str
    target: str
    source: str       # start | shortcut | steam | epic | loose

    @property
    def loose(self) -> bool:
        return self.source == "loose"


def _try(fn, *args) -> list[App]:
    """مصدر واحد متعطل لا يُسقط بقية الفهرس."""
    try:
        return fn(*args)
    except Exception as e:
        log.warning("تعذر فحص مصدر برامج (%s: %s)", fn.__name__, type(e).__name__)
        return []


def _depth(path, root) -> int:
    return len(str(path)[len(str(root)):].replace("\\", "/").strip("/").split("/")) if len(str(path)) > len(str(root)) else 0


def _shortcuts(folder: Path) -> list[App]:
    out = []
    if folder.is_dir():
        for root, dirs, files in os.walk(folder):
            for f in files:
                p = Path(root) / f
                if p.suffix.lower() in (".lnk", ".url", ".appref-ms") and not SKIP.search(p.stem):
                    out.append(App(re.sub(r"\s*-\s*(shortcut|اختصار)$", "", p.stem, flags=re.I), str(p), "shortcut"))
            if _depth(root, folder) >= 4:
                dirs.clear()
    return out


def parse_steam(steam: Path) -> list[App]:
    libs = {steam}
    try:
        text = (steam / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        libs |= {Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', text)}
    except OSError:
        pass
    out = []
    for lib in libs:
        for f in (lib / "steamapps").glob("appmanifest_*.acf"):
            text = f.read_text(encoding="utf-8", errors="replace")
            appid, name = re.search(r'"appid"\s+"(\d+)"', text), re.search(r'"name"\s+"([^"]+)"', text)
            if appid and name and not SKIP.search(name[1]) and "steamworks" not in name[1].lower():
                out.append(App(name[1], f"steam://rungameid/{appid[1]}", "steam"))
    return out


def parse_epic(folder: Path) -> list[App]:
    out = []
    for f in folder.glob("*.item"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            ids = [d["CatalogNamespace"], d["CatalogItemId"], d["AppName"]]
        except (OSError, ValueError, KeyError):
            continue
        if all(re.fullmatch(r"[\w-]+", x) for x in ids) and d.get("DisplayName") and d.get("bIsApplication", True):
            out.append(App(d["DisplayName"], f"com.epicgames.launcher://apps/{'%3A'.join(ids)}?action=launch&silent=true", "epic"))
    return out


def _start_apps() -> list[App]:
    """كل ما يظهر في قائمة Start، بما فيه تطبيقات Microsoft Store وXbox."""
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
           "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"]
    try:
        raw = subprocess.run(cmd, capture_output=True, timeout=40, creationflags=0x08000000).stdout
        items = json.loads(raw.decode("utf-8", "replace") or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    items = items if isinstance(items, list) else [items]
    return [App(i["Name"], "shell:AppsFolder\\" + i["AppID"], "start") for i in items
            if i.get("Name") and i.get("AppID") and not SKIP.search(i["Name"]) and not i["AppID"].lower().startswith("http")]


def loose_games(root: Path, stop: float) -> list[App]:
    """ألعاب منسوخة دون تثبيت: ملف التشغيل الأكبر في كل مجلد، على الأقراص غير قرص النظام."""
    out = []
    skip = {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin", "system volume information", "steamapps", "node_modules", "windowsapps", "epic games"}
    for folder, dirs, files in os.walk(root):
        depth = _depth(folder, root)
        dirs[:] = [] if depth >= 4 else [d for d in dirs if d.lower() not in skip and not d.startswith((".", "$"))]
        exes = [Path(folder) / f for f in files if f.lower().endswith(".exe") and not LOOSE_SKIP.search(f)]
        if exes and depth:
            try:
                exe = max(exes, key=lambda p: p.stat().st_size)
            except OSError:
                continue
            parent = Path(folder).name
            generic = re.fullmatch(r"(?i)(bin|binaries|win64|win32|x64|x86|game|release|shipping)", parent)
            out.append(App((Path(folder).parent.name if generic else parent), str(exe), "loose"))
        if time.monotonic() > stop:
            break
    return out


def _windows_apps() -> list[App]:
    env = os.environ.get
    out = _try(_start_apps)
    for base in (env("APPDATA"), env("PROGRAMDATA")):
        if base:
            out += _try(_shortcuts, Path(base) / "Microsoft/Windows/Start Menu/Programs")
    home = Path.home()
    for desk in [home / "Desktop", *home.glob("OneDrive*/Desktop"), Path(env("PUBLIC") or home) / "Desktop"]:
        out += _try(_shortcuts, desk)
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            out = _try(parse_steam, Path(winreg.QueryValueEx(k, "SteamPath")[0])) + out
    except OSError:
        pass
    out = _try(parse_epic, Path(env("PROGRAMDATA") or "C:/ProgramData") / "Epic/EpicGamesLauncher/Data/Manifests") + out
    import psutil
    system = (env("SystemDrive") or "C:").upper()
    for part in psutil.disk_partitions(all=False):
        if "fixed" in part.opts and not part.mountpoint.upper().startswith(system):
            out += _try(loose_games, Path(part.mountpoint), time.monotonic() + 60)
    return out


def _other_apps() -> list[App]:
    if sys.platform == "darwin":
        return [App(p.stem, str(p), "shortcut") for p in Path("/Applications").glob("*.app")]
    out = []
    for f in Path("/usr/share/applications").glob("*.desktop"):
        m = re.search(r"^Name=(.+)$", f.read_text(encoding="utf-8", errors="replace"), re.M)
        if m:
            out.append(App(m[1], f.stem, "shortcut"))
    return out


class AppIndex:
    def __init__(self, home: Path):
        self.file = home / "apps.json"
        self.apps: list[App] = []
        self.built = 0.0
        self._lock = threading.Lock()
        try:
            self.apps = [App(**a) for a in json.loads(self.file.read_text(encoding="utf-8"))]
        except (OSError, ValueError, TypeError):
            pass

    def build(self) -> None:
        if not self._lock.acquire(blocking=False):
            return
        try:
            found = _windows_apps() if sys.platform == "win32" else _other_apps()
            order = {"steam": 0, "epic": 1, "start": 2, "shortcut": 3, "loose": 4}
            best: dict[str, App] = {}
            for a in sorted(found, key=lambda a: order[a.source]):
                best.setdefault(re.sub(r"\W+", "", a.name.lower()), a)
            self.apps, self.built = list(best.values()), time.monotonic()
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps([asdict(a) for a in self.apps], ensure_ascii=False), encoding="utf-8")
            log.info("فهرس البرامج: %d", len(self.apps))
        except Exception:
            log.exception("تعذر بناء فهرس البرامج")
        finally:
            self._lock.release()

    def find(self, query: str) -> list[tuple[float, App]]:
        return [(s, self.apps[i]) for s, i in rank(query, [a.name for a in self.apps])[:6]]

    def vocabulary(self, limit: int = 260) -> str:
        """أسماء الألعاب والبرامج، تُعطى لنموذج الكلام كي يتعرف عليها."""
        first = sorted(self.apps, key=lambda a: a.source not in ("steam", "epic", "loose"))
        out = ""
        for a in first:
            if len(a.name) <= 28 and len(out) + len(a.name) < limit:
                out += a.name + "، "
        return out


def _stamp(target: str) -> str:
    try:
        info = os.stat(target)
        return f"{info.st_size}-{int(info.st_mtime)}"
    except OSError:
        return ""


def trusted(db, target: str) -> bool:
    """ملف تشغيل وافق عليه المستخدم من قبل ولم يتغير منذ ذلك."""
    row = db.one("SELECT value FROM meta WHERE key=?", f"trusted:{target.lower()}") if db else None
    return bool(row and row["value"] and row["value"] == _stamp(target))


def trust(db, target: str) -> None:
    if db and (stamp := _stamp(target)):
        db.run("INSERT OR REPLACE INTO meta VALUES(?,?)", f"trusted:{target.lower()}", stamp)


def used(db, target: str) -> int:
    row = db.one("SELECT value FROM meta WHERE key=?", f"used:{target.lower()}") if db else None
    return int(row["value"]) if row else 0


def note_use(db, target: str) -> None:
    if db:
        db.run("INSERT OR REPLACE INTO meta VALUES(?,?)", f"used:{target.lower()}", str(used(db, target) + 1))


def launch(target: str) -> None:
    if sys.platform == "win32":
        if target.startswith("shell:AppsFolder\\"):
            subprocess.Popen(["explorer.exe", target])
        elif target.lower().endswith(".exe"):
            os.startfile(target, cwd=str(Path(target).parent))  # كثير من الألعاب تتوقع أن تبدأ من مجلدها
        else:
            os.startfile(target)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["gtk-launch", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
