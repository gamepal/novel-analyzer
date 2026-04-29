"""Stalled-task sweeper.

Catches tasks that are stuck in ``PROCESSING_*`` with no active worker —
the typical cause is an ungraceful worker restart that left a pending
entry in the Redis Stream's consumer group PEL without reclaiming it, or
a crashed stage that never flipped the task to FAILED.

A task is considered stalled when ALL of:
  1. status ∈ {UPLOADED, PROCESSING_B..F}
  2. ``updated_at`` is older than ``STALL_THRESHOLD_SEC`` seconds
  3. no Redis lock ``task_lock:<stage>:<id>`` exists (so we're not
     stepping on a live run)

For each stalled task we republish its current stage to the worker
stream. Stage handlers are idempotent (Stage E's chapter-level skip,
Stage B's card-count gate, etc.) so duplicate work is safe.
"""
import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import select

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.models.enums import TaskStatus
from app.models.task import Task

logger = logging.getLogger(__name__)

SWEEP_INTERVAL_SEC = 60
# How long a task can go without any updated_at movement before we
# consider it stalled. Stage E's long LLM calls can legitimately leave
# a row untouched for minutes between group boundaries, so the floor
# needs to exceed the longest expected between-write gap.
STALL_THRESHOLD_SEC = 600
# Ensure we republish the same task at most once per REPUBLISH_COOLDOWN_SEC.
# Without this, a task whose updated_at stays pinned (e.g. Stage D running
# a slow model for 30 min) produces one duplicate stream entry per minute
# forever, eventually overflowing the worker pipeline.
REPUBLISH_COOLDOWN_SEC = 900

_STAGE_BY_STATUS: dict[TaskStatus, str] = {
    TaskStatus.UPLOADED: "B",
    TaskStatus.PROCESSING_B: "B",
    TaskStatus.PROCESSING_C: "C",
    TaskStatus.PROCESSING_D: "D",
    TaskStatus.PROCESSING_E: "E",
    TaskStatus.PROCESSING_F: "F",
}


async def _sweep_once(redis: RedisClient) -> int:
    cutoff = datetime.utcnow() - timedelta(seconds=STALL_THRESHOLD_SEC)
    async with async_session_factory() as session:
        rows = await session.execute(
            select(Task).where(
                Task.status.in_(list(_STAGE_BY_STATUS.keys())),
                Task.updated_at <= cutoff,
            )
        )
        candidates = list(rows.scalars().all())

    republished = 0
    for t in candidates:
        status_val = t.status if isinstance(t.status, TaskStatus) else TaskStatus(t.status)
        stage = _STAGE_BY_STATUS.get(status_val)
        if not stage:
            continue
        lock_key = f"task_lock:{stage}:{t.id}"
        # Skip if a live worker still holds the lock for this stage —
        # the renewal loop in stage_e keeps it fresh, so its presence
        # means "someone is actively working on it". With lock coverage
        # now extended to B/C/D/F (not just E), this cleanly distinguishes
        # "active slow run" from "orphaned after crash".
        if await redis.redis.exists(lock_key):
            continue
        # Per-task cooldown so one genuinely stalled task can't produce
        # dozens of duplicate stream entries if the sweep runs on a
        # minute timer but the task's updated_at stays frozen longer.
        cooldown_key = f"stalled_sweep_cooldown:{stage}:{t.id}"
        if await redis.redis.exists(cooldown_key):
            continue
        logger.warning(
            "stalled_sweeper: task=%s status=%s updated_at=%s — "
            "republishing stage %s",
            t.id, status_val.value, t.updated_at, stage,
        )
        await redis.publish_stage(settings.stream_name, str(t.id), stage)
        await redis.redis.set(cooldown_key, "1", ex=REPUBLISH_COOLDOWN_SEC)
        republished += 1
    return republished


async def stalled_stage_sweeper() -> None:
    """Forever loop; probe every ``SWEEP_INTERVAL_SEC`` seconds."""
    redis = RedisClient(settings.redis_url)
    await redis.connect()
    logger.info(
        "stalled_stage sweeper started (interval=%ds, threshold=%ds)",
        SWEEP_INTERVAL_SEC, STALL_THRESHOLD_SEC,
    )
    # Tiny startup delay so N workers don't all sweep simultaneously.
    await asyncio.sleep(15)
    try:
        while True:
            try:
                await _sweep_once(redis)
            except Exception:
                logger.exception("stalled_stage sweep failed")
            await asyncio.sleep(SWEEP_INTERVAL_SEC)
    finally:
        await redis.close()
