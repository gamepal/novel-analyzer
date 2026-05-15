"""Unit tests for Stage C pure functions: parse_global_constants and parse_task_analysis."""
import json

from app.worker.stages.stage_c import parse_global_constants, parse_task_analysis


class TestParseGlobalConstants:
    def test_valid_json_all_fields(self):
        raw = json.dumps({
            "char_whitelist": [{"name": "张三", "aliases": ["三哥"]}],
            "power_keywords": ["斗气", "魔法"],
            "villain_summary": ["反派甲：阴谋家"],
            "world_settings": ["大陆名：斗气大陆"],
            "name_blacklist": ["小明"],
        })
        result = parse_global_constants(raw)
        assert result["char_whitelist"] == [{"name": "张三", "aliases": ["三哥"]}]
        assert result["power_keywords"] == ["斗气", "魔法"]
        assert result["villain_summary"] == ["反派甲：阴谋家"]
        assert result["world_settings"] == ["大陆名：斗气大陆"]
        assert result["name_blacklist"] == ["小明"]

    def test_valid_json_partial_fields(self):
        raw = json.dumps({
            "char_whitelist": ["主角"],
        })
        result = parse_global_constants(raw)
        # _bound_char_whitelist normalises bare-string entries to the
        # dict shape Stage E expects ({"name": ...}); see stage_c.py.
        assert result["char_whitelist"] == [{"name": "主角"}]
        # Missing fields default to empty list
        assert result["power_keywords"] == []
        assert result["villain_summary"] == []
        assert result["world_settings"] == []
        assert result["name_blacklist"] == []

    def test_invalid_json_returns_empty_lists(self):
        result = parse_global_constants("这不是JSON格式的内容")
        assert result["char_whitelist"] == []
        assert result["power_keywords"] == []
        assert result["villain_summary"] == []
        assert result["world_settings"] == []
        assert result["name_blacklist"] == []

    def test_markdown_code_block_stripped(self):
        inner = json.dumps({
            "char_whitelist": ["李四"],
            "power_keywords": ["元气"],
            "villain_summary": [],
            "world_settings": [],
            "name_blacklist": [],
        })
        raw = f"```json\n{inner}\n```"
        result = parse_global_constants(raw)
        # See note above — bare strings become {"name": ...} dicts.
        assert result["char_whitelist"] == [{"name": "李四"}]
        assert result["power_keywords"] == ["元气"]

    def test_empty_string_returns_empty_lists(self):
        result = parse_global_constants("")
        assert result["char_whitelist"] == []
        assert result["name_blacklist"] == []

    def test_plain_code_block_stripped(self):
        inner = json.dumps({
            "char_whitelist": [],
            "power_keywords": ["力量"],
            "villain_summary": [],
            "world_settings": [],
            "name_blacklist": [],
        })
        raw = f"```\n{inner}\n```"
        result = parse_global_constants(raw)
        assert result["power_keywords"] == ["力量"]


class TestParseTaskAnalysis:
    def test_valid_json_all_fields(self):
        raw = json.dumps({
            "style_analysis": "这是一部热血爽文，文笔流畅，节奏紧凑，" * 10,
            "story_framework": "三幕式结构，起承转合完整。" * 10,
            "char_network": "主角与反派的对立关系构成主轴。",
            "world_settings": "修真大陆，灵力充沛。",
            "main_plots": "主角修炼成仙的主线贯穿全文。",
            "stage_division": "早期、中期、后期三个阶段。",
        })
        result = parse_task_analysis(raw)
        assert "热血爽文" in result["style_analysis"]
        assert "三幕式" in result["story_framework"]
        assert result["char_network"] == "主角与反派的对立关系构成主轴。"
        assert result["world_settings"] == "修真大陆，灵力充沛。"
        assert result["main_plots"] == "主角修炼成仙的主线贯穿全文。"
        assert result["stage_division"] == "早期、中期、后期三个阶段。"

    def test_valid_json_partial_fields(self):
        raw = json.dumps({
            "style_analysis": "简洁明快",
        })
        result = parse_task_analysis(raw)
        assert result["style_analysis"] == "简洁明快"
        assert result["story_framework"] == ""
        assert result["char_network"] == ""
        assert result["world_settings"] == ""
        assert result["main_plots"] == ""
        assert result["stage_division"] == ""

    def test_invalid_json_fallback_uses_raw_text(self):
        raw = "这段文字无法解析为JSON，但应该作为style_analysis保存。"
        result = parse_task_analysis(raw)
        assert result["style_analysis"] == raw
        assert result["story_framework"] == ""
        assert result["char_network"] == ""
        assert result["world_settings"] == ""
        assert result["main_plots"] == ""
        assert result["stage_division"] == ""

    def test_invalid_json_long_text_truncated_at_800(self):
        raw = "X" * 1000
        result = parse_task_analysis(raw)
        assert len(result["style_analysis"]) == 800

    def test_markdown_code_block_stripped(self):
        inner = json.dumps({
            "style_analysis": "快节奏",
            "story_framework": "英雄旅程",
            "char_network": "三角关系",
            "world_settings": "现代都市",
            "main_plots": "追查真相",
            "stage_division": "两个阶段",
        })
        raw = f"```json\n{inner}\n```"
        result = parse_task_analysis(raw)
        assert result["style_analysis"] == "快节奏"
        assert result["story_framework"] == "英雄旅程"

    def test_empty_string_fallback(self):
        result = parse_task_analysis("")
        # empty string → JSON decode fail on empty string → fallback
        # empty raw[:800] == ""
        assert result["style_analysis"] == ""
        assert result["story_framework"] == ""

    def test_truncated_json_regex_recovers_partial_fields(self):
        # Claude returns a markdown-fenced JSON that gets cut off mid-field
        # because max_tokens was hit. Parser must still recover the fields
        # it has seen in full.
        raw = (
            '```json\n'
            '{\n'
            '  "style_analysis": "现代都市言情，节奏紧凑，心理描写细腻。",\n'
            '  "story_framework": "三幕式结构，层层递进的情感冲突。",\n'
            '  "char_network": "主角与反派构成双核，配角辅助推进主线。",\n'
            '  "world_settings": "现代商业社会背景，豪门家族设定。",\n'
            '  "main_plots": "感情主线贯穿始终，穿插家族恩怨副线。",\n'
            '  "stage_division": "初识—冲突—分离—重聚四个阶段，每段约15'
        )  # truncated — no closing quote, comma, brace, or fence
        result = parse_task_analysis(raw)
        assert "现代都市言情" in result["style_analysis"]
        assert "三幕式" in result["story_framework"]
        assert "双核" in result["char_network"]
        assert "豪门家族" in result["world_settings"]
        assert "感情主线" in result["main_plots"]
        # Last field was truncated mid-value — partial recovery is fine
        assert "初识" in result["stage_division"]

    def test_truncated_json_escaped_quotes_preserved(self):
        raw = (
            '{\n'
            '  "style_analysis": "对白密集，如\\"走吧\\"这样的短句居多。",\n'
            '  "story_framework": "经典起承转合"'
        )  # truncated — no closing brace
        result = parse_task_analysis(raw)
        assert '"走吧"' in result["style_analysis"]
        assert result["story_framework"] == "经典起承转合"
