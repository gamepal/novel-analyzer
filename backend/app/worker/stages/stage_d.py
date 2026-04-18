"""Stage D — Beat Sheet Generation.

For each of 60 chapters (determined by the allocator), calls the LLM to
produce a BeatSheet with title, goal, input_state, and output_state.
Runs consistency checks between consecutive chapters.
"""
import json
import logging
import uuid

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
from app.services.allocator import allocate_chapters
from app.services.validator import check_consistency
from app.worker.stages.stage_b import _get_api_key

logger = logging.getLogger(__name__)

_TOTAL_CHAPTERS = 60
_MAX_PLACEHOLDER_CHAPTERS = 10

# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------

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
            "title": data.get("title", ""),
            "goal": data.get("goal", ""),
            "input_state": data.get("input_state", ""),
            "output_state": data.get("output_state", ""),
            "is_placeholder": False,
        }
    except (json.JSONDecodeError, AttributeError):
        logger.warning("parse_beat_sheet_response: JSON decode failed, returning placeholder")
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
    "你是专业的小说结构规划助手。根据提供的节点卡片内容，"
    "为指定章节生成章节大纲，以JSON格式输出，包含以下字段：\n"
    "- title: 章节标题（10-20字，必须唯一，不得与已有章节标题重复）\n"
    "- goal: 本章核心目标（20-40字）\n"
    "- input_state: 本章开始时的情节状态（30-50字）\n"
    "- output_state: 本章结束时的情节状态（30-50字）\n"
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
) -> str:
    """Single LLM call with token logging for Stage D."""
    api_key = _get_api_key(model_name)
    adapter = create_adapter(model_name, api_key)
    estimated_input = len(user_prompt) // 4

    async def _call():
        return await adapter.generate(
            system=_BEAT_SHEET_SYSTEM,
            user=user_prompt,
            max_tokens=512,
        )

    response = await retry_with_backoff(_call)

    log = TokenLog(
        task_id=task_id,
        run_no=run_no,
        stage=TokenLogStage.D,
        model_name=model_name,
        estimated_input_tokens=estimated_input,
        estimated_output_tokens=response.output_tokens,
        retry_count=retry_count,
        is_fallback=False,
        request_id=response.request_id,
        is_success=True,
    )
    session.add(log)
    await session.flush()

    return response.content


# ---------------------------------------------------------------------------
# Main stage handler
# ---------------------------------------------------------------------------

async def handle_stage_d(task_id: str):
    """Entry point called by the worker consumer."""
    tid = uuid.UUID(task_id)
    redis = RedisClient(settings.redis_url)
    await redis.connect()

    try:
        async with async_session_factory() as session:
            # 1. Load task and set status to PROCESSING_D
            task: Task = await session.get(Task, tid)
            if task is None:
                raise ValueError(f"Task {task_id} not found")

            task.status = TaskStatus.PROCESSING_D
            await session.commit()
            logger.info("Stage D started: task=%s", task_id)

        async with async_session_factory() as session:
            # 2. Idempotent: delete old beat_sheets for this task
            await session.execute(
                delete(BeatSheet).where(BeatSheet.task_id == tid)
            )
            await session.commit()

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
            run_no = task_obj.run_no

        # 6. Generate beat sheets for each of the 60 chapters
        placeholder_count = 0
        prev_output_state = ""
        existing_titles: list[str] = []

        for chapter_num in range(1, _TOTAL_CHAPTERS + 1):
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
            async with async_session_factory() as fail_session:
                failed_task = await fail_session.get(Task, tid)
                failed_task.status = TaskStatus.FAILED
                await fail_session.commit()
            return

        # 8. Publish stage "E"
        await redis.publish_stage(settings.stream_name, task_id, "E")
        logger.info(
            "Stage D complete: task=%s, %d placeholders, published stage E",
            task_id, placeholder_count,
        )

    finally:
        await redis.close()
