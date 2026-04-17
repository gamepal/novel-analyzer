"""Tests for the text slicer service."""
import pytest
from app.services.slicer import (
    compute_slice_id,
    detect_chapters,
    slice_standard,
    slice_short,
    slice_text,
    SHORT_THRESHOLD,
)
from app.models.enums import Tier


# ---------------------------------------------------------------------------
# compute_slice_id
# ---------------------------------------------------------------------------

def test_compute_slice_id_format():
    result = compute_slice_id("abcdef1234567890", 0, 500)
    assert result == "abcdef12-0-500"


def test_compute_slice_id_uses_first_8_chars():
    result = compute_slice_id("xxxxxxxxxxxxxxxx", 100, 200)
    assert result.startswith("xxxxxxxx-")


# ---------------------------------------------------------------------------
# detect_chapters
# ---------------------------------------------------------------------------

def test_detect_chapters_chinese_headings():
    text = "前言内容\n第一章 开始\n正文内容一\n第二章 发展\n正文内容二"
    chapters = detect_chapters(text)
    assert len(chapters) == 2
    assert chapters[0]["title"] == "第一章 开始"
    assert chapters[1]["title"] == "第二章 发展"


def test_detect_chapters_numeric():
    text = "第1章 引言\n正文1\n第2章 正文\n正文2\n第10章 结局\n正文3"
    chapters = detect_chapters(text)
    assert len(chapters) == 3
    assert chapters[0]["title"] == "第1章 引言"


def test_detect_chapters_no_chapters_returns_empty():
    text = "这是一段没有章节标题的普通文本内容。"
    chapters = detect_chapters(text)
    assert chapters == []


def test_detect_chapters_start_end_coverage():
    text = "第一章 序\n序的内容\n第二章 本文\n本文内容"
    chapters = detect_chapters(text)
    # end of first chapter should be start of second
    assert chapters[0]["end"] == chapters[1]["start"]
    # last chapter end should be len(text)
    assert chapters[-1]["end"] == len(text)


# ---------------------------------------------------------------------------
# slice_standard
# ---------------------------------------------------------------------------

def test_slice_standard_with_chapters():
    # Build a text with 3 chapters, each ~3000 chars
    ch1 = "第一章 开始\n" + "甲" * 3000
    ch2 = "第二章 中间\n" + "乙" * 3000
    ch3 = "第三章 结局\n" + "丙" * 3000
    text = ch1 + ch2 + ch3
    file_hash = "aabbccdd11223344"
    chapters = detect_chapters(text)
    assert len(chapters) == 3

    slices = slice_standard(text, file_hash, chapters)
    # All 3 chapters total ~9000 chars, within 8000-12000 target -> should be 1 slice
    assert len(slices) >= 1
    # Verify total coverage
    reconstructed = "".join(s["text"] for s in slices)
    assert reconstructed == text[chapters[0]["start"]:]


def test_slice_standard_no_chapters_produces_slices():
    text = "丁" * 60_000
    file_hash = "deadbeef00000000"
    slices = slice_standard(text, file_hash, [])
    assert len(slices) >= 1
    total_len = sum(s["end"] - s["start"] for s in slices)
    assert total_len == len(text)


def test_slice_standard_large_chapters_split():
    # Each chapter is 10000 chars - prospective combined > 12000 so they split
    ch1 = "第一章 A\n" + "甲" * 10_000
    ch2 = "第二章 B\n" + "乙" * 10_000
    ch3 = "第三章 C\n" + "丙" * 10_000
    text = ch1 + ch2 + ch3
    file_hash = "cafebabe00000000"
    chapters = detect_chapters(text)
    slices = slice_standard(text, file_hash, chapters)
    assert len(slices) >= 2


# ---------------------------------------------------------------------------
# slice_short
# ---------------------------------------------------------------------------

def test_slice_short_produces_at_least_20_slices():
    # 7500 char text should yield >= 20 slices
    text = "汉" * 7500
    file_hash = "12345678abcdefgh"
    slices = slice_short(text, file_hash)
    assert len(slices) >= 20


def test_slice_short_full_coverage():
    text = "字" * 7500
    file_hash = "abcd1234xxxxxxxx"
    slices = slice_short(text, file_hash)
    total = sum(len(s["text"]) for s in slices)
    assert total == len(text)


def test_slice_short_no_overlap():
    text = "字" * 7500
    file_hash = "abcd1234yyyyyyyy"
    slices = slice_short(text, file_hash)
    for i in range(len(slices) - 1):
        assert slices[i]["end"] == slices[i + 1]["start"]


# ---------------------------------------------------------------------------
# slice_text
# ---------------------------------------------------------------------------

def test_slice_text_short_tier():
    text = "字" * 1000
    tier, slices = slice_text(text, "hash00001234abcd")
    assert tier == Tier.SHORT
    assert len(slices) >= 1


def test_slice_text_standard_tier():
    text = "字" * (SHORT_THRESHOLD + 1)
    tier, slices = slice_text(text, "hash00009999zzzz")
    assert tier == Tier.STANDARD
    assert len(slices) >= 1


def test_slice_text_auto_detects_boundary():
    # Exactly at threshold -> SHORT
    text = "字" * SHORT_THRESHOLD
    tier, slices = slice_text(text, "boundary12345678")
    assert tier == Tier.SHORT
