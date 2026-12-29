"""يفتح فقط ما هو مكتوب في config/launcher.json. النموذج يختار اسمًا، ولا يمرر أمرًا أو رابطًا."""
import json
import os
import subprocess
import sys
import webbrowser
from urllib.parse import quote

from backend.config import ROOT
from backend.registry import ToolError, tool

ALLOWED = json.loads((ROOT / "config" / "launcher.json").read_text(encoding="utf-8"))
SITES, APPS = ALLOWED["sites"], ALLOWED["apps"]


def start_app(target):
    if sys.platform == "win32":
        os.startfile(target)
    else:
        subprocess.Popen(target, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


@tool("open_item", "يفتح تطبيقًا أو موقعًا من القائمة المسموحة، أو يبحث داخل موقع يدعم البحث.",
      {"name": {"type": "string", "enum": [*SITES, *APPS]},
       "search": {"type": "string", "description": "نص البحث، للمواقع: " + ", ".join(k for k, v in SITES.items() if "search" in v)}},
      ["name"])
def open_item(ctx, name, search=""):
    if name in SITES:
        site = SITES[name]
        if search and "search" not in site:
            raise ToolError(f"البحث غير متاح في {name}.")
        url = site["search"].replace("{q}", quote(search, safe="")) if search else site["url"]
        if not webbrowser.open(url):
            raise ToolError("تعذر فتح المتصفح.")
        return {"opened": name, "search": search or None}
    target = APPS[name].get(sys.platform)
    if not target:
        raise ToolError(f"{name} غير مضبوط لهذا النظام في config/launcher.json.")
    try:
        start_app(target)
    except OSError:
        raise ToolError(f"تعذر فتح {name}. قد لا يكون مثبتًا.")
    return {"opened": name}
