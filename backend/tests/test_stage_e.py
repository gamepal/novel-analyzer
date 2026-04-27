"""Unit tests for Stage E pure functions."""
import pytest

from app.models.enums import Tier
from app.worker.stages.stage_e import (
    _build_length_feedback,
    _MAX_CHAPTER_CHARS,
    _MAX_LENGTH_REGEN_ATTEMPTS,
    _MIN_CHAPTER_CHARS,
    _TARGET_CHAPTER_CHARS,
    build_chapter_prompt,
    generate_chapter_with_length_retry,
)


def test_build_chapter_prompt_standard():
    beat = {"title": "标题", "goal": "目标", "input_state": "起点", "output_state": "终点"}
    gc = {"char_whitelist": [{"name": "张三", "aliases": []}]}
    prompt = build_chapter_prompt(1, beat, gc, "", "卡片内容", "故事框架", Tier.STANDARD)
    assert "第01章" in prompt
    assert "张三" in prompt
    assert "故事框架" in prompt


def test_build_chapter_prompt_short():
    beat = {"title": "标题", "goal": "目标", "input_state": "起点", "output_state": "终点"}
    gc = {"char_whitelist": []}
    prompt = build_chapter_prompt(5, beat, gc, "上一章结尾", "内容", "框架", Tier.SHORT)
    assert "上一章终点" in prompt
    # Both tiers now share the same 1000–1200 char target.
    assert "1000" in prompt and "1200" in prompt


def test_build_chapter_prompt_chapter1_uses_story_framework():
    beat = {"title": "开篇", "goal": "设定世界", "input_state": "世界初始", "output_state": "踏上旅程"}
    gc = {"char_whitelist": [{"name": "李四", "aliases": ["小李"]}]}
    prompt = build_chapter_prompt(1, beat, gc, "some prev state", "卡片", "宏大世界观", Tier.STANDARD)
    # Chapter 1 always uses story_framework, not prev_output_state
    assert "故事框架" in prompt
    assert "宏大世界观" in prompt
    assert "上一章终点" not in prompt


def test_build_chapter_prompt_non_chapter1_uses_prev_output_state():
    beat = {"title": "第二章", "goal": "冒险", "input_state": "旅途中", "output_state": "到达目的地"}
    gc = {"char_whitelist": []}
    prev = "前一章的收尾状态"
    prompt = build_chapter_prompt(2, beat, gc, prev, "内容", "框架", Tier.STANDARD)
    assert "上一章终点" in prompt
    assert prev in prompt
    assert "故事框架" not in prompt


def test_build_chapter_prompt_beat_fields_included():
    beat = {"title": "决战", "goal": "最终目标", "input_state": "准备就绪", "output_state": "胜利收场"}
    gc = {"char_whitelist": []}
    prompt = build_chapter_prompt(10, beat, gc, "前章终点", "卡片素材", "框架", Tier.STANDARD)
    assert "第10章" in prompt
    assert "决战" in prompt
    assert "最终目标" in prompt
    assert "准备就绪" in prompt
    assert "胜利收场" in prompt
    assert "卡片素材" in prompt


def test_build_chapter_prompt_multiple_characters():
    beat = {"title": "群英会", "goal": "众人聚集", "input_state": "各自出发", "output_state": "齐聚一堂"}
    gc = {"char_whitelist": [
        {"name": "王五", "aliases": []},
        {"name": "赵六", "aliases": ["小赵"]},
    ]}
    prompt = build_chapter_prompt(3, beat, gc, "上章末尾", "内容", "框架", Tier.STANDARD)
    assert "王五" in prompt
    assert "赵六" in prompt


def test_build_chapter_prompt_no_short_notice_for_standard():
    beat = {"title": "标题", "goal": "目标", "input_state": "起点", "output_state": "终点"}
    gc = {"char_whitelist": []}
    prompt = build_chapter_prompt(1, beat, gc, "", "内容", "框架", Tier.STANDARD)
    assert "短篇" not in prompt


def test_build_chapter_prompt_chapter_number_zero_padded():
    beat = {"title": "标题", "goal": "目标", "input_state": "起点", "output_state": "终点"}
    gc = {"char_whitelist": []}
    prompt = build_chapter_prompt(5, beat, gc, "prev", "内容", "框架", Tier.STANDARD)
    assert "第05章" in prompt

    prompt2 = build_chapter_prompt(60, beat, gc, "prev", "内容", "框架", Tier.STANDARD)
    assert "第60章" in prompt2


# ---------------------------------------------------------------------------
# _build_length_feedback — appended to prompt when first attempt misses
# the hard length window.
# ---------------------------------------------------------------------------

def test_length_feedback_under_min_asks_to_expand():
    short = _MIN_CHAPTER_CHARS - 200
    fb = _build_length_feedback(short)
    assert str(short) in fb
    assert str(_MIN_CHAPTER_CHARS) in fb
    assert str(_MAX_CHAPTER_CHARS) in fb
    assert str(_TARGET_CHAPTER_CHARS) in fb
    # Under-min path must instruct to EXPAND, not compress
    assert "扩展" in fb or "扩充" in fb
    assert "压缩" not in fb
    # Hard-rule reminders preserved
    assert "禁止新增情节" in fb
    assert "output_state" in fb


