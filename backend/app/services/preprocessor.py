"""Text preprocessor for uploaded novel TXT files.

Handles encoding detection, BOM removal, character normalization,
and cleanup of common formatting issues in Chinese novel texts.
"""
import re
import unicodedata


def detect_and_decode(data: bytes) -> str:
    """Detect encoding and decode bytes to UTF-8 string.

    Priority: UTF-8 (with/without BOM) → GBK/GB18030 → chardet fallback.
    Raises ValueError if decoding fails entirely.
    """
    # Strip UTF-8 BOM
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]

    # Strip UTF-16 BOM (LE/BE)
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            pass

    # Try UTF-8 first
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass

    # Try GBK / GB18030 (most common for Chinese novels)
    for enc in ("gbk", "gb18030", "gb2312"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue

    # Fallback to chardet
    try:
        import chardet
        detected = chardet.detect(data)
        encoding = detected.get("encoding")
        if encoding:
            return data.decode(encoding)
    except (ImportError, UnicodeDecodeError, LookupError):
        pass

    raise ValueError("Cannot detect or decode file encoding")


def preprocess_text(text: str) -> str:
    """Clean and normalize novel text after decoding.

    Steps:
    1. Unicode normalization (NFKC)
    2. Remove control characters (keep newlines, tabs)
    3. Remove zero-width characters
    4. Normalize line endings to LF
    5. Normalize Chinese/English punctuation
    6. Collapse excessive blank lines (max 2 consecutive)
    7. Strip trailing whitespace per line
    8. Strip leading/trailing whitespace from entire text
    """
    # 1. Unicode NFKC normalization (normalizes full-width ASCII, compatibility chars)
    text = unicodedata.normalize("NFKC", text)

    # 2. Remove control characters except \n \r \t
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    # 3. Remove zero-width characters (ZWJ, ZWNJ, ZWSP, BOM, soft hyphen, etc.)
    text = re.sub(r"[​-‏ - ⁠﻿­]", "", text)

    # 4. Normalize line endings: CRLF / CR → LF
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # 5. Normalize punctuation
    text = _normalize_punctuation(text)

    # 6. Collapse excessive blank lines (3+ consecutive newlines → 2)
    text = re.sub(r"\n{3,}", "\n\n", text)

    # 7. Strip trailing whitespace per line
    text = "\n".join(line.rstrip() for line in text.split("\n"))

    # 8. Strip leading/trailing whitespace
    text = text.strip()

    return text


def _normalize_punctuation(text: str) -> str:
    """Normalize common punctuation inconsistencies in Chinese novel texts."""
    # Full-width ASCII letters/numbers already handled by NFKC

    # Normalize quotes: various fancy quotes → standard Chinese quotes
    # Left/right double quotes → Chinese double quotes
    text = text.replace("“", "“")  # " → "
    text = text.replace("”", "”")  # " → "
    text = text.replace("‘", "‘")  # ' → '
    text = text.replace("’", "’")  # ' → '

    # Normalize dashes: em-dash variants → standard em-dash
    text = re.sub(r"[‒–—―]{2,}", "——", text)  # —— (double em-dash)

    # Normalize ellipsis: each group of EXACTLY 3 dots → one Chinese ellipsis
    # char (U+2026 …). Chinese convention writes a "full" ellipsis as 6 dots
    # ("……" = two ellipsis chars), so the regex must match groups of exactly
    # 3 — using \.{3,} (greedy) would collapse 6 dots into a single "…" and
    # lose this distinction.
    text = re.sub(r"\.{3}", "…", text)
    text = re.sub(r"。{3,}", "……", text)  # 。。。 → ……

    # Normalize spaces: multiple spaces → single space (but keep indentation newlines)
    text = re.sub(r"[^\S\n]{2,}", " ", text)

    return text


def count_words(text: str) -> int:
    """Count words in Chinese text.

    Chinese characters count as 1 word each.
    Consecutive ASCII letters/digits count as 1 word.
    """
    chinese = len(re.findall(r"[一-鿿㐀-䶿]", text))
    english = len(re.findall(r"[a-zA-Z0-9]+", text))
    return chinese + english
