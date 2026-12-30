"""العقول المتاحة: Groq أولًا، ثم Gemini وNVIDIA، ومفتاح مدفوع إن وُجد. كلها بصيغة OpenAI."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from .config import Settings

SKIP_SIGNATURE = "skip_thought_signature_validator"   # من وثائق Gemini: لاستدعاء أداة لم يصدر عن Gemini نفسه


@dataclass
class Model:
    id: str
    provider: str       # groq | gemini | nvidia | custom
    base: str
    key: str = field(repr=False, default="")
    vision: bool = False

    @property
    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}

    def options(self, max_tokens: int) -> dict:
        """ما يقبله كل مزود. التفكير الطويل يؤخر الكلام، فنطلب أقله."""
        if self.provider == "groq":
            out: dict = {"max_completion_tokens": max_tokens, "temperature": 0.4}
            if self.id.startswith("openai/gpt-oss"):
                out |= {"reasoning_effort": "low", "include_reasoning": False}
            elif self.id.startswith("qwen/"):
                out |= {"reasoning_effort": "none", "reasoning_format": "hidden"}
            return out
        if self.provider == "gemini":
            return {"max_tokens": max_tokens + 2000, "reasoning_effort": "low"}  # التفكير محسوب من الحد
        if self.provider == "nvidia":
            return {"max_tokens": max_tokens, "temperature": 0.4, "reasoning_effort": "none"}
        return {}

    def adapt(self, messages: list[dict]) -> list[dict]:
        """توقيع التفكير يخص Gemini: يشترطه في كل استدعاء أداة، ويرفضه غيره."""
        if not any(m.get("tool_calls") for m in messages):
            return messages
        messages = copy.deepcopy(messages)
        for m in messages:
            for i, c in enumerate(m.get("tool_calls") or []):
                extra = c.pop("extra_content", None)
                if self.provider == "gemini" and (extra or i == 0):
                    c["extra_content"] = extra or {"google": {"thought_signature": SKIP_SIGNATURE}}
        return messages


def chat_models(s: Settings) -> list[Model]:
    out = []
    if s.custom_base_url and s.custom_model:
        out.append(Model(s.custom_model, "custom", s.custom_base_url, s.custom_api_key))
    if s.groq_api_key:
        out += [Model(m, "groq", s.groq_base_url, s.groq_api_key) for m in
                dict.fromkeys([s.groq_llm_model, "openai/gpt-oss-20b"])]
    if s.gemini_api_key:
        out += [Model(m, "gemini", s.gemini_base_url, s.gemini_api_key, True) for m in ("gemini-3.8-flash", "gemini-3.5-flash-lite")]
    if s.nvidia_api_key:
        out.append(Model("nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia", s.nvidia_base_url, s.nvidia_api_key))
    if s.groq_api_key:   # حده للطلب الواحد صغير، فهو آخر ما نجربه
        out.append(Model("qwen/qwen3.8-27b", "groq", s.groq_base_url, s.groq_api_key))
    return out


def pilot_models(s: Settings, chat: list[Model]) -> list[Model]:
    """قيادة البرامج تستهلك طلبات كثيرة، فنبدأ بغير Groq إن وُجد مفتاح له."""
    out = [m for m in chat if m.provider == "custom"]
    if s.nvidia_api_key:
        out.append(Model("qwen/qwen4-35b-a3b", "nvidia", s.nvidia_base_url, s.nvidia_api_key))
    out += [m for m in chat if m.provider == "gemini"]
    return out + [m for m in chat if m.provider == "groq"]


def vision_models(s: Settings) -> list[Model]:
    out = []
    if s.groq_api_key:
        out.append(Model("qwen/qwen3.8-27b", "groq", s.groq_base_url, s.groq_api_key, True))
    if s.gemini_api_key:
        out += [Model(m, "gemini", s.gemini_base_url, s.gemini_api_key, True) for m in ("gemini-3.8-flash", "gemini-3.5-flash-lite")]
    if s.nvidia_api_key:
        out.append(Model("nvidia/nemotron-3-nano-omni-30b-a3b-reasoning", "nvidia", s.nvidia_base_url, s.nvidia_api_key, True))
    return out
