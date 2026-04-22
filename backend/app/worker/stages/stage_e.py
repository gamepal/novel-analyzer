"""Stage E — Chapter Expansion.

Generates chapter versions 1-60 in two groups:
  Group 0: chapters 1-30
  Group 1: chapters 31-60

Supports checkpoint resume via task.e_group_done.
"""
import json
import logging
import re
import uuid

from sqlalchemy import delete, func, select

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.infra.retry import retry_with_backoff
from app.llm.adapter import create_adapter
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import TaskStatus, Tier, TokenLogStage
from app.models.global_constant import GlobalConstant
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.token_log import TokenLog
from app.services.validator import check_circuit_breaker, check_new_characters, check_word_count
from app.worker.stages.stage_b import _get_api_key

logger = logging.getLogger(__name__)

_TOTAL_CHAPTERS = 60
_GROUPS = [(1, 30), (31, 60)]

_CHAPTER_SYSTEM = (
    "你是小说大纲写作专家。根据提供的Beat Sheet和素材，撰写本章梗概。\n"
    "\n"
    "【核心红线 — 违反任何一条即为失败】\n"
    "1. 严禁虚构：只能基于节点卡素材中已有的情节、人物和场景进行梗概撰写。"
    "绝对不能引入节点卡中不存在的新情节线（如商战、阴谋、战争、军事等）。"
    "素材不足时，可以围绕现有素材展开心理描写、环境描写、对话细节，"
    "把字数补足到目标长度，但不得新增情节或角色。\n"
    "2. 人称一致：统一使用第三人称有限视角。"
    "根据人物信息中标注的性别使用正确的「他」或「她」，全文保持一致，绝对不能混用。\n"
    "3. 正文必须以output_state描述的状态收尾，不得提前或跳过。\n"
    "4. 禁止出现以下内容：流程说明、自我描述、「本章略过」「同上」、"
    "output_state/input_state等标记词。\n"
    "5. 字数硬约束：本章正文长度必须在 1000–1200 字之间，目标 1100 字。"
    "通过细化叙述、心理与环境描写来达成长度，禁止灌水式重复或加入虚构情节。\n"
    "\n"
    "【每章四要素 — 缺一重写】\n"
    "① 场景锚点：开篇 3 句内用感官细节（视/听/嗅/触/温度/光线等）确立时间、地点、氛围。\n"
    "② 章内冲突：必须具备显性冲突（对话摩擦、行动阻碍）或隐性冲突（内心撕裂、信息落差）其一。\n"
    "③ 状态变化：章末人物的处境、关系或认知须与章首呈现可见差异，不得原地踏步。\n"
    "④ 章尾钩子：末句制造悬念、反转或紧迫感；禁止以感悟、总结、抒情升华收尾。\n"
    "\n"
    "【叙事标准】\n"
    "- 用动作序列、对话冲突、环境变化推进情节，而非解释与陈述。\n"
    "- 内心独白每章 ≤ 80 字，且必须与当下行动同步，不得独立成段抒情。\n"
    "- 禁止情绪直给：不得直接写「他很难过／她很愤怒」之类标签，改为外化的动作、对话或生理反应（攥紧、喉头发紧、呼吸停顿、别开视线等）。\n"
    "- 禁用摘要腔词语：于是、最终、就这样、他意识到、从此、渐渐地、不知不觉、总之、结果、后来、终于。\n"
    "\n"
    "【表达与质感】\n"
    "- 严禁写成剧情梗概或第一人称散文式复述，每章须落地为可感知的场景。\n"
    "- 弱化摘要感、散文化、通用 AI 文风，拒绝空泛过渡与万能情绪词。\n"
    "- 允许压缩重复信息，但关键戏剧单元不得压平，须足量展开。\n"
    "- 高戏剧价值内容优先保留：场景性、冲突性、情绪推进力三项具备其一即须展开。\n"
    "\n"
    "【质量要求】\n"
    "- 紧贴节点卡素材，用细腻的叙述展开已有情节\n"
    "- 保持小说的情感基调和类型特征（如言情保持言情、玄幻保持玄幻）\n"
    "- 每章之间情节要自然衔接，不要跳跃式推进"
)

