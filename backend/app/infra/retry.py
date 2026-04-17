import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class LLMNetworkError(Exception):
    def __init__(self, last_error: Exception):
        self.last_error = last_error
        super().__init__(f"LLM network error after retries: {last_error}")


async def retry_with_backoff(
    fn: Callable[[], Awaitable[T]],
    retryable_status_codes: set[int] | None = None,
    max_retries: int = 6,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    backoff_factor: float = 2.0,
) -> T:
    if retryable_status_codes is None:
        retryable_status_codes = {429, 502, 503}

    delay = initial_delay
    last_error: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            return await fn()
        except Exception as e:
            status_code = getattr(e, "status_code", None)
            if status_code not in retryable_status_codes:
                raise
            last_error = e
            if attempt < max_retries:
                await asyncio.sleep(delay)
                delay = min(delay * backoff_factor, max_delay)

    raise LLMNetworkError(last_error)
