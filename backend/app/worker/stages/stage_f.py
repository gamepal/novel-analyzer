"""Stage F — Terminal Status & Backfill.

NO LLM calls in this stage (security red line S-06).
Backfills empty chapters using node card event_main fields,
then determines the terminal task status.
"""
import logging
import uuid
from datetime import datetime

from sqlalchemy import select

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import TaskStatus
from app.models.node_card import NodeCard
from app.models.task import Task
from app.services.validator import check_novel_word_count

logger = logging.getLogger(__name__)

_STAGE_F_LOCK_TTL_SEC = 300  # F is no-LLM assembly; 5 min is plenty

_TOTAL_CHAPTERS = 60


# ---------------------------------------------------------------------------
# Terminal status determination (public for tests)
# ---------------------------------------------------------------------------

def determine_terminal_status(
    chapters: list[dict],
    node_cards: list[dict],
    beat_sheets: list[dict],
) -> str:
    """Determine the terminal status based on chapters, node cards, and beat sheets.

    Returns "DONE", "DONE_DEGRADED", or "FAILED".
    """
    if len(chapters) != _TOTAL_CHAPTERS:
        return "FAILED"

    degraded = False

    for ch in chapters:
        if ch.get("flag_reason"):
            degraded = True
            break

    if not degraded:
        for nc in node_cards:
            if nc.get("quality") == "degraded":
                degraded = True
                break

    if not degraded:
        for bs in beat_sheets:
            if bs.get("consistency_flag"):
                degraded = True
                break

    return "DONE_DEGRADED" if degraded else "DONE"


# ---------------------------------------------------------------------------
# Main stage handler
# ---------------------------------------------------------------------------

async def handle_stage_f(task_id: str):
    """Entry point called by the worker consumer."""
    tid = uuid.UUID(task_id)
    redis = RedisClient(settings.redis_url)
    await redis.connect()

    lock_token = uuid.uuid4().hex
    lock_acquired = await redis.acquire_task_lock(
        task_id, "F", lock_token, _STAGE_F_LOCK_TTL_SEC
    )
    if not lock_acquired:
        logger.warning(
            "Stage F: task=%s already in progress on another worker, skipping",
            task_id,
        )
        await redis.close()
        return

    try:
        await _run_stage_f(task_id, tid)
    finally:
        try:
            await redis.release_task_lock(task_id, "F", lock_token)
        except Exception:
            logger.warning(
                "Stage F: failed to release task lock task=%s", task_id,
                exc_info=True,
            )
        await redis.close()


