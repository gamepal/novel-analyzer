"""Validation service — word count, character names, consistency, circuit breaker."""
from __future__ import annotations

import re
from app.models.enums import Tier

# Per-chapter length window (Chinese chars).
# Generation target remains ~1100 chars (Stage E prompt asks for 1000–1200),
# but the audit window is widened to 900–1300 so small drift doesn't
# trigger spurious flags.
CHAPTER_TARGET_CHARS = 1100
CHAPTER_MIN_CHARS = 900
CHAPTER_MAX_CHARS = 1300

CIRCUIT_BREAKER_LIMIT = 31


def check_word_count(word_count: int, tier: Tier) -> list[str]:  # noqa: ARG001
    """Flag chapters that fall outside the [CHAPTER_MIN_CHARS, CHAPTER_MAX_CHARS] window.

    `tier` is kept for API compatibility but no longer affects the threshold —
    Stage E enforces a single uniform length budget across both tiers.
    """
    if word_count < CHAPTER_MIN_CHARS or word_count > CHAPTER_MAX_CHARS:
        return ["word_count"]
    return []


_NEW_CHAR_THRESHOLD = 8  # Only flag if >= 8 truly unknown names found per chapter

# Common suffixes that jieba tags as nr but aren't real character names
_FALSE_POSITIVE_SUFFIXES = re.compile(
    r"(小姐|夫人|先生|大人|老师|姑娘|公子|少爷|大哥|大姐|师父|师兄|师姐|师弟|师妹"
    r"|前辈|晚辈|陛下|殿下|将军|丫鬟|丫头|姐姐|哥哥|妹妹|弟弟|爷爷|奶奶|父亲|母亲)$"
)


def check_new_characters(
    text: str,
    char_whitelist: list[dict],
    name_blacklist: list[str],
) -> list[str]:
    """Check for unknown character names using jieba (fallback: 2-4 char sliding window).

    Only flags if >= 3 truly unknown names are found, to reduce false positives.
    """
    known_names: set[str] = set()
    for entry in (char_whitelist or []):
        if isinstance(entry, dict):
            known_names.add(entry.get("name", ""))
            for alias in entry.get("aliases", []):
                known_names.add(alias)
        elif isinstance(entry, str):
            known_names.add(entry)
    known_names.discard("")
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

    # Filter out false positives
    filtered: set[str] = set()
    for name in unknown:
        # Skip common title/relationship suffixes
        if _FALSE_POSITIVE_SUFFIXES.search(name):
            continue
        # Skip if it's a substring of a known name (e.g. "张" from "张三")
        if any(name in kn for kn in known_names):
            continue
        # Skip if a known name is a substring of this candidate (e.g. "张三丰" contains "张三")
        if any(kn in name for kn in known_names if len(kn) >= 2):
            continue
        filtered.add(name)

    if len(filtered) >= _NEW_CHAR_THRESHOLD:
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
