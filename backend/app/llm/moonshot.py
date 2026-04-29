from openai import AsyncOpenAI

from app.config import settings
from app.llm.adapter import LLMResponse


class MoonshotAdapter:
    def __init__(self, model_name: str, api_key: str, base_url: str | None = None):
        self.model_name = model_name
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url or settings.moonshot_base_url,
        )

    async def generate(self, system: str, user: str, max_tokens: int) -> LLMResponse:
        response = await self._client.chat.completions.create(
            model=self.model_name,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        choice = response.choices[0]
        return LLMResponse(
            content=choice.message.content,
            input_tokens=response.usage.prompt_tokens,
            output_tokens=response.usage.completion_tokens,
            model_name=self.model_name,
            request_id=response.id,
        )
