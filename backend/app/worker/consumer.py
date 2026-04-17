"""Worker consumer loop — reads from Redis Stream and routes to stage handlers."""
import asyncio
import logging
import os
import uuid

from app.config import settings
from app.infra.redis_client import RedisClient

logger = logging.getLogger(__name__)


async def route_stage(task_id: str, stage: str, handlers: dict):
    """Route a task to the appropriate stage handler."""
    handler = handlers.get(stage)
    if handler is None:
        raise ValueError(f"Unknown stage: {stage}")
    await handler(task_id)


async def consumer_loop():
    """Main consumer loop — blocks on Redis Stream and dispatches stage handlers."""
    from app.worker.stages.stage_b import handle_stage_b
    from app.worker.stages.stage_c import handle_stage_c
    from app.worker.stages.stage_d import handle_stage_d
    from app.worker.stages.stage_e import handle_stage_e
    from app.worker.stages.stage_f import handle_stage_f

    handlers = {
        "B": handle_stage_b,
        "C": handle_stage_c,
        "D": handle_stage_d,
        "E": handle_stage_e,
        "F": handle_stage_f,
    }
    consumer_name = f"worker-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    redis = RedisClient(settings.redis_url)
    await redis.connect()
    await redis.ensure_stream_group(settings.stream_name, settings.consumer_group)
    logger.info("Worker %s started, consuming from %s", consumer_name, settings.stream_name)
    try:
        while True:
            messages = await redis.read_stream(
                settings.stream_name,
                settings.consumer_group,
                consumer_name,
                count=1,
                block_ms=5000,
            )
            for msg_id, data in messages:
                task_id = data["task_id"]
                stage = data["stage"]
                logger.info("Processing task=%s stage=%s", task_id, stage)
                try:
                    await route_stage(task_id, stage, handlers)
                except Exception:
                    logger.exception("Failed task=%s stage=%s", task_id, stage)
                finally:
                    await redis.ack(
                        settings.stream_name, settings.consumer_group, msg_id
                    )
    finally:
        await redis.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(consumer_loop())
