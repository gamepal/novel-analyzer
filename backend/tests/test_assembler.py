"""Tests for the TXT assembler service."""
import pytest
from app.services.assembler import assemble_outline, SEPARATOR


def _make_chapters(n: int, content_len: int = 100) -> list[dict]:
    return [
        {
            "chapter": i,
            "title": f"第{i:02d}章标题",
            "content": "内" * content_len,
        }
        for i in range(1, n + 1)
    ]


# ---------------------------------------------------------------------------
# test_assemble_basic_outline
# ---------------------------------------------------------------------------

def test_assemble_basic_outline_header():
    task_info = {
        "file_name": "我的小说.txt",
        "word_count": 100000,
        "original_chapter_count": 120,
    }
    analysis = {
        "style_analysis": "古典风格",
        "story_framework": "三幕结构",
        "char_network": "主角李明",
        "world_settings": "架空世界",
        "main_plots": "主线：寻宝",
        "stage_division": "六阶段",
    }
    chapters = _make_chapters(60)
    result = assemble_outline(task_info, analysis, chapters)

    # File name without .txt
    assert result.startswith("我的小说")
    # Word count line
    assert "100000" in result
    assert "120" in result
    assert "60" in result


def test_assemble_basic_outline_all_60_chapters_present():
    task_info = {
        "file_name": "故事.txt",
        "word_count": 50000,
        "original_chapter_count": 60,
    }
    analysis = {
        "style_analysis": "现代风格",
        "story_framework": "英雄之旅",
        "char_network": "主角",
        "world_settings": "现实世界",
        "main_plots": "成长",
        "stage_division": "四阶段",
    }
    chapters = _make_chapters(60)
    result = assemble_outline(task_info, analysis, chapters)

    for i in range(1, 61):
        assert f"第{i:02d}章" in result


def test_assemble_basic_outline_separators():
    task_info = {
        "file_name": "test.txt",
        "word_count": 1000,
        "original_chapter_count": 5,
    }
    analysis = {
        "style_analysis": "s",
        "story_framework": "s",
        "char_network": "s",
        "world_settings": "s",
        "main_plots": "s",
        "stage_division": "s",
    }
    chapters = _make_chapters(60)
    result = assemble_outline(task_info, analysis, chapters)

    # Should have separators throughout
    separator_count = result.count(SEPARATOR)
    # 1 (header) + 6 (analysis sections) + 60 (chapters) = 67
    assert separator_count == 67


def test_assemble_basic_outline_analysis_sections():
    task_info = {
        "file_name": "novel.txt",
        "word_count": 80000,
        "original_chapter_count": 80,
    }
    analysis = {
        "style_analysis": "古典风格分析内容",
        "story_framework": "三幕结构内容",
        "char_network": "人物网络内容",
        "world_settings": "世界观内容",
        "main_plots": "主线内容",
        "stage_division": "阶段内容",
    }
    chapters = _make_chapters(60)
    result = assemble_outline(task_info, analysis, chapters)

    assert "风格特征分析" in result
    assert "古典风格分析内容" in result
    assert "故事框架" in result
    assert "三幕结构内容" in result
    assert "人物网络" in result
    assert "人物网络内容" in result
    assert "世界观要点" in result
    assert "世界观内容" in result
    assert "主线梳理" in result
    assert "主线内容" in result
    assert "阶段划分" in result
    assert "阶段内容" in result


def test_assemble_basic_outline_chapter_word_count():
    task_info = {
        "file_name": "count_test.txt",
        "word_count": 50000,
        "original_chapter_count": 10,
    }
    analysis = {k: "x" for k in ["style_analysis", "story_framework", "char_network",
                                   "world_settings", "main_plots", "stage_division"]}
    # Each chapter has 50 chars of content
    chapters = _make_chapters(60, content_len=50)
    result = assemble_outline(task_info, analysis, chapters)

    # output_word_count = 60 * 50 = 3000
    assert "3000" in result


def test_assemble_chapters_sorted_by_number():
    task_info = {
        "file_name": "sort_test.txt",
        "word_count": 10000,
        "original_chapter_count": 3,
    }
    analysis = {k: "x" for k in ["style_analysis", "story_framework", "char_network",
                                   "world_settings", "main_plots", "stage_division"]}
    # Provide chapters in reverse order
    chapters = list(reversed(_make_chapters(60)))
    result = assemble_outline(task_info, analysis, chapters)

    # Find positions of chapter headings
    pos_01 = result.index("第01章")
    pos_60 = result.index("第60章")
    assert pos_01 < pos_60


# ---------------------------------------------------------------------------
# test_assemble_missing_analysis
# ---------------------------------------------------------------------------

def test_assemble_missing_analysis_none_fields():
    task_info = {
        "file_name": "partial.txt",
        "word_count": 20000,
        "original_chapter_count": None,
    }
    analysis = {
        "style_analysis": None,
        "story_framework": None,
        "char_network": None,
        "world_settings": None,
        "main_plots": None,
        "stage_division": None,
    }
    chapters = _make_chapters(60)
    result = assemble_outline(task_info, analysis, chapters)

    # None analysis fields -> placeholder text
    assert result.count("（分析未生成）") >= 6


def test_assemble_missing_analysis_none_chapter_count():
    task_info = {
        "file_name": "no_chapters.txt",
        "word_count": 5000,
        "original_chapter_count": None,
    }
    analysis = {k: "content" for k in ["style_analysis", "story_framework", "char_network",
                                        "world_settings", "main_plots", "stage_division"]}
    chapters = _make_chapters(60)
    result = assemble_outline(task_info, analysis, chapters)

    assert "无章节标识" in result


def test_assemble_missing_analysis_chapter_content_none():
    task_info = {
        "file_name": "missing_ch.txt",
        "word_count": 3000,
        "original_chapter_count": 5,
    }
    analysis = {k: "x" for k in ["style_analysis", "story_framework", "char_network",
                                   "world_settings", "main_plots", "stage_division"]}
    # Some chapters have no content key
    chapters = [{"chapter": i, "title": f"章{i}"} for i in range(1, 61)]
    result = assemble_outline(task_info, analysis, chapters)

    # Chapters with missing content -> "（分析未生成）"
    assert "（分析未生成）" in result


def test_assemble_file_name_txt_stripped():
    task_info = {
        "file_name": "myfile.txt",
        "word_count": 1000,
        "original_chapter_count": 1,
    }
    analysis = {k: "x" for k in ["style_analysis", "story_framework", "char_network",
                                   "world_settings", "main_plots", "stage_division"]}
    chapters = _make_chapters(60)
    result = assemble_outline(task_info, analysis, chapters)

    lines = result.split("\n")
    assert lines[0] == "myfile"
