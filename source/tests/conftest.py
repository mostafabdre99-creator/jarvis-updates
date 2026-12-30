import asyncio
import json
import os
import socket
import time

import pytest
import uvicorn
import websockets

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

from backend import arabic_voice, local_voice, voice
from backend import session as session_module
from backend.app import Core, create_app
from backend.config import Settings
from backend.errors import ServiceError
from backend.vad import FRAME_BYTES
from tests.mock_services import Mock, tone

SPEECH, SILENCE = b"\x00\x20" * (FRAME_BYTES // 2), b"\x00\x00" * (FRAME_BYTES // 2)
SECRET_GROQ, SECRET_GEMINI = "gsk_secret_value_123", "gemini_secret_value_456"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def serve(app, port):
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None))
    task = asyncio.create_task(server.serve())
    while not server.started:
        if task.done():
            task.result()
        await asyncio.sleep(0.01)
    return server, task


class FakeWake:
    threshold = 0.5

    def __init__(self, mock):
        self.mock = mock

    def score(self, pcm):
        return (0.99, 8000) if self.mock.name_heard and len(pcm) > 20 * FRAME_BYTES else (0.0, 0)


class Client:
    def __init__(self, ws):
        self.ws, self.events = ws, []
        self.auto_playback = True
        self.reader = asyncio.create_task(self._read())

    async def _read(self):
        try:
            async for raw in self.ws:
                m = json.loads(raw)
                self.events.append(m)
                if m["type"] == "audio_end" and self.auto_playback:
                    await self.send("playback_done", stream=m["stream"])
        except websockets.ConnectionClosed:
            pass

    async def send(self, type_, **data):
        await self.ws.send(json.dumps({"type": type_, **data}))

    async def say(self, voiced=20, silent=22):
        for frame in [SPEECH] * voiced + [SILENCE] * silent:
            await self.ws.send(frame)
            await asyncio.sleep(0.004)

    async def wait(self, type_, timeout=5, since=0, **match):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            for i, m in enumerate(self.events[since:], since):
                if m["type"] == type_ and all(m.get(k) == v for k, v in match.items()):
                    return m
            await asyncio.sleep(0.01)
        raise AssertionError(f"لم يصل {type_} {match}. وصل: {[(e['type'], e.get('state') or e.get('text') or e.get('message')) for e in self.events]}")

    def text(self):
        return "".join(e["text"] for e in self.events if e["type"] == "response_delta")


@pytest.fixture
def mock():
    return Mock()


@pytest.fixture
async def make(mock, tmp_path, monkeypatch):
    """يشغل خادمًا حقيقيًا مقابل الخدمات البديلة، ويعيد دالة تفتح اتصالًا."""
    monkeypatch.setattr(session_module, "load_vad", lambda: lambda f: 1.0 if f[1] else 0.0)
    async def nothing(self):
        pass
    monkeypatch.setattr(Core, "index_loop", nothing)
    monkeypatch.setattr(Core, "warm_voice", nothing)

    async def edge(text):
        mock.spoken.append(text)
        await asyncio.sleep(mock.voice_delay)
        if mock.edge_down:
            raise ServiceError("الصوت", "تعذر")
        yield tone(mock.audio_seconds)

    async def windows(text, language):
        if not mock.windows_voice:
            raise ServiceError("الصوت", "لا يوجد")
        mock.windows.append(text)
        return tone(0.3)
    monkeypatch.setattr(voice, "edge", edge)
    monkeypatch.setattr(local_voice, "synth", windows)
    monkeypatch.setattr(arabic_voice, "synth", lambda text, speed="normal": mock.local_voice(text))
    monkeypatch.setattr(arabic_voice, "ready", lambda: True)
    running, clients = [], []
    mport = free_port()
    running.append(await serve(mock.app, mport))

    async def start(**over):
        port = free_port()
        cfg = dict(groq_api_key=SECRET_GROQ,
                   groq_base_url=f"http://127.0.0.1:{mport}/openai/v1", gemini_base_url=f"http://127.0.0.1:{mport}/gemini/v1",
                   db_path=tmp_path / "test.db", port=port)
        app = create_app(Settings(**{**cfg, **over}))
        app.state.core.wake_model = FakeWake(mock)
        running.append(await serve(app, port))

        async def connect(mic=True, origin=None):
            ws = await websockets.connect(f"ws://127.0.0.1:{port}/ws", origin=origin or f"http://127.0.0.1:{port}")
            c = Client(ws)
            clients.append(c)
            await c.wait("hello")
            if mic:
                await c.send("mic", enabled=True)
            return c
        connect.core, connect.port = app.state.core, port
        return connect
    yield start
    for c in clients:
        await c.ws.close()
        c.reader.cancel()
    for server, task in reversed(running):
        server.should_exit = True
        await task
