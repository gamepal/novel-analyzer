import math
from app.models.enums import Tier

CHARS_TO_TOKEN_RATIO = 1.5
_LIMITS = {Tier.SHORT: 500_000, Tier.STANDARD: 2_000_000}


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) * CHARS_TO_TOKEN_RATIO)


def get_token_limit(tier: Tier) -> int:
    return _LIMITS[tier]
