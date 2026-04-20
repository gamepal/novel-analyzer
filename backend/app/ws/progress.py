import logging

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.api.deps import get_redis
from app.auth import decode_token
from app.services.session import verify_session

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/ws/tasks/{task_id}")
async def task_progress(
    websocket: WebSocket,
    task_id: str,
    redis: aioredis.Redis = Depends(get_redis),
):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001, reason="Missing token")
        return
    payload = decode_token(token)
    if payload is None or payload.get("type") != "access":
        await websocket.close(code=4001, reason="Invalid token")
        return

    user_id = payload.get("sub")
    sid = payload.get("sid")
    if not user_id or not sid:
        await websocket.close(code=4001, reason="Invalid token")
        return
    try:
        ok = await verify_session(redis, user_id, sid)
    except Exception:
        await websocket.close(code=1011, reason="service unavailable")
        return
    if not ok:
        await websocket.close(code=4401, reason="Session revoked")
        return

    await websocket.accept()
    pubsub = redis.pubsub()
    await pubsub.subscribe(f"task:{task_id}:progress")
    try:
        while True:
            message = await pubsub.get_message(
                ignore_subscribe_messages=True, timeout=30.0
            )
            if message and message["type"] == "message":
                await websocket.send_text(message["data"])
            else:
                await websocket.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("ws/tasks error: %s", e)
    finally:
        try:
            await pubsub.unsubscribe(f"task:{task_id}:progress")
            await pubsub.aclose()
        except Exception:
            pass