# Stage E length constraint (Chinese chars, applies to both tiers)
_TARGET_CHAPTER_CHARS = 1100
_MIN_CHAPTER_CHARS = 1000
_MAX_CHAPTER_CHARS = 1200


# ---------------------------------------------------------------------------
# Content cleaner — remove leaked markers from LLM output
# ---------------------------------------------------------------------------

_MARKER_PATTERNS = [
    re.compile(r"output_state[:：]\s*.*$", re.MULTILINE),
    re.compile(r"input_state[:：]\s*.*$", re.MULTILINE),
    re.compile(r"Beat\s*Sheet[:：].*$", re.MULTILINE),
    re.compile(r"^目标[:：]\s*.*$", re.MULTILINE),
    re.compile(r"^起点.*[:：]\s*.*$", re.MULTILINE),
    re.compile(r"^终点.*[:：]\s*.*$", re.MULTILINE),
]


def _clean_chapter_content(raw: str) -> str:
    """Remove leaked structural markers from chapter content."""
    content = raw.strip()
    for pattern in _MARKER_PATTERNS:
        content = pattern.sub("", content)
    # Collapse multiple blank lines left by removals
    content = re.sub(r"\n{3,}", "\n\n", content)
    return content.strip()


# ---------------------------------------------------------------------------
# Prompt builder (public for tests)
# ---------------------------------------------------------------------------

def build_chapter_prompt(
    chapter: int,
    beat: dict,
    global_constants: dict,
    prev_output_state: str,
    cards_text: str,
    story_framework: str,
    tier: Tier,
) -> str:
    """Build the user prompt for chapter expansion."""
    whitelist = global_constants.get("char_whitelist", []) or []
    char_info_parts = []
    for entry in whitelist:
        if isinstance(entry, dict):
            name = entry.get("name", "")
            gender = entry.get("gender", "")
            if name:
                if gender:
                    char_info_parts.append(f"{name}（{gender}）")
                else:
                    char_info_parts.append(name)
        elif isinstance(entry, str):
            char_info_parts.append(entry)
    char_info = ", ".join(char_info_parts) if char_info_parts else "（见节点卡素材）"

    lines = [
        f"第{chapter:02d}章 {beat['title']}",
        "",
        "Beat Sheet:",
        f"  目标: {beat['goal']}",
        f"  起点(input_state): {beat['input_state']}",
        f"  终点(output_state): {beat['output_state']}",
        "",
        f"主要人物: {char_info}",
        "（请严格按照人物性别使用「他」或「她」）",
        "",
    ]

    if chapter == 1:
        lines.append(f"故事框架: {story_framework}")
    else:
        lines.append(f"上一章终点: {prev_output_state}")

    lines += [
        "",
        "节点卡素材:",
        cards_text,
    ]

    lines += [
        "",
        f"字数要求：本章正文必须 {_MIN_CHAPTER_CHARS}–{_MAX_CHAPTER_CHARS} 字"
        f"（目标 {_TARGET_CHAPTER_CHARS} 字）。"
        "若素材有限，请围绕已有人物的心理、环境、对话细节展开，达到字数范围；"
        "禁止灌水重复或新增虚构情节。",
    ]

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# LLM helper
# ---------------------------------------------------------------------------

