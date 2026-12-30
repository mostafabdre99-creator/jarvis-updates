"""يجمع مجلد البرنامج: Electron + Python لـ Windows + المكتبات + المشروع.

python desktop/assemble.py <electron-win32-x64.zip> <python-windows-dir> <out-dir>   (out-dir يجب ألا يكون موجودًا)
"""
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from manifest import build_manifest

ROOT = Path(__file__).resolve().parent.parent
electron, py, out = Path(sys.argv[1]), Path(sys.argv[2]).resolve(), Path(sys.argv[3])
out.mkdir(parents=True)

with zipfile.ZipFile(electron) as z:
    for name in z.namelist():
        if name == "resources/default_app.asar" or (name.startswith("locales/") and name not in ("locales/ar.pak", "locales/en-US.pak")):
            continue
        z.extract(name, out)
(out / "electron.exe").rename(out / "Jarvis.exe")

res = out / "resources"
(res / "app").mkdir(parents=True)
for f in ("boot.js", "updater.js", "main.js", "env.js", "preload.js", "main-preload.js", "pill-preload.js", "settings.html", "settings.js", "update.html", "update.js", "package.json", "icon.png", "icon-tray.png"):
    shutil.copy(ROOT / "desktop" / f, res / "app")
shutil.copytree(ROOT / "desktop/ui", res / "app/ui")
skip = shutil.ignore_patterns("__pycache__", "*.pyc")
for d in ("backend", "tools", "prompts", "frontend", "config", "models"):
    shutil.copytree(ROOT / d, res / "server" / d, ignore=skip)
for f in ("run.py", ".env.example", "THIRD_PARTY.md"):
    shutil.copy(ROOT / f, res / "server")

UNUSED = {"python", "tcl", "include", "libs", "Scripts", "Lib/test", "Lib/idlelib", "Lib/tkinter", "Lib/turtledemo", "Lib/ensurepip", "Lib/site-packages"}


def ignore(folder, names):
    rel = Path(folder).relative_to(py)
    return [n for n in names if (rel / n).as_posix() in UNUSED or n == "__pycache__"
            or (rel.as_posix() == "DLLs" and n.lower().startswith(("tcl", "tk", "_tkinter", "_test")))]


shutil.copytree(py, res / "python", ignore=ignore)
# علامات البيئة تُقيَّم على جهاز البناء، فنزيلها لأن الهدف هو Windows
reqs = [line.split(";")[0].strip() for line in (ROOT / "requirements.txt").read_text().splitlines()
        if line.strip() and ">= \"3.14\"" not in line]
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-compile", "--only-binary=:all:", "--platform", "win_amd64",
                "--python-version", "3.13", "--implementation", "cp", "--target", str(res / "python/Lib/site-packages"),
                *reqs, "comtypes", "colorama"], check=True)

# ما لا يحتاجه التشغيل: يصغّر المثبّت وعدد ملفات التحديث
site = res / "python/Lib/site-packages"
for f in sorted(site.rglob("*"), reverse=True):
    rel = f.relative_to(site)
    parts = rel.parts
    heavy = parts[0] in ("numpy", "onnxruntime") and (
        {"tests", "f2py", "distutils", "testing", "_pyinstaller", "doc", "typing", "transformers", "tools", "quantization", "datasets", "backend"} & set(parts[1:-1])
        or f.suffix in (".pyi", ".h", ".c", ".lib", ".a", ".cu", ".pxd", ".md", ".whl"))
    heavy = heavy or (parts[0] in ("icalendar", "recurring_ical_events", "x_wr_timezone") and {"tests", "test", "fuzzing"} & set(parts[1:-1]))
    unused = f.suffix == ".whl" or parts[0].split("-")[0] in ("bin", "google", "protobuf", "flatbuffers", "sympy", "mpmath", "coloredlogs", "humanfriendly", "pyreadline3")
    if f.is_file() and (heavy or unused):
        f.unlink()
    elif f.is_dir() and not any(f.iterdir()):
        f.rmdir()

if (ROOT / "desktop/update-source.json").exists():
    shutil.copy(ROOT / "desktop/update-source.json", res / "app")
version = json.loads((ROOT / "desktop/package.json").read_text())["version"]
(res / "installed.json").write_text(json.dumps(build_manifest(res, version)), encoding="utf-8")
