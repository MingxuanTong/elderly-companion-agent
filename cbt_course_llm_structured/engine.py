from __future__ import annotations

import copy
import re
from typing import Any

from cbt_course_llm_structured.agent import StructuredCourseAgent
from cbt_course_llm_structured.catalog import LESSON_1_ID, LESSON_1_VERSION, course_by_id, require_available_course
from cbt_course_llm_structured.lesson_1 import (
    STAGES,
    STAGE_ATTACHMENT_KEYS,
    STAGE_PHASE,
    STATIC_ATTACHMENTS,
    TRANSITIONS,
)
from cbt_course_llm_structured.schemas import TurnResult


SCORE_RANGES = {"mood": (1, 10), "thought_belief": (0, 10), "emotion_intensity": (0, 10)}
TEXT_FIELDS = {
    "problem": "problem",
    "situation": "situation",
    "thought": "thought",
    "emotion": "emotion",
    "behavior": "behavior",
    "reflection": "reflection",
    "goal_area": "goal_area",
}
QUIZ_STAGES = {"quiz_situation", "quiz_thought", "quiz_emotion", "quiz_behavior"}


def new_course_state(lesson_id: str) -> dict[str, Any]:
    require_available_course(lesson_id)
    return {
        "implementation": "cbt_course_llm_structured",
        "lesson_id": lesson_id,
        "lesson_version": LESSON_1_VERSION,
        "stage": "mood",
        "answers": {},
        "quiz_results": {},
        "goals": [],
        "completed": False,
    }


def course_payload(state: dict[str, Any] | None) -> dict[str, Any]:
    if not state:
        return {}
    stage = str(state.get("stage") or state.get("step") or "mood")
    completed = bool(state.get("completed"))
    if completed:
        progress = 100
    elif stage in STAGES:
        progress = round(STAGES.index(stage) / (len(STAGES) - 1) * 100)
    else:
        progress = 0
    answers = dict(state.get("answers") or {})
    lesson_id = str(state.get("lesson_id") or LESSON_1_ID)
    return {
        "lesson": course_by_id(lesson_id) or course_by_id(LESSON_1_ID),
        "lesson_version": state.get("lesson_version"),
        "current_step": stage,
        "phase": STAGE_PHASE.get(stage, "课程记录"),
        "progress_percent": progress,
        "completed": completed,
        "formulation": {
            "situation": answers.get("situation", ""),
            "thought": answers.get("thought", ""),
            "thought_belief": answers.get("thought_belief"),
            "emotion": answers.get("emotion", ""),
            "emotion_intensity": answers.get("emotion_intensity"),
            "behavior": answers.get("behavior", ""),
        },
        "quiz_results": dict(state.get("quiz_results") or {}),
    }


def _single_score(content: str, minimum: int, maximum: int) -> int | None:
    values = re.findall(r"\d+", content)
    if len(values) != 1:
        return None
    value = int(values[0])
    return value if minimum <= value <= maximum else None


class StructuredCourseEngine:
    def __init__(self, *, agent: StructuredCourseAgent | None = None):
        self.agent = agent

    def process(self, state: dict[str, Any], content: str) -> TurnResult:
        next_state = copy.deepcopy(state)
        if next_state.get("implementation") != "cbt_course_llm_structured":
            raise ValueError("该课程状态不属于结构化 LLM 实现。")
        stage = str(next_state.get("stage"))
        if stage == "completed" or next_state.get("completed"):
            raise ValueError("本课已经完成，仅支持查看。")
        if stage not in TRANSITIONS:
            raise ValueError("当前课程阶段无法识别。")

        score = None
        if stage in SCORE_RANGES:
            minimum, maximum = SCORE_RANGES[stage]
            score = _single_score(content, minimum, maximum)
            if score is None:
                return TurnResult(
                    reply=f"请只回复一个 {minimum}—{maximum} 之间的分数。",
                    state=next_state,
                    trace={
                        "implementation": "cbt_course_llm_structured",
                        "stage_from": stage,
                        "stage_to": stage,
                        "validation": "retry",
                    },
                )
            next_state.setdefault("answers", {})[stage] = score

        allowed_next = sorted(TRANSITIONS[stage])
        allowed_attachments = sorted(key for key in STAGE_ATTACHMENT_KEYS.get(stage, {None}) if key)
        relevant_answers = dict(next_state.get("answers") or {})
        relevant_state = {
            "answers": relevant_answers,
            "quiz_results": dict(next_state.get("quiz_results") or {}),
            "goals": list(next_state.get("goals") or []),
        }
        if score is not None:
            relevant_state["validated_score"] = score
        if self.agent is None:
            self.agent = StructuredCourseAgent()
        result = self.agent.decide(
            stage=stage,
            allowed_next_stages=allowed_next,
            allowed_attachment_keys=allowed_attachments,
            content=content,
            relevant_state=relevant_state,
        )
        decision = result.decision
        if decision.next_stage not in TRANSITIONS[stage]:
            raise ValueError("模型选择了不合法的下一课程阶段。")
        if decision.answer_status == "retry" and decision.next_stage != stage:
            raise ValueError("模型在要求重试时不能推进课程阶段。")
        if decision.course_completed != (decision.next_stage == "completed"):
            raise ValueError("模型完成标记与下一阶段不一致。")
        if decision.attachment_key not in STAGE_ATTACHMENT_KEYS.get(stage, {None}):
            raise ValueError("模型选择了当前阶段不允许的课程材料。")
        if stage in QUIZ_STAGES and decision.quiz_correct is None:
            raise ValueError("模型没有返回概念练习判定。")

        if decision.answer_status == "accepted":
            extracted = decision.extracted_text.strip() or content.strip()
            field = TEXT_FIELDS.get(stage)
            if field:
                next_state.setdefault("answers", {})[field] = extracted
            if stage in QUIZ_STAGES:
                next_state.setdefault("quiz_results", {})[stage.removeprefix("quiz_")] = {
                    "answer": content.strip(),
                    "correct": bool(decision.quiz_correct),
                }
            if stage in {"goal_specific", "goal_confirm"} and decision.goals:
                next_state["goals"] = [goal.strip() for goal in decision.goals if goal.strip()][:5]

        next_state["stage"] = decision.next_stage
        next_state["completed"] = decision.next_stage == "completed"
        attachment = dict(STATIC_ATTACHMENTS[decision.attachment_key]) if decision.attachment_key else {}
        return TurnResult(
            reply=decision.reply.strip(),
            state=next_state,
            trace={
                "implementation": "cbt_course_llm_structured",
                "lesson_id": LESSON_1_ID,
                "lesson_version": LESSON_1_VERSION,
                "stage_from": stage,
                "stage_to": decision.next_stage,
                "answer_status": decision.answer_status,
                "completed": next_state["completed"],
                "attachment_key": decision.attachment_key,
            },
            attachment=attachment,
            completion=result.completion,
        )
