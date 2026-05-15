"""Stage D — Beat Sheet Generation.

For each of 60 chapters (determined by the allocator), calls the LLM to
produce a BeatSheet with title, goal, input_state, and output_state.
Runs consistency checks between consecutive chapters.
"""
import json
import logging
import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.infra.retry import retry_with_backoff
from app.llm.adapter import create_adapter
from app.models.beat_sheet import BeatSheet
from app.models.enums import NodeCardQuality, TaskStatus, TokenLogStage
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.token_log import TokenLog
from app.prompts.quality_rubric import QUALITY_RUBRIC
from app.prompts.stage_focus import STAGE_D_FOCUS
from app.services.allocator import allocate_chapters
from app.services.validator import check_consistency
from app.worker.failure import mark_task_failed
from app.worker.stages.stage_b import _get_api_key

logger = logging.getLogger(__name__)

_TOTAL_CHAPTERS = 60
_MAX_PLACEHOLDER_CHAPTERS = 10

# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------

_BEAT_FIELD_LIMITS = {
    "title": 60,
    "goal": 100,
    "input_state": 150,
    "output_state": 150,
}


def _bound_beat_field(name: str, value: str) -> str:
    """Truncate an over-long beat-sheet field to its DB column limit.

    BeatSheet columns are String(N); a verbose LLM (notably DS-V4-Pro)
    can exceed them, which previously crashed the Stage D INSERT with
    StringDataRightTruncationError. Silent truncation keeps the run
    alive (PRD P1 over P2); the warning lets operators spot prompt drift.
    """
    limit = _BEAT_FIELD_LIMITS[name]
    s = value or ""
    if len(s) > limit:
        logger.warning(
            "parse_beat_sheet_response: %s over limit (%d > %d), truncating",
            name, len(s), limit,
        )
        return s[:limit]
    return s


def parse_beat_sheet_response(raw: str) -> dict:
    """Parse LLM output into a beat-sheet dict.

    Valid JSON → extract title, goal, input_state, output_state; is_placeholder=False.
    Invalid    → empty strings for all fields; is_placeholder=True.
    """
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        inner: list[str] = []
        in_fence = False
        for line in lines:
            if line.startswith("```"):
                in_fence = not in_fence
                continue
            inner.append(line)
        text = "\n".join(inner).strip()

    try:
        data = json.loads(text)
        return {
            "title": _bound_beat_field("title", data.get("title", "")),
            "goal": _bound_beat_field("goal", data.get("goal", "")),
            "input_state": _bound_beat_field("input_state", data.get("input_state", "")),
            "output_state": _bound_beat_field("output_state", data.get("output_state", "")),
            "is_placeholder": False,
        }
    except (json.JSONDecodeError, AttributeError):
        # Log a short prefix so operators can tell *why* it failed (empty,
        # refused, markdown-wrapped, truncated, etc.) without leaking the full
        # payload into logs.
        sample = (raw or "")[:200].replace("\n", "\\n")
        logger.warning(
            "parse_beat_sheet_response: JSON decode failed, returning placeholder "
            "(raw_len=%d, raw_head=%r)", len(raw or ""), sample,
        )
        return {
            "title": "",
            "goal": "",
            "input_state": "",
            "output_state": "",
            "is_placeholder": True,
        }


# ---------------------------------------------------------------------------
# Prompt builder
# ---------------------------------------------------------------------------

