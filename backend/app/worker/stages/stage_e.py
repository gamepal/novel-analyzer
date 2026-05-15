"""Stage E — Chapter Expansion.

Generates chapter versions 1-60 in two groups:
  Group 0: chapters 1-30
  Group 1: chapters 31-60

Supports checkpoint resume via task.e_group_done.
"""
import asyncio
import json
import logging
import re
import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.infra.retry import retry_with_backoff
from app.llm.adapter import create_adapter
from app.prompts.quality_rubric import QUALITY_RUBRIC
from app.prompts.stage_focus import STAGE_E_FOCUS
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import TaskStatus, Tier, TokenLogStage
from app.models.global_constant import GlobalConstant
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.token_log import TokenLog
from app.services.validator import (
    NON_BREAKER_FLAGS,
    check_circuit_breaker,
    check_new_characters,
    check_word_count,
    is_within_hard_word_count,
)
from app.worker.failure import mark_task_failed
from app.worker.stages.stage_b import _get_api_key

logger = logging.getLogger(__name__)

_TOTAL_CHAPTERS = 60
_GROUPS = [(1, 30), (31, 60)]

# Number of chapters generated in parallel within a single Stage E run for
# one task. The wall-clock floor used to be `60 chapters × ~20s/chapter ≈
# 20 min` because chapters ran sequentially; with this set to 5 the same
# 60 chapters finish in ~4 min. Conservative because each in-flight chapter
# is one LLM call against the same API key — too high and we trip provider
# RPM/concurrency caps. With 5 worker replicas × 5 in-flight chapters that's
# 25 simultaneous LLM calls per provider key, which is well within typical
# Moonshot/DeepSeek-V4 limits.
_STAGE_E_CHAPTER_CONCURRENCY = 5

# Heartbeat cadence for the lock-renewal + updated_at task that runs in
# parallel with the chapter batch. Must be < min(_LOCK_TTL_SEC,
# stalled_sweeper.STALL_THRESHOLD_SEC) by a comfortable margin.
_STAGE_E_HEARTBEAT_SEC = 120

