from unittest.mock import AsyncMock, MagicMock
import pytest


@pytest.mark.asyncio
async def test_anthropic_adapter():
    from app.llm.anthropic import AnthropicAdapter

    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.content = [MagicMock(text="response text")]
    mock_response.usage.input_tokens = 100
    mock_response.usage.output_tokens = 50
    mock_response.id = "msg-123"
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    adapter = AnthropicAdapter(model_name="claude-3-sonnet-20240229", api_key="test")
    adapter._client = mock_client

    result = await adapter.generate(system="sys", user="usr", max_tokens=1000)

    assert result.content == "response text"
    assert result.input_tokens == 100
    assert result.output_tokens == 50
    assert result.model_name == "claude-3-sonnet-20240229"
    assert result.request_id == "msg-123"
    mock_client.messages.create.assert_awaited_once_with(
        model="claude-3-sonnet-20240229",
        max_tokens=1000,
        system="sys",
        messages=[{"role": "user", "content": "usr"}],
    )


@pytest.mark.asyncio
async def test_moonshot_adapter():
    from app.llm.moonshot import MoonshotAdapter

    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = "moonshot reply"
    mock_response.choices = [mock_choice]
    mock_response.usage.prompt_tokens = 80
    mock_response.usage.completion_tokens = 40
    mock_response.id = "cmpl-456"
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

    adapter = MoonshotAdapter(model_name="moonshot-v1-8k", api_key="test")
    adapter._client = mock_client

    result = await adapter.generate(system="system prompt", user="user prompt", max_tokens=500)

    assert result.content == "moonshot reply"
    assert result.input_tokens == 80
    assert result.output_tokens == 40
    assert result.model_name == "moonshot-v1-8k"
    assert result.request_id == "cmpl-456"
    mock_client.chat.completions.create.assert_awaited_once_with(
        model="moonshot-v1-8k",
        max_tokens=500,
        messages=[
            {"role": "system", "content": "system prompt"},
            {"role": "user", "content": "user prompt"},
        ],
    )


@pytest.mark.asyncio
async def test_gemini_adapter():
    from app.llm.gemini import GeminiAdapter
    from google import genai

    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.text = "gemini answer"
    mock_response.usage_metadata.prompt_token_count = 60
    mock_response.usage_metadata.candidates_token_count = 30
    mock_client.aio.models.generate_content = AsyncMock(return_value=mock_response)

    adapter = GeminiAdapter(model_name="gemini-1.5-pro", api_key="test")
    adapter._client = mock_client

    result = await adapter.generate(system="be helpful", user="what is AI?", max_tokens=200)

    assert result.content == "gemini answer"
    assert result.input_tokens == 60
    assert result.output_tokens == 30
    assert result.model_name == "gemini-1.5-pro"
    assert result.request_id == ""
    mock_client.aio.models.generate_content.assert_awaited_once()
    call_kwargs = mock_client.aio.models.generate_content.call_args
    assert call_kwargs.kwargs["model"] == "gemini-1.5-pro"
    assert call_kwargs.kwargs["contents"] == "what is AI?"
    config = call_kwargs.kwargs["config"]
    assert isinstance(config, genai.types.GenerateContentConfig)
    assert config.system_instruction == "be helpful"
    assert config.max_output_tokens == 200


def test_provider_for_model_kimi():
    """Stage B / dispatcher 通过 _provider_for_model 决定使用哪个 API
    key。Kimi K2 系列必须解析为 'moonshot',这样 _env_api_key 会取到
    settings.moonshot_api_key。"""
    from app.worker.stages.stage_b import _provider_for_model, _env_api_key
    from app.config import settings

    assert _provider_for_model("kimi-k2.6") == "moonshot"
    # 确认 provider 字符串能在 _env_api_key 中命中 moonshot key 分支
    # —— 不验证 key 真值(测试环境 settings 里可能是空串),只验证不抛错。
    _env_api_key("moonshot")
