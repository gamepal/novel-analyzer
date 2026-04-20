"""Unit tests for Stage E pure functions."""
from app.models.enums import Tier
from app.worker.stages.stage_e import build_chapter_prompt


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
