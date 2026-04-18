"""Validation service — word count, character names, consistency, circuit breaker."""
from __future__ import annotations

import re
from app.models.enums import Tier

_THRESHOLDS = {
    Tier.SHORT: {"normal_min": 100, "low_density_min": 50, "flag_below": 50},
    Tier.STANDARD: {"normal_min": 300, "low_density_min": None, "flag_below": 300},
}
CIRCUIT_BREAKER_LIMIT = 31


def check_word_count(word_count: int, tier: Tier) -> list[str]:
    t = _THRESHOLDS[tier]
    if word_count < t["flag_below"]:
        return ["word_count"]
    return []


def check_new_characters(
    text: str,
    char_whitelist: list[dict],
    name_blacklist: list[str],
) -> list[str]:
    """Check for unknown character names using jieba (fallback: 2-4 char sliding window)."""
    known_names: set[str] = set()
    for entry in (char_whitelist or []):
        if isinstance(entry, dict):
            known_names.add(entry.get("name", ""))
            for alias in entry.get("aliases", []):
                known_names.add(alias)
        elif isinstance(entry, str):
            known_names.add(entry)
    blacklist_set = set(name_blacklist or [])

    try:
        import jieba.posseg as pseg  # type: ignore

        words = pseg.cut(text)
        candidate_names = {w.word for w in words if w.flag == "nr" and 2 <= len(w.word) <= 4}
    except ImportError:
        candidate_names: set[str] = set()
        for width in range(2, 5):
            for i in range(len(text) - width + 1):
                seg = text[i : i + width]
                if re.match(r"^[\u4e00-\u9fff]+$", seg):
                    candidate_names.add(seg)

    unknown = candidate_names - known_names - blacklist_set
    if unknown:
        return ["new_character"]
    return []


def check_consistency(prev_output_state: str, curr_input_state: str) -> bool:
    """Returns True if flagged (inconsistent). Checks if character name sets are disjoint."""
    if not prev_output_state or not curr_input_state:
        return False
    name_pattern = re.compile(r"[\u4e00-\u9fff]{2,3}")
    prev_names = set(name_pattern.findall(prev_output_state))
    curr_names = set(name_pattern.findall(curr_input_state))
    if not prev_names or not curr_names:
        return False
    return len(prev_names & curr_names) == 0


def check_circuit_breaker(flagged_count: int) -> bool:
    return flagged_count >= CIRCUIT_BREAKER_LIMIT
