import pytest
import pytest_asyncio
import redis.asyncio as aioredis

from app.infra.rate_limiter import TokenBucketLimiter

REDIS_URL = "redis://localhost:6379/15"
TEST_PROVIDER = "test-provider"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _redis_available() -> bool:
    import socket
    try:
        s = socket.create_connection(("localhost", 6379), timeout=1)
        s.close()
        return True
    except OSError:
        return False


skip_no_redis = pytest.mark.skipif(
    not _redis_available(), reason="Redis not available at localhost:6379"
)


@pytest_asyncio.fixture
async def redis_conn():
    r = aioredis.from_url(REDIS_URL, decode_responses=True)
    yield r
    await r.flushdb()
    await r.aclose()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@skip_no_redis
@pytest.mark.asyncio
async def test_acquire_within_capacity(redis_conn: aioredis.Redis):
    """Acquiring tokens within the max_burst should succeed."""
    limiter = TokenBucketLimiter(
        redis=redis_conn,
        provider=TEST_PROVIDER,
        tokens_per_minute=600,
        max_burst=100,
    )
    result = await limiter.try_acquire(10)
    assert result is True


@skip_no_redis
@pytest.mark.asyncio
async def test_acquire_exceeds_capacity(redis_conn: aioredis.Redis):
    """Drain the bucket completely, then a further try_acquire should fail."""
    limiter = TokenBucketLimiter(
        redis=redis_conn,
        provider=TEST_PROVIDER,
        tokens_per_minute=600,
        max_burst=50,
    )

    # Drain the entire bucket in one shot
    drained = await limiter.try_acquire(50)
    assert drained is True, "Should successfully drain full bucket"

    # Now the bucket is empty — requesting even 1 token should fail
    result = await limiter.try_acquire(1)
    assert result is False
