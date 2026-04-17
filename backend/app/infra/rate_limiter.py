import asyncio
import time
import redis.asyncio as aioredis

TOKEN_BUCKET_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local requested = tonumber(ARGV[2])
local max_tokens = tonumber(ARGV[3])
local refill_rate = tonumber(ARGV[4])

local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
local tokens = tonumber(bucket[1])
local last_refill = tonumber(bucket[2])

if tokens == nil then
    tokens = max_tokens
    last_refill = now
end

local elapsed = now - last_refill
local refill = elapsed * refill_rate
tokens = math.min(max_tokens, tokens + refill)

if tokens >= requested then
    tokens = tokens - requested
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
    return 1
else
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
    return 0
end
"""


class TokenBucketLimiter:
    def __init__(
        self,
        redis: aioredis.Redis,
        provider: str,
        tokens_per_minute: int,
        max_burst: int,
    ):
        self._redis = redis
        self._key = f"ratelimit:{provider}"
        self._tpm = tokens_per_minute
        self._max_burst = max_burst
        self._refill_rate = tokens_per_minute / 60.0
        self._script = None

    async def _get_script(self):
        if self._script is None:
            self._script = self._redis.register_script(TOKEN_BUCKET_LUA)
        return self._script

    async def try_acquire(self, tokens: int) -> bool:
        script = await self._get_script()
        result = await script(
            keys=[self._key],
            args=[time.time(), tokens, self._max_burst, self._refill_rate],
        )
        return result == 1

    async def acquire(
        self, tokens: int, poll_interval: float = 0.5, timeout: float = 120.0
    ) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if await self.try_acquire(tokens):
                return True
            await asyncio.sleep(poll_interval)
        return False
