from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass
class LLMResponse:
    content: str
    input_tokens: int
    output_tokens: int
    model_name: str
    request_id: str


@runtime_checkable
class LLMAdapter(Protocol):
    async def generate(self, system: str, user: str, max_tokens: int) -> LLMResponse: ...


_PROVIDER_MAP = {
    "claude":   "anthropic",
    "moonshot": "moonshot",
    "kimi":     "moonshot",
    "gemini":   "gemini",
    "deepseek": "deepseek",
}


def _detect_provider(model_name: str) -> str:
    for prefix, provider in _PROVIDER_MAP.items():
        if model_name.startswith(prefix):
            return provider
    raise ValueError(f"Unknown model: {model_name}")


def create_adapter(model_name: str, api_key: str) -> LLMAdapter:
    provider = _detect_provider(model_name)
    if provider == "anthropic":
        from app.llm.anthropic import AnthropicAdapter

        return AnthropicAdapter(model_name=model_name, api_key=api_key)
    elif provider == "moonshot":
        from app.llm.moonshot import MoonshotAdapter

        return MoonshotAdapter(model_name=model_name, api_key=api_key)
    elif provider == "gemini":
        from app.llm.gemini import GeminiAdapter

        return GeminiAdapter(model_name=model_name, api_key=api_key)
    elif provider == "deepseek":
        from app.llm.deepseek import DeepSeekAdapter

        return DeepSeekAdapter(model_name=model_name, api_key=api_key)
    raise ValueError(f"Unknown provider: {provider}")
