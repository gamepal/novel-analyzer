import pytest
import fakeredis.aioredis
from datetime import datetime, timezone

from app.services.session import (
    create_session,
    create_session_with_old_sid,
    verify_session,
    SESSION_KEY_FMT,
)


@pytest.fixture
async def redis():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    yield client
    await client.aclose()


async def test_redis_fixture_basic(redis):
    await redis.set("k", "v")
    assert await redis.get("k") == "v"


async def test_create_session_stores_sid_and_ttl(redis):
    user_id = "u1"
    sid = await create_session(
        redis, user_id, ip="1.2.3.4", ua="pytest", ttl_seconds=600
    )
    assert isinstance(sid, str) and len(sid) >= 16

    key = SESSION_KEY_FMT.format(user_id=user_id)
    stored = await redis.hgetall(key)
    assert stored["sid"] == sid
    assert stored["ip"] == "1.2.3.4"
    assert stored["ua"] == "pytest"
    assert "issued_at" in stored

    ttl = await redis.ttl(key)
    assert 0 < ttl <= 600


async def test_create_session_overwrites_old_and_returns_old_sid(redis):
    user_id = "u1"
    old = await create_session(redis, user_id, ip="a", ua="b", ttl_seconds=600)
    new_sid, prev = await create_session_with_old_sid(
        redis, user_id, ip="c", ua="d", ttl_seconds=600
    )
    assert new_sid != old
    assert prev == old
    stored = await redis.hget(SESSION_KEY_FMT.format(user_id=user_id), "sid")
    assert stored == new_sid


async def test_verify_session_matches(redis):
    user_id = "u1"
    sid = await create_session(redis, user_id, ip="", ua="", ttl_seconds=600)
    assert await verify_session(redis, user_id, sid) is True
    assert await verify_session(redis, user_id, "other") is False


async def test_verify_session_no_key(redis):
    assert await verify_session(redis, "ghost", "x") is False
