"""Tests for quality_rubric loader and per-stage injection.

The rubric file is the single source for the 60/70/80/90 quality
criteria. This test ensures it loads correctly and that every stage's
system prompt embeds it intact.
"""
from __future__ import annotations

from app.prompts.quality_rubric import QUALITY_RUBRIC
from app.prompts.stage_focus import (
    STAGE_B_FOCUS,
    STAGE_C_FOCUS,
    STAGE_D_FOCUS,
    STAGE_E_FOCUS,
)


def test_rubric_loads_with_four_tiers():
    """quality_rubric.md is read at import; the four tier headers must be present."""
    assert "60 分" in QUALITY_RUBRIC
    assert "70 分" in QUALITY_RUBRIC
    assert "80 分" in QUALITY_RUBRIC
    assert "90 分" in QUALITY_RUBRIC


def test_each_stage_focus_is_distinct():
    """Each stage's focus line must be unique — they pin different tiers."""
    focuses = {STAGE_B_FOCUS, STAGE_C_FOCUS, STAGE_D_FOCUS, STAGE_E_FOCUS}
    assert len(focuses) == 4


def test_stage_b_system_contains_rubric_and_focus():
    """Stage B's module-level system prompt must contain rubric and focus."""
    from app.worker.stages import stage_b

    assert QUALITY_RUBRIC in stage_b._STAGE_B_SYSTEM
    assert STAGE_B_FOCUS in stage_b._STAGE_B_SYSTEM
    # Original instruction must be preserved
    assert "你是专业的小说分析助手" in stage_b._STAGE_B_SYSTEM


def test_stage_c_global_constants_system_contains_rubric_and_focus():
    from app.worker.stages import stage_c

    assert QUALITY_RUBRIC in stage_c._GLOBAL_CONSTANTS_SYSTEM
    assert STAGE_C_FOCUS in stage_c._GLOBAL_CONSTANTS_SYSTEM
    # Preserve original schema instruction
    assert "char_whitelist" in stage_c._GLOBAL_CONSTANTS_SYSTEM


def test_stage_c_task_analysis_system_contains_rubric_and_focus():
    from app.worker.stages import stage_c

    assert QUALITY_RUBRIC in stage_c._TASK_ANALYSIS_SYSTEM
    assert STAGE_C_FOCUS in stage_c._TASK_ANALYSIS_SYSTEM
    # Preserve original schema instruction
    assert "style_analysis" in stage_c._TASK_ANALYSIS_SYSTEM


def test_stage_d_beat_sheet_system_contains_rubric_and_focus():
    from app.worker.stages import stage_d

    assert QUALITY_RUBRIC in stage_d._BEAT_SHEET_SYSTEM
    assert STAGE_D_FOCUS in stage_d._BEAT_SHEET_SYSTEM
    # Preserve original craft instruction
    assert "衔接硬约束" in stage_d._BEAT_SHEET_SYSTEM


def test_stage_e_chapter_system_contains_rubric_and_focus():
    from app.worker.stages import stage_e

    assert QUALITY_RUBRIC in stage_e._CHAPTER_SYSTEM
    assert STAGE_E_FOCUS in stage_e._CHAPTER_SYSTEM
    # Preserve inline craft instructions
    assert "章尾钩子" in stage_e._CHAPTER_SYSTEM
    assert "四要素" in stage_e._CHAPTER_SYSTEM