async def _run_stage_f(task_id: str, tid: uuid.UUID) -> None:
    # 1. Set status PROCESSING_F
    async with async_session_factory() as session:
        task: Task = await session.get(Task, tid)
        if task is None:
            raise ValueError(f"Task {task_id} not found")
        task.status = TaskStatus.PROCESSING_F
        await session.commit()
        logger.info("Stage F started: task=%s", task_id)

    # 2. Load active chapter versions
    async with async_session_factory() as session:
        cv_result = await session.execute(
            select(ChapterVersion).where(
                ChapterVersion.task_id == tid,
                ChapterVersion.is_active == True,
            )
        )
        active_chapters = list(cv_result.scalars().all())

        # Load beat sheets and node cards for backfill
        bs_result = await session.execute(
            select(BeatSheet).where(BeatSheet.task_id == tid)
        )
        beat_sheets_by_chapter: dict[int, BeatSheet] = {
            b.chapter: b for b in bs_result.scalars().all()
        }

        nc_result = await session.execute(
            select(NodeCard).where(NodeCard.task_id == tid)
        )
        cards_by_id: dict[str, NodeCard] = {
            str(c.id): c for c in nc_result.scalars().all()
        }

    # 3. Backfill empty chapters (word_count == 0 or no content)
    for cv in active_chapters:
        if cv.word_count == 0 or not cv.content:
            beat = beat_sheets_by_chapter.get(cv.chapter)
            event_mains: list[str] = []
            if beat:
                for cid in (beat.source_node_card_ids or []):
                    card = cards_by_id.get(str(cid))
                    if card:
                        em = (card.content_json or {}).get("event_main", "")
                        if em:
                            event_mains.append(em)

            backfill_content = "本章主要描述：" + ";".join(event_mains)

            async with async_session_factory() as save_session:
                cv_obj: ChapterVersion = await save_session.get(ChapterVersion, cv.id)
                if cv_obj is not None:
                    cv_obj.content = backfill_content
                    cv_obj.word_count = len(backfill_content)
                    flag_reason = list(cv_obj.flag_reason or [])
                    if "node_card_fill" not in flag_reason:
                        flag_reason.append("node_card_fill")
                    cv_obj.flag_reason = flag_reason
                    cv_obj.status = "flagged"
                    await save_session.commit()

            logger.info(
                "Stage F: backfilled chapter %d, task=%s",
                cv.chapter, task_id,
            )

    # 3.5. Novel-level word count audit (post-backfill, pre-terminal).
    # Backfill must run first so any node_card_fill backfills are
    # included in the total. Audit flags attach to chapter 60's
    # flag_reason — the existing degrade logic in
    # determine_terminal_status will pick them up without a schema change.
    async with async_session_factory() as session:
        cv_result = await session.execute(
            select(ChapterVersion).where(
                ChapterVersion.task_id == tid,
                ChapterVersion.is_active == True,
            )
        )
        post_backfill_chapters = list(cv_result.scalars().all())

    total_chars = sum(cv.word_count for cv in post_backfill_chapters)
    novel_flags = check_novel_word_count(total_chars)
    if novel_flags:
        last_chapter = next(
            (cv for cv in post_backfill_chapters if cv.chapter == _TOTAL_CHAPTERS),
            None,
        )
        if last_chapter is not None:
            async with async_session_factory() as save_session:
                cv_obj: ChapterVersion = await save_session.get(
                    ChapterVersion, last_chapter.id,
                )
                if cv_obj is not None:
                    current = list(cv_obj.flag_reason or [])
                    for flag in novel_flags:
                        if flag not in current:  # idempotent on Stage F re-runs
                            current.append(flag)
                    cv_obj.flag_reason = current
                    # Mirror the Backfill (Step 3) pattern: any non-empty
                    # flag_reason should be visible to downstream queries that
                    # filter on status == "flagged". determine_terminal_status
                    # doesn't read status, but reporting / admin tools may.
                    cv_obj.status = "flagged"
                    await save_session.commit()

        logger.info(
            "Stage F: novel word-count audit task=%s total=%d flags=%s",
            task_id, total_chars, novel_flags,
        )

    # 4. Reload active chapters, node cards, beat sheets for final determination
    async with async_session_factory() as session:
        cv_result = await session.execute(
            select(ChapterVersion).where(
                ChapterVersion.task_id == tid,
                ChapterVersion.is_active == True,
            )
        )
        final_chapters = list(cv_result.scalars().all())

        nc_result = await session.execute(
            select(NodeCard).where(NodeCard.task_id == tid)
        )
        final_node_cards = list(nc_result.scalars().all())

        bs_result = await session.execute(
            select(BeatSheet).where(BeatSheet.task_id == tid)
        )
        final_beat_sheets = list(bs_result.scalars().all())

    # Convert to dicts for determine_terminal_status
    chapter_dicts = [
        {
            "chapter": cv.chapter,
            "flag_reason": cv.flag_reason,
            "word_count": cv.word_count,
            "status": cv.status,
        }
        for cv in final_chapters
    ]

    nc_dicts = [
        {
            "id": str(nc.id),
            "quality": nc.quality,
        }
        for nc in final_node_cards
    ]

    bs_dicts = [
        {
            "chapter": bs.chapter,
            "consistency_flag": bs.consistency_flag,
        }
        for bs in final_beat_sheets
    ]

    # 5. Determine terminal status
    terminal_status_str = determine_terminal_status(chapter_dicts, nc_dicts, bs_dicts)
    terminal_status = TaskStatus(terminal_status_str)

    # 6. Set task status and completed_at
    async with async_session_factory() as session:
        task_obj: Task = await session.get(Task, tid)
        task_obj.status = terminal_status
        if task_obj.completed_at is None:
            task_obj.completed_at = datetime.utcnow()
        await session.commit()

    logger.info(
        "Stage F complete: task=%s, terminal_status=%s",
        task_id, terminal_status_str,
    )
