"""Unit tests for Stage F pure functions."""
from app.worker.stages.stage_f import determine_terminal_status


def test_done_all_clean():
    chs = [{"flag_reason": [], "word_count": 300}] * 60
    ncs = [{"quality": "normal"}] * 60
    bss = [{"consistency_flag": False}] * 60
    assert determine_terminal_status(chs, ncs, bss) == "DONE"


def test_done_degraded_flagged():
    chs = [{"flag_reason": [], "word_count": 300}] * 59 + [{"flag_reason": ["word_count"], "word_count": 100}]
    assert determine_terminal_status(chs, [{"quality": "normal"}] * 60, [{"consistency_flag": False}] * 60) == "DONE_DEGRADED"


def test_done_degraded_nodecard():
    chs = [{"flag_reason": []}] * 60
    ncs = [{"quality": "normal"}] * 59 + [{"quality": "degraded"}]
    assert determine_terminal_status(chs, ncs, [{"consistency_flag": False}] * 60) == "DONE_DEGRADED"


def test_done_degraded_consistency():
    chs = [{"flag_reason": []}] * 60
    bss = [{"consistency_flag": False}] * 59 + [{"consistency_flag": True}]
    assert determine_terminal_status(chs, [{"quality": "normal"}] * 60, bss) == "DONE_DEGRADED"


def test_failed_not_60():
    assert determine_terminal_status([{"flag_reason": []}] * 59, [], []) == "FAILED"


def test_failed_empty_chapters():
    assert determine_terminal_status([], [], []) == "FAILED"


def test_failed_too_many_chapters():
    chs = [{"flag_reason": []}] * 61
    assert determine_terminal_status(chs, [], []) == "FAILED"


def test_done_no_flag_reason_key():
    """Chapters with missing flag_reason key should not be degraded."""
    chs = [{}] * 60
    ncs = [{"quality": "normal"}] * 60
    bss = [{"consistency_flag": False}] * 60
    assert determine_terminal_status(chs, ncs, bss) == "DONE"


def test_done_degraded_chapter_flag_reason_none():
    """flag_reason=None is falsy and should not trigger degraded."""
    chs = [{"flag_reason": None}] * 60
    ncs = [{"quality": "normal"}] * 60
    bss = [{"consistency_flag": False}] * 60
    assert determine_terminal_status(chs, ncs, bss) == "DONE"


def test_done_degraded_multiple_triggers():
    """All three degraded conditions are checked."""
    chs = [{"flag_reason": ["word_count"]}] * 60
    ncs = [{"quality": "degraded"}] * 60
    bss = [{"consistency_flag": True}] * 60
    assert determine_terminal_status(chs, ncs, bss) == "DONE_DEGRADED"
