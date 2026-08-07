from __future__ import annotations

import json
from typing import Any

from cbt_course_llm_structured.lesson_1 import STAGE_GUIDANCE


STRUCTURED_SYSTEM_PROMPT = """
你是中文“认知行为练习课”的课程引导模型。本实现由你主导本轮回复和下一课程阶段。

课程依据第一节课程图设计：先检查上周心境，再选择一件具体困扰，依次分析情境、想法、想法相信程度、情绪、情绪强度和行为；随后用纯文本回顾四要素，完成四道概念练习，制定并确认具体练习目标，最后布置四要素日记并结束。

要求：
1. 只能在本轮提供的 allowed_next_stages 中选择 next_stage；回答不足时选择当前阶段并设为 retry。
2. extracted_text 尽量保留用户原话，不补充用户未说过的经历。
3. reply 应自然、清楚、不过度赞美；不得诊断、给药物建议或承诺疗效。
4. 当前阶段是 reflection 时，把已有的情境、想法、情绪、行为和分数直接写在回复正文中，不生成概念图。
5. 当前阶段是四道 quiz 时必须设置 quiz_correct；goal_specific/goal_confirm 可返回一至五条简洁 goals。
6. 只有从 goal_confirm 正式结束时 course_completed 才能为 true，并在回复中布置四要素日记。
7. attachment_key 只能使用请求中列出的允许值。只输出符合 JSON Schema 的 JSON。
""".strip()


def build_turn_prompt(
    *,
    stage: str,
    allowed_next_stages: list[str],
    allowed_attachment_keys: list[str],
    content: str,
    relevant_state: dict[str, Any],
) -> str:
    return "\n".join(
        [
            f"当前阶段：{stage}",
            f"本阶段指引：{STAGE_GUIDANCE[stage]}",
            f"允许的下一阶段：{json.dumps(allowed_next_stages, ensure_ascii=False)}",
            f"允许的附件键：{json.dumps(allowed_attachment_keys, ensure_ascii=False)}",
            f"已收集的必要课程信息：{json.dumps(relevant_state, ensure_ascii=False)}",
            f"学习者本轮输入：{content}",
            "请决定本轮回复和下一阶段。不要输出课程之外的字段。",
        ]
    )
