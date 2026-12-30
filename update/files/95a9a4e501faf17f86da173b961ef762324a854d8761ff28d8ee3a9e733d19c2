"""خادم FastAPI: الواجهة، وWebSocket، وحفظ المعايرة."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import device_voice, tabs, usage, web
from .apps import AppIndex
from .config import ROOT, Settings, static_issues
from .conversation import Conversation
from .db import DB
from .fileindex import REFRESH, FileIndex
from .groq_client import GroqClient
from .learning import Learning
from .phrases import Phrases
from .registry import Registry
from .session import Session
from .telegram import Telegram
from .text import normalize
from .voice import Voice
from .voiceprint import load_voiceprint
from .wake_model import load_wake_model

from tools import open_item  # noqa: E402
from tools.media import set_volume  # noqa: E402

log = logging.getLogger("jarvis")
FRONTEND = ROOT / "frontend"


class Core:
    """الخدمات المشتركة بين الجلسات."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.db = DB(settings.db_path)
        self.http = httpx.AsyncClient(limits=httpx.Limits(keepalive_expiry=120))
        self.groq = GroqClient(settings, self.http)
        self.registry = Registry.discover()
        home = Path(settings.db_path).parent
        self.apps, self.files = AppIndex(home), FileIndex(home)
        self.phrases = Phrases(home)
        self.voice = Voice(settings, self.http, self.phrases)
        self.conversation = Conversation(settings, self.db)
        self.mind = self.conversation.mind = Learning(self.db, self.knows_app, self.exact_name)
        self.issues = static_issues(settings)
        self.wake_model = load_wake_model()
        self.voiceprint = load_voiceprint(Path(settings.db_path).parent)
        if self.wake_model and settings.wake_sensitivity == "high":
            self.wake_model.threshold = 0.35
        if not self.wake_model:
            self.issues.append({"key": "WAKE", "message": "كاشف الاسم لا يعمل على هذا الجهاز. انقر على الدائرة كي أسمعك."})
        self.session: Session | None = None
        self.telegram = Telegram(self)

    @staticmethod
    def is_open(name: str) -> bool:
        """هل يوجد برنامج أو صفحة مفتوحة بهذا الاسم؟ عندها نغلقها دون الرجوع إلى النموذج."""
        if sys.platform != "win32":
            return False
        try:
            return open_item.find_window(name) is not None
        except Exception:
            log.warning("تعذرت معرفة النوافذ المفتوحة", exc_info=True)
            return False

    @staticmethod
    def here() -> str | None:
        """الموقع المفتوح أمام المستخدم، ليكون البحث فيه لا في صفحة جديدة."""
        try:
            return tabs.current_site()
        except Exception:
            log.warning("تعذرت معرفة الموقع المفتوح", exc_info=True)
            return None

    def knows_app(self, name: str) -> bool:
        """هل الاسم برنامج أو لعبة مثبتة بوضوح؟ عندها ننفذ دون الرجوع إلى النموذج."""
        found = self.apps.find(name)
        return bool(found) and found[0][0] >= 0.85

    def exact_name(self, name: str) -> bool:
        """اسم معروف كما هو، فلا يُعد سمعًا خاطئًا."""
        key = normalize(name)
        if key in web.SITE_NAMES or key in web.BROWSER_NAMES:
            return True
        found = self.apps.find(name)
        return bool(found) and found[0][0] >= 0.97

    def vocabulary(self) -> str:
        return self.mind.words() + "افتح يوتيوب، دور على ملف، وطي الصوت، Brave، Steam، " + self.apps.vocabulary()

    async def index_loop(self) -> None:
        """فهرسة البرامج والملفات في الخلفية، ثم تحديثها دوريًا."""
        await asyncio.sleep(3)
        while True:
            await asyncio.to_thread(self.apps.build)
            await asyncio.to_thread(self.files.build)
            await asyncio.sleep(REFRESH)

    async def warm_voice(self) -> None:
        await asyncio.sleep(4)
        await self.voice.prepare()
        await self.phrases.warm(self.voice, lambda: bool(self.session and not self.session.available()))

    async def validate(self) -> None:
        found = await self.groq.validate()
        self.issues += found
        if self.session:
            for issue in found:
                await self.session.send("notice", **issue)
        for issue in self.issues:
            log.error("الإعدادات: %s", issue["message"])
        if not self.issues:
            log.info("المفاتيح والنماذج سليمة.")

    def brief_due(self, now: datetime) -> bool:
        """مرة واحدة يوميًا، من الموعد المختار وحتى أربع ساعات بعده إن كان الجهاز مغلقًا وقتها."""
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", self.settings.brief_time):
            return False
        late = now.hour * 60 + now.minute - int(self.settings.brief_time[:2]) * 60 - int(self.settings.brief_time[3:])
        today = f"{now:%Y-%m-%d}"
        if not 0 <= late <= 240 or self.db.one("SELECT 1 FROM meta WHERE key='brief' AND value=?", today):
            return False
        self.db.run("INSERT OR REPLACE INTO meta VALUES('brief',?)", today)
        return True

    async def reminder_loop(self) -> None:
        told: set[int] = set()
        while True:
            await asyncio.sleep(1)
            try:
                s = self.session
                due = self.db.one("SELECT * FROM reminders WHERE delivered=0 AND due<=? ORDER BY due LIMIT 1", time.time())
                if due and self.telegram.owner and due["id"] not in told:   # إلى الهاتف أيضًا، ولو لم يكن أمام الجهاز
                    told.add(due["id"])
                    self.telegram._spawn(self.telegram.send(f"تذكير: {due['content']}"))
                if not s or not s.available():
                    continue  # يبقى التذكير محفوظًا حتى توجد واجهة تسمعه
                if due:
                    self.db.run("UPDATE reminders SET delivered=1 WHERE id=?", due["id"])
                    await s.announce(due)
                elif self.brief_due(datetime.now(self.settings.tz)):
                    await s.brief()
            except Exception:
                log.exception("خطأ في حلقة التذكيرات")


