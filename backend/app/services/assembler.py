"""TXT assembler service — produces the final download-mode outline."""
from __future__ import annotations

SEPARATOR = "────────"


def assemble_outline(task_info: dict, analysis: dict, chapters: list[dict]) -> str:
    """Assemble the final TXT outline.

    task_info: {file_name, word_count, original_chapter_count}
    analysis:  {style_analysis, story_framework, char_network,
                world_settings, main_plots, stage_division}
    chapters:  [{chapter, title, content}] sorted by chapter number
    """
    file_name = task_info["file_name"].replace(".txt", "")
    original_count = task_info["original_chapter_count"]
    original_count_str = str(original_count) if original_count is not None else "无章节标识"
    output_word_count = sum(len(ch.get("content", "")) for ch in chapters)

    lines = [
        file_name,
        f"原始总字数 / 原始章节数：{task_info['word_count']} / {original_count_str}",
        f"当前总字数 / 当前章节数：{output_word_count} / 60",
        SEPARATOR,
    ]

    section_map = [
        ("风格特征分析", analysis.get("style_analysis")),
        ("故事框架", analysis.get("story_framework")),
        ("人物网络", analysis.get("char_network")),
        ("世界观要点", analysis.get("world_settings")),
        ("主线梳理", analysis.get("main_plots")),
        ("阶段划分", analysis.get("stage_division")),
    ]
    for title, content in section_map:
        lines.append(title)
        lines.append(content if content else "（分析未生成）")
        lines.append(SEPARATOR)

    for ch in sorted(chapters, key=lambda c: c["chapter"]):
        lines.append(f"第{ch['chapter']:02d}章 {ch.get('title', '')}")
        lines.append(ch.get("content", "（分析未生成）"))
        lines.append(SEPARATOR)

    return "\n".join(lines)
