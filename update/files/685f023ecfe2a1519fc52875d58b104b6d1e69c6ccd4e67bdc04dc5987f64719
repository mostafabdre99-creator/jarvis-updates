"""البحث في ملفات المستخدم بالاسم وفتحها. لا يقرأ المحتوى، ولا يفتح ملفات تنفيذية."""
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from backend.registry import ToolError, tool
from backend.text import normalize

FOLDERS = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos")
KINDS = {
    "document": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".epub"},
    "spreadsheet": {".xls", ".xlsx", ".csv", ".ods"}, "presentation": {".ppt", ".pptx", ".odp"},
    "image": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".heic", ".tif", ".tiff", ".psd"},
    "audio": {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"}, "video": {".mp4", ".mkv", ".mov", ".avi", ".webm"},
    "archive": {".zip", ".rar", ".7z"},
}
OPENABLE = set().union(*KINDS.values())
SKIP = {"node_modules", "appdata", "$recycle.bin", "__pycache__", "venv", "site-packages"}
_last: dict[int, Path] = {}


def roots() -> list[Path]:
    home = Path.home()
    out = [home / f for f in FOLDERS] + [p / f for p in home.glob("OneDrive*") for f in FOLDERS]
    return [p for p in out if p.is_dir()]


def open_path(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def find(query: str, kind: str | None) -> list[Path]:
    words, stop, hits = normalize(query).split(), time.monotonic() + 6, []
    for root in roots():
        for folder, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP]
            for name in names:
                ext = Path(name).suffix.lower()
                if name.startswith((".", "~$")) or (kind and ext not in KINDS[kind]):
                    continue
                n = normalize(name)
                got = sum(w in n for w in words)
                if got == len(words):
                    path = Path(folder) / name
                    try:
                        hits.append((path.stat().st_mtime, path))
                    except OSError:
                        pass
            if time.monotonic() > stop:
                break
    seen, out = set(), []
    for _, p in sorted(hits, key=lambda h: h[0], reverse=True):
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


@tool("files", "ملفات المستخدم في سطح المكتب والمستندات والتنزيلات والصور والموسيقى والفيديو: بحث بالاسم، أو فتح نتيجة برقمها. مع نص فارغ يعرض الأحدث.",
      {"action": {"type": "string", "enum": ["search", "open", "show_in_folder"]},
       "query": {"type": "string", "description": "كلمات من اسم الملف"},
       "kind": {"type": "string", "enum": list(KINDS)},
       "id": {"type": "integer", "description": "رقم النتيجة من آخر بحث"}}, ["action"])
def files(ctx, action, query="", kind=None, id=None):
    if action == "search":
        found = find(query, kind)
        _last.clear()
        _last.update({i: p for i, p in enumerate(found[:8], 1)})
        return {"total": len(found), "results": [
            {"id": i, "name": p.name, "folder": p.parent.name,
             "modified": datetime.fromtimestamp(p.stat().st_mtime, ctx.settings.tz).strftime("%Y-%m-%d")} for i, p in _last.items()]}
    path = _last.get(id)
    if not path or not path.exists():
        raise ToolError("ابحث عن الملف أولًا، ثم استخدم رقمه من النتائج.")
    if action == "show_in_folder":
        open_path(path.parent)
        return {"opened_folder": path.parent.name}
    if path.suffix.lower() not in OPENABLE:
        raise ToolError("لا أفتح هذا النوع من الملفات. يمكنني إظهاره في مجلده.")
    open_path(path)
    return {"opened": path.name}
