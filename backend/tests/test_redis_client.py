import asyncio
import pytest
import pytest_asyncio
import redis.asyncio as aioredis

from app.infra.redis_client import RedisClient

REDIS_URL = "redis://localhost:6379/15"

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
async def client():
    rc = RedisClient(REDIS_URL)
    await rc.connect()
    yield rc
    # Clean up DB 15 after each test
    await rc.redis.flushdb()
    await rc.close()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@skip_no_redis
@pytest.mark.asyncio
async def test_publish_and_read_stream(client: RedisClient):
    stream = "test:stream"
    group = "test-group"
    consumer = "worker-1"
    task_id = "task-abc"
    stage = "stage_b"

    await client.ensure_stream_group(stream, group)
    await client.publish_stage(stream, task_id, stage)

    messages = await client.read_stream(stream, group, consumer, count=1, block_ms=1000)

    assert len(messages) == 1
    msg_id, fields = messages[0]
    assert fields["task_id"] == task_id
    assert fields["stage"] == stage

    # Acknowledge the message — should not raise
    await client.ack(stream, group, msg_id)


@skip_no_redis
@pytest.mark.asyncio
async def test_ensure_stream_group_idempotent(client: RedisClient):
    """Calling ensure_stream_group twice should not raise."""
    stream = "test:idempotent"
    group = "grp"
    await client.ensure_stream_group(stream, group)
    await client.ensure_stream_group(stream, group)  # BUSYGROUP — must be swallowed


@skip_no_redis
@pytest.mark.asyncio
async def test_publish_progress_via_pubsub(client: RedisClient):
    task_id = "task-xyz"
    channel = f"task:{task_id}:progress"
    payload = '{"pct": 42}'

    received: list[str] = []

    async def subscriber():
        sub_redis = aioredis.from_url(REDIS_URL, decode_responses=True)
        pubsub = sub_redis.pubsub()
        await pubsub.subscribe(channel)
        # Drain the subscribe confirmation message, then wait for the real one
        async for message in pubsub.listen():
            if message["type"] == "message":
                received.append(message["data"])
                break
        await pubsub.unsubscribe(channel)
        await sub_redis.aclose()

    # Start subscriber in background, give it a moment to subscribe
    task = asyncio.create_task(subscriber())
    await asyncio.sleep(0.1)

    await client.publish_progress(task_id, payload)

    await asyncio.wait_for(task, timeout=5.0)
    assert received == [payload]
