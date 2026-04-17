"""Unit tests for Stage B pure functions: parse_node_card_response and build_node_card_prompt."""
import json

from app.worker.stages.stage_b import build_node_card_prompt, parse_node_card_response


class TestParseNodeCardResponse:
    def test_parse_valid_json(self):
        raw = json.dumps({
            "event_main": "击败boss",
            "char_changes": "实力提升",
            "stage_end": "进入新地图",
            "char_list": ["张三"],
        })
        quality, content = parse_node_card_response(raw)
        assert quality == "normal"
        assert content["event_main"] == "击败boss"
        assert content["char_changes"] == "实力提升"
        assert content["stage_end"] == "进入新地图"
        assert content["char_list"] == ["张三"]

    def test_parse_partial_json(self):
        raw = json.dumps({"event_main": "事件描述"})
        quality, content = parse_node_card_response(raw)
        assert quality == "degraded"
        assert content["event_main"] == "事件描述"
        # Missing fields should default to empty
        assert content["char_changes"] == ""
        assert content["stage_end"] == ""
        assert content["char_list"] == []

    def test_parse_invalid_json(self):
        quality, content = parse_node_card_response("Not JSON at all")
        assert quality == "degraded"
        assert "Not JSON" in content["event_main"]

    def test_parse_markdown_code_block(self):
        inner = json.dumps({
            "event_main": "战斗开始",
            "char_changes": "主角受伤",
            "stage_end": "逃离现场",
            "char_list": ["李四", "王五"],
        })
        raw = f"```json\n{inner}\n```"
        quality, content = parse_node_card_response(raw)
        assert quality == "normal"
        assert content["event_main"] == "战斗开始"

    def test_parse_empty_fields_treated_as_degraded(self):
        raw = json.dumps({
            "event_main": "",
            "char_changes": "变化",
            "stage_end": "结局",
            "char_list": ["赵六"],
        })
        quality, content = parse_node_card_response(raw)
        assert quality == "degraded"

    def test_parse_empty_char_list_treated_as_degraded(self):
        raw = json.dumps({
            "event_main": "事件",
            "char_changes": "变化",
            "stage_end": "结局",
            "char_list": [],
        })
        quality, content = parse_node_card_response(raw)
        assert quality == "degraded"

    def test_invalid_json_truncates_at_500_chars(self):
        long_raw = "x" * 600
        quality, content = parse_node_card_response(long_raw)
        assert quality == "degraded"
        assert len(content["event_main"]) == 500


class TestBuildNodeCardPrompt:
    def test_build_prompt_retry_levels(self):
        p0 = build_node_card_prompt("text", retry=0)
        p1 = build_node_card_prompt("text", retry=1)
        p2 = build_node_card_prompt("text", retry=2)
        assert "JSON" in p0
        assert "严格" in p1 or "strict" in p1.lower()
        assert p2 != p0  # degraded prompt is different

    def test_retry_0_contains_all_4_fields(self):
        prompt = build_node_card_prompt("novel text", retry=0)
        for field in ("event_main", "char_changes", "stage_end", "char_list"):
            assert field in prompt

    def test_retry_1_has_strict_hint(self):
        prompt = build_node_card_prompt("novel text", retry=1)
        assert "严格" in prompt

    def test_retry_2_is_degraded(self):
        prompt = build_node_card_prompt("novel text", retry=2)
        # Degraded prompt should not ask for JSON
        assert "event_main" not in prompt
        assert "char_changes" not in prompt

    def test_retry_3_same_as_retry_2(self):
        p2 = build_node_card_prompt("text", retry=2)
        p3 = build_node_card_prompt("text", retry=3)
        assert p2 == p3

    def test_text_included_in_prompt(self):
        text = "主角踏上了征程"
        for retry in range(3):
            prompt = build_node_card_prompt(text, retry=retry)
            assert text in prompt
