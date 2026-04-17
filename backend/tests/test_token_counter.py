import pytest
from app.services.token_counter import estimate_tokens, get_token_limit
from app.models.enums import Tier


def test_estimate_tokens_chinese():
    # 9 Chinese chars -> ceil(9 * 1.5) = ceil(13.5) = 14
    text = "这是一段测试文本内"  # exactly 9 chars
    assert len(text) == 9
    assert estimate_tokens(text) == 14


def test_estimate_tokens_english():
    # 10 chars -> ceil(10 * 1.5) = 15
    text = "helloworld"
    assert estimate_tokens(text) == 15


def test_estimate_tokens_empty():
    assert estimate_tokens("") == 0


def test_estimate_tokens_exact():
    # 2 chars -> ceil(3.0) = 3
    text = "ab"
    assert estimate_tokens(text) == 3


def test_get_token_limit_short():
    assert get_token_limit(Tier.SHORT) == 500_000


def test_get_token_limit_standard():
    assert get_token_limit(Tier.STANDARD) == 2_000_000
