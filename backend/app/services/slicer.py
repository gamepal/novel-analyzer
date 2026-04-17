"""Text slicer service — chapter-aware and fixed-size strategies."""
from __future__ import annotations

import re
from app.models.enums import Tier

SHORT_THRESHOLD = 50_000  # chars

# Fixed-size configs for slice_short by text length
_SHORT_CONFIGS = [
    (5_000, 8_000, 250, 400, 200),    # (min_len, max_len, target_min, target_max, window)
    (8_000, 20_000, 400, 800, 200),
    (20_000, 50_000, 800, 1_500, 200),
]

# Standard (long) slice config
_STD_TARGET_MIN = 8_000
_STD_TARGET_MAX = 12_000
_STD_WINDOW = 500
_SHORT_MIN_SLICES = 20


def compute_slice_id(file_hash: str, start: int, end: int) -> str:
    return f"{file_hash[:8]}-{start}-{end}"


def detect_chapters(text: str) -> list[dict]:
    """Find Chinese chapter headings like 第X章 and return list of {title, start, end}."""
    pattern = re.compile(r"第[零一二三四五六七八九十百千\d]+章[^\n]*")
    matches = list(pattern.finditer(text))
    if not matches:
        return []

    chapters = []
    for i, match in enumerate(matches):
        title = match.group().strip()
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        chapters.append({"title": title, "start": start, "end": end})
    return chapters


def _find_paragraph_break(text: str, center: int, window: int) -> int:
    """Find the nearest paragraph/sentence break within [center-window, center+window].

    Preferred break markers in order: \\n\\n, \\n, 。, ., ！, ？
    Falls back to center if nothing found.
    """
    lo = max(0, center - window)
    hi = min(len(text), center + window)
    segment = text[lo:hi]

    markers = ["\n\n", "\n", "。", ".", "！", "？"]
    best_pos = None
    best_dist = window + 1

    for marker in markers:
        idx = segment.rfind(marker, 0, center - lo + 1)
        if idx != -1:
            abs_pos = lo + idx + len(marker)
            dist = abs(abs_pos - center)
            if dist < best_dist:
                best_dist = dist
                best_pos = abs_pos
            break  # prefer highest-priority marker that exists

    if best_pos is None:
        return center
    return best_pos


def _fixed_slice(
    text: str,
    file_hash: str,
    target: int,
    window: int,
) -> list[dict]:
    """Generic fixed-size slicer with paragraph alignment."""
    slices = []
    pos = 0
    length = len(text)

    while pos < length:
        ideal_end = pos + target
        if ideal_end >= length:
            end = length
        else:
            end = _find_paragraph_break(text, ideal_end, window)
            if end <= pos:
                end = min(ideal_end, length)

        slice_id = compute_slice_id(file_hash, pos, end)
        slices.append({
            "id": slice_id,
            "text": text[pos:end],
            "start": pos,
            "end": end,
        })
        pos = end

    return slices


def slice_standard(
    text: str,
    file_hash: str,
    chapters: list[dict],
) -> list[dict]:
    """For long texts (>50k chars). Aggregate chapters targeting 8000-12000 chars.
    If no chapters, use fixed-size slicer with paragraph alignment.
    """
    if not chapters:
        return _fixed_slice(text, file_hash, (_STD_TARGET_MIN + _STD_TARGET_MAX) // 2, _STD_WINDOW)

    slices: list[dict] = []
    group_start = chapters[0]["start"]
    group_end = chapters[0]["end"]

    for ch in chapters[1:]:
        prospective_len = ch["end"] - group_start
        if prospective_len > _STD_TARGET_MAX and (group_end - group_start) >= _STD_TARGET_MIN:
            # flush current group
            slice_id = compute_slice_id(file_hash, group_start, group_end)
            slices.append({
                "id": slice_id,
                "text": text[group_start:group_end],
                "start": group_start,
                "end": group_end,
            })
            group_start = ch["start"]
            group_end = ch["end"]
        else:
            group_end = ch["end"]

    # flush last group
    slice_id = compute_slice_id(file_hash, group_start, group_end)
    slices.append({
        "id": slice_id,
        "text": text[group_start:group_end],
        "start": group_start,
        "end": group_end,
    })
    return slices


def slice_short(text: str, file_hash: str) -> list[dict]:
    """For short texts (<=50k chars), fixed-size with minimum 20 slices.

    Config by text length:
      5k-8k   -> target 250-400, window 200
      8k-20k  -> target 400-800, window 200
      20k-50k -> target 800-1500, window 200
    If <20 slices, shrink target and retry.
    """
    length = len(text)

    # Determine target range
    target_min, target_max, window = 250, 400, 200  # default for very short texts
    for cfg_lo, cfg_hi, t_min, t_max, w in _SHORT_CONFIGS:
        if cfg_lo <= length < cfg_hi:
            target_min, target_max = t_min, t_max
            window = w
            break

    target = (target_min + target_max) // 2

    slices = _fixed_slice(text, file_hash, target, window)

    # If fewer than 20 slices, progressively shrink target
    while len(slices) < _SHORT_MIN_SLICES and target > 50:
        target = max(50, target // 2)
        slices = _fixed_slice(text, file_hash, target, window)

    return slices


def slice_text(text: str, file_hash: str) -> tuple[Tier, list[dict]]:
    """Auto-detect tier and dispatch to appropriate slicer.

    Returns (tier, slices).
    """
    if len(text) <= SHORT_THRESHOLD:
        tier = Tier.SHORT
        slices = slice_short(text, file_hash)
    else:
        tier = Tier.STANDARD
        chapters = detect_chapters(text)
        slices = slice_standard(text, file_hash, chapters)

    return tier, slices
