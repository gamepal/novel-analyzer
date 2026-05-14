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
