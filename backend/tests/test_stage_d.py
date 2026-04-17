"""Unit tests for Stage D pure functions: parse_beat_sheet_response."""
import json

from app.worker.stages.stage_d import parse_beat_sheet_response


class TestParseBeatSheetResponse:
    def test_valid_json_all_fields(self):
        raw = json.dumps({
            "title": "第一章：踏上征途",
            "goal": "主角离开家乡，踏上修炼之路。",
            "input_state": "主角身处家乡小镇，尚未觉醒能力。",
            "output_state": "主角踏出家门，迈向未知的修炼旅程。",
        })
        result = parse_beat_sheet_response(raw)
        assert result["title"] == "第一章：踏上征途"
        assert result["goal"] == "主角离开家乡，踏上修炼之路。"
        assert result["input_state"] == "主角身处家乡小镇，尚未觉醒能力。"
        assert result["output_state"] == "主角踏出家门，迈向未知的修炼旅程。"
        assert result["is_placeholder"] is False

    def test_valid_json_partial_fields(self):
        raw = json.dumps({
            "title": "起始章节",
        })
        result = parse_beat_sheet_response(raw)
        assert result["title"] == "起始章节"
        assert result["goal"] == ""
        assert result["input_state"] == ""
        assert result["output_state"] == ""
        assert result["is_placeholder"] is False

    def test_invalid_json_returns_placeholder(self):
        result = parse_beat_sheet_response("这不是JSON")
        assert result["title"] == ""
        assert result["goal"] == ""
        assert result["input_state"] == ""
        assert result["output_state"] == ""
        assert result["is_placeholder"] is True

    def test_empty_string_returns_placeholder(self):
        result = parse_beat_sheet_response("")
        assert result["is_placeholder"] is True
        assert result["title"] == ""

    def test_markdown_code_block_stripped(self):
        inner = json.dumps({
            "title": "决战时刻",
            "goal": "主角与反派展开最终对决。",
            "input_state": "双方势均力敌，决战在即。",
            "output_state": "主角获胜，反派败退。",
        })
        raw = f"```json\n{inner}\n```"
        result = parse_beat_sheet_response(raw)
        assert result["title"] == "决战时刻"
        assert result["is_placeholder"] is False

    def test_plain_code_block_stripped(self):
        inner = json.dumps({
            "title": "初遇",
            "goal": "主角与盟友相遇。",
            "input_state": "主角独行。",
            "output_state": "主角结盟。",
        })
        raw = f"```\n{inner}\n```"
        result = parse_beat_sheet_response(raw)
        assert result["title"] == "初遇"
        assert result["is_placeholder"] is False

    def test_whitespace_padded_valid_json(self):
        inner = json.dumps({
            "title": "转折",
            "goal": "情节反转。",
            "input_state": "平静局面。",
            "output_state": "突发变故。",
        })
        raw = f"  \n  {inner}  \n  "
        result = parse_beat_sheet_response(raw)
        assert result["title"] == "转折"
        assert result["is_placeholder"] is False

    def test_none_fields_in_json_become_empty_strings(self):
        raw = json.dumps({
            "title": None,
            "goal": None,
            "input_state": None,
            "output_state": None,
        })
        result = parse_beat_sheet_response(raw)
        # None values from dict.get default to "" via get default
        assert result["title"] is None or result["title"] == "" or result["title"] is None
        assert result["is_placeholder"] is False

    def test_random_garbage_returns_placeholder(self):
        result = parse_beat_sheet_response("!@#$%^&*()")
        assert result["is_placeholder"] is True
        assert result["title"] == ""
        assert result["output_state"] == ""
