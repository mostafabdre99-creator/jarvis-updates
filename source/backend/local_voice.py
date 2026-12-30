"""الأصوات المثبتة مع Windows. ليست الأجمل، لكنها على الجهاز: لا إنترنت ولا حدود ولا انتظار."""
from __future__ import annotations

import asyncio
import logging
import sys
from concurrent.futures import ThreadPoolExecutor

from .errors import ServiceError

log = logging.getLogger("jarvis.voice")
_one = ThreadPoolExecutor(1, thread_name_prefix="sapi")   # كائنات COM تبقى في خيط واحد
_ROOTS = (r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\Voices")
_PRIMARY = {1: "ar", 9: "en"}
_EGYPT = 0x0C01
_tokens: dict | None = None


def _load() -> dict:
    """{"ar": صوت، "en": صوت} لما هو مثبت. المصري والرجالي أولى."""
    global _tokens
    if _tokens is not None:
        return _tokens
    _tokens = {}
    if sys.platform != "win32":
        return _tokens
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    best: dict = {}
    for root in _ROOTS:
        try:
            category = comtypes.client.CreateObject("SAPI.SpObjectTokenCategory", dynamic=True)
            category.SetId(root, False)
            found = category.EnumerateTokens("", "")
            for i in range(found.Count):
                token = found.Item(i)
                for code in str(token.GetAttribute("Language")).split(";"):
                    lcid = int(code, 16)
                    lang = _PRIMARY.get(lcid & 0x3FF)
                    rank = (lcid == _EGYPT) * 2 + (str(token.GetAttribute("Gender")).lower() == "male")
                    if lang and rank > best.get(lang, -1):
                        best[lang], _tokens[lang] = rank, token
        except Exception as e:
            log.info("أصوات Windows: %s", type(e).__name__)
    log.info("أصوات Windows المثبتة: %s", "، ".join(sorted(_tokens)) or "لا شيء مناسب")
    return _tokens


def _synth(text: str, language: str) -> bytes:
    token = _load().get(language)
    if token is None:
        raise ServiceError("الصوت", "لا يوجد صوت مثبت لهذه اللغة.")
    import comtypes.client
    try:
        voice = comtypes.client.CreateObject("SAPI.SpVoice", dynamic=True)
        stream = comtypes.client.CreateObject("SAPI.SpMemoryStream", dynamic=True)
        stream.Format.Type = 26   # 24 كيلوهرتز، 16 بت، قناة واحدة
        voice.Voice = token
        voice.AudioOutputStream = stream
        voice.Rate = 1
        voice.Speak(text, 16)     # 16: نص عادي، فلا يُفسَّر كوسوم XML
        data = bytes(stream.GetData())
    except Exception as e:
        log.warning("صوت Windows: %s", type(e).__name__)
        raise ServiceError("الصوت", "تعذر تشغيل صوت Windows.") from e
    if not data:
        raise ServiceError("الصوت", "تعذر تشغيل صوت Windows.")
    return data


async def synth(text: str, language: str) -> bytes:
    return await asyncio.get_running_loop().run_in_executor(_one, _synth, text, language)


async def installed() -> set[str]:
    return set(await asyncio.get_running_loop().run_in_executor(_one, _load))
