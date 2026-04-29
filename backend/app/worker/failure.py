"""Shared failure-handling primitives for stage workers.

When a stage decides a task has terminally failed, it should call
``mark_task_failed`` instead of poking ``task.status`` directly. This records
which stage the failure happened in and schedules the next auto-retry attempt
(unless the retry budget is exhausted), which the sweeper in
``app.worker.auto_retry`` consumes.
"""
from datetime import datetime, timedelta

from app.models.enums import TaskStatus
from app.models.task import Task


# Backoff between auto-retry attempts. Index == auto_retry_count at time of
# failure. When auto_retry_count >= len(AUTO_RETRY_BACKOFF_SEC) the task is
# considered permanently failed (next_auto_retry_at stays None).
AUTO_RETRY_BACKOFF_SEC: tuple[int, ...] = (60, 180, 600)
MAX_AUTO_RETRIES: int = len(AUTO_RETRY_BACKOFF_SEC)

# Stages that schedule an automatic retry on failure. Stage handlers are
# idempotent (B's S-03 gate, D's already_done_chapters skip, E's chapter-
# level skip), so resuming after a vendor blip picks up where the crash
# left off rather than redoing finished work. F is excluded because it's
# the terminal status-flip stage with no LLM work worth retrying.
AUTO_RETRY_STAGES: frozenset[str] = frozenset({"B", "C", "D", "E"})


def mark_task_failed(
    task: Task,
    stage_letter: str,
    status: TaskStatus,
    reason: str | None = None,
) -> None:
    """Set terminal-failure fields on ``task`` in-place.

    ``reason`` is a short human-readable explanation that the UI surfaces in
    the failure banner. Keep it compact — full stack traces still go to the
    worker logs.

    The caller still owns the session commit.
    """
    task.status = status
    task.failed_at_stage = stage_letter
    if reason is not None:
        # Trim runaway tracebacks before persisting.
        task.failure_reason = reason[:2000]
    already_tried = task.auto_retry_count or 0
    if (
        stage_letter in AUTO_RETRY_STAGES
        and already_tried < MAX_AUTO_RETRIES
    ):
        delay = AUTO_RETRY_BACKOFF_SEC[already_tried]
        task.next_auto_retry_at = datetime.utcnow() + timedelta(seconds=delay)
    else:
        task.next_auto_retry_at = None
