"""Fish Audio: بث الصوت عبر WebSocket (MessagePack)، مع بديل HTTP عند تعذره."""
from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

import httpx
import ormsgpack
import websockets
from websockets.exceptions import InvalidStatus, WebSocketException

from .config import Settings
from .errors import ServiceError, describe, parse_retry_after, with_retry

log = logging.getLogger("jarvis.fish")
SAMPLE_RATE = 24000
FREE = ("s3-pro-free", "s2.1-pro-free")   # المجانيان مستقلان في السرعة، فنستخدم الأسرع


class FishClient:
    def __init__(self, s: Settings, http: httpx.AsyncClient):
        self.s, self.http = s, http
        self.model = s.fish_tts_model

    @property
    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.s.fish_api_key}", "model": self.model}

    def request(self, text: str = "") -> dict:
        # الخطة المجانية لا تدعم low
        latency = "balanced" if self.model.endswith("-free") else "low"
        return {"text": text, "reference_id": self.s.fish_voice_id, "format": "pcm",
                "sample_rate": SAMPLE_RATE, "latency": latency}

    async def mp3(self, text: str) -> bytes:
        try:
            r = await self.http.post(f"{self.s.fish_base_url}/v1/tts", json={**self.request(text), "format": "mp3", "sample_rate": 44100},
                                     headers=self.headers, timeout=60)
        except httpx.HTTPError as e:
            raise ServiceError("Fish Audio", "تعذر الاتصال بـ Fish Audio.") from e
        if r.status_code != 200:
            raise ServiceError("Fish Audio", describe("Fish Audio", r.status_code), r.status_code)
        return r.content

    async def validate(self) -> list[dict]:
        """يتحقق من المفتاح ومعرّف الصوت دون استهلاك رصيد."""
        if not (self.s.fish_api_key and self.s.fish_voice_id):
            return []
        try:
            r = await self.http.get(f"{self.s.fish_base_url}/model/{self.s.fish_voice_id}",
                                    headers={"Authorization": self.headers["Authorization"]}, timeout=8)
        except httpx.HTTPError:
            return [{"key": "FISH", "message": "تعذر الاتصال بـ Fish Audio. تحقق من الإنترنت."}]
        if r.status_code == 200:
            return []
        if r.status_code in (400, 404, 422):
            return [{"key": "FISH_VOICE_MODEL_ID", "message": "الصوت المحدد في FISH_VOICE_MODEL_ID غير موجود في Fish Audio."}]
        if r.status_code == 403:
            return [{"key": "FISH_VOICE_MODEL_ID", "message": "لا يملك مفتاح Fish صلاحية استخدام الصوت المحدد في FISH_VOICE_MODEL_ID."}]
        return [{"key": "FISH_API_KEY", "message": describe("Fish Audio", r.status_code)}]


