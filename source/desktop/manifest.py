"""قائمة ملفات النسخة وبصماتها، ونشر تحديث في مجلد التحديثات.

python desktop/manifest.py publish <resources-dir> <updates-dir> <base-installed.json> "ملاحظات النسخة"
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOTS = ("app", "server", "python", "models")


def build_manifest(resources: Path, version: str, notes: str = "") -> dict:
    files = {}
    for root in ROOTS:
        for f in sorted((resources / root).rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                data = f.read_bytes()
                files[f.relative_to(resources).as_posix()] = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
    return {"version": version, "notes": notes, "files": files}


def publish(resources: Path, updates: Path, base: Path, notes: str) -> None:
    version = json.loads((resources / "app/package.json").read_text())["version"]
    manifest = build_manifest(resources, version, notes)
    have = json.loads(base.read_text(encoding="utf-8"))["files"]  # ما في المثبّت الأول لا يحتاج رفعًا
    (updates / "files").mkdir(parents=True, exist_ok=True)
    added = 0
    for rel, f in manifest["files"].items():
        target = updates / "files" / f["sha256"]
        if have.get(rel, {}).get("sha256") != f["sha256"] and not target.exists():
            shutil.copyfile(resources / rel, target)
            added += 1
    # القائمة تُكتب أخيرًا، بعد وجود كل ملفاتها
    (updates / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    print(f"version {version}: {added} new files")


if __name__ == "__main__" and sys.argv[1:2] == ["publish"]:
    publish(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), sys.argv[5] if len(sys.argv) > 5 else "")
