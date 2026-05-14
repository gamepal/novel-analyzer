"""Stage C — Skeleton Reconstruction.

Loads all node cards for the task, calls the LLM twice to produce:
1. GlobalConstant — char_whitelist, power_keywords, villain_summary,
   world_settings, name_blacklist
2. TaskAnalysis   — style_analysis, story_framework, char_network,
   world_settings, main_plots, stage_division

Both rows are persisted idempotently (old rows are deleted first).
"""
import json
import logging
import re
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.infra.retry import retry_with_backoff
from app.llm.adapter import create_adapter
from app.models.enums import NodeCardQuality, TaskStatus, TokenLogStage
from app.models.global_constant import GlobalConstant
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.token_log import TokenLog
from app.prompts.quality_rubric import QUALITY_RUBRIC
from app.prompts.stage_focus import STAGE_C_FOCUS
from app.worker.failure import mark_task_failed
from app.worker.stages.stage_b import _get_api_key

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Response parsers
# ---------------------------------------------------------------------------

def _strip_code_block(text: str) -> str:
    """Remove markdown code fences (``` or ```json) from LLM responses."""
    text = text.strip()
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
    return text


def _bound_char_whitelist(entries: list) -> list:
    """Defensive bounds on char_whitelist entries. JSONB has no length cap
    so the DB can't help, but the list re-injects into every Stage E
    prompt × 60 chapters × N tasks — runaway names/traits silently bloat
    every chapter call. Caps:
      * name 12 chars  (Chinese names ≤ 4 chars + alias parens at most)
      * gender 4 chars (男/女/不明 + buffer)
      * role 6 chars   (主角/配角/反派/路人/...)
      * trait 50 chars (12–25 prompt budget × 2 buffer)
      * aliases: max 5 entries × 12 chars each
    Bad shapes (non-dict, missing name) are dropped entirely."""
    bounded: list[dict] = []
    for entry in entries or []:
        if isinstance(entry, str):
            # Older shape — keep as bounded string.
            bounded.append({"name": entry[:12]})
            continue
        if not isinstance(entry, dict):
            continue
        name = (entry.get("name") or "").strip()[:12]
        if not name:
            continue
        new_entry: dict = {"name": name}
        if entry.get("gender"):
            new_entry["gender"] = str(entry["gender"]).strip()[:4]
        if entry.get("role"):
            new_entry["role"] = str(entry["role"]).strip()[:6]
        if entry.get("trait"):
            new_entry["trait"] = str(entry["trait"]).strip()[:50]
        aliases = entry.get("aliases") or []
        if isinstance(aliases, list):
            new_entry["aliases"] = [
                str(a).strip()[:12] for a in aliases[:5] if a
            ]
        bounded.append(new_entry)
    return bounded[:30]  # cap total cast size — beyond 30 named characters
                          # the prompt is too noisy regardless


def _bound_string_list(entries: list, max_items: int, max_each: int) -> list:
    """Generic bound for power_keywords / villain_summary / world_settings /
    name_blacklist — JSONB string lists that get loaded into prompts."""
    out: list[str] = []
    for e in entries or []:
        if isinstance(e, dict):
            # If LLM emitted dict instead of string, take a "name"/"text"
            # field if present, else stringify.
            s = e.get("name") or e.get("text") or json.dumps(e, ensure_ascii=False)
        else:
            s = str(e)
        s = s.strip()[:max_each]
        if s:
            out.append(s)
        if len(out) >= max_items:
            break
    return out


def parse_global_constants(raw: str) -> dict:
    """Parse LLM output into global-constants dict.

    On success: returns dict with char_whitelist, power_keywords,
    villain_summary, world_settings, name_blacklist.
    On failure: returns dict with empty lists for all five fields.

    All fields are defensively bounded so that downstream Stage E prompt
    construction (which re-injects char_whitelist every chapter) cannot
    blow up token usage if the LLM produced runaway entries.
    """
    text = _strip_code_block(raw)
    try:
        data = json.loads(text)
        return {
            "char_whitelist": _bound_char_whitelist(
                data.get("char_whitelist", [])
            ),
            "power_keywords": _bound_string_list(
                data.get("power_keywords", []), max_items=20, max_each=30
            ),
            "villain_summary": _bound_string_list(
                data.get("villain_summary", []), max_items=10, max_each=200
            ),
            "world_settings": _bound_string_list(
                data.get("world_settings", []), max_items=15, max_each=150
            ),
            "name_blacklist": _bound_string_list(
                data.get("name_blacklist", []), max_items=30, max_each=12
            ),
        }
    except (json.JSONDecodeError, AttributeError):
        logger.warning("parse_global_constants: JSON decode failed, using empty fallback")
        return {
            "char_whitelist": [],
            "power_keywords": [],
            "villain_summary": [],
            "world_settings": [],
            "name_blacklist": [],
        }


