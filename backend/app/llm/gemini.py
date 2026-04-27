from google import genai

from app.llm.adapter import LLMResponse


class GeminiAdapter:
    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self._client = genai.Client(api_key=api_key)

    async def generate(self, system: str, user: str, max_tokens: int) -> LLMResponse:
        types = genai.types
        # Note: Gemini 2.5 Pro *requires* thinking mode and rejects
        # ``thinking_budget=0`` with 400 INVALID_ARGUMENT, while 2.5 Flash
        # accepts it. Rather than fork config per model we simply don't pin
        # the budget here — the per-stage ``max_tokens`` caps in stage_b/c/d/e
        # already give thinking-capable models enough headroom. We still ask
        # for JSON mime so parsers don't need to peel markdown fences.
        config_kwargs: dict = {
            "system_instruction": system,
            "max_output_tokens": max_tokens,
            "response_mime_type": "application/json",
        }

        response = await self._client.aio.models.generate_content(
            model=self.model_name,
            contents=user,
            config=types.GenerateContentConfig(**config_kwargs),
        )
        # Gemini returns None for candidates_token_count when the response is
        # blocked/truncated/empty; coerce so the NOT NULL token_logs column
        # doesn't trip an IntegrityError and rollback-loop the whole stage.
        usage = response.usage_metadata
        return LLMResponse(
            content=response.text or "",
            input_tokens=usage.prompt_token_count or 0,
            output_tokens=usage.candidates_token_count or 0,
            model_name=self.model_name,
            request_id="",
        )
