"""سجل الأدوات: يكتشف ملفات tools/ تلقائيًا، ويفرض الموافقة قبل أي إجراء حساس."""
from __future__ import annotations

import asyncio
import importlib
import inspect
import json
import logging
import pkgutil
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import httpx

from .config import Settings
from .db import DB
from .redact import clean

log = logging.getLogger("jarvis.tools")
Confirm = Callable[[str], Awaitable[bool]]


class ToolError(Exception):
    """خطأ متوقع تصل رسالته إلى النموذج ليشرحه للمستخدم."""


@dataclass
class ToolContext:
    settings: Settings
    db: DB
    http: httpx.AsyncClient
    confirm: Confirm | None = None
    forget_conversation: Callable[[], None] = lambda: None
    apps: Any = None    # فهرس البرامج
    files: Any = None   # فهرس الملفات
    brain: Any = None   # للنظر في الصور
    camera: Callable[..., Awaitable[Any]] | None = None
    mind: Any = None    # ما تعلمه من صاحبه
    language: str = "ar"
    status: Callable[[str], Awaitable[None]] | None = None    # خطوة جارية تظهر على الشاشة
    execute: Callable[[str, dict], Awaitable[dict]] | None = None   # أداة أخرى، بقواعد الموافقة نفسها


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    fn: Callable[..., Any]
    # دالة (ctx, args) تعيد نص سؤال الموافقة، أو None إن كان الإجراء آمنًا
    confirm: Callable[[ToolContext, dict], str | None] | None = None
    timeout: float = 20
    notice: tuple[str, str] | None = None  # ما يقوله (عربي، إنجليزي) قبل أداة بطيئة
    # (args, result, ar) -> جملة تُقال مباشرة بعد النجاح، فلا ننتظر النموذج ليصوغها. None = دع النموذج يصوغ
    say: Callable[[dict, Any, bool], str | None] | None = None
    needs: Callable[[Settings], bool] | None = None   # أداة لخدمة لم تُربط بعد لا تُعرض على النموذج

    def schema(self) -> dict:
        params = self.parameters
        if self.say:  # يخبرنا النموذج إن بقيت خطوات، وإلا ننهي الرد فورًا
            params = {**params, "properties": {**params["properties"], "more_steps": {"type": "boolean", "description": "true only if the request needs another tool after this"}}}
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": params}}


_registered: dict[str, Tool] = {}


def tool(name: str, description: str, properties: dict | None = None, required: list[str] | None = None,
         confirm: Callable[[ToolContext, dict], str | None] | None = None, timeout: float = 20,
         notice: tuple[str, str] | None = None, say: Callable[[dict, Any, bool], str | None] | None = None,
         needs: Callable[[Settings], bool] | None = None):
    def wrap(fn):
        _registered[name] = Tool(name, description, {
            "type": "object", "properties": properties or {}, "required": required or []}, fn, confirm, timeout, notice, say, needs)
        return fn
    return wrap


_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool}


@dataclass
class Registry:
    tools: dict[str, Tool] = field(default_factory=dict)

    @classmethod
    def discover(cls, package: str = "tools") -> "Registry":
        pkg = importlib.import_module(package)
        for info in pkgutil.iter_modules(pkg.__path__):
            if info.name.startswith("_"):
                continue
            try:
                importlib.import_module(f"{package}.{info.name}")
            except Exception:
                log.exception("تعذر تحميل الأداة %s، سنكمل بدونها", info.name)
        return cls(dict(_registered))

    def schemas(self, s: Settings | None = None) -> list[dict]:
        return [t.schema() for t in self.tools.values() if not t.needs or (s and t.needs(s))]

    @staticmethod
    def _validate(t: Tool, raw: str) -> dict:
        try:
            args = json.loads(raw or "{}")
        except json.JSONDecodeError:
            raise ToolError("المعاملات ليست JSON صالحًا.")
        if not isinstance(args, dict):
            raise ToolError("المعاملات يجب أن تكون كائن JSON.")
        props = t.parameters["properties"]
        args = {k: v for k, v in args.items() if k in props and v is not None}
        for key in t.parameters["required"]:
            if key not in args:
                raise ToolError(f"المعامل {key} مطلوب.")
        for key, value in args.items():
            spec = props[key]
            kind = spec.get("type")
            if kind == "integer" and isinstance(value, (str, float)):
                try:
                    value = args[key] = int(value)
                except ValueError:
                    raise ToolError(f"المعامل {key} يجب أن يكون رقمًا صحيحًا.")
            if kind in _TYPES and (not isinstance(value, _TYPES[kind]) or (kind != "boolean" and isinstance(value, bool))):
                raise ToolError(f"نوع المعامل {key} غير صحيح.")
            if "enum" in spec and value not in spec["enum"]:
                raise ToolError(f"قيمة {key} يجب أن تكون من: {', '.join(map(str, spec['enum']))}.")
        return args

    async def execute(self, name: str, raw_args: str, ctx: ToolContext) -> dict:
        t = self.tools.get(name)
        if not t or (t.needs and not t.needs(ctx.settings)):
            return {"ok": False, "error": f"لا توجد أداة باسم {name}."}
        try:
            args = self._validate(t, raw_args)
            question = await asyncio.to_thread(t.confirm, ctx, args) if t.confirm else None
            if question is not None:
                # الشرط هنا في الكود: لا طريق إلى التنفيذ دون موافقة، مهما قال النموذج
                if ctx.confirm is None or not await ctx.confirm(question):
                    return {"ok": False, "status": "not_approved", "error": "لم يوافق المستخدم، ولم يُنفذ الإجراء."}
            if inspect.iscoroutinefunction(t.fn):
                result = await asyncio.wait_for(t.fn(ctx, **args), t.timeout)
            else:
                result = await asyncio.wait_for(asyncio.to_thread(t.fn, ctx, **args), t.timeout)
            return {"ok": True, "result": clean(result)}
        except ToolError as e:
            return {"ok": False, "error": str(e)}
        except asyncio.TimeoutError:
            return {"ok": False, "error": "استغرقت الأداة وقتًا أطول من المسموح."}
        except Exception as e:
            log.exception("فشلت الأداة %s", name)
            return {"ok": False, "error": f"فشل داخلي في الأداة ({type(e).__name__})."}
