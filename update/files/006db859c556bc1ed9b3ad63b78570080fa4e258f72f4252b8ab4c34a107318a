"""فهرس أسماء الملفات على كل الأقراص، في قاعدة محلية منفصلة. الأسماء والتواريخ فقط، دون قراءة المحتوى."""
from __future__ import annotations

import logging
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path

from .names import skeleton
from .text import normalize

log = logging.getLogger("jarvis.files")
SKIP = {"windows", "program files", "program files (x86)", "programdata", "appdata", "$recycle.bin", "system volume information", "node_modules",
        "__pycache__", "site-packages", "venv", ".venv", "windowsapps", "steamapps", "recovery", "perflogs", "msocache", "$windows.~bt", "onedrivetemp"}
KINDS = {
    "document": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".epub"},
    "spreadsheet": {".xls", ".xlsx", ".csv", ".ods"}, "presentation": {".ppt", ".pptx", ".odp"},
    "image": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".heic", ".tif", ".tiff", ".psd"},
    "audio": {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"}, "video": {".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv"},
    "archive": {".zip", ".rar", ".7z", ".iso"}, "program": {".exe", ".msi"},
}
SAFE = set().union(*(v for k, v in KINDS.items() if k != "program"))
REFRESH = 6 * 3600


def roots() -> list[Path]:
    home = Path.home()
    first = [home / n for n in ("Desktop", "Downloads", "Documents", "Pictures", "Videos", "Music")] + list(home.glob("OneDrive*"))
    out = [p for p in first if p.is_dir()]
    if sys.platform == "win32":
        import psutil
        system = (os.environ.get("SystemDrive") or "C:").upper()
        for part in psutil.disk_partitions(all=False):
            if "fixed" in part.opts:
                m = Path(part.mountpoint)
                out.append(home if part.mountpoint.upper().startswith(system) else m)
    return out


class FileIndex:
    def __init__(self, home: Path):
        home.mkdir(parents=True, exist_ok=True)
        self.path = home / "files.db"
        self._lock = threading.Lock()
        self.ready = False
        with self._con() as c:
            c.executescript("CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, name TEXT, norm TEXT, skel TEXT, ext TEXT, mtime REAL, dir INTEGER, seen INTEGER);"
                            "CREATE INDEX IF NOT EXISTS m ON files(mtime);")
            self.ready = c.execute("SELECT 1 FROM files LIMIT 1").fetchone() is not None

    def _con(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=20)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=OFF")
        return c

    def build(self, where: list[Path] | None = None, limit: int = 1_500_000) -> None:
        if not self._lock.acquire(blocking=False):
            return
        start, stamp, n, rows = time.monotonic(), int(time.time()), 0, []
        try:
            con = self._con()

            def flush():
                con.executemany("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?,?,?)", rows)
                con.commit()
                rows.clear()
                time.sleep(0.01)  # لا نزاحم بقية الجهاز
            done: set[str] = set()
            for root in where or roots():
                stack = [str(root)]
                while stack and n < limit:
                    folder = stack.pop()
                    if folder.lower() in done:
                        continue
                    done.add(folder.lower())
                    try:
                        entries = list(os.scandir(folder))
                    except OSError:
                        continue
                    for e in entries:
                        if e.name.startswith((".", "~$", "$")) or e.name.lower() in SKIP:
                            continue
                        try:
                            is_dir = e.is_dir(follow_symlinks=False)
                            mtime = e.stat(follow_symlinks=False).st_mtime
                        except OSError:
                            continue
                        if is_dir:
                            stack.append(e.path)
                        stem = e.name if is_dir else os.path.splitext(e.name)[0]
                        rows.append((e.path, e.name, normalize(stem.replace("_", " ")), skeleton(stem), "" if is_dir else os.path.splitext(e.name)[1].lower(), mtime, int(is_dir), stamp))
                        n += 1
                        if len(rows) >= 2000:
                            flush()
            flush()
            if not where:
                con.execute("DELETE FROM files WHERE seen<>?", (stamp,))
                con.commit()
            con.close()
            self.ready = True
            log.info("فهرس الملفات: %d خلال %.0f ث", n, time.monotonic() - start)
        except Exception:
            log.exception("تعذر بناء فهرس الملفات")
        finally:
            self._lock.release()

    def search(self, query: str = "", kind: str | None = None, since: float | None = None, until: float | None = None, limit: int = 8) -> list[dict]:
        base, args = [], []
        if kind == "folder":
            base.append("dir=1")
        elif kind:
            base.append(f"ext IN ({','.join('?' * len(KINDS[kind]))})")
            args += sorted(KINDS[kind])
        if since:
            base.append("mtime>=?")
            args.append(since)
        if until:
            base.append("mtime<?")
            args.append(until)
        words = [w for w in normalize(query).split() if w not in ("ملف", "فولدر", "مجلد", "صوره", "فيديو", "اسمه", "اسمها", "بتاع", "بتاعي", "file", "folder", "the", "my")]
        words = [w[2:] if w.startswith("ال") and len(w) > 4 else w for w in words]
        tries = [("norm", words)]
        skel = [s for s in (skeleton(w) for w in words) if len(s) >= 2]
        if skel and len(skel) == len(words):
            tries.append(("skel", skel))
        con = self._con()
        try:
            for column, parts in tries if words else [("norm", [])]:
                cond = base + [f"{column} LIKE ? ESCAPE '\\'" for _ in parts]
                like = ["%" + p.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for p in parts]
                sql = "SELECT path,name,mtime,dir FROM files" + (" WHERE " + " AND ".join(cond) if cond else "") + \
                      f" ORDER BY {'length(name),' if parts and column == 'skel' else ''} mtime DESC LIMIT 60"
                hits = [r for r in con.execute(sql, args + like) if os.path.exists(r[0])]
                if hits:
                    return [{"path": p, "name": n, "mtime": m, "dir": bool(d)} for p, n, m, d in hits[:limit]]
        finally:
            con.close()
        return []

    def refresh_recent(self) -> None:
        """يلتقط ما نزل للتو، قبل البحث عن الأحدث."""
        home = Path.home()
        self.build([p for p in (home / "Downloads", home / "Desktop") if p.is_dir()], 20000)
