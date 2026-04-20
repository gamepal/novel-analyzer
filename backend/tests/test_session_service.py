import pytest
import fakeredis.aioredis


@pytest.fixture
async def redis():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    yield client
    await client.aclose()


async def test_redis_fixture_basic(redis):
    await redis.set("k", "v")
    assert await redis.get("k") == "v"
