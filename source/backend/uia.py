"""خيط واحد لكل عمل UI Automation. كائنات COM ترتبط بالخيط الذي أنشأها، وتوزيعها على خيوط الأدوات يسقط الخادم."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor


def _start() -> None:
    import comtypes
    comtypes.CoInitializeEx()


_one = ThreadPoolExecutor(1, thread_name_prefix="uia", initializer=_start)


def run(fn, *args, timeout: float = 20):
    return _one.submit(fn, *args).result(timeout)
