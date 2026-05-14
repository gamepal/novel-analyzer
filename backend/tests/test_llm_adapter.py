import pytest
from unittest.mock import patch


def test_llm_response_dataclass():
    from app.llm.adapter import LLMResponse

    r = LLMResponse(
        content="hello",
        input_tokens=10,
        output_tokens=5,
        model_name="claude-3-sonnet-20240229",
        request_id="req-001",
    )
    assert r.content == "hello"
    assert r.input_tokens == 10
    assert r.output_tokens == 5
    assert r.model_name == "claude-3-sonnet-20240229"
    assert r.request_id == "req-001"


def test_create_adapter_anthropic():
    from app.llm.adapter import create_adapter
    from app.llm.anthropic import AnthropicAdapter

    adapter = create_adapter(model_name="claude-3-sonnet-20240229", api_key="test-key")
    assert isinstance(adapter, AnthropicAdapter)
    assert adapter.__class__.__name__ == "AnthropicAdapter"


def test_create_adapter_moonshot():
    from app.llm.adapter import create_adapter
    from app.llm.moonshot import MoonshotAdapter

    adapter = create_adapter(model_name="moonshot-v1-8k", api_key="test-key")
    assert isinstance(adapter, MoonshotAdapter)
    assert adapter.__class__.__name__ == "MoonshotAdapter"


def test_create_adapter_gemini():
    from app.llm.adapter import create_adapter
    from app.llm.gemini import GeminiAdapter

    adapter = create_adapter(model_name="gemini-1.5-pro", api_key="test-key")
    assert isinstance(adapter, GeminiAdapter)
    assert adapter.__class__.__name__ == "GeminiAdapter"


def test_create_adapter_unknown_raises():
    from app.llm.adapter import create_adapter

    with pytest.raises(ValueError, match="Unknown model"):
        create_adapter(model_name="gpt-4o", api_key="test-key")


def test_create_adapter_kimi():
    """Kimi K2 系列(model_id 以 'kimi' 开头)应路由到 MoonshotAdapter —
    Kimi 与 Moonshot 共用 OpenAI 兼容接口、API key、base URL。"""
    from app.llm.adapter import create_adapter
    from app.llm.moonshot import MoonshotAdapter

    adapter = create_adapter(model_name="kimi-k2.6", api_key="test-key")
    assert isinstance(adapter, MoonshotAdapter)
    assert adapter.__class__.__name__ == "MoonshotAdapter"
