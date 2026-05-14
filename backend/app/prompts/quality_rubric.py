"""Loads the four-tier quality rubric markdown at module import.

The rubric is the single source of truth for the 60/70/80/90 quality
criteria. Every stage's system prompt embeds the QUALITY_RUBRIC string
verbatim — edit quality_rubric.md to update the rubric.

Fail-fast on missing file: an empty fallback would silently bypass the
new quality constraint, masking deployment errors. Letting ImportError
crash the worker forces a visible failure that ops can fix in minutes.
"""
from __future__ import annotations

from pathlib import Path

_RUBRIC_PATH = Path(__file__).parent / "quality_rubric.md"
QUALITY_RUBRIC: str = _RUBRIC_PATH.read_text(encoding="utf-8")
