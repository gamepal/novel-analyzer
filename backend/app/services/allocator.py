"""D-Stage chapter allocator — maps node cards to 60 output chapters."""
from __future__ import annotations

import math
from app.models.enums import NodeCardQuality

_KEY_CHAPTERS = [6, 12, 18, 24, 30, 36, 42, 48, 54, 60]
_TOTAL_CHAPTERS = 60


def allocate_chapters(cards: list[dict]) -> dict[int, dict]:
    """Map node cards to 60 output chapters.

    Each card has keys: id, quality, event_main_len, seq_order.

    M >= 60: base = floor(M / 60), remainder R distributed to key chapters
             first (round-robin), then chapter 1-60.
    M < 60:  each card gets at least 1 chapter; 60-M extra chapters created
             by splitting cards (prefer normal quality with event_main_len>=150,
             sampled evenly by seq_order; fallback to degraded).
    """
    M = len(cards)

    if M == 0:
        return {ch: {"source_node_card_ids": []} for ch in range(1, _TOTAL_CHAPTERS + 1)}

    if M >= _TOTAL_CHAPTERS:
        return _allocate_large(cards)
    else:
        return _allocate_small(cards)


# ---------------------------------------------------------------------------
# M >= 60
# ---------------------------------------------------------------------------

def _allocate_large(cards: list[dict]) -> dict[int, dict]:
    M = len(cards)
    base = M // _TOTAL_CHAPTERS
    remainder = M % _TOTAL_CHAPTERS

    # How many extra cards each chapter gets (on top of base)
    extras: dict[int, int] = {ch: 0 for ch in range(1, _TOTAL_CHAPTERS + 1)}

    if remainder > 0:
        # Distribute remainder to key chapters first (round-robin), then 1..60
        priority = list(_KEY_CHAPTERS) + [ch for ch in range(1, _TOTAL_CHAPTERS + 1) if ch not in _KEY_CHAPTERS]
        for i in range(remainder):
            extras[priority[i]] += 1

    # Sort cards by seq_order (stable ordering)
    sorted_cards = sorted(cards, key=lambda c: c["seq_order"])

    result: dict[int, dict] = {}
    idx = 0
    for ch in range(1, _TOTAL_CHAPTERS + 1):
        count = base + extras[ch]
        chapter_cards = sorted_cards[idx : idx + count]
        result[ch] = {"source_node_card_ids": [c["id"] for c in chapter_cards]}
        idx += count

    return result


# ---------------------------------------------------------------------------
# M < 60
# ---------------------------------------------------------------------------

def _allocate_small(cards: list[dict]) -> dict[int, dict]:
    M = len(cards)
    needed_splits = _TOTAL_CHAPTERS - M  # number of extra chapters to create

    # Sort cards by seq_order for even sampling
    sorted_cards = sorted(cards, key=lambda c: c["seq_order"])

    # Select split candidates: prefer normal quality with event_main_len >= 150
    normal_candidates = [
        c for c in sorted_cards
        if c.get("quality") == NodeCardQuality.NORMAL and c.get("event_main_len", 0) >= 150
    ]
    if len(normal_candidates) < needed_splits:
        # fallback: also include degraded cards to make up the count
        degraded_candidates = [c for c in sorted_cards if c not in normal_candidates]
        # Sort degraded by event_main_len descending as a secondary preference
        degraded_candidates.sort(key=lambda c: c.get("event_main_len", 0), reverse=True)
        split_candidates = normal_candidates + degraded_candidates
    else:
        split_candidates = normal_candidates

    # Sample evenly by seq_order from split_candidates
    split_set = _even_sample(split_candidates, needed_splits)

    # Build chapter assignments: each card → one chapter (or two if selected for split)
    result: dict[int, dict] = {}
    chapter_num = 1

    for card in sorted_cards:
        if card["id"] in split_set and chapter_num + 1 <= _TOTAL_CHAPTERS:
            # This card occupies 2 chapters
            result[chapter_num] = {"source_node_card_ids": [card["id"]]}
            chapter_num += 1
            result[chapter_num] = {"source_node_card_ids": [card["id"]]}
            chapter_num += 1
            split_set.discard(card["id"])
        else:
            result[chapter_num] = {"source_node_card_ids": [card["id"]]}
            chapter_num += 1

    # Fill any remaining chapters (safety net)
    while chapter_num <= _TOTAL_CHAPTERS:
        result[chapter_num] = {"source_node_card_ids": []}
        chapter_num += 1

    return result


def _even_sample(candidates: list[dict], n: int) -> set[str]:
    """Pick n items as evenly spaced by index from candidates."""
    if not candidates or n <= 0:
        return set()
    n = min(n, len(candidates))
    if n == len(candidates):
        return {c["id"] for c in candidates}

    step = len(candidates) / n
    selected = set()
    for i in range(n):
        idx = int(i * step)
        selected.add(candidates[idx]["id"])
    return selected
