"""Stage B — Hierarchical Summarization.

For each text slice produced by the slicer, call the LLM to produce a
NodeCard (event_main, char_changes, stage_end, char_list).  The slices and
node-cards are persisted idempotently so the stage can be safely resumed from
a checkpoint.
"""
import asyncio
import json
import logging
import uuid
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.infra.retry import retry_with_backoff
from app.llm.adapter import create_adapter
from app.models.enums import NodeCardQuality, TaskStatus, Tier, TokenLogStage
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.slice_unit import SliceUnit
from app.models.task import Task
from app.models.token_log import TokenLog
from app.services.slicer import slice_text

logger = logging.getLogger(__name__)

_MAX_CONCURRENT = 10
_NODE_CARD_FIELDS = ("event_main", "char_changes", "stage_end", "char_list")


# ---------------------------------------------------------------------------
# API-key helper
# ---------------------------------------------------------------------------

def _get_api_key(model_name: str) -> str:
    if model_name.startswith("claude"):
        return settings.anthropic_api_key
    elif model_name.startswith("moonshot"):
        return settings.moonshot_api_key
    elif model_name.startswith("gemini"):
        return settings.gemini_api_key
    raise ValueError(f"No API key for model: {model_name}")


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

def build_node_card_prompt(text: str, retry: int) -> str:
    """Build the LLM prompt for node-card extraction.

    retry 0  — full prompt, ask for all 4 JSON fields
    retry 1  — same + strict JSON hint (严格JSON输出)
    retry 2+ — degraded prompt, only ask for event_main
    """
    if retry >= 2:
        return (
            "请用一句话总结以下小说片段的主要事件，直接输出纯文本，不需要JSON格式。\n\n"
            f"小说片段：\n{text}"
        )

    base = (
        "你是一个专业的小说分析助手。请分析以下小说片段，提取关键信息，"
        "以JSON格式输出，包含以下4个字段：\n"
        "- event_main: 本段核心事件（字符串）\n"
        "- char_changes: 人物状态变化（字符串）\n"
        "- stage_end: 本段末尾的情节转折点（字符串）\n"
        "- char_list: 本段出现的人物名单（字符串数组）\n\n"
        "只输出JSON，不要其他内容。\n\n"
        f"小说片段：\n{text}"
    )

    if retry == 1:
        return "严格JSON输出，不要markdown代码块，不要解释。\n\n" + base

    return base


# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------

def parse_node_card_response(raw: str) -> tuple[str, dict]:
    """Parse raw LLM text into (quality, content_dict).

    quality is "normal" when all 4 fields are present and non-empty,
    otherwise "degraded".
    """
    # Strip markdown code fences if present
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        # drop first and last fence lines
        inner_lines = []
        in_fence = False
        for line in lines:
            if line.startswith("```"):
                in_fence = not in_fence
                continue
            inner_lines.append(line)
        text = "\n".join(inner_lines).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # Cannot parse — return degraded with raw text as event_main
        return ("degraded", {
            "event_main": raw[:500],
            "char_changes": "",
            "stage_end": "",
            "char_list": [],
        })

    # Check all 4 fields present and non-empty
    all_present = all(
        field in data and data[field] not in (None, "", [], {})
        for field in _NODE_CARD_FIELDS
    )

    content = {
        "event_main": data.get("event_main", ""),
        "char_changes": data.get("char_changes", ""),
        "stage_end": data.get("stage_end", ""),
        "char_list": data.get("char_list", []),
    }

    quality = "normal" if all_present else "degraded"
    return (quality, content)


# ---------------------------------------------------------------------------
# LLM call for a single slice
# ---------------------------------------------------------------------------

async def _call_llm(
    model_name: str,
    prompt: str,
    task_id: uuid.UUID,
    run_no: int,
    retry_count: int,
    is_fallback: bool,
    session: AsyncSession,
) -> str:
    """Call the LLM via retry_with_backoff and log a TokenLog row.

    Returns the raw response text.
    """
    api_key = _get_api_key(model_name)
    adapter = create_adapter(model_name, api_key)

    system_prompt = "你是专业的小说分析助手，请按照用户要求输出JSON。"
    estimated_input = len(prompt) // 4  # rough token estimate

    async def _call():
        return await adapter.generate(
            system=system_prompt,
            user=prompt,
            max_tokens=1024,
        )

    response = await retry_with_backoff(_call)

    # Persist token log
    log = TokenLog(
        task_id=task_id,
        run_no=run_no,
        stage=TokenLogStage.B,
        model_name=model_name,
        estimated_input_tokens=estimated_input,
        estimated_output_tokens=response.output_tokens,
        retry_count=retry_count,
        is_fallback=is_fallback,
        request_id=response.request_id,
        is_success=True,
    )
    session.add(log)
    await session.flush()

    return response.content


