from google import genai

from app.llm.adapter import LLMResponse


class GeminiAdapter:
    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self._client = genai.Client(api_key=api_key)

    async def generate(self, system: str, user: str, max_tokens: int) -> LLMResponse:
        response = await self._client.aio.models.generate_content(
            model=self.model_name,
            contents=user,
            config=genai.types.GenerateContentConfig(
                system_instruction=system,
                max_output_tokens=max_tokens,
            ),
        )
        return LLMResponse(
            content=response.text,
            input_tokens=response.usage_metadata.prompt_token_count,
            output_tokens=response.usage_metadata.candidates_token_count,
            model_name=self.model_name,
            request_id="",
        )
