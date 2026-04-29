from openai import AsyncOpenAI

from app.llm.adapter import LLMResponse

# https://api-docs.deepseek.com/ — OpenAI-compatible. Models:
#   deepseek-chat       (DeepSeek-V3, general chat, cheap)
#   deepseek-reasoner   (DeepSeek-R1, reasoning; pricier, slower)
DEEPSEEK_BASE_URL = "https://api.deepseek.com"


class DeepSeekAdapter:
    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self._client = AsyncOpenAI(api_key=api_key, base_url=DEEPSEEK_BASE_URL)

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
        content = choice.message.content or ""
        usage = response.usage
        return LLMResponse(
            content=content,
            input_tokens=(usage.prompt_tokens or 0) if usage else 0,
            output_tokens=(usage.completion_tokens or 0) if usage else 0,
            model_name=self.model_name,
            request_id=response.id or "",
        )
