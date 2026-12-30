"""Telegram: تكلم جارفيس من هاتفك كتابة أو بصوتك. لصاحبه وحده، بعد ربط بكود يظهر على شاشة هذا الجهاز."""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
import uuid

import httpx

from . import agent, backup_voice
from .conversation import Conversation
from .errors import ServiceError
from .text import speakable

log = logging.getLogger("jarvis.telegram")
API = "https://api.telegram.org"
HIDDEN = frozenset({"look_through_camera", "camera", "pilot"})  # لا كاميرا ولا تحكم مباشر عن بعد
CODE_LIFE, TRIES = 600, 5
CONFIRM_FOR = 120
MAX_VOICE = 5 * 1024 * 1024


class Telegram:
    def __init__(self, core, base: str = API):
        self.core, self.base = core, base
        self.token = core.settings.telegram_token
        self.convo = Conversation(core.settings, core.db)
        self.code, self.code_until, self.tries, self.asking = "", 0.0, 0, None
        self.pending: dict[str, asyncio.Future] = {}
        self.jobs: set[asyncio.Task] = set()
        self.turn = asyncio.Lock()

    @property
    def owner(self) -> int | None:
        row = self.core.db.one("SELECT value FROM meta WHERE key='telegram_owner'")
        return int(row["value"]) if row else None

    async def call(self, method: str, within: float = 20, files=None, **data):
        """الرابط يحمل الرمز السري، فلا يصل أي خطأ من httpx إلى السجل كما هو."""
        try:
            url = f"{self.base}/bot{self.token}/{method}"
            r = await (self.core.http.post(url, data=data, files=files, timeout=within) if files else self.core.http.post(url, json=data, timeout=within))
            body = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise ServiceError("Telegram", f"تعذر الاتصال بـ Telegram ({type(e).__name__}).") from None
        if not body.get("ok"):
            raise ServiceError("Telegram", f"رفض Telegram الطلب: {str(body.get('description'))[:100]}", body.get("error_code"))
        return body["result"]

    async def run(self) -> None:
        if not self.token:
            return
        offset, wait = 0, 2.0
        while True:
            try:
                updates = await self.call("getUpdates", 40, offset=offset, timeout=30, allowed_updates=["message", "callback_query"])
                wait = 2.0
                for u in updates:
                    offset = u["update_id"] + 1
                    self._spawn(self._handle(u))
            except ServiceError as e:
                if e.status in (401, 404):
                    log.warning("رمز بوت Telegram غير صالح")
                    self.core.issues.append({"key": "TELEGRAM_BOT_TOKEN", "message": "رمز بوت Telegram غير صالح. راجعه في الإعدادات."})
                    return
                log.info("%s", e.message)
                await asyncio.sleep(wait)
                wait = min(60, wait * 2)

    def _spawn(self, coro) -> None:
        async def safe() -> None:
            try:
                await coro
            except ServiceError as e:
                log.info("%s", e.message)
            except Exception:
                log.exception("خطأ في رسالة Telegram")
        task = asyncio.create_task(safe())
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)

    async def _handle(self, u: dict) -> None:
        if q := u.get("callback_query"):
            if q["from"]["id"] == self.owner:
                key, _, answer = str(q.get("data")).partition(":")
                if (f := self.pending.get(key)) and not f.done():
                    f.set_result(answer == "yes")
            await self.call("answerCallbackQuery", callback_query_id=q["id"])
            return
        m = u.get("message") or {}
        chat = m.get("chat") or {}
        if chat.get("type") != "private" or not m.get("from"):
            return
        if chat["id"] != self.owner:
            return await self._pair(chat["id"], str(m.get("text") or "").strip())
        text = str(m.get("text") or "").strip()
        async with self.turn:
            try:
                await self.call("sendChatAction", chat_id=chat["id"], action="typing")
                if voice := m.get("voice"):
                    text = await self._listen(voice)
                    if not text:
                        return await self.send("لم أسمع كلامًا واضحًا. أعد من فضلك.")
                if text and text != "/start":
                    reply = await agent.ask(self.core, self.convo, text[:4000], self._confirm, HIDDEN)
                    await self.send(reply)
                    if m.get("voice"):
                        await self._speak(reply)
                elif text:
                    await self.send(f"أنا معك، {self.core.settings.user_title}.")
            except ServiceError as e:
                await self.send(e.message)

    async def _pair(self, chat: int, text: str) -> None:
        """أي شخص يجد البوت لا يحصل على شيء دون الكود الظاهر على شاشة الجهاز."""
        if self.owner is not None:
            return
        now = time.monotonic()
        if self.code and now < self.code_until and chat == self.asking and text:
            self.tries += 1
            if secrets.compare_digest(text.encode(), self.code.encode()):
                self.core.db.run("INSERT OR REPLACE INTO meta VALUES('telegram_owner',?)", str(chat))
                self.code = ""
                await self.call("sendMessage", chat_id=chat, text="تم الربط. كلمني من هنا كتابة أو بصوتك.")
                if self.core.session:
                    await self.core.session.send("notice", key="TELEGRAM", message="تم ربط هاتفك بـ Telegram.")
                return
            if self.tries >= TRIES:
                self.code, self.code_until = "", now + CODE_LIFE  # توقف حتى ينتهي الوقت
            return await self.call("sendMessage", chat_id=chat, text="الكود غير صحيح.")
        if now < self.code_until:
            return
        if not self.core.session:
            return await self.call("sendMessage", chat_id=chat, text="افتح نافذة جارفيس على الكمبيوتر، ثم أرسل /start.")
        self.code, self.code_until, self.tries, self.asking = f"{secrets.randbelow(10**6):06d}", now + CODE_LIFE, 0, chat
        await self.core.session.send("notice", key="TELEGRAM", message=f"كود ربط Telegram: {self.code}. اكتبه في المحادثة مع البوت. إن لم تطلبه أنت فتجاهله.")
        await self.call("sendMessage", chat_id=chat, text="اكتب الكود الظاهر الآن على شاشة جارفيس.")

    async def send(self, text: str) -> None:
        if self.token and (owner := self.owner):
            for part in (text[i:i + 4000] for i in range(0, len(text), 4000)):
                await self.call("sendMessage", chat_id=owner, text=part)

    async def _listen(self, voice: dict) -> str:
        if voice.get("file_size", 0) > MAX_VOICE:
            raise ServiceError("Telegram", "الرسالة الصوتية طويلة جدًا.")
        f = await self.call("getFile", file_id=voice["file_id"])
        try:
            r = await self.core.http.get(f"{self.base}/file/bot{self.token}/{f['file_path']}", timeout=30)
        except httpx.HTTPError:
            raise ServiceError("Telegram", "تعذر تنزيل الرسالة الصوتية.") from None
        return await self.core.groq.transcribe_file(r.content, "voice.ogg", "audio/ogg", self.core.vocabulary())

    async def _speak(self, text: str) -> None:
        """على الهاتف يمكن أن ننتظر صوت جارفيس قليلًا، ثم نكتفي بالاحتياطي."""
        text = speakable(text)[:700]
        mp3 = None
        if self.core.tts_ready:
            try:
                mp3 = await asyncio.wait_for(self.core.fish.mp3(text), 6 if not self.core.health.good else 20)
            except (ServiceError, asyncio.TimeoutError):
                pass
        if not mp3 and self.core.settings.backup_voice:
            try:
                mp3 = await backup_voice.fetch(text)
            except ServiceError:
                return
        if mp3:
            await self.call("sendVoice", 40, files={"voice": ("jarvis.mp3", mp3, "audio/mpeg")}, chat_id=str(self.owner))

    async def _confirm(self, question: str) -> bool:
        key = uuid.uuid4().hex[:16]
        future = self.pending[key] = asyncio.get_running_loop().create_future()
        try:
            sent = await self.call("sendMessage", chat_id=self.owner, text=question, reply_markup={"inline_keyboard": [[
                {"text": "أوافق", "callback_data": f"{key}:yes"}, {"text": "إلغاء", "callback_data": f"{key}:no"}]]})
            try:
                ok = await asyncio.wait_for(future, CONFIRM_FOR)
            except asyncio.TimeoutError:
                ok = False
            await self.call("editMessageReplyMarkup", chat_id=self.owner, message_id=sent["message_id"], reply_markup={"inline_keyboard": []})
            return ok
        finally:
            self.pending.pop(key, None)

    def forget(self) -> None:
        self.core.db.run("DELETE FROM meta WHERE key='telegram_owner'")
        self.code, self.code_until = "", 0.0
