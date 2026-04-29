"""Background sweeper that auto-resumes terminally failed tasks.

Runs alongside ``consumer_loop``. Every ``SWEEP_INTERVAL_SEC`` seconds it
scans for tasks whose ``next_auto_retry_at`` has elapsed, flips them back to
``PROCESSING_<failed_at_stage>``, bumps ``auto_retry_count``, clears
``next_auto_retry_at``, and republishes the stored stage letter to the
worker stream. No data is wiped — this is a resume, not a restart.
"""
import asyncio
import logging
from datetime import datetime

from sqlalchemy import select

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.models.enums import TaskStatus
from app.models.task import Task
from app.worker.failure import AUTO_RETRY_STAGES, MAX_AUTO_RETRIES

logger = logging.getLogger(__name__)

SWEEP_INTERVAL_SEC = 30

_FAILED_STATUSES = (
    TaskStatus.FAILED,
    TaskStatus.OVERLIMIT,
    TaskStatus.QUALITY_ERROR,
)


async def _sweep_once(redis: RedisClient) -> int:
    """Find due failed tasks, flip each to PROCESSING_<stage> and republish.

    Returns the number of tasks retried in this pass.
    """
    now = datetime.utcnow()
    to_publish: list[tuple[str, str]] = []
    async with async_session_factory() as session:
        rows = await session.execute(
            select(Task).where(
                Task.status.in_(_FAILED_STATUSES),
                Task.failed_at_stage.in_(list(AUTO_RETRY_STAGES)),
                Task.next_auto_retry_at.is_not(None),
                Task.next_auto_retry_at <= now,
                Task.auto_retry_count < MAX_AUTO_RETRIES,
            )
        )
        tasks = list(rows.scalars().all())
        for t in tasks:
            stage = t.failed_at_stage
            try:
                t.status = TaskStatus(f"PROCESSING_{stage}")
            except ValueError:
                logger.error(
                    "auto_retry: invalid failed_at_stage=%r on task=%s, skipping",
                    stage, t.id,
                )
                continue
            t.auto_retry_count = (t.auto_retry_count or 0) + 1
            t.next_auto_retry_at = None
            to_publish.append((str(t.id), stage))
            logger.info(
                "auto_retry: task=%s resume stage=%s attempt=%d",
                t.id, stage, t.auto_retry_count,
            )
        await session.commit()

    for task_id, stage in to_publish:
        await redis.publish_stage(settings.stream_name, task_id, stage)
    return len(to_publish)


async def auto_retry_sweeper() -> None:
    """Forever-loop sweeper; one shared Redis connection."""
    redis = RedisClient(settings.redis_url)
    await redis.connect()
    logger.info("auto_retry sweeper started (interval=%ds)", SWEEP_INTERVAL_SEC)
    try:
        while True:
            try:
                await _sweep_once(redis)
            except Exception:
                logger.exception("auto_retry sweep failed")
            await asyncio.sleep(SWEEP_INTERVAL_SEC)
    finally:
        await redis.close()
