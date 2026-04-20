import json
import logging

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
import redis.asyncio as aioredis

from app.api.deps import get_redis
from app.auth import decode_token
from app.services.session import verify_session, EVENTS_CHANNEL_FMT

router = APIRouter()
logger = logging.getLogger(__name__)

WS_CLOSE_INVALID_TOKEN = 4001
WS_CLOSE_SESSION_REVOKED = 4401


@router.websocket("/ws/user")
async def user_events(
    websocket: WebSocket,
    redis: aioredis.Redis = Depends(get_redis),
):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=WS_CLOSE_INVALID_TOKEN, reason="Missing token")
        return
    payload = decode_token(token)
    if payload is None or payload.get("type") != "access":
        await websocket.close(code=WS_CLOSE_INVALID_TOKEN, reason="Invalid token")
        return

    user_id = payload.get("sub")
    sid = payload.get("sid")
    if not user_id or not sid:
        await websocket.close(code=WS_CLOSE_INVALID_TOKEN, reason="Invalid token")
        return

    try:
        ok = await verify_session(redis, user_id, sid)
    except Exception:
        await websocket.close(code=1011, reason="service unavailable")
        return
    if not ok:
        await websocket.close(code=WS_CLOSE_SESSION_REVOKED, reason="Session revoked")
        return

    await websocket.accept()
    pubsub = redis.pubsub()
    channel = EVENTS_CHANNEL_FMT.format(user_id=user_id)
    await pubsub.subscribe(channel)

    try:
        while True:
            msg = await pubsub.get_message(
                ignore_subscribe_messages=True, timeout=30.0
            )
            if msg and msg.get("type") == "message":
                data = json.loads(msg["data"])
                if (
                    data.get("type") == "session_revoked"
                    and data.get("sid") == sid
                ):
                    await websocket.send_json(data)
                    await websocket.close(code=WS_CLOSE_SESSION_REVOKED)
                    return
            else:
                await websocket.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("ws/user error: %s", e)
    finally:
        try:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()
        except Exception:
            pass
