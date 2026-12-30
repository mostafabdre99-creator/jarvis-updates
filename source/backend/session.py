"""جلسة صوتية واحدة: تربط الميكروفون وSTT وLLM والأدوات وTTS والواجهة."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
import uuid
from datetime import datetime

from fastapi import WebSocket

from . import games, quick, speedtest
from .learning import Plan, describe
from .errors import ServiceError
from .groq_client import ToolCall
from .registry import ToolContext, ToolError
from .speech import Speaker
from .voice import SAMPLE_RATE
from .text import SentenceSplitter, WakeWord, is_arabic, is_echo, language_of, normalize, parse_yes_no, sounds_finished
from .vad import Segmenter, load_vad
from .voiceprint import LEVELS, SAMPLES_NEEDED

log = logging.getLogger("jarvis.session")

FOLLOW_UP_SECONDS = 8.0
CONFIRM_TIMEOUT = 60.0
MAX_TOOL_ROUNDS = 6
FILLER_AFTER = 0.95   # إن لم يبدأ الرد خلالها قلنا "لحظة" من الصوت المحفوظ
CONTINUE_WITHIN = 1.5
HUSH = {"اسكت", "اسكت خلاص", "بس خلاص", "كفايه", "كفايه كده", "shut up", "be quiet", "quiet"}
HALT = {"وقف", "توقف", "بس", "خلاص", "ستوب", "stop", "stop it", "enough"}
ENROLL_LINES = ("جارفيس", "يا جارفيس، كم الساعة؟", "أنا صاحب هذا الجهاز، وهذا صوتي الطبيعي", "جارفيس، افتح يوتيوب وارفع الصوت قليلًا")


class Session:
    def __init__(self, ws: WebSocket, core):
        self.ws, self.core, self.s = ws, core, core.settings
        self.state = "idle"
        self.closed = False
        self.done: list[tuple[str, dict]] = []   # ما نفذه النموذج في الدور الحالي
        self.quiet = False
        self.voice_on = True
        self.mic_on = False
        self.segmenter = Segmenter(load_vad())
        self.wake = WakeWord(self.s.assistant_name)
        self.turn_task: asyncio.Task | None = None
        self.turn = 0
        self.window_task: asyncio.Task | None = None
        self.speculative: asyncio.Task | None = None
        self.segment_active = False
        self.woken = False            # سمعنا الاسم في المقطع الحالي
        self.scan: asyncio.Task | None = None
        self.emit = None                            # يرسل صوتًا على مسار الرد الحالي
        self.last_pcm, self.last_end = b"", 0.0     # آخر مقطع، لو أكمل المستخدم جملته بعد سكتة
        self.scan_at = 0
        self.enroll: list | None = None   # عينات بصمة الصوت أثناء التسجيل
        self.trusted = False             # نقر المستخدم على الواجهة، فلا حاجة لبصمة صوته
        self._assistant_with_calls: dict = {}
        self.carry = b""              # كلام قوطع قبل تحويله إلى نص؛ يُضم إلى ما بعده
        self.tts: Speaker | None = None
        self.stream = 0               # رقم مسار الصوت؛ الواجهة تتجاهل المسارات الملغاة
        self.playback: dict[int, asyncio.Event] = {}
        self.audio_ms = 0.0
        self.pending: tuple[str, asyncio.Future] | None = None
        self.spoken = ""              # آخر ما قاله المساعد، لكشف الصدى
        self.spoken_at = 0.0
        self.language = "ar"
        self.timing: dict[str, float] = {}
        self.background: set[asyncio.Task] = set()
        self._tts_notice = False
        self.frame: asyncio.Future | None = None
        self.camera_on = False
        self.cut_at = 0.0                # متى قوطع آخر مرة وهو يتكلم
        self._send_lock = asyncio.Lock()

    # ---------- الإرسال ----------
    async def send(self, type_: str, **data) -> None:
        if self.closed:
            return
        try:
            async with self._send_lock:
                await self.ws.send_text(json.dumps({"type": type_, **data}, ensure_ascii=False))
        except Exception:
            self.closed = True

    async def set_state(self, state: str) -> None:
        if state != self.state:
            if self.state == "idle":
                self.quiet = games.playing(self.core.apps)   # فوق الألعاب لا يظهر شيء
            self.state = state
            await self.send("state", state=state, quiet=self.quiet)

    def _spawn(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self.background.add(task)

        def done(t: asyncio.Task) -> None:
            self.background.discard(t)
            if not t.cancelled() and t.exception():
                log.error("خطأ في مهمة خلفية", exc_info=t.exception())
        task.add_done_callback(done)
        return task

    # ---------- دورة الحياة ----------
    async def open(self) -> None:
        await self.send("hello", name=self.s.assistant_name, sample_rate=SAMPLE_RATE)
        await self.send("state", state=self.state)
        for issue in self.core.issues:
            await self.send("notice", **issue)

    async def close(self) -> None:
        self.closed = True
        self._resolve(False)
        await self.interrupt(notify=False)
        self._cancel_window()
        for task in list(self.background):
            task.cancel()

    # ---------- الرسائل الواردة ----------
    async def on_message(self, msg: dict) -> None:
        kind = msg.get("type")
        if kind == "text":
            text = str(msg.get("text", "")).strip()[:4000]
            if text:
                await self._submit_text(text)
        elif kind == "activate":
            self.carry = self.last_pcm = b""
            self.enroll = None
            await self.interrupt()
            await self.listen()
            self.trusted = True
        elif kind == "stop":
            self.carry = self.last_pcm = b""
            self.enroll = None
            self._resolve(False)
            await self.interrupt()
            self._cancel_window()
            await self.set_state("idle")
        elif kind == "confirmation_response":
            if self.pending and msg.get("id") == self.pending[0]:
                self._resolve(msg.get("approved") is True)
        elif kind == "playback_done":
            if ev := self.playback.get(msg.get("stream")):
                ev.set()
        elif kind == "voice":
            self.voice_on = bool(msg.get("enabled"))
            if not self.voice_on:
                await self._stop_audio()
        elif kind == "pick" and isinstance(msg.get("number"), int):
            await self.interrupt()
            self._start_turn(self._pick(msg["number"]))
        elif kind == "camera_frame":
            if self.frame and not self.frame.done():
                try:
                    data = base64.b64decode(str(msg.get("data") or ""), validate=True)
                except ValueError:
                    data = b""
                self.frame.set_result(data if data[:2] == b"\xff\xd8" else b"")
        elif kind == "speedtest":
            await self.interrupt()
            self._start_turn(self._speedtest())
        elif kind == "enroll":
            await self._start_enroll()
        elif kind == "forget_phone":
            self.core.telegram.forget()
        elif kind == "forget_voice":
            if self.core.voiceprint:
                self.core.voiceprint.delete()
        elif kind == "mic":
            self.mic_on = msg.get("enabled") is True
            if self.mic_on:
                return
            self.carry = b""
            self.segmenter.reset()
            self._drop_speculative()
            if self.state == "listening" and not self.pending:
                self._cancel_window()
                await self.set_state("idle")

    async def _submit_text(self, text: str) -> None:
        if self.pending:
            answer = parse_yes_no(text)
            await self.send("transcript", text=text)
            if answer is not None:
                self._resolve(answer)
                return
            if len(text.split()) <= 2 and not quick.match_all(text, self.core.knows_app):
                await self.send("error", message="لم أفهم جوابك. قل نعم أو لا." if self.language == "ar" else "Please say yes or no.")
                return   # السؤال ما زال مفتوحًا؛ كلمة لم نفهمها ليست رفضًا ولا موافقة
            self._resolve(False)
        self.carry = self.last_pcm = b""
        await self.interrupt()
        self._start_turn(self._respond(text, time.perf_counter()))

    # ---------- الصوت ----------
    async def on_audio(self, data: bytes) -> None:
        strict = self.pending is not None or self.state in ("speaking", "thinking")
        for kind, pcm in self.segmenter.push(data, strict):
            if self.enroll is not None:
                if kind == "end":
                    self._spawn(self._enroll_sample(pcm))
                continue
            if kind == "start":
                await self._speech_started()
            elif kind == "pause":
                self._drop_speculative()
                if not self.carry and self.core.groq.spare_hearing:
                    self.speculative = asyncio.create_task(
                        self._transcribe(pcm, True) if self.segment_active else self._if_called(pcm))
                    self.speculative.add_done_callback(lambda t: t.cancelled() or t.exception())
            elif kind == "resume":
                self._drop_speculative()
            elif kind == "drop":
                self._drop_speculative()
                if (self.segment_active or self.woken) and not self.pending:
                    await self.listen()
            elif kind == "end":
                await self._speech_ended(pcm)
        await self._maybe_finish_early()
        self._scan_for_name()

    async def _maybe_finish_early(self) -> None:
        """إن وصل النص والجملة مكتملة فلا داعي لانتظار بقية الصمت."""
        t = self.speculative
        if not (t and t.done() and self.segmenter.paused) or self.enroll is not None or t.cancelled() or t.exception():
            return
        text = t.result()
        if not text or not (sounds_finished(text) or quick.match_all(self.wake.match(text, True)[1], self.core.knows_app)):
            return
        if (pcm := self.segmenter.finish()) is not None:
            await self._speech_ended(pcm)

    def _prewarm(self) -> None:
        """يفتح الاتصال بالعقل بينما المستخدم ما زال يتكلم، فنوفر زمن المصافحة."""
        self._spawn(self.core.groq.warm())

    def _scan_for_name(self) -> None:
        """يفحص آخر ثانيتين كل 200 مللي ثانية أثناء الكلام، ليلتفت فور سماع اسمه."""
        seg, model = self.segmenter, self.core.wake_model
        if not model or not seg.in_speech or self.enroll is not None or self.segment_active or self.woken or (self.scan and not self.scan.done()):
            return
        if abs(len(seg.frames) - self.scan_at) < 6:
            return
        self.scan_at = len(seg.frames)
        frames = b"".join(seg.frames[-62:])

        async def scan() -> None:
            score, _ = await asyncio.to_thread(model.score, frames)
            # أشد من فحص نهاية الجملة، حتى لا ينتبه لكلام يشبه اسمه
            if score >= min(0.95, model.threshold + 0.25) and await self._is_owner(frames, scanning=True) and not self.woken and not self.segment_active and seg.in_speech:
                self.woken = True
                await self.interrupt()
                await self.send("wake", sound=False)
                await self.set_state("listening")
                self._prewarm()
        self.scan = self._spawn(scan())

    # ---------- بصمة الصوت ----------
    async def _is_owner(self, pcm: bytes, slack: float = 0.0, scanning: bool = False) -> bool:
        vp, level = self.core.voiceprint, LEVELS.get(self.s.voice_lock)
        if not vp or vp.profile is None or level is None:
            return True
        score = await asyncio.to_thread(vp.score, pcm)
        if score is None:
            return not scanning  # أثناء الكلام ننتظر حتى يكفي للحكم
        # المقطع أثناء الكلام قصير ونتيجته أقل ثباتًا، فنطلب تشابهًا أعلى قبل أن نلتفت
        if score >= level + (0.12 if scanning else -slack):
            return True
        if not scanning:
            log.info("صوت لا يشبه صاحب الجهاز (%.2f)", score)
        return False

    async def _start_enroll(self) -> None:
        await self.interrupt()
        self._cancel_window()
        if not self.core.voiceprint or not self.mic_on:
            await self.send("error", message="لا يمكن تسجيل الصوت الآن. تأكد من تشغيل الميكروفون.")
            return
        self.segmenter.reset()
        self.enroll = []
        await self.set_state("listening")
        await self._enroll_prompt()

    async def _enroll_prompt(self, note: str = "") -> None:
        n = len(self.enroll)
        await self.send("enroll", step=n + 1, total=SAMPLES_NEEDED, text=ENROLL_LINES[n], note=note)

    async def _enroll_sample(self, pcm: bytes) -> None:
        vp = self.core.voiceprint
        e = await asyncio.to_thread(vp.embed, pcm)
        if self.enroll is None or len(self.enroll) >= SAMPLES_NEEDED:
            return
        if e is None:
            return await self._enroll_prompt("لم أسمعك جيدًا، أعد من فضلك.")
        if self.enroll and max(float(e @ x) for x in self.enroll) < 0.25:
            return await self._enroll_prompt("يبدو هذا صوتًا مختلفًا، أعد من فضلك.")
        self.enroll.append(e)
        if len(self.enroll) < SAMPLES_NEEDED:
            return await self._enroll_prompt()
        vp.save(self.enroll)
        self.enroll = None
        await self.send("enroll_done")
        self._start_turn(self._speak_line(f"حفظت صوتك، {self.s.user_title}. من الآن أستجيب لك وحدك."))

    def _drop_speculative(self) -> None:
        if self.speculative:
            self.speculative.cancel()
            self.speculative = None

    async def _speech_started(self) -> None:
        self._cancel_window()
        if self.pending:
            self.segment_active = True
            await self._stop_audio()
        elif self.state in ("thinking", "speaking"):
            # في وضع المحادثة يقاطعه أي كلام. وإلا فاسمه وحده يقاطعه (راجع _scan_for_name)،
            # إلا إن كان المستخدم يكمل جملته نفسها قبل أن تُحوَّل إلى نص.
            unfinished = self.last_pcm and "audio" not in self.timing and time.perf_counter() - self.last_end < CONTINUE_WITHIN
            if unfinished and not self.carry:
                self.carry = self.last_pcm
            self.segment_active = self.s.chat_mode or bool(self.carry)
            if self.segment_active:
                await self.interrupt()
                history = self.core.conversation.messages
                if unfinished:  # نصف جملة؛ ستصل كاملة. نحذفها مع أي رد بدأ عليها ولم يُسمع
                    if history and str(history[-1].get("content")).endswith("[قوطع الرد]"):
                        history.pop()
                    if history and history[-1]["role"] == "user":
                        history.pop()
        else:
            self.segment_active = self.state == "listening"
        self.woken, self.scan_at = False, 0
        if self.segment_active:
            await self.set_state("listening")
            self._prewarm()

    async def _speech_ended(self, pcm: bytes) -> None:
        ended = time.perf_counter() - self.segmenter.last_silence_ms / 1000
        early, self.speculative = self.speculative, None
        if self.carry:
            pcm, self.carry = (self.carry + pcm)[-960_000:], b""
            if early:
                early.cancel()
                early = None
        if self.pending:
            self._spawn(self._answer_pending(pcm, early))
        elif self.segment_active:
            self.last_pcm, self.last_end = pcm, time.perf_counter()
            if self.turn_task and not self.turn_task.done():
                await self.interrupt()
            self._start_turn(self._voice_turn(pcm, early, ended))
        else:
            self._spawn(self._wake_check(pcm, early, ended, self.woken))

    async def _transcribe(self, pcm: bytes, active: bool) -> str:
        # التلميح يحسن كتابة الاسم، لكنه قد يختلقه، فلا نرسله حين نتأكد من أن الاسم قيل فعلًا
        words = self.core.vocabulary()
        return await self.core.groq.transcribe(pcm, f"جارفيس، {words}" if active else words)

    async def _if_called(self, pcm: bytes) -> str | None:
        """يحوّل الكلام إلى نص فقط إن سُمع الاسم على الجهاز. غير ذلك لا يغادر الصوت هذا الجهاز."""
        model = self.core.wake_model
        if not model:
            return None
        score, end = await asyncio.to_thread(model.score, pcm)
        if score < model.threshold:
            if score > 0.15:
                log.info("كلام يشبه الاسم، ولم ألتفت له (%.2f)", score)
            return None
        if not await self._is_owner(pcm[max(0, end - 20800) * 2:]):
            return None
        # نرسل ما يبدأ من الاسم، لا ما قيل قبله؛ إلا إن جاء الاسم في آخر الجملة
        if len(pcm) // 2 - end > 16000:
            pcm = pcm[max(0, end - 22400) * 2:]
        else:
            pcm = pcm[-16000 * 2 * 8:]
        text = await self._transcribe(pcm, False)
        if text and not self.wake.match(text, True)[0] and score > 0.9:
            text = await self._transcribe(pcm, True)  # أخطأ في إملاء الاسم: نعيد مع تلميح
        log.info("سمعت الاسم (%.2f)", score)
        return text

    async def _wake_check(self, pcm: bytes, early: asyncio.Task | None, ended: float, woken: bool) -> None:
        try:
            text = await (early or self._if_called(pcm))
        except asyncio.CancelledError:
            if early and early.cancelled():
                return
            raise
        except ServiceError as e:
            log.warning("كلمة التفعيل: %s", e.message)
            if e.status in (401, 429):
                await self.send("error", message=e.message)
            if woken:
                await self.set_state("idle")
            return
        called, rest = self.wake.match(text or "", True)
        if not called or self._is_own_voice(text):
            # كلام ليس موجهًا إلينا: لا نعرضه ولا نحفظه
            if woken and self.state == "listening" and not self.segmenter.in_speech:
                await self.set_state("idle")
            return
        if self.state in ("thinking", "speaking"):
            await self.interrupt()
        if rest:
            self.last_pcm, self.last_end = pcm, time.perf_counter()
            self._start_turn(self._respond(rest, ended))
        else:
            await self.send("wake", sound=True)  # تأكدنا من الاسم: "تفضل"
            await self.listen()

    async def _after_reply(self) -> None:
        """وضع المحادثة يبقيه مستمعًا بعد الرد. وإلا ينتظر اسمه، إلا إن سأل هو سؤالًا فينتظر جوابه."""
        if self.s.chat_mode or self.spoken.rstrip().endswith(("؟", "?")):
            await self.listen()
        else:
            await self.set_state("idle")

    async def _voice_turn(self, pcm: bytes, early: asyncio.Task | None, ended: float) -> None:
        if not self.trusted and not await self._is_owner(pcm):
            if early:
                early.cancel()
            await self._after_reply()
            return
        self.carry = pcm
        await self.set_state("thinking")
        try:
            text = await (early or self._transcribe(pcm, True))
        finally:
            if early and not early.done():
                early.cancel()
        self.carry = b""
        if not text or self._is_own_voice(text):
            await self.listen()
            return
        called, rest = self.wake.match(text)
        if called and not rest:
            await self.listen()
            return
        await self._respond(rest if called else text, ended)

    async def _answer_pending(self, pcm: bytes, early: asyncio.Task | None) -> None:
        if not await self._is_owner(pcm, slack=0.1):
            await self.send("error", message="لم أتعرف على صوتك. وافق أو ارفض من النافذة.")
            return
        text = await (early or self._transcribe(pcm, True))
        if not text or not self.pending or self._is_own_voice(text):
            return
        await self._submit_text(text)

    def _is_own_voice(self, text: str) -> bool:
        return time.monotonic() - self.spoken_at < 12 and is_echo(text, self.spoken)

    # ---------- نافذة المتابعة ----------
    async def listen(self) -> None:
        """يستمع 8 ثوانٍ دون حاجة لكلمة التفعيل، ثم يعود إلى السكون."""
        self._cancel_window()
        self.trusted = False
        if not self.mic_on:
            await self.set_state("idle")
            return
        await self.set_state("listening")

        async def expire() -> None:
            await asyncio.sleep(FOLLOW_UP_SECONDS)
            if self.state == "listening" and not self.segmenter.in_speech:
                await self.set_state("idle")
        self.window_task = asyncio.create_task(expire())

    def _cancel_window(self) -> None:
        if self.window_task:
            self.window_task.cancel()
            self.window_task = None

    # ---------- تشغيل الدور ومقاطعته ----------
    def _start_turn(self, coro) -> None:
        self._cancel_window()
        self.turn += 1
        self.turn_task = asyncio.create_task(self._guard(coro))

    async def _guard(self, coro) -> None:
        try:
            await coro
        except asyncio.CancelledError:
            raise
        except ServiceError as e:
            log.warning("%s: %s", e.service, e.message)
            await self._fail(e.message)
        except Exception:
            log.exception("خطأ غير متوقع أثناء الدور")
            await self._fail("حدث خطأ داخلي. التفاصيل في سجل الخادم.")
        finally:
            if self.tts:
                await self.tts.cancel()
                self.tts = None

    async def _fail(self, message: str) -> None:
        self.carry = b""
        await self.send("error", message=message)
        await self.set_state("error")
        await asyncio.sleep(1.5)
        await self._after_reply()

    async def interrupt(self, notify: bool = True) -> None:
        """يوقف الصوت أولًا، ثم يلغي التوليد الجاري."""
        if self.state in ("speaking", "thinking"):
            self.cut_at = time.monotonic()
        self._resolve(False)
        if notify:
            await self._stop_audio()
        task, self.turn_task = self.turn_task, None
        if task and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _stop_audio(self) -> None:
        """إيقاف الصوت الحالي نهائيًا، دون المساس ببقية الدور."""
        if self.stream:
            await self.send("stop_audio", stream=self.stream)
            if ev := self.playback.get(self.stream):
                ev.set()
        if self.tts:
            tts, self.tts = self.tts, None
            await tts.cancel()

    # ---------- الكلام ----------
    def _open_tts(self) -> None:
        if self.tts or not self.voice_on:
            return
        self.stream += 1
        stream, seq = self.stream, 0
        self.playback = {stream: asyncio.Event()}
        self.audio_ms = 0.0

        async def on_audio(pcm: bytes, real: bool = True) -> None:
            nonlocal seq
            if stream != self.stream:
                return
            if seq == 0 and not self.pending:
                await self.set_state("speaking")
            if real and "audio" not in self.timing:  # "لحظة" ليست ردًا، فلا تُحسب
                self.timing["audio"] = time.perf_counter()
                self._report_timing()
            self.audio_ms = self.audio_ms + len(pcm) / 2 / SAMPLE_RATE * 1000
            await self.send("audio_chunk", stream=stream, seq=seq, data=base64.b64encode(pcm).decode())
            seq += 1
        self.emit = on_audio
        self.tts = Speaker(self.core.voice, on_audio)

    async def _filler(self, ended: float) -> None:
        """إن تأخر الرد نقول "لحظة" فورًا من الصوت المحفوظ، فلا يبقى المستخدم في صمت."""
        await asyncio.sleep(max(0.0, ended + FILLER_AFTER - time.perf_counter()))
        stream = self.stream
        if self.tts and not self.tts.got_audio and not self.pending and self.state == "thinking" and self.emit:
            pcm = self.core.phrases.filler(self.language, "microsoft" if self.core.voice.good else "device")
            if pcm and stream == self.stream:
                self.timing["filler"] = 1
                await self.emit(pcm, False)

    def _say(self, sentence: str) -> None:
        self._open_tts()
        self.spoken = (self.spoken + " " + sentence)[-1500:]
        self.spoken_at = time.monotonic()
        if self.tts:
            self.timing.setdefault("sentence", time.perf_counter())
            self.tts.say(sentence)

    async def _drain_speech(self) -> None:
        """ينتظر انتهاء التوليد ثم انتهاء التشغيل الفعلي في المتصفح."""
        tts, stream = self.tts, self.stream
        if not tts:
            return
        await tts.finish()
        if tts.error:
            await self._tts_failed(tts.error)
        if tts.got_audio:
            await self.send("audio_end", stream=stream)
            try:
                await asyncio.wait_for(self.playback[stream].wait(), self.audio_ms / 1000 + 5)
            except asyncio.TimeoutError:
                pass
            self.spoken_at = time.monotonic()
        if self.tts is tts:
            self.tts = None

    async def _tts_failed(self, e: ServiceError) -> None:
        if not self._tts_notice:
            await self.send("error", message=f"{e.message} الرد مكتوب أمامك.")
            self._tts_notice = True

    def _report_timing(self) -> None:
        t = self.timing
        if "ended" not in t or t.get("reported"):
            return
        t["reported"] = 1
        ms = lambda a, b: round((t[b] - t[a]) * 1000) if a in t and b in t else None
        data = {"stt_ms": ms("ended", "text"), "llm_first_token_ms": ms("text", "token"),
                "first_sentence_ms": ms("token", "sentence"), "tts_first_audio_ms": ms("sentence", "audio"),
                "total_ms": ms("ended", "audio")}
        if "filler" in t:
            data["filler"] = True
        data["voice"] = self.tts.source if self.tts else "cache"
        log.info("الزمن: %s", " | ".join(f"{k}={v}" for k, v in data.items()))
        self._spawn(self.send("metrics", **data))

    # ---------- الموافقة ----------
    def _resolve(self, approved: bool) -> None:
        if self.pending and not self.pending[1].done():
            self.pending[1].set_result(approved)

    async def _confirm(self, question: str) -> bool:
        if self.language == "en":
            question = await self._in_english(question)
        cid = uuid.uuid4().hex
        future = asyncio.get_running_loop().create_future()
        self.pending = (cid, future)
        approved = False
        try:
            await self.send("confirmation_request", id=cid, message=question, timeout=CONFIRM_TIMEOUT)
            self._say(question)
            if self.tts:
                self.tts.end()
            await self.set_state("listening")
            approved = await asyncio.wait_for(future, CONFIRM_TIMEOUT)
        except asyncio.TimeoutError:
            pass
        finally:
            self.pending = None
            await self.send("confirmation_closed", id=cid, approved=approved)
        await self._stop_audio()
        await self.set_state("thinking")
        return approved

    # ---------- الرد ----------
    async def _respond(self, text: str, ended: float) -> None:
        convo = self.core.conversation
        self.timing = {"ended": ended, "text": time.perf_counter()}
        self.spoken = ""
        self.language = language_of(text)
        await self.set_state("thinking")
        await self.send("transcript", text=text)
        word = normalize(text)
        if word in HUSH or (word in HALT and time.monotonic() - self.cut_at < 5):
            await self.set_state("idle")   # "جارفيس، وقف" وهو يتكلم تعني اسكت، لا أوقف الموسيقى
            return
        if plan := self.core.mind.understand(text):
            return await self._run_plan(text, plan)
        if instant := quick.match_all(text, self.core.knows_app, self.core.here, self.core.is_open) or self.core.mind.compile(text, strict=True):
            return await self._run_quick(text, instant)
        convo.messages.append({"role": "user", "content": text})
        filler = self._spawn(self._filler(ended))
        self._open_tts()  # نفتح اتصال الصوت بالتوازي مع التفكير لتوفير زمن المصافحة

        ctx, self.done = self._tool_context(), []
        for round_ in range(MAX_TOOL_ROUNDS):
            tools = self.core.registry.schemas(self.s) if round_ < MAX_TOOL_ROUNDS - 1 else None
            calls = await self._stream_reply(tools)
            if not calls:
                break
            direct = await self._run_tools(calls, ctx)
            self.core.mind.note(text, self.done, by_model=bool(direct) and round_ == 0)
            if direct:
                # الأداة نفسها تعرف ماذا تقول: نوفر طلبًا ثانيًا للنموذج وثانية من الانتظار
                await self.send("response_delta", text=direct)
                splitter = SentenceSplitter()
                for sentence in splitter.feed(direct) + splitter.flush():
                    self._say(sentence)
                convo.messages.append({"role": "assistant", "content": direct})
                break
        filler.cancel()
        await self.send("response_end")
        await self._drain_speech()
        self._spawn(convo.compact(self.core.groq))
        await self._after_reply()

    async def _run_plan(self, text: str, plan: Plan) -> None:
        """جملة فهمها مما تعلمه، أو درس جديد."""
        ar, mind = self.language == "ar", self.core.mind
        log.info("التعلم: %s", plan.kind)
        if plan.kind == "teach_alias":
            mind.add_alias(*plan.learned)
            return await self._answer(text, f"فهمت. لما أسمع {plan.learned[0]}، هعرف إنك تقصد {plan.learned[1]}." if ar else f"Got it, {plan.learned[0]} means {plan.learned[1]}.")
        if plan.kind == "teach":
            problem = mind.add_skill(plan.name, plan.steps)
            if problem and not ar:
                problem = await self._in_english(problem)
            return await self._answer(text, problem or (f"اتعلمتها. لما تقول {plan.name}، {describe(plan.steps)}." if ar else f"Learned. Just say {plan.name}."))
        if plan.kind == "skill":
            return await self._run_skill(text, plan)
        after = ""
        if plan.learned:
            mind.add_alias(*plan.learned)
            after = " وهفتكرها المرة الجاية." if ar else " I'll remember that."
        await self._run_quick(text, plan.steps, after)

    async def _answer(self, text: str, reply: str) -> None:
        self.core.conversation.messages += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
        await self._speak_line(reply)

    async def _run_skill(self, text: str, plan: Plan) -> None:
        """كل الخطوات، ولو تعذرت واحدة. ولا نقول إنها تمت إلا إن أكدتها الأداة."""
        ctx, failed, done = self._tool_context(), [], 0
        for q in plan.steps:
            await self.send("tool_call", id="skill", name=q.tool)
            r = await self.core.registry.execute(q.tool, json.dumps(q.args), ctx)
            await self.send("tool_result", id="skill", name=q.tool, ok=r["ok"])
            log.info("مهارة، %s: %s", q.tool, "نجح" if r["ok"] else r.get("error"))
            done += r["ok"]
            if not r["ok"] and q.tool != "close_app":   # المغلق أصلًا لا يُعد فشلًا
                failed.append(describe([q]))
        if self.language == "ar":
            reply = f"{plan.name} جاهز." if not failed else f"نفذت {plan.name}، لكن لم أستطع أن {'، ولا أن '.join(failed)}." if done else f"لم أستطع تنفيذ {plan.name}."
        else:
            reply = f"{plan.name} is ready." if not failed else f"I ran {plan.name}, but some steps failed." if done else f"I couldn't run {plan.name}."
        await self._answer(text, reply)

    async def _run_quick(self, text: str, steps: list[quick.Quick], after: str = "") -> None:
        """أمر معروف: ننفذه مباشرة، ولا نقول إنه تم إلا إن أكدت الأداة ذلك."""
        ctx, replies = self._tool_context(), []
        for q in steps:
            await self.send("tool_call", id="quick", name=q.tool)
            r = await self.core.registry.execute(q.tool, json.dumps(q.args), ctx)
            await self.send("tool_result", id="quick", name=q.tool, ok=r["ok"])
            log.info("أمر فوري %s: %s", q.tool, "نجح" if r["ok"] else r.get("error"))
            if r["ok"]:
                await self._show_list(r["result"])
                reply = q.reply(r["result"]) if q.reply else self.core.registry.tools[q.tool].say(q.args, r["result"], self.language == "ar")
                replies.append(reply or "تم.")
            else:
                replies.append(await self._in_english(r["error"]) if self.language == "en" else r["error"])
                break
        else:
            replies[-1] += after
        self.core.mind.note(text, [(q.tool, q.args) for q in steps])
        reply = " ".join(replies)
        self.core.conversation.messages += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
        await self._speak_line(reply)

    def _tool_context(self) -> ToolContext:
        c = self.core
        ctx = ToolContext(self.s, c.db, c.http, self._confirm, c.conversation.reset, c.apps, c.files, c.groq,
                          self._camera, c.mind, self.language, lambda text: self.send("step", text=text))
        ctx.execute = lambda name, args: c.registry.execute(name, json.dumps(args), ctx)
        return ctx

    async def _camera(self, on: bool | None = None) -> bytes | None:
        """يشغل الكاميرا أو يوقفها، أو (دون قيمة) يطلب لقطة واحدة من الواجهة."""
        if on is not None:
            self.camera_on = on
            await self.send("camera", on=on)
            return None
        future = self.frame = asyncio.get_running_loop().create_future()
        await self.send("camera_shot")
        try:
            data = await asyncio.wait_for(future, 20)
        except asyncio.TimeoutError:
            raise ToolError("لم تفتح الكاميرا.")
        finally:
            self.frame = None
        if not data:
            raise ToolError("لم أستطع فتح الكاميرا. تأكد أنها موصلة وغير مستخدمة في برنامج آخر.")
        return data

    async def _in_english(self, text: str) -> str:
        """رسائل الأدوات بالعربية. من سأل بالإنجليزية يسمع الرد بها."""
        try:
            return await self.core.groq.complete([{"role": "system", "content": "Translate this assistant message to natural spoken English. Output only the translation."},
                                                  {"role": "user", "content": text}], 200) or text
        except ServiceError:
            return "Sorry, I couldn't do that."

    async def _speedtest(self) -> None:
        self.timing, self.spoken, self.language = {}, "", "ar"
        await self.set_state("thinking")
        await self.send("transcript", text="قياس السرعة")
        await self.send("response_delta", text="أقيس من جهازك، ثوانٍ…")
        rows, summary = await speedtest.run(self.core)
        await self.send("report", rows=rows)
        self._say(summary)
        await self.send("response_end")
        await self._drain_speech()
        await self._after_reply()

    async def _show_list(self, result) -> None:
        items = result.get("list") or result.get("choices") if isinstance(result, dict) else None
        if items and isinstance(items, list) and isinstance(items[0], dict) and "number" in items[0]:
            await self.send("list", items=items)

    async def _speak_line(self, text: str) -> None:
        await self.send("response_delta", text=text)
        splitter = SentenceSplitter()
        for sentence in splitter.feed(text) + splitter.flush():
            self._say(sentence)
        await self.send("response_end")
        await self._drain_speech()
        await self._after_reply()

    async def _pick(self, number: int) -> None:
        self.timing, self.spoken = {}, ""
        await self.set_state("thinking")
        await self._run_quick(f"افتح رقم {number}", [quick.Quick("open_number", {"number": number})])

    async def brief(self) -> None:
        self._start_turn(self._respond("أعطني ملخص الصباح", time.perf_counter()))

    async def _stream_reply(self, tools: list[dict] | None) -> list[ToolCall]:
        convo, splitter = self.core.conversation, SentenceSplitter()
        epoch, reply, calls = convo.epoch, "", []
        done = False
        try:
            for attempt in range(2):
                try:
                    async for ev in self.core.groq.chat(convo.build(), tools):
                        if ev.text:
                            self.timing.setdefault("token", time.perf_counter())
                            reply += ev.text
                            await self.send("response_delta", text=ev.text)
                            for sentence in splitter.feed(ev.text):
                                self._say(sentence)
                        calls = ev.tool_calls or calls
                    break
                except ServiceError as e:
                    # النموذج يخطئ أحيانًا في صياغة استدعاء الأداة (400)، فنعيد مرة إن لم يظهر شيء بعد
                    if e.status != 400 or reply or attempt:
                        raise
            for sentence in splitter.flush():
                self._say(sentence)
            done = True
        finally:
            # عند المقاطعة نحفظ ما قيل فعلًا حتى يبقى السياق صحيحًا
            if epoch == convo.epoch and not calls and reply.strip():
                convo.messages.append({"role": "assistant", "content": reply.strip() + ("" if done else " [قوطع الرد]")})
        if calls:
            for i, c in enumerate(calls):
                c.id = c.id or f"call_{uuid.uuid4().hex[:8]}_{i}"
            self._assistant_with_calls = {"role": "assistant", "content": reply, "tool_calls": [
                {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments or "{}"},
                 **({"extra_content": c.extra} if c.extra else {})} for c in calls]}
        elif not reply.strip():
            raise ServiceError("Groq", "وصل رد فارغ من Groq. أعد المحاولة.")
        return calls

    async def _run_tools(self, calls: list[ToolCall], ctx: ToolContext) -> str:
        """ينفذ الأدوات، ويعيد جملة الختام إن كانت معروفة ولم تبقَ خطوات."""
        said: list[str | None] = []
        convo = self.core.conversation
        results: dict[str, dict] = {}
        try:
            for c in calls:
                await self.send("tool_call", id=c.id, name=c.name)
                tool = self.core.registry.tools.get(c.name)
                if tool and tool.notice and not self.spoken and "filler" not in self.timing:
                    self._say(tool.notice[0 if self.language == "ar" else 1])
                results[c.id] = await self.core.registry.execute(c.name, c.arguments, ctx)
                log.info("أداة %s%s: %s", c.name, f" {c.arguments[:60]}" if c.name == "media_control" else "", "نجحت" if results[c.id]["ok"] else results[c.id].get("error"))
                await self.send("tool_result", id=c.id, name=c.name, ok=results[c.id]["ok"])
                r = results[c.id]
                await self._show_list(r.get("result"))
                try:
                    args = json.loads(c.arguments or "{}")
                    more = args.pop("more_steps", False)
                    if r["ok"] and "choices" not in (r.get("result") or {}):
                        self.done.append((c.name, args))
                    said.append(tool.say(args, r["result"], self.language == "ar") if r["ok"] and tool.say and not more else None)
                except (ValueError, KeyError, TypeError, AttributeError):
                    said.append(None)
        finally:
            # السجل يبقى متسقًا حتى لو قوطعنا بين أداتين
            convo.messages.append(self._assistant_with_calls)
            for c in calls:
                result = results.get(c.id, {"ok": False, "error": "قوطع قبل التأكد من اكتماله."})
                convo.messages.append({"role": "tool", "tool_call_id": c.id, "name": c.name,
                                       "content": json.dumps(result, ensure_ascii=False)[:6000]})
        return " ".join(said) if said and all(said) else ""

    # ---------- التذكيرات ----------
    def available(self) -> bool:
        busy = self.turn_task and not self.turn_task.done()
        return not (self.closed or busy or self.pending or self.segmenter.in_speech) and self.state in ("idle", "listening")

    async def announce(self, reminder: dict) -> None:
        late = time.time() - reminder["due"] > 90
        when = datetime.fromtimestamp(reminder["due"], self.s.tz)
        if is_arabic(reminder["content"]):
            text = f"{self.s.user_title}، تذكير: {reminder['content']}."
            if late:
                text += f" كان موعده {when:%H:%M}، ولم أكن أعمل حينها."
        else:
            text = f"Sir, a reminder: {reminder['content']}."
            if late:
                text += f" It was due at {when:%H:%M}, while I was offline."

        async def speak() -> None:
            self.timing, self.spoken = {}, ""
            await self.send("response_start")
            await self.send("response_delta", text=text)
            self.core.conversation.messages.append({"role": "assistant", "content": text})
            self._say(text)
            await self.send("response_end")
            await self._drain_speech()
            await self._after_reply()
        self._start_turn(speak())
