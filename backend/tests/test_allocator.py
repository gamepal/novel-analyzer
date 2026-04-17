"""Tests for the D-stage chapter allocator."""
import pytest
from app.services.allocator import allocate_chapters
from app.models.enums import NodeCardQuality


def _make_cards(n: int, quality=NodeCardQuality.NORMAL, event_main_len=200) -> list[dict]:
    return [
        {
            "id": f"card-{i:04d}",
            "quality": quality,
            "event_main_len": event_main_len,
            "seq_order": i,
        }
        for i in range(n)
    ]


# ---------------------------------------------------------------------------
# M = 60: exactly one card per chapter
# ---------------------------------------------------------------------------

def test_m_equals_60_each_chapter_gets_one_card():
    cards = _make_cards(60)
    result = allocate_chapters(cards)
    assert len(result) == 60
    for ch in range(1, 61):
        assert ch in result
        assert len(result[ch]["source_node_card_ids"]) == 1


def test_m_equals_60_all_cards_assigned():
    cards = _make_cards(60)
    result = allocate_chapters(cards)
    all_ids = [cid for ch_data in result.values() for cid in ch_data["source_node_card_ids"]]
    assert len(all_ids) == 60
    assert set(all_ids) == {c["id"] for c in cards}


# ---------------------------------------------------------------------------
# M = 120: total 120 cards distributed across 60 chapters
# ---------------------------------------------------------------------------

def test_m_equals_120_total_assignments():
    cards = _make_cards(120)
    result = allocate_chapters(cards)
    assert len(result) == 60
    total = sum(len(v["source_node_card_ids"]) for v in result.values())
    assert total == 120


def test_m_equals_120_each_chapter_has_two():
    cards = _make_cards(120)
    result = allocate_chapters(cards)
    for ch in range(1, 61):
        assert len(result[ch]["source_node_card_ids"]) == 2


# ---------------------------------------------------------------------------
# M = 75: remainder 15 distributed to key chapters first
# ---------------------------------------------------------------------------

def test_m_equals_75_total_assignments():
    cards = _make_cards(75)
    result = allocate_chapters(cards)
    total = sum(len(v["source_node_card_ids"]) for v in result.values())
    assert total == 75


def test_m_equals_75_key_chapters_get_extra():
    cards = _make_cards(75)
    result = allocate_chapters(cards)
    # base = 75 // 60 = 1, remainder = 15
    # First 15 key chapters from [6,12,18,24,30,36,42,48,54,60,1,2,...] get 2 cards
    key_chapters = [6, 12, 18, 24, 30, 36, 42, 48, 54, 60]
    # All 10 key chapters should have 2 cards (remainder=15 > 10, so all key chapters get extra)
    for ch in key_chapters:
        assert len(result[ch]["source_node_card_ids"]) == 2, f"Chapter {ch} should have 2 cards"


def test_m_equals_75_non_key_non_remainder_chapters():
    cards = _make_cards(75)
    result = allocate_chapters(cards)
    # base=1, remainder=15: 10 key chapters + 5 non-key chapters get 2 cards; rest get 1
    two_card_chapters = sum(1 for ch_data in result.values() if len(ch_data["source_node_card_ids"]) == 2)
    one_card_chapters = sum(1 for ch_data in result.values() if len(ch_data["source_node_card_ids"]) == 1)
    assert two_card_chapters == 15
    assert one_card_chapters == 45


# ---------------------------------------------------------------------------
# M = 40: produces 60 chapters via splitting
# ---------------------------------------------------------------------------

def test_m_equals_40_produces_60_chapters():
    cards = _make_cards(40)
    result = allocate_chapters(cards)
    assert len(result) == 60


def test_m_equals_40_all_chapters_present():
    cards = _make_cards(40)
    result = allocate_chapters(cards)
    for ch in range(1, 61):
        assert ch in result


# ---------------------------------------------------------------------------
# M = 30, mixed quality: prefer splitting normal cards
# ---------------------------------------------------------------------------

def test_m_equals_30_prefers_normal_over_degraded():
    """With 40 normal cards and 10 degraded, all 30 needed splits come from normal cards."""
    normal_cards = _make_cards(40, quality=NodeCardQuality.NORMAL, event_main_len=200)
    degraded_cards = _make_cards(10, quality=NodeCardQuality.DEGRADED, event_main_len=50)
    # Give degraded cards unique ids and higher seq_order
    for i, c in enumerate(degraded_cards):
        c["id"] = f"deg-{i:04d}"
        c["seq_order"] = 40 + i
    cards = normal_cards + degraded_cards  # M = 50

    result = allocate_chapters(cards)
    assert len(result) == 60

    # Cards that appear in 2 chapters are the split ones
    id_chapter_count: dict[str, int] = {}
    for ch_data in result.values():
        for cid in ch_data["source_node_card_ids"]:
            id_chapter_count[cid] = id_chapter_count.get(cid, 0) + 1

    split_ids = {cid for cid, cnt in id_chapter_count.items() if cnt > 1}

    # All split cards should be normal quality (we have 40 normal, only need 10 splits)
    normal_ids = {c["id"] for c in normal_cards}
    for sid in split_ids:
        assert sid in normal_ids, f"Split card {sid} should be a normal-quality card"


def test_m_equals_30_total_chapters_correct():
    cards = _make_cards(30)
    result = allocate_chapters(cards)
    assert len(result) == 60
    for ch in range(1, 61):
        assert ch in result
