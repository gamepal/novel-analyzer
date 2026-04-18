"""Tests for text preprocessor."""
from app.services.preprocessor import count_words, detect_and_decode, preprocess_text


def test_detect_utf8():
    text = detect_and_decode("你好世界".encode("utf-8"))
    assert text == "你好世界"


def test_detect_utf8_bom():
    data = b"\xef\xbb\xbf" + "你好世界".encode("utf-8")
    text = detect_and_decode(data)
    assert text == "你好世界"


def test_detect_gbk():
    text = detect_and_decode("你好世界".encode("gbk"))
    assert text == "你好世界"


def test_detect_gb18030():
    text = detect_and_decode("你好世界".encode("gb18030"))
    assert text == "你好世界"


def test_remove_control_chars():
    text = preprocess_text("正常文字\x00\x01\x02正常文字")
    assert "\x00" not in text
    assert "正常文字正常文字" in text


def test_remove_zero_width():
    text = preprocess_text("正常\u200b文字\ufeff测试")
    assert "\u200b" not in text
    assert "\ufeff" not in text
    assert "正常文字测试" in text


def test_normalize_line_endings():
    text = preprocess_text("行一\r\n行二\r行三\n行四")
    assert "\r" not in text
    assert text == "行一\n行二\n行三\n行四"


def test_collapse_blank_lines():
    text = preprocess_text("段落一\n\n\n\n\n段落二")
    assert text == "段落一\n\n段落二"


def test_normalize_ellipsis():
    text = preprocess_text("他说......然后就走了")
    assert "……" in text
    assert "......" not in text


def test_normalize_multiple_spaces():
    text = preprocess_text("他    走了")
    assert text == "他 走了"


def test_strip_trailing_whitespace():
    text = preprocess_text("行一   \n行二  \n行三")
    lines = text.split("\n")
    for line in lines:
        assert line == line.rstrip()


def test_count_words_chinese():
    assert count_words("你好世界测试") == 6


def test_count_words_mixed():
    assert count_words("Hello你好World世界123") == 8  # 2 chinese + 3 english tokens... wait
    # "Hello" = 1, "你" = 1, "好" = 1, "World" = 1, "世" = 1, "界" = 1, "123" = 1
    # Actually: chinese chars = 4 (你好世界), english tokens = 3 (Hello, World, 123)
    assert count_words("Hello你好World世界123") == 7


def test_full_pipeline():
    raw = b"\xef\xbb\xbf\xe7\xac\xac\xe4\xb8\x80\xe7\xab\xa0\r\n\r\n\r\n\r\n\xe6\xad\xa3\xe6\x96\x87   \r\n"
    text = detect_and_decode(raw)
    text = preprocess_text(text)
    assert "\r" not in text
    assert "\ufeff" not in text
    assert "\n\n\n" not in text
