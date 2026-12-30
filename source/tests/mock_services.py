"""بديل محلي لـ Groq وFish Audio، لاختبار المسار كاملًا دون مفاتيح أو رصيد."""
import asyncio
import json
import math
import struct
from collections import deque

import ormsgpack
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response, StreamingResponse


def tone(seconds: float, rate: int = 24000) -> bytes:
    n = int(seconds * rate)
    return b"".join(struct.pack("<h", int(9000 * math.sin(i * 0.05) * (0.6 + 0.4 * math.sin(i / 1500)))) for i in range(n))


class Mock:
    def __init__(self):
        self.transcripts: deque[str] = deque()
        self.default_transcript = ""
        self.replies: deque = deque()   # نص، أو ("tool", name, args)، أو رقم حالة خطأ
        self.default_reply = "الساعة الآن السادسة، سيدي."
        self.chats: list[dict] = []
        self.spoken: list[str] = []
        self.tts_headers: list[dict] = []
        self.tts_requests: list[dict] = []
        self.tts_status = 200
        self.ws_status = 200
        self.token_delay = 0.0
        self.audio_seconds = 0.3
        self.handshake = 0.0              # زمن فتح اتصال الصوت
        self.tts_delay = 0.0
        self.backup: list[str] = []       # ما قيل بالصوت الاحتياطي
        self.backup_down = False
        self.slow_text = ""
        self.languages: deque[str] = deque()   # اللغة التي يعلنها Whisper
        self.looks: list[dict] = []
        self.bad_key: set[str] = set()         # عناوين مزودين مفاتيحهم مرفوضة
        self.auth: list[str] = []
        self.stt_limited = False
        self.hearing_left = 90
        self.first_token = 0.0
        self.stt_calls = 0
        self.stt_forms: list[dict] = []
        self.limited: set[str] = set()     # نماذج بلغت حدها
        self.stt_delay = 0.0
        self.key_status = 200
        self.name_heard = True          # نتيجة كاشف الاسم المحلي البديل
        self.app = self._build()

    def _build(self) -> FastAPI:
        app = FastAPI()

        @app.get("/openai/v1/models")
        async def models():
            if self.key_status != 200:
                return JSONResponse({"error": {"message": "bad key"}}, self.key_status)
            return {"data": [{"id": "openai/gpt-oss-120b"}, {"id": "qwen/qwen3.8-27b"}, {"id": "openai/gpt-oss-20b"}, {"id": "whisper-large-v3"}, {"id": "whisper-large-v3-turbo"}]}

        @app.get("/model/{mid}")
        async def model(mid: str):
            return {"title": "voice"} if mid == "voice-id" else JSONResponse({"message": "no"}, 404)

        @app.post("/openai/v1/audio/transcriptions")
        async def stt(request: Request):
            form = await request.form()
            self.stt_forms.append({k: v for k, v in form.items() if k != "file"})
            self.stt_calls += 1
            if self.stt_limited:
                return JSONResponse({"error": {"message": "limit"}}, 429, headers={"retry-after": "600"})
            await asyncio.sleep(self.stt_delay)
            text = self.transcripts.popleft() if self.transcripts else self.default_transcript
            out = {"text": text, "language": self.languages.popleft() if self.languages else "Arabic", "segments": [{"text": text, "no_speech_prob": 0.01, "avg_logprob": -0.2}]}
            return JSONResponse(out, headers={"x-ratelimit-remaining-requests": str(self.hearing_left)})

        @app.post("/{where}/v1/chat/completions")
        async def chat(where: str, request: Request):
            body = await request.json()
            self.auth.append(f"{where}:{request.headers.get('authorization')}")
            if where in self.bad_key:
                return JSONResponse([{"error": {"message": "bad key"}}], 401)
            if not body.get("stream") and isinstance(body["messages"][0]["content"], list):
                self.looks.append(body)
                return {"choices": [{"message": {"content": self.replies.popleft() if self.replies else "أرى متصفحًا مفتوحًا."}}]}
            if body["model"] in self.limited:
                return JSONResponse({"error": {"message": "limit"}}, 429, headers={"retry-after": "30"})
            self.chats.append(body)
            reply = self.replies.popleft() if self.replies else self.default_reply
            if isinstance(reply, int):
                return JSONResponse({"error": {"message": "mock"}}, reply, headers={"retry-after": "0"})

            async def stream():
                if isinstance(reply, tuple):
                    _, name, args = reply
                    raw = json.dumps(args, ensure_ascii=False)
                    deltas = [{"tool_calls": [{"index": 0, "id": "c1", "function": {"name": name, "arguments": raw[:5]}}]},
                              {"tool_calls": [{"index": 0, "function": {"arguments": raw[5:]}}]}]
                else:
                    deltas = [{"content": reply[i:i + 4]} for i in range(0, len(reply), 4)]
                await asyncio.sleep(self.first_token)
                for d in deltas:
                    yield "data: " + json.dumps({"choices": [{"delta": d}]}) + "\n\n"
                    await asyncio.sleep(self.token_delay)
                yield "data: [DONE]\n\n"
            return StreamingResponse(stream(), media_type="text/event-stream")

        @app.post("/v1/tts")
        async def tts(request: Request):
            body = await request.json()
            if self.tts_status != 200:
                return JSONResponse({"status": self.tts_status, "message": "mock"}, self.tts_status)
            self.spoken.append(body["text"])
            return Response(tone(self.audio_seconds), media_type="application/octet-stream")

        @app.websocket("/v1/tts/live")
        async def live(ws: WebSocket):
            self.tts_headers.append(dict(ws.headers))
            if self.ws_status != 200:
                await ws.send_denial_response(JSONResponse({"message": "mock"}, self.ws_status))
                return
            await asyncio.sleep(self.handshake)
            await ws.accept()
            buf = ""
            try:
                while True:
                    m = ormsgpack.unpackb(await ws.receive_bytes())
                    if m["event"] == "start":
                        self.tts_requests.append(m["request"])
                    elif m["event"] == "text":
                        buf += m["text"]
                    elif m["event"] == "flush" and buf.strip():
                        slow = self.slow_text and self.slow_text in buf
                        self.spoken.append(buf.strip())
                        buf = ""
                        await asyncio.sleep(5 if slow else self.tts_delay)
                        pcm = tone(self.audio_seconds)
                        for i in range(0, len(pcm), 4801):  # حجم فردي عمدًا
                            await ws.send_bytes(ormsgpack.packb({"event": "audio", "audio": pcm[i:i + 4801]}))
                    elif m["event"] == "stop":
                        await ws.send_bytes(ormsgpack.packb({"event": "finish", "reason": "stop"}))
            except (WebSocketDisconnect, RuntimeError):
                pass
        return app
