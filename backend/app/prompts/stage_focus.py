"""Per-stage focus lines for the four-tier quality rubric.

Each constant is one Chinese sentence appended to its stage's system
prompt right after the full rubric. The line tells the model which
tier(s) its stage primarily contributes to, so the rubric's abstract
criteria map onto concrete pipeline responsibilities.
"""
from __future__ import annotations

STAGE_B_FOCUS: str = (
    "你提取的节点卡是 70/80 档的源头——"
    "把人物行为、动机、关键转折准确捕捉,后续 stage 才有「立得起来」的素材。"
)

STAGE_C_FOCUS: str = (
    "你产出的人物档案与世界观决定 80 档(人物棱角、声音指纹、世界观自洽)。"
    "trait 字段必须给每人一个独有的「让人略感不适或意外的一面」,不可雷同。"
)

STAGE_D_FOCUS: str = (
    "你产出的 60 章节拍决定 70 档(因果链、伏笔、节奏)与 80 档(主题埋藏)。"
    "每章 beat 之间必须能用「因为前一章 X,所以本章 Y」串起;"
    "伏笔必须在 ±3 章内有回收节点。"
)

STAGE_E_FOCUS: str = (
    "你产出的正文必须同时扛 60(去 AI 味)、80(细节服务功能)、90(留白/比喻/腔调)。"
    "Stage E 是用户能直接读到的层——前面 stage 的所有铺垫,最终都要在你笔下兑现。"
)
