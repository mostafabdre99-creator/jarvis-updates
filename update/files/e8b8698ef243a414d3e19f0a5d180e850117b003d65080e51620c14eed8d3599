"""أخطاء الخدمات الخارجية وإعادة المحاولة."""
from __future__ import annotations

import asyncio
import random

RETRYABLE = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 4
MAX_WAIT = 8.0


class ServiceError(Exception):
    def __init__(self, service: str, message: str, status: int | None = None, retry_after: float | None = None):
        super().__init__(message)
        self.service, self.message, self.status, self.retry_after = service, message, status, retry_after


def describe(service: str, status: int, detail: str = "") -> str:
    key = {"Groq": "GROQ_API_KEY", "Gemini": "GEMINI_API_KEY", "NVIDIA": "NVIDIA_API_KEY", "الخدمة المخصصة": "CUSTOM_API_KEY"}.get(service, "FISH_API_KEY")
    if status == 401:
        return f"المفتاح {key} غير صالح. راجعه في ملف .env ثم أعد التشغيل."
    if status == 402:
        return f"رصيد {service} غير كافٍ. يلزم شحن الرصيد من حسابك."
    if status == 403:
        return f"{service} رفضت الطلب: لا توجد صلاحية."
    if status == 429:
        return f"تجاوزنا حد الطلبات في {service}. انتظر قليلًا ثم أعد المحاولة."
    if status == 413:
        return f"الطلب أكبر من المسموح في {service} الآن. أعد المحاولة بعد دقيقة."
    if status >= 500:
        return f"خدمة {service} غير متاحة حاليًا."
    return f"خطأ من {service} ({status}). {detail[:160]}".strip()


def parse_retry_after(value: str | None) -> float | None:
    try:
        return max(0.0, float(value)) if value else None
    except ValueError:
        return None


async def with_retry(fn, attempts: int = MAX_ATTEMPTS, base: float = 0.4):
    """يعيد المحاولة بتأخير متزايد عند 429 وأخطاء 5xx وانقطاع الشبكة، بعدد محدود."""
    for i in range(attempts):
        try:
            return await fn()
        except ServiceError as e:
            retryable = e.status is None or e.status in RETRYABLE
            wait = e.retry_after if e.retry_after is not None else base * 2**i + random.uniform(0, 0.1)
            if not retryable or i == attempts - 1 or wait > MAX_WAIT:
                raise
            await asyncio.sleep(wait)
