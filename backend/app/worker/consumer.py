"""Worker consumer loop — reads from Redis Stream and routes to stage handlers."""
import asyncio
import logging
import os
import traceback
import uuid

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.models.enums import TaskStatus
from app.models.task import Task
from app.worker.failure import mark_task_failed

logger = logging.getLogger(__name__)


async def route_stage(task_id: str, stage: str, handlers: dict):
    """Route a task to the appropriate stage handler."""
    handler = handlers.get(stage)
    if handler is None:
        raise ValueError(f"Unknown stage: {stage}")
    await handler(task_id)


_RUNNING_STATUSES = {
    TaskStatus.UPLOADED,
    TaskStatus.PROCESSING_B,
    TaskStatus.PROCESSING_C,
    TaskStatus.PROCESSING_D,
    TaskStatus.PROCESSING_E,
    TaskStatus.PROCESSING_F,
}


async def _persist_unhandled_failure(
    task_id: str, stage: str, exc: BaseException
) -> None:
    """Record an unhandled stage exception on the task so the UI can show it.

    Only transitions the task if its status is still in-flight — a handler
    may have already set a terminal status (e.g. FAILED/QUALITY_ERROR) with a
    more specific reason that we should not overwrite.
    """
    try:
        tb = traceback.format_exception_only(type(exc), exc)
        reason_head = (tb[-1] if tb else f"{type(exc).__name__}: {exc}").strip()
        reason = f"Stage {stage} 抛出未处理异常：{reason_head}"
        async with async_session_factory() as session:
            task = await session.get(Task, uuid.UUID(task_id))
            if task is None:
                return
            current = task.status
            if isinstance(current, str):
                try:
                    current = TaskStatus(current)
                except ValueError:
                    current = None
            if current not in _RUNNING_STATUSES:
                return
            mark_task_failed(task, stage, TaskStatus.FAILED, reason=reason)
            await session.commit()
    except Exception:
        logger.exception(
            "Failed to persist unhandled-failure marker for task=%s stage=%s",
            task_id, stage,
        )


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
                except Exception as exc:
                    logger.exception("Failed task=%s stage=%s", task_id, stage)
                    await _persist_unhandled_failure(task_id, stage, exc)
                finally:
                    await redis.ack(
                        settings.stream_name, settings.consumer_group, msg_id
                    )
    finally:
        await redis.close()


async def _main() -> None:
    from app.worker.auto_retry import auto_retry_sweeper
    from app.worker.model_health import model_health_sweeper
    from app.worker.stalled_sweeper import stalled_stage_sweeper

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _trigger_shutdown() -> None:
        if not stop_event.is_set():
            logger.info("worker: shutdown signal received, draining")
            stop_event.set()

    # Linux signals only. Catching SIGTERM lets the stage handlers' `finally`
    # blocks run — most importantly release_task_lock — before the process
    # exits, preventing orphan task locks after `docker compose down/up`.
    import signal as _signal
    for sig in (_signal.SIGTERM, _signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _trigger_shutdown)
        except (NotImplementedError, RuntimeError):
            # Windows / non-main thread — fall back to bare-default handling.
            pass

    tasks = [
        asyncio.create_task(consumer_loop(), name="consumer_loop"),
        asyncio.create_task(auto_retry_sweeper(), name="auto_retry_sweeper"),
        asyncio.create_task(model_health_sweeper(), name="model_health_sweeper"),
        asyncio.create_task(stalled_stage_sweeper(), name="stalled_stage_sweeper"),
    ]
    stop_task = asyncio.create_task(stop_event.wait(), name="stop_event")

    done, pending = await asyncio.wait(
        tasks + [stop_task], return_when=asyncio.FIRST_COMPLETED
    )
    for t in pending:
        t.cancel()
    # Give cancelled tasks a moment to run their finally blocks (lock
    # releases, redis close) before exiting.
    try:
        await asyncio.wait_for(
            asyncio.gather(*pending, return_exceptions=True),
            timeout=30,
        )
    except asyncio.TimeoutError:
        logger.warning("worker: shutdown timed out after 30s, exiting anyway")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_main())
