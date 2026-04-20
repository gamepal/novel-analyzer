import json
import uuid
from datetime import datetime, timezone

import redis.asyncio as aioredis

SESSION_KEY_FMT = "session:{user_id}"
EVENTS_CHANNEL_FMT = "user:{user_id}:events"


async def create_session(
    redis: aioredis.Redis,
    user_id: str,
    ip: str,
    ua: str,
    ttl_seconds: int,
) -> str:
    """Overwrite user's active session with a new sid. Returns the new sid."""
    new_sid, _ = await create_session_with_old_sid(
        redis, user_id, ip=ip, ua=ua, ttl_seconds=ttl_seconds
    )
    return new_sid


async def create_session_with_old_sid(
    redis: aioredis.Redis,
    user_id: str,
    ip: str,
    ua: str,
    ttl_seconds: int,
) -> tuple[str, str | None]:
    """Like create_session, but also returns the previous sid (or None)."""
    key = SESSION_KEY_FMT.format(user_id=user_id)
    old_sid = await redis.hget(key, "sid")
    new_sid = uuid.uuid4().hex
    await redis.hset(
        key,
        mapping={
            "sid": new_sid,
            "issued_at": datetime.now(timezone.utc).isoformat(),
            "ip": ip,
            "ua": ua,
        },
    )
    await redis.expire(key, ttl_seconds)
    return new_sid, old_sid


async def verify_session(
    redis: aioredis.Redis, user_id: str, sid: str
) -> bool:
    key = SESSION_KEY_FMT.format(user_id=user_id)
    stored = await redis.hget(key, "sid")
    return stored is not None and stored == sid


async def broadcast_revoke(
    redis: aioredis.Redis, user_id: str, revoked_sid: str
) -> None:
    """Publish a session_revoked event. Only WS connections with matching sid react."""
    channel = EVENTS_CHANNEL_FMT.format(user_id=user_id)
    payload = {
        "type": "session_revoked",
        "sid": revoked_sid,
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    await redis.publish(channel, json.dumps(payload))


async def revoke_session(
    redis: aioredis.Redis, user_id: str
) -> str | None:
    """Delete session key and broadcast revoke. Returns the revoked sid, or None."""
    key = SESSION_KEY_FMT.format(user_id=user_id)
    old_sid = await redis.hget(key, "sid")
    if old_sid is None:
        return None
    await redis.delete(key)
    await broadcast_revoke(redis, user_id, revoked_sid=old_sid)
    return old_sid
