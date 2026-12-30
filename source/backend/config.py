"""قراءة الإعدادات من .env والتحقق منها."""
from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
# مجلد بيانات المستخدم: البرنامج المثبَّت يمرره كي تبقى المفاتيح والذاكرة بعد التحديث
HOME = Path(os.environ.get("JARVIS_HOME") or ROOT)

# المحركات المقبولة في ترويسة `model` لنقطة /v1/tts.
# مهم: Fish تُحوِّل أي اسم غير معروف إلى s3-pro وتحاسب عليه، لذا نتحقق هنا بأنفسنا.
FISH_ENGINES = {"s1", "s2-pro", "s2.1-pro", "s2.1-pro-free", "drama-3", "s3-pro", "s3-pro-free"}


@dataclass
class Settings:
    groq_api_key: str = field(default="", repr=False)
    groq_llm_model: str = "openai/gpt-oss-120b"
    groq_stt_model: str = "whisper-large-v3"
    gemini_api_key: str = field(default="", repr=False)
    nvidia_api_key: str = field(default="", repr=False)
    custom_base_url: str = ""          # أي خدمة بصيغة OpenAI، بمفتاح المستخدم
    custom_api_key: str = field(default="", repr=False)
    custom_model: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    calendar_ics: str = field(default="", repr=False)      # رابط سري: من يملكه يقرأ التقويم
    gmail_address: str = ""
    gmail_password: str = field(default="", repr=False)
    telegram_token: str = field(default="", repr=False)
    fish_api_key: str = field(default="", repr=False)
    fish_voice_id: str = ""
    fish_tts_model: str = "s3-pro-free"
    assistant_name: str = "Jarvis"
    user_title: str = "سيدي"
    timezone: str = "Africa/Cairo"
    default_city: str = ""
    wake_sensitivity: str = "normal"
    backup_voice: bool = True   # صوت مجاني حين يتأخر Fish
    speech_language: str = "auto"   # تلقائي بين العربية والإنجليزية. ar أو en للاختبار فقط
    voice_lock: str = "normal"
    brief_time: str = ""
    chat_mode: bool = False   # متابعة الحديث ومقاطعته دون ذكر الاسم
    host: str = "127.0.0.1"
    port: int = 8000
    groq_base_url: str = "https://api.groq.com/openai/v1"
    fish_base_url: str = "https://api.fish.audio"
    db_path: Path = HOME / "data" / "jarvis.db"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def fish_ws_url(self) -> str:
        return self.fish_base_url.replace("http", "ws", 1) + "/v1/tts/live"

    @property
    def tts_configured(self) -> bool:
        return bool(self.fish_api_key and self.fish_voice_id and self.fish_tts_model in FISH_ENGINES)


def safe_base(url: str) -> str:
    """المفتاح لا يُرسل إلا عبر https، أو إلى هذا الجهاز نفسه."""
    url = url.rstrip("/").removesuffix("/chat/completions")
    return url if re.match(r"https://|http://(?:127\.0\.0\.1|localhost)[:/]", url) else ""