_BEAT_SHEET_SYSTEM = (
    f"{QUALITY_RUBRIC}\n\n"
    f"## 本 stage 焦点\n{STAGE_D_FOCUS}\n\n"
    "你是专业的小说结构规划助手。根据提供的节点卡片内容，"
    "为指定章节生成章节大纲，以JSON格式输出，包含以下字段：\n"
    "- title: 章节标题（10-20字，必须唯一，不得与已有章节标题重复）\n"
    "- goal: 本章核心目标（20-40字）\n"
    "- input_state: 本章开始时的情节状态（30-50字）\n"
    "- output_state: 本章结束时的情节状态（30-50字）\n"
    "\n"
    "【衔接硬约束】\n"
    "- 若提示中给出「上一章结束状态」，本章 input_state 必须与之在场景 / 时间 / 人物状态上自然对接，"
    "不得跳到与上一章结束状态完全无关的新场景。\n"
    "- 若需时空跳跃（换地点 / 换时间），input_state 须显式交代过渡，"
    "例如以「三日后于…」「翌日清晨在…」开头，避免下一章开篇出现剧情断层。\n"
    "\n"
    "只输出JSON，不要其他内容。"
)


def _build_beat_sheet_prompt(
    chapter_num: int,
    card_context: str,
    prev_output_state: str,
    existing_titles: list[str] | None = None,
) -> str:
    parts = [f"请为第{chapter_num}章生成章节大纲。"]
    if prev_output_state:
        parts.append(f"上一章结束状态：{prev_output_state}")
    if existing_titles:
        parts.append(f"已有章节标题（请勿重复）：{', '.join(existing_titles[-10:])}")
    parts.append(f"本章相关节点卡片内容：\n{card_context}")
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# LLM helper
# ---------------------------------------------------------------------------

async def _call_llm_d(
    model_name: str,
    user_prompt: str,
    task_id: uuid.UUID,
    run_no: int,
    retry_count: int,
    session: AsyncSession,
    fallback_model: str | None = None,
) -> str:
    """LLM call with token logging for Stage D; promotes to fallback on failure."""
    from app.llm.dispatcher import call_with_fallback

    estimated_input = len(user_prompt) // 4
    # 512 was too tight for reasoning/thinking-capable models (the thinking
    # phase alone ate the whole budget and produced an empty final
    # response). 4096 leaves plenty of headroom.
    outcome = await call_with_fallback(
        model_name,
        fallback_model,
        system=_BEAT_SHEET_SYSTEM,
        user=user_prompt,
        max_tokens=4096,
    )

    log = TokenLog(
        task_id=task_id,
        run_no=run_no,
        stage=TokenLogStage.D,
        model_name=outcome.model_name,
        estimated_input_tokens=estimated_input,
        estimated_output_tokens=outcome.response.output_tokens,
        retry_count=retry_count,
        is_fallback=outcome.used_fallback,
        request_id=outcome.response.request_id,
        is_success=True,
    )
    session.add(log)
    await session.flush()

    return outcome.response.content


# ---------------------------------------------------------------------------
# Main stage handler
# ---------------------------------------------------------------------------

_LOCK_TTL_SEC = 1800  # 30 min — covers the whole 60-chapter beat-sheet run


