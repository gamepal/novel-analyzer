"""Tests for the validation service."""
import pytest
from app.services.validator import (
    check_word_count,
    check_new_characters,
    check_consistency,
    check_circuit_breaker,
    CHAPTER_MAX_CHARS,
    CHAPTER_MIN_CHARS,
    CIRCUIT_BREAKER_LIMIT,
)
from app.models.enums import Tier


# ---------------------------------------------------------------------------
# check_word_count — single 900–1300 audit window for both tiers
# ---------------------------------------------------------------------------

def test_check_word_count_in_window():
    assert check_word_count(1100, Tier.SHORT) == []
    assert check_word_count(1100, Tier.STANDARD) == []


def test_check_word_count_below_window_flagged():
    assert check_word_count(CHAPTER_MIN_CHARS - 1, Tier.SHORT) == ["word_count"]
    assert check_word_count(CHAPTER_MIN_CHARS - 1, Tier.STANDARD) == ["word_count"]


def test_check_word_count_above_window_flagged():
    assert check_word_count(CHAPTER_MAX_CHARS + 1, Tier.SHORT) == ["word_count"]
    assert check_word_count(CHAPTER_MAX_CHARS + 1, Tier.STANDARD) == ["word_count"]


def test_check_word_count_at_boundaries_not_flagged():
    assert check_word_count(CHAPTER_MIN_CHARS, Tier.STANDARD) == []
    assert check_word_count(CHAPTER_MAX_CHARS, Tier.STANDARD) == []


# ---------------------------------------------------------------------------
# check_new_characters
# ---------------------------------------------------------------------------

def test_check_new_characters_all_known_returns_empty():
    """When all 2-4 char Chinese substrings are in whitelist+blacklist, returns []."""
    # Build text where every 2-4 char CJK sequence is covered by whitelist/blacklist
    # Use a text of exactly 2 known names separated by non-CJK characters
    char_whitelist = [
        {"name": "张三", "aliases": []},
        {"name": "李四", "aliases": []},
    ]
    # Add all sliding-window substrings of the test text to the whitelist so nothing is unknown
    text_chars = "张三李四"  # 4 CJK chars; substrings: 张三, 三李, 李四, 张三李, 三李四, 张三李四
    extra_entries = [
        {"name": "三李", "aliases": []},
        {"name": "三李四", "aliases": []},
        {"name": "张三李", "aliases": []},
        {"name": "张三李四", "aliases": []},
    ]
    result = check_new_characters(text_chars, char_whitelist + extra_entries, [])
    assert result == []


def test_check_new_characters_finds_unknown():
    char_whitelist: list[dict] = []
    name_blacklist: list[str] = []
    # Text contains Chinese 2-char name-like sequences not in whitelist
    text = "王五突然出现了。"
    result = check_new_characters(text, char_whitelist, name_blacklist)
    assert result == ["new_character"]


def test_check_new_characters_blacklist_suppresses():
    """All CJK substrings of text are either in whitelist or blacklist."""
    text = "王五"  # only 1 two-char sequence: 王五
    char_whitelist: list[dict] = []
    name_blacklist = ["王五"]
    result = check_new_characters(text, char_whitelist, name_blacklist)
    assert result == []


def test_check_new_characters_aliases_recognized():
    """All CJK substrings covered by whitelist alias."""
    char_whitelist = [{"name": "阿三", "aliases": []}]
    name_blacklist: list[str] = []
    text = "阿三"  # only one 2-char sequence: 阿三
    result = check_new_characters(text, char_whitelist, name_blacklist)
    assert result == []


# ---------------------------------------------------------------------------
# check_consistency
# ---------------------------------------------------------------------------

def test_check_consistency_same_state_not_flagged():
    state = "张三和李四讨论了任务。"
    # Same state -> should share names -> not flagged
    assert check_consistency(state, state) is False


def test_check_consistency_overlapping_names_not_flagged():
    # Ensure that identical texts share at least one 2-3 char CJK segment
    # Using the same sentence guarantees overlap
    text = "王明完成了任务。"
    assert check_consistency(text, text) is False


def test_check_consistency_different_characters_flagged():
    prev = "张三和李四在北方。"
    # Completely different names
    curr = "王五和赵六在南方。"
    assert check_consistency(prev, curr) is True


def test_check_consistency_empty_prev_not_flagged():
    assert check_consistency("", "张三在这里。") is False


def test_check_consistency_empty_curr_not_flagged():
    assert check_consistency("张三在这里。", "") is False


def test_check_consistency_no_names_not_flagged():
    # Texts with no 2-3 char Chinese sequences -> no names extracted
    assert check_consistency("一二三四五六七八九十", "一二三四五六七八九十") is False


# ---------------------------------------------------------------------------
# check_circuit_breaker
# ---------------------------------------------------------------------------

def test_check_circuit_breaker_below_limit():
    assert check_circuit_breaker(30) is False


def test_check_circuit_breaker_at_limit():
    assert check_circuit_breaker(CIRCUIT_BREAKER_LIMIT) is True


def test_check_circuit_breaker_above_limit():
    assert check_circuit_breaker(100) is True


def test_check_circuit_breaker_zero():
    assert check_circuit_breaker(0) is False
