"""Groq: تحويل الكلام إلى نص، والمحادثة مع بث الرد والأدوات."""
from __future__ import annotations

import asyncio
import io
import json
import logging
import time
import wave
from dataclasses import dataclass, field
from typing import AsyncIterator

import httpx

from .config import Settings
from .errors import ServiceError, describe, parse_retry_after

log = logging.getLogger("jarvis.groq")

# جمل يختلقها Whisper عادة عند سماع ضوضاء أو صمت
HALLUCINATIONS = (
    "اشتركوا في القناة", "ترجمة نانسي قنقر", "شكرا للمشاهدة", "شكرًا للمشاهدة", "لا تنسوا الاشتراك",
    "thank you for watching", "thanks for watching", "please subscribe", "subtitles by",
)


@dataclass
class ToolCall:
    id: str = ""
    name: str = ""
    arguments: str = ""


@dataclass
class ChatEvent:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


def pcm_to_wav(pcm: bytes, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def clean_transcript(data: dict) -> str:
    """يرفض ما يبدو صمتًا أو هلوسة، ويعيد النص الموثوق."""
    kept = []
    for seg in data.get("segments") or [{"text": data.get("text", "")}]:
        if seg.get("no_speech_prob", 0) > 0.6 and seg.get("avg_logprob", 0) < -0.7:
            continue
        if seg.get("avg_logprob", 0) < -1.4:
            continue
        kept.append(seg.get("text", ""))
    text = " ".join(t.strip() for t in kept).strip()
    if len(text) < 60 and any(h in text.lower() for h in HALLUCINATIONS):
        return ""
    return text


class GroqClient:
    def __init__(self, s: Settings, http: httpx.AsyncClient):
        self.s, self.http = s, http
        # لكل نموذج حد مستقل. عند امتلاء حد أحدها ننتقل فورًا إلى التالي بدل الانتظار
        self.chat_models = list(dict.fromkeys([s.groq_llm_model, "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]))
        self.stt_models = list(dict.fromkeys([s.groq_stt_model, "whisper-large-v3", "whisper-large-v3-turbo"]))
        self.cooling: dict[str, float] = {}
        self.used_at = 0.0

    @property
    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.s.groq_api_key}"}

    def _require_key(self) -> None:
        if not self.s.groq_api_key:
            raise ServiceError("Groq", "المفتاح GROQ_API_KEY ناقص. ضعه في ملف .env ثم أعد التشغيل.", 401)

    def _error(self, r: httpx.Response) -> ServiceError:
        try:
            detail = r.json().get("error", {}).get("message", "")
        except Exception:
            detail = ""
        return ServiceError("Groq", describe("Groq", r.status_code, detail), r.status_code,
                            parse_retry_after(r.headers.get("retry-after")))

    async def validate(self) -> list[dict]:
        if not self.s.groq_api_key:
            return []
        try:
            r = await self.http.get(f"{self.s.groq_base_url}/models", headers=self._headers, timeout=8)
        except httpx.HTTPError:
            return [{"key": "GROQ", "message": "تعذر الاتصال بـ Groq. تحقق من الإنترنت."}]
        if r.status_code != 200:
            return [{"key": "GROQ_API_KEY", "message": self._error(r).message}]
        ids = {m.get("id") for m in r.json().get("data", [])}
        if ids:
            self.chat_models = [m for m in self.chat_models if m in ids] or self.chat_models[:1]
            self.stt_models = [m for m in self.stt_models if m in ids] or self.stt_models[:1]
        return [{"key": k, "message": f"النموذج {v} غير متاح في حساب Groq. راجع {k}."}
                for k, v in (("GROQ_LLM_MODEL", self.s.groq_llm_model), ("GROQ_STT_MODEL", self.s.groq_stt_model))
                if ids and v not in ids]

    async def _first_free(self, models: list[str], call):
        """يجرب النماذج بالترتيب، متخطيًا ما بلغ حده. لا ينتظر إلا إن بلغت كلها حدودها، ولمدة قصيرة."""
        error: ServiceError | None = None
        for round_ in range(2):
            for m in models:
                if self.cooling.get(m, 0) > time.monotonic():
                    continue
                try:
                    out = await call(m)
                    self.used_at = time.monotonic()
                    return out
                except ServiceError as e:
                    error = e
                    if e.status == 429:
                        self.cooling[m] = time.monotonic() + min(e.retry_after if e.retry_after is not None else 15, 600)
                        log.info("بلغ %s حده، ننتقل إلى نموذج آخر", m)
                    elif e.status is not None and e.status < 500:
                        raise
            wait = min((self.cooling.get(m, 0) for m in models), default=0) - time.monotonic()
            if round_ or wait > 3:
                break
            await asyncio.sleep(max(0.15, wait))
        raise error or ServiceError("Groq", describe("Groq", 429), 429)

    async def warm(self) -> None:
        """يفتح الاتصال قبل الحاجة إليه، فنوفر زمن المصافحة."""
        if self.s.groq_api_key and time.monotonic() - self.used_at > 45:
            self.used_at = time.monotonic()
            try:
                await self.http.get(f"{self.s.groq_base_url}/models", headers=self._headers, timeout=5)
            except httpx.HTTPError:
                pass

    async def transcribe(self, pcm: bytes, prompt: str = "") -> str:
        self._require_key()
        wav = pcm_to_wav(pcm)
        language = self.s.speech_language if self.s.speech_language in ("ar", "en") else None

        async def once(model: str) -> dict:
            data = {"model": model, "response_format": "verbose_json", "temperature": "0"}
            if prompt:
                data["prompt"] = prompt
            if language:
                data["language"] = language
            try:
                r = await self.http.post(f"{self.s.groq_base_url}/audio/transcriptions", headers=self._headers,
                                         data=data, files={"file": ("speech.wav", wav, "audio/wav")}, timeout=20)
            except httpx.HTTPError as e:
                raise ServiceError("Groq", "انقطع الاتصال بـ Groq أثناء تحويل الكلام.") from e
            if r.status_code != 200:
                raise self._error(r)
            return r.json()

        text = clean_transcript(await self._first_free(self.stt_models, once))
        # مع الضوضاء قد يعيد النموذج التلميح نفسه
        return "" if prompt and len(text) > 12 and text.strip(" .،") in prompt else text

    async def chat(self, messages: list[dict], tools: list[dict] | None = None,
                   max_tokens: int = 1200, models: list[str] | None = None) -> AsyncIterator[ChatEvent]:
        """يبث نص الرد، ثم حدثًا أخيرًا يحمل استدعاءات الأدوات إن وُجدت."""
        self._require_key()

        async def connect(model: str) -> httpx.Response:
            body: dict = {"model": model, "messages": messages, "stream": True, "stream_options": {"include_usage": True},
                          "max_completion_tokens": max_tokens, "temperature": 0.4}
            if model.startswith("openai/gpt-oss"):
                body |= {"reasoning_effort": "low", "include_reasoning": False}
            elif model.startswith("qwen/"):
                body |= {"reasoning_effort": "none", "reasoning_format": "hidden"}
            if tools:
                body |= {"tools": tools, "tool_choice": "auto"}
            req = self.http.build_request("POST", f"{self.s.groq_base_url}/chat/completions", json=body,
                                          headers=self._headers, timeout=httpx.Timeout(30, connect=8))
            try:
                r = await self.http.send(req, stream=True)
            except httpx.HTTPError as e:
                raise ServiceError("Groq", "تعذر الاتصال بـ Groq. تحقق من الإنترنت.") from e
            if r.status_code != 200:
                await r.aread()
                await r.aclose()
                raise self._error(r)
            return r

        r = await self._first_free(models or self.chat_models, connect)
        calls: dict[int, ToolCall] = {}
        try:
            async for line in r.aiter_lines():
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                chunk = json.loads(payload)
                if chunk.get("error"):
                    raise ServiceError("Groq", describe("Groq", 400, chunk["error"].get("message", "")), 400)
                if usage := chunk.get("usage"):
                    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
                    log.info("توكن: %s داخل (%s محفوظ) | %s خارج", usage.get("prompt_tokens"), cached, usage.get("completion_tokens"))
                for choice in chunk.get("choices") or []:
                    delta = choice.get("delta") or {}
                    if delta.get("content"):
                        yield ChatEvent(text=delta["content"])
                    for tc in delta.get("tool_calls") or []:
                        call = calls.setdefault(tc.get("index", 0), ToolCall())
                        fn = tc.get("function") or {}
                        call.id = tc.get("id") or call.id
                        call.name = fn.get("name") or call.name
                        call.arguments += fn.get("arguments") or ""
        except httpx.HTTPError as e:
            raise ServiceError("Groq", "انقطع الاتصال بـ Groq أثناء الرد.") from e
        finally:
            await r.aclose()
        if calls:
            yield ChatEvent(tool_calls=[calls[i] for i in sorted(calls)])

    async def complete(self, messages: list[dict], max_tokens: int = 700) -> str:
        return "".join([e.text async for e in self.chat(messages, max_tokens=max_tokens, models=self.chat_models[::-1])]).strip()