async def handle_stage_d(task_id: str):
    """Entry point called by the worker consumer."""
    tid = uuid.UUID(task_id)
    redis = RedisClient(settings.redis_url)
    await redis.connect()

    # Per-task lock — prevents duplicate stream deliveries (from manual
    # republish, stalled_sweeper, or unacked messages after a worker
    # crash) from running Stage D in parallel with itself. Without this,
    # the old `delete all beat_sheets` at entry wipes in-progress work.
    lock_token = uuid.uuid4().hex
    lock_acquired = await redis.acquire_task_lock(
        task_id, "D", lock_token, _LOCK_TTL_SEC
    )
    if not lock_acquired:
        logger.warning(
            "Stage D: task=%s already in progress on another worker, skipping",
            task_id,
        )
        await redis.close()
        return

    try:
        async with async_session_factory() as session:
            # 1. Load task and set status to PROCESSING_D
            task: Task = await session.get(Task, tid)
            if task is None:
                raise ValueError(f"Task {task_id} not found")

            task.status = TaskStatus.PROCESSING_D
            await session.commit()
            logger.info("Stage D started: task=%s", task_id)

        # 2. Chapter-level idempotency: read what's already saved, only
        # generate the gaps. We used to blanket-delete every beat_sheet
        # on entry, which turned an accidental second delivery into a
        # full restart. Now a resume keeps prior work.
        async with async_session_factory() as session:
            rows = await session.execute(
                select(BeatSheet.chapter).where(BeatSheet.task_id == tid)
            )
            already_done_chapters: set[int] = {int(r[0]) for r in rows.all()}

        async with async_session_factory() as session:
            # 3. Load node cards, build card_dicts for allocator
            result = await session.execute(
                select(NodeCard)
                .where(NodeCard.task_id == tid)
                .order_by(NodeCard.seq_order)
            )
            cards = list(result.scalars().all())

            card_dicts = [
                {
                    "id": str(c.id),
                    "quality": c.quality,
                    "event_main_len": len((c.content_json or {}).get("event_main", "")),
                    "seq_order": c.seq_order,
                }
                for c in cards
            ]

            # Build a lookup dict: card_id → NodeCard
            card_by_id = {str(c.id): c for c in cards}

            # 4. Call allocate_chapters → {chapter_num: {source_node_card_ids: [...]}}
            allocation = allocate_chapters(card_dicts)

            # 5. Load model plan — stage_cd_primary
            task_obj = await session.get(Task, tid)
            model_plan: ModelPlan = await session.get(ModelPlan, task_obj.model_plan_id)
            model_name = model_plan.stage_cd_primary
            fallback_name = model_plan.stage_cd_fallback
            run_no = task_obj.run_no

        # 6. Generate beat sheets for each of the 60 chapters
        placeholder_count = 0
        prev_output_state = ""
        existing_titles: list[str] = []

        for chapter_num in range(1, _TOTAL_CHAPTERS + 1):
            if chapter_num in already_done_chapters:
                # Chain prev_output_state from the saved row so newly-
                # generated tail chapters have the right continuity.
                async with async_session_factory() as skip_session:
                    prev_row = await skip_session.execute(
                        select(BeatSheet).where(
                            BeatSheet.task_id == tid,
                            BeatSheet.chapter == chapter_num,
                        )
                    )
                    prev_bs = prev_row.scalar_one_or_none()
                    if prev_bs:
                        prev_output_state = prev_bs.output_state or ""
                        if prev_bs.title:
                            existing_titles.append(prev_bs.title)
                        if prev_bs.is_placeholder:
                            placeholder_count += 1
                logger.info(
                    "Stage D: chapter %d already saved, skipping, task=%s",
                    chapter_num, task_id,
                )
                continue
            chapter_info = allocation.get(chapter_num, {"source_node_card_ids": []})
            source_ids = chapter_info["source_node_card_ids"]

            # Build card context from source node cards' event_main
            context_parts: list[str] = []
            for cid in source_ids:
                card = card_by_id.get(cid)
                if card:
                    event_main = (card.content_json or {}).get("event_main", "")
                    context_parts.append(event_main)
            card_context = "\n".join(context_parts) if context_parts else "（无关联卡片内容）"

            prompt = _build_beat_sheet_prompt(
                chapter_num=chapter_num,
                card_context=card_context,
                prev_output_state=prev_output_state,
                existing_titles=existing_titles,
            )

            # LLM call with max 3 retries
            parsed: dict | None = None
            for attempt in range(3):
                try:
                    async with async_session_factory() as llm_session:
                        raw = await _call_llm_d(
                            model_name=model_name,
                            user_prompt=prompt,
                            task_id=tid,
                            run_no=run_no,
                            retry_count=attempt,
                            session=llm_session,
                            fallback_model=fallback_name,
                        )
                        await llm_session.commit()

                    result = parse_beat_sheet_response(raw)
                    if not result["is_placeholder"]:
                        parsed = result
                        break
                    logger.warning(
                        "Stage D: chapter %d attempt %d returned placeholder, task=%s",
                        chapter_num, attempt, task_id,
                    )
                except Exception as exc:
                    logger.warning(
                        "Stage D: chapter %d attempt %d failed: %s, task=%s",
                        chapter_num, attempt, exc, task_id,
                    )

            if parsed is None:
                # All retries failed — write placeholder
                logger.error(
                    "Stage D: chapter %d all retries failed, writing placeholder, task=%s",
                    chapter_num, task_id,
                )
                parsed = {
                    "title": "",
                    "goal": "",
                    "input_state": "",
                    "output_state": "",
                    "is_placeholder": True,
                }
                placeholder_count += 1
            elif parsed["is_placeholder"]:
                placeholder_count += 1

            # Run consistency check between prev output_state and current input_state
            is_inconsistent = check_consistency(prev_output_state, parsed["input_state"])

            # Save BeatSheet to DB
            async with async_session_factory() as save_session:
                beat = BeatSheet(
                    task_id=tid,
                    chapter=chapter_num,
                    title=parsed["title"],
                    goal=parsed["goal"],
                    input_state=parsed["input_state"],
                    output_state=parsed["output_state"],
                    source_node_card_ids=source_ids,
                    consistency_flag=is_inconsistent,
                    is_placeholder=parsed["is_placeholder"],
                )
                save_session.add(beat)
                await save_session.commit()

            prev_output_state = parsed["output_state"]
            if parsed.get("title"):
                existing_titles.append(parsed["title"])

            # Heartbeat: bump task.updated_at every 10 chapters so the
            # stalled_sweeper (which uses updated_at as the liveness signal)
            # doesn't republish a slow-but-progressing Stage D run. Without
            # this the task row sits untouched for the entire 60-chapter
            # loop while only beat_sheets get inserted, looking dead to the
            # sweeper after its 600s threshold.
            if chapter_num % 10 == 0:
                async with async_session_factory() as hb_session:
                    hb_task = await hb_session.get(Task, tid)
                    if hb_task is not None:
                        hb_task.updated_at = datetime.utcnow()
                        await hb_session.commit()

            logger.info(
                "Stage D: chapter %d/%d done (placeholder=%s, inconsistent=%s), task=%s",
                chapter_num, _TOTAL_CHAPTERS,
                parsed["is_placeholder"], is_inconsistent,
                task_id,
            )

        # 7. Count placeholders — if > 10 → FAILED
        if placeholder_count > _MAX_PLACEHOLDER_CHAPTERS:
            logger.error(
                "Stage D FAILED: task=%s has %d placeholder chapters (max %d)",
                task_id, placeholder_count, _MAX_PLACEHOLDER_CHAPTERS,
            )
            reason = (
                f"Stage D 生成的 Beat Sheet 含 {placeholder_count} 个 placeholder 章节，"
                f"超过上限 {_MAX_PLACEHOLDER_CHAPTERS}。通常表示 LLM 对章节素材理解不足，"
                f"可调整模型方案或缩减切片后手动继续。"
            )
            async with async_session_factory() as fail_session:
                failed_task = await fail_session.get(Task, tid)
                mark_task_failed(failed_task, "D", TaskStatus.FAILED, reason=reason)
                await fail_session.commit()
            return

        # 8. Advance task.status BEFORE publishing so the UI sees
        # PROCESSING_E immediately rather than lagging until a worker
        # picks up the E message from the queue.
        async with async_session_factory() as advance_session:
            advance_task = await advance_session.get(Task, tid)
            if advance_task is not None:
                advance_task.status = TaskStatus.PROCESSING_E
                await advance_session.commit()
        await redis.publish_stage(settings.stream_name, task_id, "E")
        logger.info(
            "Stage D complete: task=%s, %d placeholders, published stage E",
            task_id, placeholder_count,
        )

    finally:
        try:
            await redis.release_task_lock(task_id, "D", lock_token)
        except Exception:
            logger.warning(
                "Stage D: failed to release task lock task=%s", task_id,
                exc_info=True,
            )
        await redis.close()
