from anthropic import AsyncAnthropic

from app.llm.adapter import LLMResponse


class AnthropicAdapter:
    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self._client = AsyncAnthropic(api_key=api_key)

    async def generate(self, system: str, user: str, max_tokens: int) -> LLMResponse:
        response = await self._client.messages.create(
            model=self.model_name,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return LLMResponse(
            content=response.content[0].text,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            model_name=self.model_name,
            request_id=response.id,
        )
