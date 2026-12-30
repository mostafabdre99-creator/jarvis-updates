"""يخفي كلمات السر والمفاتيح والبطاقات ورموز التحقق قبل أن يصل أي نص إلى النموذج."""
from __future__ import annotations

import re

HIDDEN = "[مخفي]"
_KEYS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"
    r"|\b(?:sk|rk|pk)[-_][A-Za-z0-9_-]{16,}|\bgsk_[A-Za-z0-9]{20,}|\bnvapi-[A-Za-z0-9_-]{20,}|\b(?:gh[pousr]|github_pat)_[A-Za-z0-9_]{20,}"
    r"|\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{30,}|\bxox[abprs]-[A-Za-z0-9-]{10,}|\b\d{8,10}:AA[A-Za-z0-9_-]{30,}"
    r"|\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}", re.S)
_LABELLED = re.compile(
    r"(?i)((?:\b(?:password|passcode|passwd|pwd|pin|cvv|cvc|secret|api[ _-]?key|(?:access|auth)[ _-]?token)\b"
    r"|(?:كلمة|كلمه) (?:السر|المرور)|الباسورد|باسورد|الرقم السري|الرقم السرى)\s*(?:is|هي|هو|:|=)+\s*)([^\s\"',،]+)")
_OTP = re.compile(r"(?i)((?:\b(?:otp|one[- ]time|verification|security code|login code|confirmation code)\b|(?:رمز|كود) (?:التحقق|التأكيد|الدخول|الأمان))[^.\n\d]{0,40}?)\b(\d{4,8})\b")
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def redact(text: str) -> str:
    text = _KEYS.sub(HIDDEN, text)
    text = _LABELLED.sub(lambda m: m[1] + HIDDEN, text)
    text = _OTP.sub(lambda m: m[1] + HIDDEN, text)
    return _CARD.sub(lambda m: HIDDEN if _luhn(re.sub(r"\D", "", m[0])) else m[0], text)


def clean(value):
    """يطبق الإخفاء على نتيجة أداة كاملة، دون تغيير شكلها."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value