def test_length_feedback_over_max_asks_to_compress():
    long = _MAX_CHAPTER_CHARS + 200
    fb = _build_length_feedback(long)
    assert str(long) in fb
    # Over-max path must instruct to COMPRESS, not expand
    assert "压缩" in fb
    assert "扩展" not in fb
    # Must still forbid scene/role removal
    assert "禁止删除情节" in fb
    assert "output_state" in fb


def test_length_feedback_marks_hard_constraint_violation():
    fb = _build_length_feedback(500)
    # The header must announce the hard-constraint trigger so the LLM treats
    # it as a rewrite, not a fresh generation.
    assert "字数硬约束未满足" in fb
    assert "重写" in fb


def test_max_regen_attempts_is_bounded():
    # Guards against accidentally letting the loop spin too many times.
    assert 1 <= _MAX_LENGTH_REGEN_ATTEMPTS <= 3


# ---------------------------------------------------------------------------
# generate_chapter_with_length_retry — regen loop driven by an injected LLM
# ---------------------------------------------------------------------------

def _ch(n: int) -> str:
    """Produce a chapter body of exactly n CJK chars (passes _clean_chapter_content
    untouched because it contains no leaked markers)."""
    return "字" * n


@pytest.mark.asyncio
async def test_regen_loop_first_attempt_in_window_no_retry():
    calls: list[tuple[str, int]] = []

    async def llm(prompt: str, attempt: int) -> str:
        calls.append((prompt, attempt))
        return _ch(_TARGET_CHAPTER_CHARS)  # 1100 — inside [1000,1200]

    content, wc, last = await generate_chapter_with_length_retry(
        base_prompt="P", call_llm=llm,
    )
    assert wc == _TARGET_CHAPTER_CHARS
    assert last == 0
    assert len(calls) == 1
    # First call must use the untouched base prompt.
    assert calls[0] == ("P", 0)
    assert content == _ch(_TARGET_CHAPTER_CHARS)


@pytest.mark.asyncio
async def test_regen_loop_short_then_ok_uses_one_retry_with_feedback():
    calls: list[tuple[str, int]] = []
    outputs = [_ch(800), _ch(1100)]

    async def llm(prompt: str, attempt: int) -> str:
        calls.append((prompt, attempt))
        return outputs[attempt]

    content, wc, last = await generate_chapter_with_length_retry(
        base_prompt="BASE", call_llm=llm,
    )
    assert wc == 1100
    assert last == 1
    assert len(calls) == 2
    # Retry prompt must extend the base prompt with a feedback suffix mentioning
    # the previous attempt's actual word count and asking to expand.
    retry_prompt = calls[1][0]
    assert retry_prompt.startswith("BASE")
    assert "800" in retry_prompt
    assert "字数硬约束未满足" in retry_prompt
    assert content == _ch(1100)


@pytest.mark.asyncio
async def test_regen_loop_all_short_exhausts_attempts_returns_last():
    calls: list[tuple[str, int]] = []

    async def llm(prompt: str, attempt: int) -> str:
        calls.append((prompt, attempt))
        # Always too short, distinct lengths so we can verify "last" wins.
        return _ch(700 + attempt * 50)

    content, wc, last = await generate_chapter_with_length_retry(
        base_prompt="BASE", call_llm=llm, max_regen_attempts=2,
    )
    assert len(calls) == 3  # 1 initial + 2 regens
    assert last == 2
    # Returned content is from the final attempt.
    assert wc == 700 + 2 * 50
    assert content == _ch(wc)
    # All retry prompts must include the feedback suffix.
    assert calls[1][0].startswith("BASE") and "字数硬约束未满足" in calls[1][0]
    assert calls[2][0].startswith("BASE") and "字数硬约束未满足" in calls[2][0]


@pytest.mark.asyncio
async def test_regen_loop_long_then_ok_uses_one_retry_with_compress_feedback():
    outputs = [_ch(1400), _ch(1100)]
    captured: list[str] = []

    async def llm(prompt: str, attempt: int) -> str:
        captured.append(prompt)
        return outputs[attempt]

    content, wc, last = await generate_chapter_with_length_retry(
        base_prompt="BP", call_llm=llm,
    )
    assert last == 1
    assert wc == 1100
    # Over-max feedback must instruct compression, not expansion.
    retry_prompt = captured[1]
    assert "1400" in retry_prompt
    assert "压缩" in retry_prompt
    assert "扩展" not in retry_prompt
    assert content == _ch(1100)


@pytest.mark.asyncio
async def test_regen_loop_zero_attempts_means_single_call():
    calls = 0

    async def llm(prompt: str, attempt: int) -> str:
        nonlocal calls
        calls += 1
        return _ch(500)  # short, but no retries allowed

    _content, wc, last = await generate_chapter_with_length_retry(
        base_prompt="P", call_llm=llm, max_regen_attempts=0,
    )
    assert calls == 1
    assert last == 0
    assert wc == 500
