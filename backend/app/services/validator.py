"""Validation service — word count, character names, consistency, circuit breaker."""
from __future__ import annotations

import re
from app.models.enums import Tier

# Per-chapter length policy (Chinese chars).
# Single window 1100–2500 (target 1800): Stage E uses it for both the
# regeneration gate and the post-persistence flagging check. Widened
# from the prior 900–2000 (target 1100) to reduce floor-hugging output
# (which dragged novel totals below the new 70k floor) and to give more
# room for narratively rich chapters.
CHAPTER_TARGET_CHARS = 1800
CHAPTER_HARD_MIN_CHARS = 1100
CHAPTER_HARD_MAX_CHARS = 2500
CHAPTER_MIN_CHARS = 1100
CHAPTER_MAX_CHARS = 2500


# Novel-level word count audit. Sum of all 60 chapters' word_count
# falls outside [NOVEL_MIN_CHARS, NOVEL_MAX_CHARS] → flag the last
# chapter so determine_terminal_status downgrades to DONE_DEGRADED.
# Lower bound: 60 × CHAPTER_HARD_MIN_CHARS = 66_000 < 70_000 — tasks
# whose chapters all hug the floor will get flagged.
NOVEL_MIN_CHARS = 70_000
NOVEL_MAX_CHARS = 150_000


def check_novel_word_count(total_chars: int) -> list[str]:
    """Return flag list for novel-level word count audit.

    Mirrors check_word_count's contract: empty list = no flag.
    Currently emits at most one of ``novel_too_short`` / ``novel_too_long``.
    """
    if total_chars < NOVEL_MIN_CHARS:
        return ["novel_too_short"]
    if total_chars > NOVEL_MAX_CHARS:
        return ["novel_too_long"]
    return []


CIRCUIT_BREAKER_LIMIT = 31


def check_word_count(word_count: int, tier: Tier) -> list[str]:  # noqa: ARG001
    """Flag chapters that fall outside the [CHAPTER_MIN_CHARS, CHAPTER_MAX_CHARS] window.

    `tier` is kept for API compatibility but no longer affects the threshold —
    Stage E enforces a single uniform length budget across both tiers.
    """
    if word_count < CHAPTER_MIN_CHARS or word_count > CHAPTER_MAX_CHARS:
        return ["word_count"]
    return []


def is_within_hard_word_count(word_count: int) -> bool:
    """True iff word_count is inside the hard generation window
    [CHAPTER_HARD_MIN_CHARS, CHAPTER_HARD_MAX_CHARS] (currently [1100, 2500])."""
    return CHAPTER_HARD_MIN_CHARS <= word_count <= CHAPTER_HARD_MAX_CHARS


_NEW_CHAR_THRESHOLD = 8  # Only flag if >= 8 truly unknown names found per chapter

# Common suffixes that jieba tags as nr but aren't real character names.
# Kept permissive — real Chinese names very rarely end in these morphemes.
_FALSE_POSITIVE_SUFFIXES = re.compile(
    r"(小姐|夫人|先生|大人|老师|姑娘|公子|少爷|大哥|大姐|师父|师兄|师姐|师弟|师妹"
    r"|前辈|晚辈|陛下|殿下|将军|丫鬟|丫头|姐姐|哥哥|妹妹|弟弟|爷爷|奶奶|父亲|母亲"
    r"|岳父|岳母|相公|娘子|王爷|王妃|王后|皇后|皇帝|皇上|太后|太子|太妃|太祖"
    r"|母妃|父皇|母后|主公|主上|主母|主公)$"
)

# Place / building / organisation suffixes — anything ending in these is
# structural rather than a character name.
_PLACE_SUFFIXES = re.compile(
    r"(府|宅|院|堂|殿|楼|阁|阵|庄|村|镇|城|关|国|朝|州|县|市|坊|阁|台|都|宫|寺|庙|观|门)$"
)

# Leading tokens that jieba sometimes glues onto a real name producing things
# like "那林枫" (demonstrative + name) or "和林枫" (conjunction + name). Strip
# these one-char prefixes before deciding if the residual is actually new.
_STICKY_PREFIXES = set("那这此其某和与及跟向在对给为让被把")

# Bare nouns/verbs that jieba occasionally mis-tags as nr. Extend conservatively.
_NON_NAME_BLACKLIST = {
    "明白", "清楚", "知道", "看见", "听见", "发现", "觉得",
    "所以", "然后", "因此", "但是", "可是", "不过",
}


def check_new_characters(
    text: str,
    char_whitelist: list[dict],
    name_blacklist: list[str],
) -> list[str]:
    """Check for unknown character names using jieba (fallback: 2-4 char sliding window).

    Only flags if >= ``_NEW_CHAR_THRESHOLD`` truly unknown names are found,
    to reduce false positives from incidental noun phrases.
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

    unknown = candidate_names - known_names - blacklist_set - _NON_NAME_BLACKLIST

    # Filter out false positives
    filtered: set[str] = set()
    for name in unknown:
        # Skip common title/relationship suffixes (王爷, 岳父, 太祖 …)
        if _FALSE_POSITIVE_SUFFIXES.search(name):
            continue
        # Skip anything ending in a place/building suffix (王府, 李府, 国子监 …)
        if _PLACE_SUFFIXES.search(name):
            continue
        # Strip demonstrative / conjunction prefix that jieba sometimes glues on
        # ("那林枫" → "林枫"). If the residual is already known, skip.
        if len(name) >= 3 and name[0] in _STICKY_PREFIXES:
            stripped = name[1:]
            if stripped in known_names or stripped in blacklist_set:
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


# Flags that do NOT indicate a terminal quality failure and should not be
# counted toward the circuit breaker. `new_character` is a discovery signal —
# Stage E's auto-promote pathway merges recurring names into the whitelist
# and re-validates flagged chapters, so these are self-healing.
NON_BREAKER_FLAGS: frozenset[str] = frozenset(
    {
        "new_character",
        # Length-window deviation. Demoted from breaker-counting per
        # 2026-04-30 incident analysis: 5 consecutive tasks all hit the
        # circuit breaker because the chosen model (DS-V4-Pro) consistently
        # writes 2200+ char chapters against a 2000-char ceiling. Each
        # chapter's prose was still readable and narratively complete; the
        # only defect was the length window. Treating word_count as a
        # quality-fatal flag means a single chatty model can kill a
        # 60-chapter run, even though the model selection is the actual
        # root cause (handled separately by the active_only validator).
        "word_count",
        # Novel-level word count flags — both attached to chapter 60 by
        # Stage F. Same rationale as word_count: total length is a model /
        # genre artifact, not a structural failure. Should not trip the
        # 31-chapter breaker.
        "novel_too_short",
        "novel_too_long",
    }
)
