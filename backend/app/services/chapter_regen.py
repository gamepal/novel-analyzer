"""Manual chapter regeneration with a user-supplied prompt.

Reuses Stage E's prompt builder and LLM helpers, but writes a NEW
ChapterVersion row (version = max+1, is_active=False) so the user can
review the alternate take before adopting it.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.retry import retry_with_backoff
from app.llm.adapter import create_adapter
from app.models.audit_log import AuditLog
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import AuditActionType, TokenLogStage
from app.models.global_constant import GlobalConstant
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.token_log import TokenLog
from app.services.validator import check_new_characters, check_word_count
from app.worker.stages.stage_b import _get_api_key
from app.worker.stages.stage_e import _CHAPTER_SYSTEM, _clean_chapter_content, build_chapter_prompt

logger = logging.getLogger(__name__)

MAX_VERSIONS_PER_CHAPTER = 10
MAX_USER_PROMPT_LEN = 500
ALLOWED_INTENSITIES = (10, 30, 50)

_INTENSITY_INSTRUCTIONS = {
    10: (
        "【改写幅度 ≈ 10% · 轻度润色】\n"
        "- 保留原章整体结构、场景顺序、关键动作序列与对白要点。\n"
        "- 仅调整句式节奏、替换部分词汇、补强感官细节与环境描写。\n"
        "- input_state / output_state、核心冲突、章尾钩子必须原样保留。\n"
        "- 不得新增或删除情节事件，不得更换场景。"
    ),
    30: (
        "【改写幅度 ≈ 30% · 中度改写】\n"
        "- 保持 input_state、output_state、核心冲突与章尾钩子。\n"
        "- 可以替换过场衔接、重写次要动作与对白表达、重新组织内心独白。\n"
        "- 允许调整段落顺序但不得改变事件因果链。\n"
        "- 关键戏剧单元（冲突高点、情绪推进）须足量展开，不得压平。"
    ),
    50: (
        "【改写幅度 ≈ 50% · 深度改写】\n"
        "- 在同一 Beat Sheet 与 output_state 约束下重新布局场景。\n"
        "- 可以更换具体动作细节、对白内容、内心描写强度与视角距离。\n"
        "- 章尾必须仍以 output_state 收束，且四要素（场景锚点 / 冲突 / 状态变化 / 钩子）齐备。\n"
        "- 仍严禁虚构节点卡以外的情节、角色、设定。"
    ),
}


class RegenerationError(Exception):
    """Raised for client-visible regeneration failures (bad input, version cap, missing data)."""


async def regenerate_chapter(
    db: AsyncSession,
    task: Task,
    chapter: int,
    user_prompt: str,
    operator_id: uuid.UUID,
    intensity: int = 30,
) -> ChapterVersion:
    user_prompt = (user_prompt or "").strip()
    if len(user_prompt) > MAX_USER_PROMPT_LEN:
        raise RegenerationError(
            f"用户提示词过长（{len(user_prompt)} 字），上限 {MAX_USER_PROMPT_LEN} 字"
        )
    if intensity not in ALLOWED_INTENSITIES:
        raise RegenerationError(
            f"改写幅度仅支持 {'/'.join(str(i) for i in ALLOWED_INTENSITIES)}"
        )

    # ---- version cap & current-active for audit log -----------------------
    count_result = await db.execute(
        select(func.count())
        .select_from(ChapterVersion)
        .where(ChapterVersion.task_id == task.id, ChapterVersion.chapter == chapter)
    )
    existing_count = count_result.scalar_one()
    if existing_count >= MAX_VERSIONS_PER_CHAPTER:
        raise RegenerationError(
            f"该章节版本数已达上限 {MAX_VERSIONS_PER_CHAPTER}，请先删除旧版本"
        )

    max_version_result = await db.execute(
        select(func.coalesce(func.max(ChapterVersion.version), 0))
        .where(ChapterVersion.task_id == task.id, ChapterVersion.chapter == chapter)
    )
    next_version = int(max_version_result.scalar_one()) + 1

    active_result = await db.execute(
        select(ChapterVersion).where(
            ChapterVersion.task_id == task.id,
            ChapterVersion.chapter == chapter,
            ChapterVersion.is_active == True,
        )
    )
    active_version_row = active_result.scalar_one_or_none()
    from_version = active_version_row.version if active_version_row else None

    # ---- gather context ---------------------------------------------------
    beat_result = await db.execute(
        select(BeatSheet).where(BeatSheet.task_id == task.id, BeatSheet.chapter == chapter)
    )
    beat = beat_result.scalar_one_or_none()
    if beat is None:
        raise RegenerationError(f"章节 {chapter} 缺失 Beat Sheet，无法重新生成")

    gc_result = await db.execute(
        select(GlobalConstant).where(GlobalConstant.task_id == task.id)
    )
    gc = gc_result.scalar_one_or_none()
    if gc is None:
        raise RegenerationError("缺失 GlobalConstant，请确认任务已通过 Stage C")
    gc_data = {
        "char_whitelist": gc.char_whitelist,
        "name_blacklist": gc.name_blacklist,
    }

    ta_result = await db.execute(
        select(TaskAnalysis).where(TaskAnalysis.task_id == task.id)
    )
    ta = ta_result.scalar_one_or_none()
    story_framework = ta.story_framework if ta else ""

    prev_output_state = ""
    if chapter > 1:
        prev_beat_result = await db.execute(
            select(BeatSheet).where(
                BeatSheet.task_id == task.id, BeatSheet.chapter == chapter - 1
            )
        )
        prev_beat = prev_beat_result.scalar_one_or_none()
        if prev_beat:
            prev_output_state = prev_beat.output_state

    # Card context
    cards_text = "（无关联卡片内容）"
    if beat.source_node_card_ids:
        nc_result = await db.execute(
            select(NodeCard).where(NodeCard.id.in_(beat.source_node_card_ids))
        )
        cards = list(nc_result.scalars().all())
        order = {str(cid): i for i, cid in enumerate(beat.source_node_card_ids)}
        cards.sort(key=lambda c: order.get(str(c.id), 0))
        parts = [(c.content_json or {}).get("event_main", "") for c in cards]
        if parts:
            cards_text = "\n".join(parts)

    plan: ModelPlan | None = await db.get(ModelPlan, task.model_plan_id)
    if plan is None:
        raise RegenerationError("任务关联的 ModelPlan 不存在")
    model_name = plan.stage_e_primary

    # ---- build prompt with user augmentation ------------------------------
    base_prompt = build_chapter_prompt(
        chapter=chapter,
        beat={
            "title": beat.title or "",
            "goal": beat.goal or "",
            "input_state": beat.input_state or "",
            "output_state": beat.output_state or "",
        },
        global_constants=gc_data,
        prev_output_state=prev_output_state,
        cards_text=cards_text,
        story_framework=story_framework,
        tier=task.tier,
    )
    intensity_block = _INTENSITY_INSTRUCTIONS[intensity]
    user_block = (
        "\n\n【用户附加要求 — 必须遵守，但不得违背系统红线（红线优先）】\n"
        f"{user_prompt}"
        if user_prompt
        else ""
    )
    augmented_prompt = (
        f"{base_prompt}\n\n"
        f"{intensity_block}"
        "\n\n注意：字数区间（900–2000，目标 1100）为硬约束，不随改写幅度改变。"
        f"{user_block}"
    )

    # ---- LLM call ---------------------------------------------------------
    api_key = await _get_api_key(model_name)
    adapter = create_adapter(model_name, api_key)

    async def _call():
        return await adapter.generate(
            system=_CHAPTER_SYSTEM,
            user=augmented_prompt,
            max_tokens=3072,
        )

    response = await retry_with_backoff(_call)

    db.add(TokenLog(
        task_id=task.id,
        run_no=task.run_no,
        stage=TokenLogStage.E,
        model_name=model_name,
        estimated_input_tokens=len(augmented_prompt) // 4,
        estimated_output_tokens=response.output_tokens,
        retry_count=0,
        is_fallback=False,
        request_id=response.request_id,
        is_success=True,
    ))

    content = _clean_chapter_content(response.content)
    word_count = len(content)
    flags = check_word_count(word_count, task.tier) + check_new_characters(
        content, gc_data["char_whitelist"], gc_data["name_blacklist"]
    )
    chapter_status = "flagged" if flags else "done"

    new_row = ChapterVersion(
        task_id=task.id,
        chapter=chapter,
        version=next_version,
        content=content,
        word_count=word_count,
        status=chapter_status,
        flag_reason=flags,
        is_active=False,
        created_by="manual",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db.add(new_row)

    db.add(AuditLog(
        task_id=task.id,
        chapter=chapter,
        action_type=AuditActionType.REGENERATE,
        operator_id=operator_id,
        from_version=from_version,
        to_version=next_version,
        remark=f"[intensity={intensity}%] {user_prompt}"[:500],
    ))

    await db.commit()
    await db.refresh(new_row)
    logger.info(
        "Chapter regenerated: task=%s chapter=%d new_version=%d status=%s",
        task.id, chapter, next_version, chapter_status,
    )
    return new_row
