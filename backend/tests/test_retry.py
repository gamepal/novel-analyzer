import pytest
from unittest.mock import AsyncMock

from app.infra.retry import LLMNetworkError, retry_with_backoff


# ---------------------------------------------------------------------------
# Helper — a fake exception that carries a status_code attribute
# ---------------------------------------------------------------------------

class TransientError(Exception):
    def __init__(self, status_code: int, message: str = "transient"):
        self.status_code = status_code
        super().__init__(message)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_retry_succeeds_on_first_try():
    fn = AsyncMock(return_value="ok")
    result = await retry_with_backoff(fn, initial_delay=0.01)
    assert result == "ok"
    fn.assert_awaited_once()


@pytest.mark.asyncio
async def test_retry_succeeds_after_transient_failure():
    """Fails twice with status 502, succeeds on the third attempt."""
    call_count = 0

    async def flaky():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise TransientError(502, "bad gateway")
        return "success"

    result = await retry_with_backoff(flaky, initial_delay=0.01, max_delay=0.05)
    assert result == "success"
    assert call_count == 3


@pytest.mark.asyncio
async def test_retry_exhausted_raises_llm_network_error():
    """After max_retries+1 attempts all failing with 503, raise LLMNetworkError."""
    attempts = 0

    async def always_fail():
        nonlocal attempts
        attempts += 1
        raise TransientError(503, "service unavailable")

    with pytest.raises(LLMNetworkError) as exc_info:
        await retry_with_backoff(
            always_fail,
            max_retries=3,
            initial_delay=0.01,
            max_delay=0.05,
        )

    # max_retries=3 means 4 total attempts (0..3)
    assert attempts == 4
    assert isinstance(exc_info.value.last_error, TransientError)
    assert exc_info.value.last_error.status_code == 503


@pytest.mark.asyncio
async def test_non_retryable_error_propagates():
    """Errors with status 400 are not in the retryable set — must propagate immediately."""
    call_count = 0

    async def bad_request():
        nonlocal call_count
        call_count += 1
        raise TransientError(400, "bad request")

    with pytest.raises(TransientError) as exc_info:
        await retry_with_backoff(bad_request, initial_delay=0.01)

    assert call_count == 1  # No retries
    assert exc_info.value.status_code == 400
