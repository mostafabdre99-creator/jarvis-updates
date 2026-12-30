"""البحث في أسماء الملفات والمجلدات على كل الأقراص، وفتح نتيجة برقمها."""
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from backend import apps as apps_module
from backend import results
from backend.fileindex import KINDS, SAFE
from backend.registry import ToolError, tool

RUNNABLE = {".exe", ".msi"}


def open_path(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _day(ctx, text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=ctx.settings.tz)
    except ValueError:
        raise ToolError("التاريخ بصيغة YYYY-MM-DD.")


def _say(args, r, ar):
    if r.get("opened"):
        return f"فتحت {r['opened']}." if ar else f"Opened {r['opened']}."
    found = r["list"]
    if not found:
        return None
    if len(found) == 1:
        return f"وجدت {found[0]['name']} في {found[0]['where']}. هل أفتحه؟" if ar else f"Found {found[0]['name']} in {found[0]['where']}. Open it?"
    return f"وجدت {len(found)} نتائج، أولها {found[0]['name']}. أي رقم أفتح؟" if ar else f"Found {len(found)}. The first is {found[0]['name']}. Which number?"


@tool("find_files", "Search file and folder names on all drives. Empty query with kind/dates lists the most recent.",
      {"query": {"type": "string", "description": "words from the name, not 'file' or 'folder'"},
       "kind": {"type": "string", "enum": [*KINDS, "folder"]},
       "from_date": {"type": "string", "description": "YYYY-MM-DD"}, "to_date": {"type": "string", "description": "YYYY-MM-DD inclusive"},
       "open": {"type": "boolean", "description": "user asked to open it, not only find it"}}, say=_say, timeout=30)
def find_files(ctx, query="", kind=None, from_date="", to_date="", open=False):
    if not ctx.files or not ctx.files.ready:
        raise ToolError("ما زلت أفهرس ملفاتك لأول مرة. جرب بعد دقيقتين.")
    if from_date or not query:
        ctx.files.refresh_recent()
    since = _day(ctx, from_date).timestamp() if from_date else None
    until = (_day(ctx, to_date) + timedelta(days=1)).timestamp() if to_date else None
    found = ctx.files.search(query, kind, since, until)
    if not found and not from_date:
        ctx.files.refresh_recent()
        found = ctx.files.search(query, kind, since, until)
    if not found:
        raise ToolError("لم أجد ملفًا بهذا الاسم.")
    shown = results.show([results.Item(f["name"], "file", f["path"], Path(f["path"]).parent.name or f["path"][:3],
                                       Path(f["name"]).suffix.lower() in RUNNABLE) for f in found])
    if open and len(found) == 1 and (found[0]["dir"] or Path(found[0]["name"]).suffix.lower() in SAFE):
        open_path(Path(found[0]["path"]))
        return {"opened": found[0]["name"]}
    return {"list": shown}


FOLDERS = {"desktop": "سطح المكتب", "documents": "المستندات", "downloads": "التنزيلات", "pictures": "الصور", "videos": "الفيديو", "music": "الموسيقى"}


def user_folder(name):
    """مكان المجلد الحقيقي، حتى لو نقله OneDrive أو المستخدم."""
    if sys.platform == "win32":
        import winreg
        value = {"desktop": "Desktop", "documents": "Personal", "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
                 "pictures": "My Pictures", "videos": "My Video", "music": "My Music"}[name]
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                return Path(os.path.expandvars(winreg.QueryValueEx(k, value)[0]))
        except OSError:
            pass
    return Path.home() / name.capitalize()


def _move_question(ctx, a):
    return f"سأنقل {_item(a['number']).label} إلى {FOLDERS[a['folder']]}. هل أمضي؟"


@tool("move_file", "Move item N from the last file list into one of the user's folders.",
      {"number": {"type": "integer"}, "folder": {"type": "string", "enum": list(FOLDERS)}}, ["number", "folder"], confirm=_move_question, timeout=120,
      say=lambda a, r, ar: f"نقلته إلى {FOLDERS[a['folder']]}." if ar else f"Moved it to {a['folder']}.")
def move_file(ctx, number, folder):
    x = _item(number)
    if x.kind != "file":
        raise ToolError("هذا ليس ملفًا.")
    source, target = Path(x.target), user_folder(folder) / Path(x.target).name
    if not source.exists():
        raise ToolError("الملف لم يعد في مكانه.")
    if target.exists():
        raise ToolError("يوجد ملف بنفس الاسم هناك، فلم أنقله.")
    try:
        shutil.move(source, target)
    except OSError:
        raise ToolError("لم أستطع نقله. قد يكون مفتوحًا في برنامج آخر.")
    x.target = str(target)
    return {"moved": x.label, "to": folder}


def _item(number):
    if not 1 <= number <= len(results.last):
        raise ToolError("لا توجد نتيجة بهذا الرقم. ابحث أولًا.")
    return results.last[number - 1]


def _confirm(ctx, args):
    x = _item(args["number"])
    if x.loose and not args.get("show_folder") and not apps_module.trusted(ctx.db, x.target):
        return f"{x.label} ملف تشغيل، ومكانه {x.target}. هل أشغله؟"
    return None


@tool("open_number", "Open item N from the last list shown to the user (الأول، التاني...), or show its folder.",
      {"number": {"type": "integer"}, "show_folder": {"type": "boolean"}}, ["number"], confirm=_confirm,
      say=lambda a, r, ar: f"فتحت {r['opened']}." if ar else f"Opened {r['opened']}.")
def open_number(ctx, number, show_folder=False):
    x = _item(number)
    if x.kind == "app":
        apps_module.launch(x.target)
        apps_module.note_use(ctx.db, x.target)
        return {"opened": x.label}
    path = Path(x.target)
    if not path.exists():
        raise ToolError("الملف لم يعد في مكانه.")
    if show_folder:
        open_path(path.parent)
        return {"opened": f"مجلد {path.parent.name}"}
    ext = path.suffix.lower()
    if not path.is_dir() and ext not in SAFE | RUNNABLE:
        raise ToolError("لا أفتح هذا النوع من الملفات. يمكنني إظهاره في مجلده.")
    apps_module.launch(str(path)) if ext == ".exe" else open_path(path)
    if x.loose:
        apps_module.trust(ctx.db, x.target)
    return {"opened": x.label}