_TA_FIELDS = (
    "style_analysis",
    "story_framework",
    "char_network",
    "world_settings",
    "main_plots",
    "stage_division",
)


def _regex_extract_ta_fields(text: str) -> dict:
    """Extract "field": "value" pairs from a JSON-ish string that failed strict parsing.

    Handles truncated responses: a closing quote/brace may be missing for the last
    field, so we anchor each capture on the NEXT field name or end-of-text.
    Recognizes escaped quotes within values.
    """
    out: dict[str, str] = {f: "" for f in _TA_FIELDS}
    names_alt = "|".join(_TA_FIELDS)
    for i, fname in enumerate(_TA_FIELDS):
        # Match: "field_name": "....."   where ..... stops at the next field key,
        # the closing } of the object, or end of string.
        pattern = (
            rf'"{fname}"\s*:\s*"'
            rf'(?P<val>(?:[^"\\]|\\.)*?)'
            rf'(?="\s*(?:,\s*"(?:{names_alt})"|\}}|$)|$)'
        )
        m = re.search(pattern, text, re.DOTALL)
        if m:
            raw_val = m.group("val")
            try:
                out[fname] = json.loads(f'"{raw_val}"')
            except json.JSONDecodeError:
                out[fname] = raw_val
    return out


def parse_task_analysis(raw: str) -> dict:
    """Parse LLM output into task-analysis dict.

    Happy path: strict JSON decode.
    Fallback: regex-extract each known field from the (possibly truncated) body.
    """
    text = _strip_code_block(raw)
    try:
        data = json.loads(text)
        return {f: data.get(f, "") for f in _TA_FIELDS}
    except (json.JSONDecodeError, AttributeError):
        extracted = _regex_extract_ta_fields(text)
        recovered = sum(1 for v in extracted.values() if v)
        if recovered:
            logger.warning(
                "parse_task_analysis: JSON decode failed; regex-recovered %d/%d fields",
                recovered, len(_TA_FIELDS),
            )
            return extracted
        logger.warning("parse_task_analysis: JSON decode failed, no fields recovered")
        return {f: (raw[:800] if f == "style_analysis" else "") for f in _TA_FIELDS}


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

_GLOBAL_CONSTANTS_SYSTEM = (
    f"{QUALITY_RUBRIC}\n\n"
    f"## 本 stage 焦点\n{STAGE_C_FOCUS}\n\n"
    "你是专业的小说分析助手。根据提供的小说节点卡片内容，"
    "提取全局常量信息，以JSON格式输出，包含以下字段：\n"
    '- char_whitelist: 主要人物列表（数组），每个元素格式为 '
    '{"name":"人名","aliases":["别称"],"gender":"男/女",'
    '"role":"主角/配角/反派","trait":"该角色的辨识标记，用 12–25 字描述其口头禅、'
    '肢体习惯、看世界的偏好镜头或独特立场，以便后续章节保持一致"}。'
    "role 与 trait 字段必须填写，不得留空 —— 它们是后续章节生成时维持人物连贯感与"
    "差异化的关键线索。同一 trait 描述不得重复套用到两个不同人物。\n"
    "- power_keywords: 力量体系关键词（数组）\n"
    "- villain_summary: 反派角色简介（数组）\n"
    "- world_settings: 世界观设定要点（数组）\n"
    "- name_blacklist: 需要屏蔽/忽略的名称（数组）\n"
    "只输出JSON，不要其他内容。"
)

_TASK_ANALYSIS_SYSTEM = (
    f"{QUALITY_RUBRIC}\n\n"
    f"## 本 stage 焦点\n{STAGE_C_FOCUS}\n\n"
    "你是专业的小说分析助手。根据提供的小说节点卡片内容，"
    "进行深度分析，以JSON格式输出，包含以下字段：\n"
    "- style_analysis: 写作风格分析（400-800字），"
    "必须明确识别并标注原文的叙述人称（第一人称/第三人称有限/第三人称全知/客观视角）\n"
    "- story_framework: 故事结构框架分析（400-800字）\n"
    "- char_network: 人物关系网络描述（字符串）\n"
    "- world_settings: 世界观与设定描述（字符串）\n"
    "- main_plots: 主要情节线索梳理（字符串）\n"
    "- stage_division: 故事阶段划分分析（字符串）\n"
    "只输出JSON，不要其他内容。"
)