async def _call_llm_e(
    model_name: str,
    user_prompt: str,
    task_id: uuid.UUID,
    run_no: int,
    retry_count: int,
    session,
) -> str:
    """Single LLM call with token logging for Stage E."""
    api_key = _get_api_key(model_name)
    adapter = create_adapter(model_name, api_key)
    estimated_input = len(user_prompt) // 4

    async def _call():
        return await adapter.generate(
            system=_CHAPTER_SYSTEM,
            user=user_prompt,
            # 1100 Chinese chars ≈ 1800-2200 tokens; budget headroom for retries/wrap.
            max_tokens=3072,
        )

    response = await retry_with_backoff(_call)

    log = TokenLog(
        task_id=task_id,
        run_no=run_no,
        stage=TokenLogStage.E,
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

async def handle_stage_e(task_id: str):
    """Entry point called by the worker consumer."""
    tid = uuid.UUID(task_id)
    redis = RedisClient(settings.redis_url)
    await redis.connect()

    try:
        # 1. Set status PROCESSING_E
        async with async_session_factory() as session:
            task: Task = await session.get(Task, tid)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            task.status = TaskStatus.PROCESSING_E
            await session.commit()
            logger.info("Stage E started: task=%s", task_id)

        # 2. Load data needed for generation
        async with async_session_factory() as session:
            task_obj: Task = await session.get(Task, tid)
            tier = task_obj.tier
            run_no = task_obj.run_no
            e_group_done = task_obj.e_group_done

            # GlobalConstant
            gc_result = await session.execute(
                select(GlobalConstant).where(GlobalConstant.task_id == tid)
            )
            gc: GlobalConstant = gc_result.scalar_one()
            gc_data = {
                "char_whitelist": gc.char_whitelist,
                "name_blacklist": gc.name_blacklist,
            }

            # TaskAnalysis
            ta_result = await session.execute(
                select(TaskAnalysis).where(TaskAnalysis.task_id == tid)
            )
            ta: TaskAnalysis = ta_result.scalar_one()
            story_framework = ta.story_framework

            # All BeatSheets keyed by chapter number
            bs_result = await session.execute(
                select(BeatSheet).where(BeatSheet.task_id == tid)
            )
            beat_sheets_by_chapter: dict[int, BeatSheet] = {
                b.chapter: b for b in bs_result.scalars().all()
            }

            # All NodeCards keyed by str(id)
            nc_result = await session.execute(
                select(NodeCard)
                .where(NodeCard.task_id == tid)
                .order_by(NodeCard.seq_order)
            )
            cards_by_id: dict[str, NodeCard] = {
                str(c.id): c for c in nc_result.scalars().all()
            }

            # ModelPlan
            model_plan: ModelPlan = await session.get(ModelPlan, task_obj.model_plan_id)
            model_name = model_plan.stage_e_primary

        # 3. Process groups with checkpoint support
        for group_idx, (chap_start, chap_end) in enumerate(_GROUPS):
            if group_idx < e_group_done:
                logger.info(
                    "Stage E: skipping group %d (already done), task=%s",
                    group_idx, task_id,
                )
                continue

            # Delete existing ChapterVersions for this group (idempotent)
            async with async_session_factory() as session:
                await session.execute(
                    delete(ChapterVersion).where(
                        ChapterVersion.task_id == tid,
                        ChapterVersion.chapter >= chap_start,
                        ChapterVersion.chapter <= chap_end,
                    )
                )
                await session.commit()

            # prev_output_state for chapter continuity within this group
            # For group 0, chapter 1 uses story_framework; others need prior output_state
            # We build a running state across the entire 60-chapter sequence
            # Load the output_state from the last chapter of the previous group if needed
            prev_output_state = ""
            if chap_start > 1:
                prev_beat = beat_sheets_by_chapter.get(chap_start - 1)
                if prev_beat:
                    prev_output_state = prev_beat.output_state

            # Generate chapters in this group
            for chapter_num in range(chap_start, chap_end + 1):
                beat = beat_sheets_by_chapter.get(chapter_num)
                if beat is None:
                    logger.error(
                        "Stage E: no beat sheet for chapter %d, task=%s",
                        chapter_num, task_id,
                    )
                    beat_dict = {
                        "title": "",
                        "goal": "",
                        "input_state": "",
                        "output_state": "",
                    }
                    is_placeholder = True
                else:
                    beat_dict = {
                        "title": beat.title,
                        "goal": beat.goal,
                        "input_state": beat.input_state,
                        "output_state": beat.output_state,
                    }
                    is_placeholder = beat.is_placeholder

                # Build card context from source_node_card_ids
                source_ids = beat.source_node_card_ids if beat else []
                cards_parts: list[str] = []
                for cid in source_ids:
                    card = cards_by_id.get(str(cid))
                    if card:
                        event_main = (card.content_json or {}).get("event_main", "")
                        cards_parts.append(event_main)
                cards_text = "\n".join(cards_parts) if cards_parts else "（无关联卡片内容）"

                prompt = build_chapter_prompt(
                    chapter=chapter_num,
                    beat=beat_dict,
                    global_constants=gc_data,
                    prev_output_state=prev_output_state,
                    cards_text=cards_text,
                    story_framework=story_framework,
                    tier=tier,
                )

                content = ""
                word_count = 0
                flags: list[str] = []
                chapter_status = "flagged"

                try:
                    async with async_session_factory() as llm_session:
                        raw = await _call_llm_e(
                            model_name=model_name,
                            user_prompt=prompt,
                            task_id=tid,
                            run_no=run_no,
                            retry_count=0,
                            session=llm_session,
                        )
                        await llm_session.commit()

                    content = _clean_chapter_content(raw)
                    word_count = len(content)

                    # Validate
                    flags += check_word_count(word_count, tier)
                    flags += check_new_characters(
                        content,
                        gc_data["char_whitelist"],
                        gc_data["name_blacklist"],
                    )

                    if is_placeholder:
                        flags.append("placeholder_beat")

                    chapter_status = "flagged" if flags else "done"
                    prev_output_state = beat_dict["output_state"]

                except Exception as exc:
                    logger.exception(
                        "Stage E: chapter %d failed: %s, task=%s",
                        chapter_num, exc, task_id,
                    )
                    content = ""
                    word_count = 0
                    flags = ["generation_error"]
                    chapter_status = "flagged"

                # Save ChapterVersion
                async with async_session_factory() as save_session:
                    cv = ChapterVersion(
                        task_id=tid,
                        chapter=chapter_num,
                        version=1,
                        content=content,
                        word_count=word_count,
                        status=chapter_status,
                        flag_reason=flags,
                        is_active=True,
                        created_by="auto",
                    )
                    save_session.add(cv)
                    await save_session.commit()

                # Circuit breaker: count flagged active chapters
                async with async_session_factory() as cb_session:
                    flagged_count_result = await cb_session.execute(
                        select(func.count(ChapterVersion.id)).where(
                            ChapterVersion.task_id == tid,
                            ChapterVersion.is_active == True,
                            ChapterVersion.status == "flagged",
                        )
                    )
                    flagged_count = flagged_count_result.scalar_one()

                if check_circuit_breaker(flagged_count):
                    logger.error(
                        "Stage E: circuit breaker triggered (%d flagged), task=%s",
                        flagged_count, task_id,
                    )
                    async with async_session_factory() as fail_session:
                        fail_task: Task = await fail_session.get(Task, tid)
                        fail_task.status = TaskStatus.QUALITY_ERROR
                        await fail_session.commit()
                    return

                # Publish progress
                progress_data = json.dumps({
                    "stage": "E",
                    "chapter": chapter_num,
                    "total": _TOTAL_CHAPTERS,
                    "status": chapter_status,
                })
                await redis.publish_progress(task_id, progress_data)

                logger.info(
                    "Stage E: chapter %d/%d done (status=%s, flags=%s), task=%s",
                    chapter_num, _TOTAL_CHAPTERS, chapter_status, flags, task_id,
                )

            # After each group: update e_group_done
            async with async_session_factory() as session:
                t: Task = await session.get(Task, tid)
                t.e_group_done = group_idx + 1
                await session.commit()

            logger.info(
                "Stage E: group %d complete, task=%s", group_idx, task_id
            )

        # 4. Publish stage "F"
        await redis.publish_stage(settings.stream_name, task_id, "F")
        logger.info("Stage E complete: task=%s, published stage F", task_id)

    finally:
        await redis.close()