def _check_layout(data) -> dict:
    """يقبل فقط أرقامًا بين 0 و1 في بنية معروفة."""
    def num(v) -> float:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1:
            raise ValueError("القيم يجب أن تكون بين 0 و1")
        return round(float(v), 5)

    current = json.loads((FRONTEND / "layout.json").read_text(encoding="utf-8"))
    for group in ("orb", "elements", "zones", "text"):
        for key, item in current[group].items():
            new = data[group][key]
            if isinstance(item, dict):
                for f in item.keys() & {"x", "y", "w", "h"}:
                    item[f] = num(new[f])
            else:
                current[group][key] = num(new)
    return current


def create_app(settings: Settings) -> FastAPI:
    core = Core(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # الفحص في الخلفية: لا نؤخر ظهور الواجهة إن كان الإنترنت بطيئًا
        tasks = [asyncio.create_task(core.validate()), asyncio.create_task(core.reminder_loop()),
                 asyncio.create_task(core.index_loop()), asyncio.create_task(core.warm_voice()),
                 asyncio.create_task(usage.track(core.db)), asyncio.create_task(core.telegram.run())]
        for t in tasks:   # مهمة خلفية تتوقف يجب أن تظهر في السجل، لا أن تختفي بصمت
            t.add_done_callback(lambda t: t.cancelled() or not t.exception() or log.error("توقفت مهمة خلفية", exc_info=t.exception()))
        yield
        for t in tasks:
            t.cancel()
        if core.session:
            await core.session.close()
        await core.http.aclose()
        core.db.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.core = core
    # يمنع DNS rebinding: لا نقبل إلا العناوين المحلية أو العنوان الذي اختاره المستخدم
    hosts = {"127.0.0.1", "localhost", settings.host} - {"0.0.0.0", "::"}
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(hosts))

    def same_origin(headers) -> bool:
        origin = headers.get("origin")
        return bool(origin) and urlsplit(origin).netloc == headers.get("host")

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-cache"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "connect-src 'self' ws: wss:; frame-ancestors 'none'")
        return response

    @app.post("/api/layout")
    async def save_layout(request: Request):
        if not same_origin(request.headers):
            raise HTTPException(403)
        try:
            layout = _check_layout(await request.json())
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(422, f"تخطيط غير صالح: {e}")
        (FRONTEND / "layout.json").write_text(json.dumps(layout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"ok": True}

    @app.post("/api/volume")
    async def volume(request: Request):
        """صوت الجهاز من شاشة الإعدادات. بدون رقم: قراءة فقط."""
        if not same_origin(request.headers):
            raise HTTPException(403)
        try:
            level = (await request.json()).get("level")
            if level is not None and (isinstance(level, bool) or not isinstance(level, int) or not 0 <= level <= 100):
                raise ValueError
        except (ValueError, AttributeError):
            raise HTTPException(422)
        try:
            return {"level": await asyncio.to_thread(set_volume, level)}
        except Exception as e:
            log.info("صوت الجهاز: %s", type(e).__name__)
            raise HTTPException(503)

    @app.post("/api/preview")
    async def preview(request: Request):
        """عينة من صوت قبل اختياره."""
        if not same_origin(request.headers):
            raise HTTPException(403)
        name = (await request.json()).get("name")
        if name not in device_voice.NAMES or not (pcm := await core.voice.preview(name)):
            raise HTTPException(422)
        return {"pcm": base64.b64encode(pcm).decode()}

    @app.post("/api/learned")
    async def learned(request: Request):
        """ما تعلمه، لعرضه في الإعدادات. ومع remove يمسح عنصرًا واحدًا."""
        if not same_origin(request.headers):
            raise HTTPException(403)
        drop = (await request.json()).get("remove")
        if isinstance(drop, dict) and isinstance(drop.get("id"), int):
            core.mind.remove(str(drop.get("kind")), drop["id"])
        return {"items": core.mind.listing()}

    @app.post("/api/clear")
    async def clear(request: Request):
        if not same_origin(request.headers):
            raise HTTPException(403)
        if core.session:
            await core.session.interrupt()
        core.conversation.reset()
        return {"ok": True}

    @app.websocket("/ws")
    async def websocket(ws: WebSocket):
        # بدون هذا الفحص يستطيع أي موقع مفتوح في المتصفح التحكم في المساعد
        if not same_origin(ws.headers):
            await ws.close(1008)
            return
        await ws.accept()
        old, session = core.session, Session(ws, core)
        core.session = session
        if old:
            await old.close()
            try:
                await old.ws.close(4000, "opened elsewhere")
            except Exception:
                pass
        await session.open()
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("bytes"):
                    await session.on_audio(msg["bytes"])
                elif msg.get("text"):
                    try:
                        data = json.loads(msg["text"])
                    except json.JSONDecodeError:
                        continue
                    if isinstance(data, dict):
                        await session.on_message(data)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            await session.close()
            if core.session is session:
                core.session = None

    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    return app