# ---------------------------------------------------------------------------
# Card text builder
# ---------------------------------------------------------------------------

def _build_cards_text(cards: list[NodeCard]) -> str:
    """Build the unified text block from all node cards.

    Standard (normal) cards: include event_main, char_changes, stage_end.
    Degraded cards: include only event_main (timeline contribution only).
    """
    lines: list[str] = []
    for i, card in enumerate(cards, start=1):
        content = card.content_json or {}
        event_main = content.get("event_main", "")
        if card.quality == NodeCardQuality.DEGRADED:
            lines.append(f"[卡片{i}·降级] {event_main}")
        else:
            char_changes = content.get("char_changes", "")
            stage_end = content.get("stage_end", "")
            lines.append(
                f"[卡片{i}] {event_main}\n"
                f"人物变化: {char_changes}\n"
                f"阶段状态: {stage_end}"
            )
    return "\n\n".join(lines)


# ---------------------------------------------------------------------------
# LLM helper
# ---------------------------------------------------------------------------

async def _call_llm_c(
    model_name: str,
    system_prompt: str,
    user_prompt: str,
    task_id: uuid.UUID,
    run_no: int,
    session: AsyncSession,
    max_tokens: int = 2048,
    fallback_model: str | None = None,
) -> str:
    """LLM call with token logging for Stage C; promotes to fallback on failure."""
    from app.llm.dispatcher import call_with_fallback

    estimated_input = len(user_prompt) // 4
    outcome = await call_with_fallback(
        model_name,
        fallback_model,
        system=system_prompt,
        user=user_prompt,
        max_tokens=max_tokens,
    )

    log = TokenLog(
        task_id=task_id,
        run_no=run_no,
        stage=TokenLogStage.C,
        model_name=outcome.model_name,
        estimated_input_tokens=estimated_input,
        estimated_output_tokens=outcome.response.output_tokens,
        retry_count=0,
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

_STAGE_C_LOCK_TTL_SEC = 900  # C does 2 big LLM calls; 15 min is plenty


async def handle_stage_c(task_id: str):
    """Entry point called by the worker consumer."""
    tid = uuid.UUID(task_id)
    redis = RedisClient(settings.redis_url)
    await redis.connect()

    lock_token = uuid.uuid4().hex
    lock_acquired = await redis.acquire_task_lock(
        task_id, "C", lock_token, _STAGE_C_LOCK_TTL_SEC
    )
    if not lock_acquired:
        logger.warning(
            "Stage C: task=%s already in progress on another worker, skipping",
            task_id,
        )
        await redis.close()
        return

    try:
        async with async_session_factory() as session:
            # 1. Load task and set status to PROCESSING_C
            task: Task = await session.get(Task, tid)
            if task is None:
                raise ValueError(f"Task {task_id} not found")

            task.status = TaskStatus.PROCESSING_C
            await session.commit()
            logger.info("Stage C started: task=%s", task_id)

        # 2. Hotfix: if GlobalConstant + TaskAnalysis already exist for
        # this task, skip the LLM work entirely. The previous behaviour
        # was to DELETE both rows here (as "idempotency on retry"), then
        # spend ~30s on LLM calls before recreating them — leaving Stage E
        # readers facing zero rows and hitting NoResultFound. With the
        # expanded auto-retry coverage and Stage E parallelism this race
        # turned a latent bug into a fatal one. Skip-on-exists is also
        # what Stages B/D/E do for their idempotency.
        async with async_session_factory() as session:
            gc_exists = (await session.execute(
                select(GlobalConstant.task_id).where(GlobalConstant.task_id == tid)
            )).first() is not None
            ta_exists = (await session.execute(
                select(TaskAnalysis.task_id).where(TaskAnalysis.task_id == tid)
            )).first() is not None

        if gc_exists and ta_exists:
            logger.info(
                "Stage C: task=%s already has global_constants + task_analysis, "
                "skipping LLM work and publishing stage D",
                task_id,
            )
            async with async_session_factory() as advance_session:
                advance_task = await advance_session.get(Task, tid)
                if advance_task is not None:
                    advance_task.status = TaskStatus.PROCESSING_D
                    await advance_session.commit()
            await redis.publish_stage(settings.stream_name, task_id, "D")
            return

        # Partial state: exactly one of GC / TA exists. A previous Stage C
        # run crashed between the two INSERTs (or a manual_restart wiped
        # one but not the other). Falling through to the LLM path would
        # crash on the unique constraint when re-INSERTing whichever side
        # already exists. Clear the orphan now so the LLM path below can
        # write both rows atomically as a fresh pair.
        if gc_exists ^ ta_exists:
            logger.warning(
                "Stage C: task=%s has partial state (gc=%s, ta=%s) — clearing "
                "orphan rows before regenerating",
                task_id, gc_exists, ta_exists,
            )
            async with async_session_factory() as cleanup_session:
                await cleanup_session.execute(
                    delete(GlobalConstant).where(GlobalConstant.task_id == tid)
                )
                await cleanup_session.execute(
                    delete(TaskAnalysis).where(TaskAnalysis.task_id == tid)
                )
                await cleanup_session.commit()

        async with async_session_factory() as session:
            # 3. Load all node cards ordered by seq_order
            result = await session.execute(
                select(NodeCard)
                .where(NodeCard.task_id == tid)
                .order_by(NodeCard.seq_order)
            )
            cards = list(result.scalars().all())

            # 4. Gate: must have at least one standard (normal) card
            standard_cards = [c for c in cards if c.quality == NodeCardQuality.NORMAL]
            if not standard_cards:
                logger.error(
                    "Stage C FAILED: task=%s has no standard (normal) node cards", task_id
                )
                task_fail = await session.get(Task, tid)
                mark_task_failed(
                    task_fail,
                    "C",
                    TaskStatus.FAILED,
                    reason=(
                        "Stage C 无法重建骨架：上游节点卡全部为 degraded，"
                        "缺少至少一张 normal 质量的卡片。建议检查 Stage B 日志或更换模型方案。"
                    ),
                )
                await session.commit()
                return

            # 5. Build unified card text
            cards_text = _build_cards_text(cards)
            user_prompt = f"以下是小说的节点卡片内容：\n\n{cards_text}"

            # 6. Load model plan — stage_cd_primary model
            task_obj = await session.get(Task, tid)
            model_plan: ModelPlan = await session.get(ModelPlan, task_obj.model_plan_id)
            model_name = model_plan.stage_cd_primary
            fallback_name = model_plan.stage_cd_fallback

            # 7. Call LLM for global_constants
            logger.info("Stage C: calling LLM for global_constants, task=%s", task_id)
            raw_gc = await _call_llm_c(
                model_name=model_name,
                system_prompt=_GLOBAL_CONSTANTS_SYSTEM,
                user_prompt=user_prompt,
                task_id=tid,
                run_no=task_obj.run_no,
                session=session,
                fallback_model=fallback_name,
            )
            gc_data = parse_global_constants(raw_gc)

            # 8. Call LLM for task_analysis (6 long-form fields; allow generous budget)
            logger.info("Stage C: calling LLM for task_analysis, task=%s", task_id)
            raw_ta = await _call_llm_c(
                model_name=model_name,
                system_prompt=_TASK_ANALYSIS_SYSTEM,
                user_prompt=user_prompt,
                task_id=tid,
                run_no=task_obj.run_no,
                session=session,
                max_tokens=8192,
                fallback_model=fallback_name,
            )
            ta_data = parse_task_analysis(raw_ta)

            # 9. Save both to DB
            gc = GlobalConstant(
                task_id=tid,
                char_whitelist=gc_data["char_whitelist"],
                power_keywords=gc_data["power_keywords"],
                villain_summary=gc_data["villain_summary"],
                world_settings=gc_data["world_settings"],
                name_blacklist=gc_data["name_blacklist"],
            )
            session.add(gc)

            ta = TaskAnalysis(
                task_id=tid,
                style_analysis=ta_data["style_analysis"] or "",
                story_framework=ta_data["story_framework"] or "",
                char_network=ta_data["char_network"] or "",
                world_settings=ta_data["world_settings"] or "",
                main_plots=ta_data["main_plots"] or "",
                stage_division=ta_data["stage_division"] or "",
            )
            session.add(ta)

            await session.commit()
            logger.info("Stage C: saved global_constants + task_analysis for task=%s", task_id)

        # 10. Advance task.status BEFORE publishing so the UI doesn't lag
        # the actual progress while the D message sits in the worker queue.
        async with async_session_factory() as advance_session:
            advance_task = await advance_session.get(Task, tid)
            if advance_task is not None:
                advance_task.status = TaskStatus.PROCESSING_D
                await advance_session.commit()
        await redis.publish_stage(settings.stream_name, task_id, "D")
        logger.info("Stage C complete: task=%s, published stage D", task_id)

    finally:
        try:
            await redis.release_task_lock(task_id, "C", lock_token)
        except Exception:
            logger.warning(
                "Stage C: failed to release task lock task=%s", task_id,
                exc_info=True,
            )
        await redis.close()
