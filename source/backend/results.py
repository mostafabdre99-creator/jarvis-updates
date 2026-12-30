"""آخر قائمة عرضها المساعد، كي يفهم "افتح التاني". مشتركة بين البرامج والملفات."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Item:
    label: str
    kind: str      # app | file
    target: str
    detail: str = ""
    loose: bool = False   # ملف تشغيل غير مسجل كبرنامج: يحتاج موافقة


last: list[Item] = []


def show(items: list[Item]) -> list[dict]:
    last[:] = items[:8]
    return [{"number": i, "name": x.label, **({"where": x.detail} if x.detail else {})} for i, x in enumerate(last, 1)]
