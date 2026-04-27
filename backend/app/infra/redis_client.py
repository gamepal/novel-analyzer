import json
import redis.asyncio as aioredis


class RedisClient:
    def __init__(self, url: str):
        self._url = url
        self.redis: aioredis.Redis | None = None

    async def connect(self):
        self.redis = aioredis.from_url(self._url, decode_responses=True)

    async def close(self):
        if self.redis:
            await self.redis.aclose()

    async def ensure_stream_group(self, stream: str, group: str):
        try:
            await self.redis.xgroup_create(stream, group, id="0", mkstream=True)
        except aioredis.ResponseError as e:
            if "BUSYGROUP" not in str(e):
                raise

    async def publish_stage(self, stream: str, task_id: str, stage: str):
        await self.redis.xadd(stream, {"task_id": task_id, "stage": stage})

    async def read_stream(
        self,
        stream: str,
        group: str,
        consumer: str,
        count: int = 1,
        block_ms: int = 5000,
    ) -> list[tuple[str, dict]]:
        results = await self.redis.xreadgroup(
            group, consumer, {stream: ">"}, count=count, block=block_ms
        )
        if not results:
            return []
        return results[0][1]

    async def ack(self, stream: str, group: str, msg_id: str):
        await self.redis.xack(stream, group, msg_id)

    async def publish_progress(self, task_id: str, data: str):
        await self.redis.publish(f"task:{task_id}:progress", data)

    async def acquire_task_lock(
        self, task_id: str, stage: str, token: str, ttl_sec: int
    ) -> bool:
        """SETNX-style mutex so only one worker runs ``stage`` for ``task_id``.

        Returns True on acquire. ``token`` should uniquely identify the
        caller (e.g. a uuid) — only the holder may release.
        """
        key = f"task_lock:{stage}:{task_id}"
        # SET key token NX EX ttl — atomic and self-expiring.
        ok = await self.redis.set(key, token, nx=True, ex=ttl_sec)
        return bool(ok)

    async def renew_task_lock(
        self, task_id: str, stage: str, token: str, ttl_sec: int
    ) -> bool:
        """Extend the TTL only if we still hold the lock (token match)."""
        key = f"task_lock:{stage}:{task_id}"
        script = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('expire', KEYS[1], ARGV[2])
else
  return 0
end
"""
        result = await self.redis.eval(script, 1, key, token, str(ttl_sec))
        return bool(result)

    async def release_task_lock(self, task_id: str, stage: str, token: str) -> bool:
        """Release only if we still hold the lock (token match)."""
        key = f"task_lock:{stage}:{task_id}"
        # Lua-based compare-and-delete to avoid clobbering a re-acquired lock.
        script = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('del', KEYS[1])
else
  return 0
end
"""
        result = await self.redis.eval(script, 1, key, token)
        return bool(result)