class SpeechStream:
    """مسار صوت واحد: تُضاف إليه الجمل بالترتيب، ويسلّم PCM بالترتيب نفسه."""

    def __init__(self, client: FishClient, on_audio: Callable[[bytes], Awaitable[None]]):
        self.client, self.on_audio = client, on_audio
        self.queue: asyncio.Queue[str | None] = asyncio.Queue()
        self.error: ServiceError | None = None
        self.got_audio = False
        self._odd = b""
        self._finished = False
        self.usable = True            # صالح لأن يُسند إليه رد، إن فُتح مسبقًا
        self._task = asyncio.create_task(self._run())

    def say(self, sentence: str) -> None:
        if not self._finished and sentence.strip():
            self.queue.put_nowait(sentence.strip())

    def end(self) -> None:
        if not self._finished:
            self._finished = True
            self.queue.put_nowait(None)

    async def finish(self) -> None:
        """يعلن نهاية النص وينتظر آخر مقطع صوتي. الخطأ إن وُجد يبقى في self.error."""
        self.end()
        await asyncio.wait({self._task})  # لا يرث إلغاء المسار إن أوقفه المستخدم

    async def cancel(self) -> None:
        self._finished = True
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)

    async def _emit(self, data: bytes) -> None:
        data = self._odd + data
        cut = len(data) & ~1  # العينة بايتان؛ لا نرسل نصف عينة
        self._odd = data[cut:]
        if cut:
            self.got_audio = True
            await self.on_audio(data[:cut])

    async def _run(self) -> None:
        sent: list[str] = []
        try:
            try:
                await self._run_ws(sent)
                return
            except (OSError, WebSocketException, asyncio.TimeoutError, ServiceError) as e:
                if isinstance(e, ServiceError) and e.status in (400, 401, 402, 403):
                    raise
                self.usable = False
                log.warning("تعذر بث Fish المباشر، ننتقل إلى HTTP: %s", type(e).__name__ if not isinstance(e, ServiceError) else e)
            for sentence in ([] if self.got_audio else sent):
                await self._http(sentence)
            while (item := await self.queue.get()) is not None:
                await self._http(item)
        except ServiceError as e:
            self.error = e
            log.warning("Fish Audio: %s", e.message)

    async def _run_ws(self, sent: list[str]) -> None:
        try:
            ws = await websockets.connect(self.client.s.fish_ws_url, additional_headers=self.client.headers,
                                          open_timeout=5, close_timeout=0.3, max_size=None)
        except InvalidStatus as e:
            code = e.response.status_code
            raise ServiceError("Fish Audio", describe("Fish Audio", code), code) from e
        async with ws:
            await ws.send(ormsgpack.packb({"event": "start", "request": self.client.request()}))

            async def pump() -> None:
                while (item := await self.queue.get()) is not None:
                    sent.append(item)
                    await ws.send(ormsgpack.packb({"event": "text", "text": item + " "}))
                    await ws.send(ormsgpack.packb({"event": "flush"}))
                await ws.send(ormsgpack.packb({"event": "stop"}))

            pumping = asyncio.create_task(pump())
            try:
                async for raw in ws:
                    msg = ormsgpack.unpackb(raw)
                    kind = msg.get("event")
                    if kind == "audio":
                        await self._emit(msg["audio"])
                    elif kind == "finish":
                        if msg.get("reason") == "error":
                            raise ServiceError("Fish Audio", "تعذر على Fish Audio توليد الصوت.", 500)
                        return
                    elif kind == "error":
                        detail = str(msg.get("error", ""))
                        low = detail.lower()
                        status = (402 if any(w in low for w in ("balance", "credit", "payment")) else
                                  400 if "reference" in low else 429 if "concurren" in low else 500)
                        raise ServiceError("Fish Audio", describe("Fish Audio", status, detail), status)
                raise ServiceError("Fish Audio", "أغلقت Fish Audio الاتصال قبل اكتمال الصوت.", 500)
            finally:
                pumping.cancel()
                await asyncio.gather(pumping, return_exceptions=True)

    async def _http(self, sentence: str) -> None:
        c = self.client

        async def connect() -> httpx.Response:
            req = c.http.build_request("POST", f"{c.s.fish_base_url}/v1/tts", json=c.request(sentence),
                                       headers=c.headers, timeout=httpx.Timeout(30, connect=8))
            try:
                r = await c.http.send(req, stream=True)
            except httpx.HTTPError as e:
                raise ServiceError("Fish Audio", "تعذر الاتصال بـ Fish Audio.") from e
            if r.status_code != 200:
                await r.aread()
                await r.aclose()
                raise ServiceError("Fish Audio", describe("Fish Audio", r.status_code), r.status_code,
                                   parse_retry_after(r.headers.get("retry-after")))
            return r

        r = await with_retry(connect, attempts=3)
        try:
            async for data in r.aiter_bytes():
                await self._emit(data)
        except httpx.HTTPError as e:
            raise ServiceError("Fish Audio", "انقطع الصوت من Fish Audio.") from e
        finally:
            await r.aclose()