async def _generate_node_card(
    slice_text_content: str,
    primary_model: str,
    fallback_model: str,
    task_id: uuid.UUID,
    run_no: int,
    session: AsyncSession,
) -> tuple[str, dict]:
    """Business-level retry across models (up to 3 rounds).

    Round 0: primary, full prompt
    Round 1: primary, strict JSON hint
    Round 2: fallback (if available), full prompt
    All fail → degraded card with truncated raw text
    """
    models = [
        (primary_model, 0, False),
        (primary_model, 1, False),
    ]
    if fallback_model and fallback_model != primary_model:
        models.append((fallback_model, 0, True))

    last_raw = ""
    for model_name, retry_level, is_fallback in models:
        prompt = build_node_card_prompt(slice_text_content, retry=retry_level)
        try:
            raw = await _call_llm(
                model_name=model_name,
                prompt=prompt,
                task_id=task_id,
                run_no=run_no,
                retry_count=retry_level,
                is_fallback=is_fallback,
                session=session,
            )
            last_raw = raw
            quality, content = parse_node_card_response(raw)
            if quality == "normal":
                return (quality, content)
            # degraded but parseable — continue to next round to try better
        except Exception as exc:
            logger.warning(
                "LLM call failed (task=%s model=%s retry=%s): %s",
                task_id, model_name, retry_level, exc,
            )
            last_raw = str(exc)

    # All rounds failed or produced degraded — return degraded
    logger.warning("All LLM rounds failed/degraded for task=%s, using fallback card", task_id)
    _, content = parse_node_card_response(last_raw)
    return ("degraded", content) if last_raw else (
        "degraded",
        {
            "event_main": slice_text_content[:300],
            "char_changes": "",
            "stage_end": "",
            "char_list": [],
        },
    )


# ---------------------------------------------------------------------------
# Main stage handler
# ---------------------------------------------------------------------------

async def handle_stage_b(task_id: str):
    """Entry point called by the worker consumer."""
    tid = uuid.UUID(task_id)
    redis = RedisClient(settings.redis_url)
    await redis.connect()

    try:
        async with async_session_factory() as session:
            # 1. Load task and set status to PROCESSING_B
            task: Task = await session.get(Task, tid)
            if task is None:
                raise ValueError(f"Task {task_id} not found")

            task.status = TaskStatus.PROCESSING_B
            await session.commit()
            logger.info("Stage B started: task=%s", task_id)

            # 2. Read uploaded file
            upload_path = Path(settings.upload_dir) / f"{task_id}.txt"
            text = upload_path.read_text(encoding="utf-8")

            # 3. Slice text
            _tier, slices = slice_text(text, task.file_hash)
            logger.info("Stage B: task=%s sliced into %d units", task_id, len(slices))

            # 4. Save SliceUnits to DB (idempotent by slice id — skip existing)
            async with async_session_factory() as save_session:
                for s in slices:
                    existing = await save_session.get(SliceUnit, s["id"])
                    if existing is None:
                        unit = SliceUnit(
                            id=s["id"],
                            file_hash=task.file_hash,
                            start_pos=s["start"],
                            end_pos=s["end"],
                            raw_text=s["text"],
                        )
                        save_session.add(unit)
                await save_session.commit()

            # 5. Load model plan
            model_plan: ModelPlan = await session.get(ModelPlan, task.model_plan_id)
            primary_model = model_plan.stage_b_primary
            fallback_model = model_plan.stage_b_fallback

            # 6. Generate node cards with max 10 concurrent
            semaphore = asyncio.Semaphore(_MAX_CONCURRENT)
            total = len(slices)
            done_count = 0
            has_failure = False

            async def process_slice(idx: int, s: dict):
                nonlocal done_count
                async with semaphore:
                    slice_id = s["id"]
                    async with async_session_factory() as card_session:
                        # Checkpoint resume: skip if node card already exists
                        existing_card = await card_session.execute(
                            select(NodeCard).where(
                                NodeCard.task_id == tid,
                                NodeCard.slice_id == slice_id,
                            )
                        )
                        if existing_card.scalar_one_or_none() is not None:
                            logger.debug(
                                "Stage B: task=%s slice=%s already done, skipping",
                                task_id, slice_id,
                            )
                            done_count += 1
                            await redis.publish_progress(
                                task_id,
                                json.dumps({
                                    "stage": "B",
                                    "done": done_count,
                                    "total": total,
                                    "slice_id": slice_id,
                                }),
                            )
                            return

                        # Generate node card via LLM
                        quality_str, content = await _generate_node_card(
                            slice_text_content=s["text"],
                            primary_model=primary_model,
                            fallback_model=fallback_model,
                            task_id=tid,
                            run_no=task.run_no,
                            session=card_session,
                        )

                        quality = (
                            NodeCardQuality.NORMAL
                            if quality_str == "normal"
                            else NodeCardQuality.DEGRADED
                        )

                        node_card = NodeCard(
                            task_id=tid,
                            slice_id=slice_id,
                            quality=quality,
                            content_json=content,
                            seq_order=idx,
                        )
                        card_session.add(node_card)
                        await card_session.commit()

                    done_count += 1
                    await redis.publish_progress(
                        task_id,
                        json.dumps({
                            "stage": "B",
                            "done": done_count,
                            "total": total,
                            "slice_id": slice_id,
                            "quality": quality_str,
                        }),
                    )
                    logger.info(
                        "Stage B: task=%s slice %d/%d done (quality=%s)",
                        task_id, done_count, total, quality_str,
                    )

            await asyncio.gather(*[process_slice(i, s) for i, s in enumerate(slices)])

            # 7. S-03 gate: verify all slices have node cards
            async with async_session_factory() as verify_session:
                count_result = await verify_session.execute(
                    select(func.count()).select_from(NodeCard).where(
                        NodeCard.task_id == tid
                    )
                )
                card_count = count_result.scalar()

            if card_count < total:
                logger.error(
                    "Stage B S-03 gate FAILED: task=%s expected %d cards, found %d",
                    task_id, total, card_count,
                )
                async with async_session_factory() as fail_session:
                    failed_task = await fail_session.get(Task, tid)
                    failed_task.status = TaskStatus.FAILED
                    await fail_session.commit()
                return

            # 8. Publish next stage "C" to Redis stream
            await redis.publish_stage(settings.stream_name, task_id, "C")
            logger.info("Stage B complete: task=%s, published stage C", task_id)

    finally:
        await redis.close()
