"""نقطة التشغيل: python run.py"""
import os
import shutil
import sys
import threading
import webbrowser

if sys.version_info < (3, 11):
    sys.exit("يلزم Python 3.11 أو أحدث.")
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

import uvicorn

from backend.app import create_app
from backend.config import HOME, ROOT, load_settings, setup_logging


def exit_with_parent() -> None:
    """إن أُغلق البرنامج المثبَّت أو تعطل نغلق الخادم معه، فلا يبقى يعمل في الخلفية."""
    import psutil
    try:
        psutil.Process(os.getppid()).wait()
    except psutil.NoSuchProcess:
        pass
    os._exit(0)


def main() -> None:
    desktop = "--desktop" in sys.argv
    if desktop:
        threading.Thread(target=exit_with_parent, daemon=True).start()
    elif not (HOME / ".env").exists():
        shutil.copy(ROOT / ".env.example", HOME / ".env")
        print(f"أنشأتُ الملف {HOME / '.env'}. ضع مفاتيحك فيه ثم أعد التشغيل.")
    settings = load_settings()
    setup_logging(settings)
    app = create_app(settings)
    url = f"http://{'127.0.0.1' if settings.host == '0.0.0.0' else settings.host}:{settings.port}"
    print(f"\n  {settings.assistant_name}: {url}\n")
    if not desktop and "--no-browser" not in sys.argv:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    uvicorn.run(app, host=settings.host, port=settings.port, log_config=None, ws_max_size=2**20)


if __name__ == "__main__":
    main()
