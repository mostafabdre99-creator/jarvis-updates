"""العقول المتاحة: Gemini أولًا، ثم NVIDIA، وGroq آخرًا كي يبقى رصيده اليومي للبحث. ومفتاح مدفوع يسبق الجميع إن وُجد."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from .config import Settings

effort = {"quick": "minimal"}   # أقل تفكير لنماذج Gemini. إن رفضته الخدمة نعود إلى low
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

    def options(self, max_tokens: int, quick: bool = False) -> dict:
        """ما يقبله كل مزود. التفكير الطويل يؤخر الكلام، فنطلب أقله."""
        if self.provider == "groq":
            out: dict = {"max_completion_tokens": max_tokens, "temperature": 0.2}
            if self.id.startswith("openai/gpt-oss"):
                out |= {"reasoning_effort": "low", "include_reasoning": False}
            elif self.id.startswith("qwen/"):
                out |= {"reasoning_effort": "none", "reasoning_format": "hidden"}
            return out
        if self.provider == "gemini":
            return {"max_tokens": max_tokens + 2000, "reasoning_effort": effort["quick"] if quick else "low"}  # التفكير محسوب من الحد
        if self.provider == "nvidia":
            return {"max_tokens": max_tokens, "temperature": 0.2, "reasoning_effort": "none"}
        return {}

    def tools(self, schemas: list[dict]) -> list[dict]:
        """كل خدمة تتشدد في شيء: Groq يرفض null في خانة اختيارية يكتبها نموذجه نفسه، وGemini يرفض كائنًا بلا خصائص."""
        if self.provider not in ("groq", "gemini"):
            return schemas
        out = copy.deepcopy(schemas)
        for t in out:
            f = t["function"]
            p = f["parameters"]
            if self.provider == "gemini":
                if not p["properties"]:
                    del f["parameters"]
                elif not p["required"]:
                    del p["required"]
                continue
            for name, spec in p["properties"].items():
                if name not in p["required"]:
                    spec["type"] = [spec["type"], "null"]
                    if "enum" in spec:
                        spec["enum"] = [*spec["enum"], None]
        return out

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


# الخفيف أولًا: على حساب مجاني يرد في ثانية، والأثقل كثيرًا ما يتأخر أو يبلغ حده. ولكل منها حد يومي مستقل
GEMINI = ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.5-flash")
GEMINI_EARS = ("gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash")


def _gemini(s: Settings, ids=GEMINI) -> list[Model]:
    return [Model(m, "gemini", s.gemini_base_url, s.gemini_api_key, True) for m in ids] if s.gemini_api_key else []


def _groq(s: Settings, *ids: str) -> list[Model]:
    return [Model(m, "groq", s.groq_base_url, s.groq_api_key) for m in dict.fromkeys(ids)] if s.groq_api_key else []


def chat_models(s: Settings) -> list[Model]:
    out = [Model(s.custom_model, "custom", s.custom_base_url, s.custom_api_key)] if s.custom_base_url and s.custom_model else []
    out += _gemini(s)
    if s.nvidia_api_key:
        out.append(Model("nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia", s.nvidia_base_url, s.nvidia_api_key))
    return out + _groq(s, s.groq_llm_model, "openai/gpt-oss-20b", "qwen/qwen3.8-27b")   # حد qwen للطلب الواحد صغير


def ears(s: Settings) -> list[Model]:
    return _gemini(s, GEMINI_EARS)


def pilot_models(s: Settings, chat: list[Model]) -> list[Model]:
    """قيادة البرامج تستهلك طلبات كثيرة، فنبدأ بـ NVIDIA إن وُجد مفتاحه كي لا ينفد حد Gemini."""
    fast = [Model("qwen/qwen4-35b-a3b", "nvidia", s.nvidia_base_url, s.nvidia_api_key)] if s.nvidia_api_key else []
    return [m for m in chat if m.provider == "custom"] + fast + [m for m in chat if m.provider in ("gemini", "groq")]


def vision_models(s: Settings) -> list[Model]:
    out = _gemini(s) + _groq(s, "qwen/qwen3.8-27b")
    if s.nvidia_api_key:
        out.append(Model("nvidia/nemotron-3-nano-omni-30b-a3b-reasoning", "nvidia", s.nvidia_base_url, s.nvidia_api_key, True))
    return out