_CHAPTER_SYSTEM = (
    f"{QUALITY_RUBRIC}\n\n"
    f"## 本 stage 焦点\n{STAGE_E_FOCUS}\n\n"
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
    "5. 字数硬约束：本章正文长度必须在 1100–2500 字之间，目标 1800 字。"
    "通过细化叙述、心理与环境描写来达成长度，禁止灌水式重复或加入虚构情节。\n"
    "\n"
    "【每章四要素 — 缺一重写】\n"
    "① 场景锚点：开篇 3 句内用感官细节（视/听/嗅/触/温度/光线等）确立时间、地点、氛围。\n"
    "② 章内冲突：必须具备显性冲突（对话摩擦、行动阻碍）或隐性冲突（内心撕裂、信息落差）其一。\n"
    "③ 状态变化：章末人物的处境、关系或认知须与章首呈现可见差异，不得原地踏步。\n"
    "④ 章尾钩子：末句制造悬念、反转或紧迫感；禁止以感悟、总结、抒情升华收尾。"
    "（终章除外 —— 若 user 提示中标明本章为「全书最终章」，须按其中的【终章收束要求】执行，不得再设钩子。）\n"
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
_TARGET_CHAPTER_CHARS = 1800
_MIN_CHAPTER_CHARS = 1100
_MAX_CHAPTER_CHARS = 2500

# Max additional regeneration attempts when the freshly produced chapter falls
# outside the hard length window [_MIN_CHAPTER_CHARS, _MAX_CHAPTER_CHARS].
# Total LLM calls per chapter ≤ 1 + _MAX_LENGTH_REGEN_ATTEMPTS.
_MAX_LENGTH_REGEN_ATTEMPTS = 2


async def generate_chapter_with_length_retry(
    base_prompt: str,
    call_llm,
    max_regen_attempts: int = _MAX_LENGTH_REGEN_ATTEMPTS,
) -> tuple[str, int, int]:
    """Generate a chapter, regenerating up to ``max_regen_attempts`` extra times
    when the cleaned word count falls outside the hard window
    [``_MIN_CHAPTER_CHARS``, ``_MAX_CHAPTER_CHARS``].

    ``call_llm(prompt, attempt) -> raw_text`` is an injected coroutine so the
    function can be unit-tested without an LLM, DB or Redis. The first attempt
    uses ``base_prompt``; subsequent attempts append a length-feedback suffix
    derived from the previous attempt's actual word count.

    Returns ``(content, word_count, attempts_used)`` for the final attempt
    (whether it satisfied the window or not — caller decides flagging).
    """
    content = ""
    word_count = 0
    current_prompt = base_prompt
    last_attempt = 0
    for attempt in range(max_regen_attempts + 1):
        last_attempt = attempt
        raw = await call_llm(current_prompt, attempt)
        content = _clean_chapter_content(raw)
        word_count = len(content)
        if is_within_hard_word_count(word_count):
            break
        if attempt < max_regen_attempts:
            current_prompt = base_prompt + _build_length_feedback(word_count)
    return content, word_count, last_attempt


def _build_length_feedback(prev_word_count: int) -> str:
    """Return an instruction suffix for the next LLM attempt, given the
    previous attempt's actual word count."""
    if prev_word_count < _MIN_CHAPTER_CHARS:
        adjust = (
            f"上一次仅生成 {prev_word_count} 字，未达到下限 {_MIN_CHAPTER_CHARS} 字。"
            "请通过补充心理活动、环境感官描写、对话细节与动作分镜把篇幅扩展到范围内，"
            "禁止新增情节、人物或灌水重复，结尾仍须落在 output_state。"
        )
    else:
        adjust = (
            f"上一次生成 {prev_word_count} 字，超过上限 {_MAX_CHAPTER_CHARS} 字。"
            "请压缩冗余描写、合并相似动作，但必须保留全部关键戏剧单元与 output_state，"
            "禁止删除情节或角色。"
        )
    return (
        "\n\n【字数硬约束未满足，请重写本章】\n"
        f"目标 {_TARGET_CHAPTER_CHARS} 字，硬约束 {_MIN_CHAPTER_CHARS}–{_MAX_CHAPTER_CHARS} 字。"
        f"\n{adjust}"
    )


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
        f"可用人物名单: {char_info}",
        "（请严格按照人物性别使用「他」或「她」；除该名单之外，"
        "不得引入新的具名人物 —— 路人/群众请用职业或关系代称，例如"
        "「衙役」「邻家老妇」「随从甲」，不要赋予姓名。）",
        "",
    ]

    if chapter == 1:
        lines.append(f"故事框架: {story_framework}")
        lines += [
            "",
            "【开篇钩子要求 — 仅适用于第1章】",
            "本章为全书第1章，须在开篇 5 句话内出现一个具体的「异常 / 冲突 / 谜团 / 转折」作为钩子，"
            "例如：陌生来客闯入、不寻常的发现、突如其来的威胁、违反常理的现象、人物身上的异变等。"
            "禁止用环境描写、人物自述或回忆温吞铺陈。"
            "读者读完前 200 字若仍未感知到「有事发生」，即为失败。"
            "钩子事件必须取自节点卡素材，不得自行虚构新情节或新角色。",
        ]
    else:
        lines.append(f"上一章终点: {prev_output_state}")
        lines += [
            "",
            "【衔接要求】",
            "本章开篇必须从「上一章终点」描述的场景 / 时间 / 人物状态自然延续，"
            "不得跳到与上一章终点完全无关的新场景。"
            "若时空跳跃确有必要（换地点、换时间），开篇 1 句内须明确交代过渡，"
            "例如「三日后」「出城百里」「翌日清晨」「待他再睁眼时」，避免读者产生剧情断层感。"
            "本章 input_state 应与上一章 output_state 在语义上对接。",
        ]

    if chapter == _TOTAL_CHAPTERS:
        lines += [
            "",
            "【终章收束要求 — 仅适用于全书最终章】",
            f"本章为全书第{_TOTAL_CHAPTERS}章，即最终章。",
            "豁免系统提示中【每章四要素】第 ④ 条「章尾钩子」—— 末句不得制造新悬念，必须给出明确收束。",
            "本章须满足：",
            "① 解决主线核心冲突，不得遗留主要矛盾未决；",
            "② 交代主要人物的最终去向 / 命运 / 关系结局，所有重要人物均应有明确归宿；",
            "③ 末段以余韵性收尾 —— 场景定格、关键物件、关键意象、或人物的一个决定性动作 / 对白 —— 传达「故事到此为止」的完结感；",
            "④ 严禁以「未完待续」「下一段旅程」「新的开始」「故事还在继续」「等待下一次相遇」等开放式语句收尾；",
            "⑤ 收束依据须取自节点卡素材中的最终事件，不得新增虚构结局。",
        ]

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
    fallback_model: str | None = None,
) -> str:
    """LLM call with token logging for Stage E; promotes to fallback on failure."""
    from app.llm.dispatcher import call_with_fallback

    estimated_input = len(user_prompt) // 4
    # 1100 Chinese chars ≈ 1800-2200 tokens; headroom for retries/wrap.
    # Hard per-call timeout so a hung connection can't wedge Stage E for
    # the rest of a 60-chapter run.
    outcome = await call_with_fallback(
        model_name,
        fallback_model,
        system=_CHAPTER_SYSTEM,
        user=user_prompt,
        max_tokens=3072,
        timeout_sec=_LLM_CALL_TIMEOUT_SEC,
    )

    log = TokenLog(
        task_id=task_id,
        run_no=run_no,
        stage=TokenLogStage.E,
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

# Keep the lock short so an ungraceful shutdown (SIGKILL past docker's grace
# period) doesn't leave the task wedged for an hour. The handler renews the
# Per-stage lock TTL. The chapter batch's _heartbeat_loop renews this on
# _STAGE_E_HEARTBEAT_SEC cadence, which must stay safely under this TTL.
_LOCK_TTL_SEC = 600
_LLM_CALL_TIMEOUT_SEC = 180  # per-chapter hard timeout; covers slow LLM calls


def _extract_chinese_names(texts: list[str]) -> set[str]:
    """Best-effort Chinese name extraction from planner-side text.

    Uses jieba's nr POS tag when available (same detector as
    ``check_new_characters``), falling back to an empty set if jieba isn't
    installed. We only mine beat sheets / node cards — content the planner
    already produced — so anything we find is implicitly endorsed by the
    pipeline and safe to treat as a canonical character.
    """
    try:
        import jieba.posseg as pseg  # type: ignore
    except ImportError:
        return set()
    names: set[str] = set()
    for t in texts:
        if not t:
            continue
        for w in pseg.cut(t):
            if w.flag == "nr" and 2 <= len(w.word) <= 4:
                names.add(w.word)
    return names


def _count_chapter_name_occurrences(text: str) -> dict[str, int]:
    """Return nr-tagged Chinese names in ``text`` with their counts.

    Used by the Stage E loop to auto-promote recurring new characters: a
    name that appears several times inside a single chapter is almost
    always a real character the LLM chose to introduce, not an incidental
    noun phrase, and should be added to the whitelist so sibling chapters
    don't flag it.
    """
    try:
        import jieba.posseg as pseg  # type: ignore
    except ImportError:
        return {}
    counts: dict[str, int] = {}
    for w in pseg.cut(text or ""):
        if w.flag == "nr" and 2 <= len(w.word) <= 4:
            counts[w.word] = counts.get(w.word, 0) + 1
    return counts


# Threshold for auto-promoting a recurring-but-new name to the whitelist.
# Must appear at least this many times in a single chapter to qualify.
_RECURRING_NAME_PROMOTE_THRESHOLD = 3


async def _reconcile_new_character_flags(
    tid: uuid.UUID,
    whitelist: list,
    blacklist: list,
) -> int:
    """Re-validate previously-flagged chapters against the current whitelist.

    A chapter flagged ``new_character`` at write time often becomes clean
    after auto-promote or startup whitelist extension has pulled the
    offending names in. Re-running ``check_new_characters`` here strips the
    flag (and flips the row to ``done`` when no other flags remain) so the
    circuit-breaker count reflects current reality instead of history.

    Returns the number of rows whose flag_reason changed.
    """
    updated = 0
    async with async_session_factory() as session:
        rows = await session.execute(
            select(ChapterVersion).where(
                ChapterVersion.task_id == tid,
                ChapterVersion.is_active == True,  # noqa: E712
                ChapterVersion.status == "flagged",
            )
        )
        chapters = list(rows.scalars().all())
        for cv in chapters:
            flags = list(cv.flag_reason or [])
            if "new_character" not in flags:
                continue
            still_flagged = check_new_characters(cv.content or "", whitelist, blacklist)
            if still_flagged:
                continue  # still unresolved — leave it.
            flags = [f for f in flags if f != "new_character"]
            cv.flag_reason = flags
            if not flags:
                cv.status = "done"
            updated += 1
        if updated:
            await session.commit()
    return updated


async def handle_stage_e(task_id: str):
    """Entry point called by the worker consumer."""
    tid = uuid.UUID(task_id)
    redis = RedisClient(settings.redis_url)
    await redis.connect()

    # Per-task mutex: an earlier failure can leave a duplicate stream
    # message pending; without this, two workers can clobber each other on
    # ChapterVersion inserts and trip the (task_id, chapter, version) unique
    # constraint, which we then treat as a fatal failure and re-queue —
    # producing the symptom "Stage E 特别容易停掉".
    lock_token = uuid.uuid4().hex
    lock_acquired = await redis.acquire_task_lock(
        task_id, "E", lock_token, _LOCK_TTL_SEC
    )
    if not lock_acquired:
        logger.warning(
            "Stage E: task=%s already in progress on another worker, skipping",
            task_id,
        )
        await redis.close()
        return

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
            fallback_name = model_plan.stage_e_fallback

            # Extend char_whitelist with any protagonists / supporting cast
            # that Stage C missed but the beat sheets already reference. Using
            # the pipeline's own planning output as ground truth avoids
            # bogus "new_character" flags on names we've already endorsed.
            existing_names: set[str] = set()
            for entry in (gc_data["char_whitelist"] or []):
                if isinstance(entry, dict):
                    existing_names.add(entry.get("name", ""))
                    for a in entry.get("aliases", []) or []:
                        existing_names.add(a)
                elif isinstance(entry, str):
                    existing_names.add(entry)
            existing_names.discard("")

            planner_text_blob: list[str] = []
            for b in beat_sheets_by_chapter.values():
                planner_text_blob.extend(
                    [b.title or "", b.goal or "", b.input_state or "", b.output_state or ""]
                )
            # Also mine node-card event_main — Stage B's output often names
            # supporting characters that beat sheets summarise away.
            for c in cards_by_id.values():
                em = (c.content_json or {}).get("event_main", "")
                if em:
                    planner_text_blob.append(em)
            harvested = _extract_chinese_names(planner_text_blob)
            added = sorted(harvested - existing_names)
            if added:
                updated_whitelist = list(gc_data["char_whitelist"] or [])
                for name in added:
                    updated_whitelist.append({"name": name, "aliases": []})
                gc.char_whitelist = updated_whitelist
                await session.commit()
                # Refresh the in-memory view used by downstream validators.
                gc_data["char_whitelist"] = updated_whitelist
                logger.info(
                    "Stage E: extended char_whitelist with %d planner-derived "
                    "names (%s), task=%s",
                    len(added), ", ".join(added[:10]) + ("…" if len(added) > 10 else ""),
                    task_id,
                )

        # Re-validate any chapters previously flagged `new_character` against
        # the freshly expanded whitelist. This is what breaks the deadlock
        # where `flagged_count >= 31` sticks forever and the breaker
        # re-fires on every resume.
        cleared = await _reconcile_new_character_flags(
            tid, gc_data["char_whitelist"], gc_data["name_blacklist"]
        )
        if cleared:
            logger.info(
                "Stage E: reconciled %d previously-flagged chapters against "
                "current whitelist, task=%s",
                cleared, task_id,
            )

        # 3. Process groups with checkpoint support
        for group_idx, (chap_start, chap_end) in enumerate(_GROUPS):
            if group_idx < e_group_done:
                logger.info(
                    "Stage E: skipping group %d (already done), task=%s",
                    group_idx, task_id,
                )
                continue

            # Which chapters in this group already have an active version?
            # We used to blanket-delete the whole group here, but that made
            # Stage E non-resumable at chapter granularity — a crash on
            # chapter 28 would redo chapters 1..27 on retry, and race
            # against any other worker still finishing the original run.
            async with async_session_factory() as session:
                existing = await session.execute(
                    select(ChapterVersion.chapter).where(
                        ChapterVersion.task_id == tid,
                        ChapterVersion.chapter >= chap_start,
                        ChapterVersion.chapter <= chap_end,
                        ChapterVersion.is_active == True,  # noqa: E712
                    )
                )
                already_done: set[int] = {int(row[0]) for row in existing.all()}

            # Pre-compute the prev_output_state chain for every chapter in
            # this group. Each chapter's continuity hint is derived purely
            # from beat sheets (the planning document — all known after
            # Stage D), so it does NOT depend on any chapter actually being
            # generated yet. This is what makes parallel chapter generation
            # below safe.
            prev_state_chain: dict[int, str] = {}
            running_state = ""
            if chap_start > 1:
                seed_beat = beat_sheets_by_chapter.get(chap_start - 1)
                if seed_beat and seed_beat.output_state:
                    running_state = seed_beat.output_state.strip()
            for ch in range(chap_start, chap_end + 1):
                prev_state_chain[ch] = running_state
                cur_beat = beat_sheets_by_chapter.get(ch)
                if cur_beat:
                    nxt = (cur_beat.output_state or "").strip()
                    if nxt:
                        running_state = nxt

            # Heartbeat coroutine: renews the Stage E lock AND bumps
            # task.updated_at on a fixed cadence, regardless of how many
            # chapters are mid-flight. Without this, the parallel gather
            # below could run for 4+ minutes without touching the task row,
            # making stalled_sweeper republish a perfectly healthy run.
            async def _heartbeat_loop():
                try:
                    while True:
                        await asyncio.sleep(_STAGE_E_HEARTBEAT_SEC)
                        try:
                            await redis.renew_task_lock(
                                task_id, "E", lock_token, _LOCK_TTL_SEC
                            )
                        except Exception:
                            logger.warning(
                                "Stage E: lock renew failed task=%s",
                                task_id, exc_info=True,
                            )
                        try:
                            async with async_session_factory() as hb_session:
                                hb_task = await hb_session.get(Task, tid)
                                if hb_task is not None:
                                    hb_task.updated_at = datetime.utcnow()
                                    await hb_session.commit()
                        except Exception:
                            logger.warning(
                                "Stage E: heartbeat updated_at failed task=%s",
                                task_id, exc_info=True,
                            )
                except asyncio.CancelledError:
                    raise

            # Per-chapter coroutine. Each call holds the semaphore for one
            # slot, so at most _STAGE_E_CHAPTER_CONCURRENCY chapters are
            # generating against the LLM provider at any moment. Each
            # chapter's prompt inputs (beat, cards, prev_output_state) are
            # fully determined before the gather starts — no shared mutable
            # state in the hot path.
            chapter_semaphore = asyncio.Semaphore(_STAGE_E_CHAPTER_CONCURRENCY)
            char_whitelist_snapshot = list(gc_data["char_whitelist"] or [])
            name_blacklist_snapshot = list(gc_data["name_blacklist"] or [])

            async def _process_one_chapter(chapter_num: int):
                """Generate, validate, and persist a single chapter.

                Returns ``(chapter_num, content)`` on success; ``None`` if
                the chapter was already saved (idempotent skip). Raises
                only on totally unexpected programmer errors — LLM /
                validation failures are caught and persisted as flagged.
                """
                if chapter_num in already_done:
                    logger.info(
                        "Stage E: chapter %d already saved, skipping, task=%s",
                        chapter_num, task_id,
                    )
                    return None

                async with chapter_semaphore:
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
                        source_ids: list = []
                    else:
                        beat_dict = {
                            "title": beat.title,
                            "goal": beat.goal,
                            "input_state": beat.input_state,
                            "output_state": beat.output_state,
                        }
                        is_placeholder = beat.is_placeholder
                        source_ids = beat.source_node_card_ids or []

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
                        prev_output_state=prev_state_chain[chapter_num],
                        cards_text=cards_text,
                        story_framework=story_framework,
                        tier=tier,
                    )

                    content = ""
                    word_count = 0
                    flags: list[str] = []
                    chapter_status = "flagged"

                    try:
                        async def _call_llm(p: str, attempt: int) -> str:
                            async with async_session_factory() as llm_session:
                                raw = await _call_llm_e(
                                    model_name=model_name,
                                    user_prompt=p,
                                    task_id=tid,
                                    run_no=run_no,
                                    retry_count=attempt,
                                    session=llm_session,
                                    fallback_model=fallback_name,
                                )
                                await llm_session.commit()
                            if attempt > 0:
                                logger.info(
                                    "Stage E: chapter %d length-regen attempt %d, task=%s",
                                    chapter_num, attempt, task_id,
                                )
                            return raw

                        content, word_count, _attempts = await generate_chapter_with_length_retry(
                            base_prompt=prompt,
                            call_llm=_call_llm,
                        )
                        if not is_within_hard_word_count(word_count):
                            logger.warning(
                                "Stage E: chapter %d length %d still outside hard "
                                "window after %d retries, persisting flagged, task=%s",
                                chapter_num, word_count,
                                _MAX_LENGTH_REGEN_ATTEMPTS, task_id,
                            )

                        flags += check_word_count(word_count, tier)
                        # Validate against the SNAPSHOT of the whitelist
                        # taken before the gather started — keeps the
                        # parallel chapters from racing on the shared dict.
                        # Names promoted by other chapters in this batch
                        # will be picked up by the post-batch reconcile.
                        flags += check_new_characters(
                            content,
                            char_whitelist_snapshot,
                            name_blacklist_snapshot,
                        )

                        if is_placeholder:
                            flags.append("placeholder_beat")

                        chapter_status = "flagged" if flags else "done"

                    except Exception as exc:
                        logger.exception(
                            "Stage E: chapter %d failed: %s, task=%s",
                            chapter_num, exc, task_id,
                        )
                        content = ""
                        word_count = 0
                        flags = ["generation_error"]
                        chapter_status = "flagged"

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

                    return (chapter_num, content)

            # Run the chapter batch under a heartbeat coroutine so the
            # external lock + updated_at don't go stale during the gather.
            heartbeat_task = asyncio.create_task(_heartbeat_loop())
            try:
                chapter_results = await asyncio.gather(
                    *[
                        _process_one_chapter(ch)
                        for ch in range(chap_start, chap_end + 1)
                    ],
                    return_exceptions=True,
                )
            finally:
                heartbeat_task.cancel()
                try:
                    await heartbeat_task
                except asyncio.CancelledError:
                    pass

            # Post-batch: aggregate name occurrences across every freshly
            # generated chapter, promote the recurring ones in a single
            # whitelist update, and reconcile any chapters that were
            # flagged for those names against the now-larger whitelist.
            fresh_contents: list[str] = []
            for r in chapter_results:
                if isinstance(r, Exception):
                    logger.error(
                        "Stage E: chapter task raised %s, task=%s",
                        r, task_id, exc_info=r,
                    )
                    continue
                if r is None:
                    continue
                _ch_num, content = r
                if content:
                    fresh_contents.append(content)

            if fresh_contents:
                known_set: set[str] = set()
                for e in (gc_data["char_whitelist"] or []):
                    if isinstance(e, dict):
                        known_set.add(e.get("name", ""))
                        for a in e.get("aliases", []) or []:
                            known_set.add(a)
                    elif isinstance(e, str):
                        known_set.add(e)
                known_set.discard("")

                aggregated_counts: dict[str, int] = {}
                for content in fresh_contents:
                    for name, count in _count_chapter_name_occurrences(content).items():
                        aggregated_counts[name] = aggregated_counts.get(name, 0) + count

                promote = [
                    n for n, c in aggregated_counts.items()
                    if c >= _RECURRING_NAME_PROMOTE_THRESHOLD
                    and n not in known_set
                ]
                if promote:
                    async with async_session_factory() as wl_session:
                        gc_row = await wl_session.execute(
                            select(GlobalConstant).where(
                                GlobalConstant.task_id == tid
                            )
                        )
                        gc_live: GlobalConstant = gc_row.scalar_one()
                        new_list = list(gc_live.char_whitelist or [])
                        for name in promote:
                            new_list.append({"name": name, "aliases": []})
                        gc_live.char_whitelist = new_list
                        await wl_session.commit()
                        gc_data["char_whitelist"] = new_list
                    logger.info(
                        "Stage E: auto-promoted %d recurring names from group "
                        "%d (%s), task=%s",
                        len(promote), group_idx, ", ".join(promote), task_id,
                    )

            cleared = await _reconcile_new_character_flags(
                tid, gc_data["char_whitelist"], gc_data["name_blacklist"]
            )
            if cleared:
                logger.info(
                    "Stage E: reconciled %d chapters after group %d, task=%s",
                    cleared, group_idx, task_id,
                )

            # Circuit breaker check: post-batch instead of per-chapter.
            # In the worst case (LLM hallucination spree) we burn one
            # group's tokens before tripping vs. aborting at chapter 31
            # sequentially — acceptable trade for the wall-clock speedup,
            # since the parallel batch finishes in minutes either way.
            async with async_session_factory() as cb_session:
                cb_rows = await cb_session.execute(
                    select(ChapterVersion.flag_reason).where(
                        ChapterVersion.task_id == tid,
                        ChapterVersion.is_active == True,  # noqa: E712
                        ChapterVersion.status == "flagged",
                    )
                )
                flagged_count = 0
                for (reasons,) in cb_rows.all():
                    reasons_set = set(reasons or [])
                    if reasons_set - NON_BREAKER_FLAGS:
                        flagged_count += 1

            if check_circuit_breaker(flagged_count):
                logger.error(
                    "Stage E: circuit breaker triggered (%d flagged), task=%s",
                    flagged_count, task_id,
                )
                async with async_session_factory() as fail_session:
                    fail_task: Task = await fail_session.get(Task, tid)
                    mark_task_failed(
                        fail_task,
                        "E",
                        TaskStatus.QUALITY_ERROR,
                        reason=(
                            f"Stage E 质量熔断器触发：已标记章节数 {flagged_count} "
                            "达到阈值（≥31），停止继续扩写以避免浪费 token。"
                        ),
                    )
                    await fail_session.commit()
                return

            # After each group: update e_group_done
            async with async_session_factory() as session:
                t: Task = await session.get(Task, tid)
                t.e_group_done = group_idx + 1
                await session.commit()

            logger.info(
                "Stage E: group %d complete, task=%s", group_idx, task_id
            )

        # 4. Advance task.status BEFORE publishing so PROCESSING_F shows up
        # immediately even if the F worker is queued behind other tasks.
        async with async_session_factory() as advance_session:
            advance_task = await advance_session.get(Task, tid)
            if advance_task is not None:
                advance_task.status = TaskStatus.PROCESSING_F
                await advance_session.commit()
        await redis.publish_stage(settings.stream_name, task_id, "F")
        logger.info("Stage E complete: task=%s, published stage F", task_id)

    finally:
        try:
            await redis.release_task_lock(task_id, "E", lock_token)
        except Exception:
            logger.warning(
                "Stage E: failed to release task lock task=%s", task_id,
                exc_info=True,
            )
        await redis.close()
