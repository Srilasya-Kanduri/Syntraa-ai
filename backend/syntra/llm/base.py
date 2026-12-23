"""Provider abstraction. To add another LLM, implement LLMProvider and register it in factory().

Messages and content blocks use the Claude Messages API shape as the internal format.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class LLMError(Exception):
    """The model could not be reached or returned an unusable response."""


@dataclass
class LLMResponse:
    content: list[dict]                 # complete blocks, including any thinking blocks
    stop_reason: str
    usage: dict = field(default_factory=dict)

    @property
    def tool_uses(self) -> list[dict]:
        return [b for b in self.content if b.get("type") == "tool_use"]

    @property
    def text(self) -> str:
        return "\n".join(b.get("text", "") for b in self.content if b.get("type") == "text").strip()


class LLMProvider(ABC):
    name = "base"

    @abstractmethod
    async def complete(self, *, system: str, messages: list[dict], tools: list[dict], model: str) -> LLMResponse:
        ...


def factory(settings) -> LLMProvider | None:
    """None means 'not configured': the API then shows a setup message instead of faking output."""
    if settings.provider == "anthropic":
        if not settings.llm_configured:
            return None
        from .anthropic_provider import AnthropicProvider
        return AnthropicProvider(settings)
    raise ValueError(f"Unknown LLM_PROVIDER '{settings.provider}'. Available: anthropic")