def load_settings(env_file: Path | None = None) -> Settings:
    env = {**dotenv_values(env_file or HOME / ".env", encoding="utf-8-sig", interpolate=False), **os.environ}

    def get(key: str, default: str = "") -> str:
        return (env.get(key) or "").strip().strip("\"'") or default

    d = Settings()
    return Settings(
        groq_api_key=get("GROQ_API_KEY"),
        groq_llm_model=get("GROQ_LLM_MODEL", d.groq_llm_model),
        groq_stt_model=get("GROQ_STT_MODEL", d.groq_stt_model),
        gemini_api_key=get("GEMINI_API_KEY"),
        nvidia_api_key=get("NVIDIA_API_KEY"),
        custom_base_url=safe_base(get("CUSTOM_BASE_URL")),
        custom_api_key=get("CUSTOM_API_KEY"),
        custom_model=get("CUSTOM_MODEL"),
        gemini_base_url=get("GEMINI_BASE_URL", d.gemini_base_url).rstrip("/"),
        nvidia_base_url=get("NVIDIA_BASE_URL", d.nvidia_base_url).rstrip("/"),
        calendar_ics=u if (u := get("GOOGLE_CALENDAR_ICS").replace("webcal://", "https://")).startswith("https://") else "",
        gmail_address=get("GMAIL_ADDRESS"),
        gmail_password=get("GMAIL_APP_PASSWORD").replace(" ", ""),
        telegram_token=get("TELEGRAM_BOT_TOKEN"),
        fish_api_key=get("FISH_API_KEY"),
        fish_voice_id=get("FISH_VOICE_MODEL_ID"),
        fish_tts_model=get("FISH_TTS_MODEL", d.fish_tts_model),
        assistant_name=get("ASSISTANT_NAME", d.assistant_name),
        user_title=get("USER_TITLE", d.user_title),
        timezone=get("USER_TIMEZONE", d.timezone),
        default_city=get("DEFAULT_CITY"),
        backup_voice=get("BACKUP_VOICE", "1") == "1",
        voice_lock=get("VOICE_LOCK", "normal"),
        brief_time=get("BRIEF_TIME"),
        chat_mode=get("CHAT_MODE") == "1",
        wake_sensitivity=get("WAKE_SENSITIVITY", "normal"),
        host=get("HOST", d.host),
        port=int(get("PORT", str(d.port))),
        groq_base_url=get("GROQ_BASE_URL", d.groq_base_url).rstrip("/"),
        fish_base_url=get("FISH_BASE_URL", d.fish_base_url).rstrip("/"),
        db_path=Path(get("JARVIS_DB", str(d.db_path))),
    )


def static_issues(s: Settings) -> list[dict]:
    """مشاكل تُكتشف دون اتصال بالإنترنت."""
    issues = []
    silent = "سأرد بالصوت الاحتياطي." if s.backup_voice else "سأرد نصًا دون صوت."

    def add(key: str, message: str) -> None:
        issues.append({"key": key, "message": message})

    if not s.groq_api_key:
        add("GROQ_API_KEY", "المفتاح GROQ_API_KEY ناقص في ملف .env. لا يمكنني السمع بدونه.")
    if not s.fish_api_key:
        add("FISH_API_KEY", f"المفتاح FISH_API_KEY ناقص في ملف .env. {silent}")
    if not s.fish_voice_id:
        add("FISH_VOICE_MODEL_ID", f"FISH_VOICE_MODEL_ID ناقص في ملف .env. {silent}")
    elif s.fish_voice_id in FISH_ENGINES:
        add("FISH_VOICE_MODEL_ID", "FISH_VOICE_MODEL_ID يحمل اسم محرك. ضع فيه معرّف الصوت من صفحة الصوت.")
    if s.fish_tts_model not in FISH_ENGINES:
        add("FISH_TTS_MODEL",
            f"اسم المحرك FISH_TTS_MODEL={s.fish_tts_model} غير معروف. القيم المقبولة: {', '.join(sorted(FISH_ENGINES))}.")
    try:
        s.tz
    except Exception:
        add("USER_TIMEZONE", f"المنطقة الزمنية {s.timezone} غير صحيحة. سأستخدم Africa/Cairo.")
        s.timezone = "Africa/Cairo"
    return issues


class RedactingFormatter(logging.Formatter):
    """يحجب المفاتيح من كل سطر في السجل، بما فيه تتبّع الأخطاء."""

    def __init__(self, fmt: str, secrets: list[str]):
        super().__init__(fmt, "%H:%M:%S")
        self.secrets = [x for x in secrets if x]

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        for secret in self.secrets:
            text = text.replace(secret, "***")
        return text


def setup_logging(s: Settings) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s",
                                            [s.groq_api_key, s.fish_api_key, s.gemini_api_key, s.nvidia_api_key, s.custom_api_key,
                                             s.calendar_ics, s.gmail_password, s.telegram_token]))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    for noisy in ("httpx", "httpcore", "websockets", "uvicorn.access", "comtypes"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
