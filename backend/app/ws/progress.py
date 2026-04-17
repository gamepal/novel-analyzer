import asyncio
import logging

import redis.asyncio as aioredis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.auth import decode_token
from app.config import settings

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/ws/tasks/{task_id}")
async def task_progress(websocket: WebSocket, task_id: str):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001, reason="Missing token")
        return
    payload = decode_token(token)
    if payload is None:
        await websocket.close(code=4001, reason="Invalid token")
        return
    await websocket.accept()
    redis = aioredis.from_url(settings.redis_url, decode_responses=True)
    pubsub = redis.pubsub()
    await pubsub.subscribe(f"task:{task_id}:progress")
    try:
        while True:
            message = await asyncio.wait_for(
                pubsub.get_message(ignore_subscribe_messages=True), timeout=30
            )
            if message and message["type"] == "message":
                await websocket.send_text(message["data"])
            else:
                await websocket.send_json({"type": "ping"})
    except (WebSocketDisconnect, asyncio.TimeoutError, Exception):
        pass
    finally:
        await pubsub.unsubscribe(f"task:{task_id}:progress")
        await redis.aclose()
