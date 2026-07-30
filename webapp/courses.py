from __future__ import annotations

import copy
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict


LESSON_1_ID = "lesson-1"
LESSON_1_VERSION = "1.0-xmind-2023-10-18"


COURSE_CATALOG = [
    {
        "id": LESSON_1_ID,
        "number": 1,
        "title": "认知行为三角",
        "summary": "认识情境、想法、情绪和行为，完成一次个人案例梳理。",
        "practice": "区分四要素 · 建立练习目标",
        "available": True,
        "duration": "约 25 分钟",
    },
    {
        "id": "lesson-2",
        "number": 2,
        "title": "捕捉我的思维",
        "summary": "识别自动思维，学习记录三栏表。",
        "practice": "识别自动思维 · 三栏表",
        "available": False,
        "duration": "待接入",
    },
    {
        "id": "lesson-3",
        "number": 3,
        "title": "识别歪曲思维",
        "summary": "认识常见的思维偏差，并在自己的记录中辨认它们。",
        "practice": "识别被歪曲的想法",
        "available": False,
        "duration": "待接入",
    },
    {
        "id": "lesson-4",
        "number": 4,
        "title": "相反行为",
        "summary": "理解情绪推动的行为，并练习选择不同的回应。",
        "practice": "学习相反行为",
        "available": False,
        "duration": "待接入",
    },
    {
        "id": "lesson-5",
        "number": 5,
        "title": "行为改变（二选一）",
        "summary": "根据需要选择行为激活或行为暴露。",
        "practice": "行为激活 / 行为暴露",
        "available": False,
        "duration": "待接入",
    },
    {
        "id": "lesson-6",
        "number": 6,
        "title": "修正我的思维",
        "summary": "用苏格拉底提问检查想法，并继续练习三栏表。",
        "practice": "苏格拉底提问 · 三栏表",
        "available": False,
        "duration": "待接入",
    },
    {
        "id": "lesson-7",
        "number": 7,
        "title": "身心调节（二选一）",
        "summary": "根据需要选择睡眠训练或放松训练。",
        "practice": "睡眠 / 放松训练",
        "available": False,
        "duration": "待接入",
    },
    {
        "id": "lesson-8",
        "number": 8,
        "title": "预防复发",
        "summary": "回顾练习进展，制定可以继续使用的预防复发计划。",
        "practice": "回顾进展 · 制定计划",
        "available": False,
        "duration": "待接入",
    },
]


STEP_ORDER = [
    "welcome",
    "mood",
    "problem",
    "situation",
    "thought",
    "thought_belief",
    "thought_material_ack",
    "emotion",
    "emotion_intensity",
    "emotion_material_ack",
    "behavior",
    "model_ack",
    "reflection",
    "practice_material_ack",
    "quiz_situation",
    "quiz_thought",
    "quiz_emotion",
    "quiz_behavior",
    "quiz_summary_ack",
    "goal",
    "complete",
]


STEP_PHASE = {
    "welcome": ("课程导入", 1),
    "mood": ("心境检查", 1),
    "problem": ("我的案例", 2),
    "situation": ("我的案例", 2),
    "thought": ("我的案例", 2),
    "thought_belief": ("我的案例", 2),
    "thought_material_ack": ("我的案例", 2),
    "emotion": ("我的案例", 2),
    "emotion_intensity": ("我的案例", 2),
    "emotion_material_ack": ("我的案例", 2),
    "behavior": ("我的案例", 2),
    "model_ack": ("认知行为模型", 3),
    "reflection": ("认知行为模型", 3),
    "practice_material_ack": ("概念练习", 4),
    "quiz_situation": ("概念练习", 4),
    "quiz_thought": ("概念练习", 4),
    "quiz_emotion": ("概念练习", 4),
    "quiz_behavior": ("概念练习", 4),
    "quiz_summary_ack": ("概念练习", 4),
    "goal": ("目标与课后练习", 5),
    "complete": ("已完成", 5),
}


MATERIALS = {
    "welcome": {
        "src": "/static/course/lesson-1/course-overview.png",
        "alt": "八次 CBT 课程内容总览",
        "caption": "课程总览：本课程共 8 课，第 1 课先学习认知行为三角。",
    },
    "thought_material_ack": {
        "src": "/static/course/lesson-1/thought-example.png",
        "alt": "情境与想法示例",
        "caption": "想法是我们对事情的即时解读，常常可以写成“我觉得……”或“我认为……”。",
    },
    "emotion_material_ack": {
        "src": "/static/course/lesson-1/emotion-vocabulary.png",
        "alt": "消极情绪词汇表",
        "caption": "如果一时找不到合适的词，可以从图中选一个最接近的感受。",
    },
    "practice_material_ack": {
        "src": "/static/course/lesson-1/practice-scenario.png",
        "alt": "认知行为四要素练习材料",
        "caption": "请阅读这段材料，接下来依次找出其中的情境、想法、情绪和行为。",
    },
    "quiz_summary_ack": {
        "src": "/static/course/lesson-1/practice-answers.png",
        "alt": "认知行为四要素练习答案汇总",
        "caption": "对照答案再看一次四个要素之间的区别。",
    },
}


INPUT_TYPES = {
    "welcome": "ack",
    "mood": "scale-1-10",
    "thought_belief": "scale-0-10",
    "thought_material_ack": "ack",
    "emotion_intensity": "scale-0-10",
    "emotion_material_ack": "ack",
    "model_ack": "ack",
    "practice_material_ack": "ack",
    "quiz_summary_ack": "ack",
    "complete": "none",
}


PLACEHOLDERS = {
    "problem": "请描述最近一件具体困扰你的事……",
    "situation": "当时在哪里、和谁、发生了什么？",
    "thought": "那一刻脑中最先出现了什么想法？",
    "emotion": "例如：紧张、难过、担心、生气……",
    "behavior": "当时你做了什么，或刻意没有做什么？",
    "reflection": "你现在有什么新的理解或感受？",
    "quiz_situation": "写出材料中描述“情境”的部分……",
    "quiz_thought": "写出材料中描述“想法”的部分……",
    "quiz_emotion": "写出材料中描述“情绪”的部分……",
    "quiz_behavior": "写出材料中描述“行为”的部分……",
    "goal": "完成全部课程后，你希望生活中的什么有所改善？",
}


INITIAL_MESSAGE = (
    "你好，欢迎来到 CBT 数字练习课程。整套课程共有 8 课，围绕理解想法与调整行动逐步展开。"
    "第 1 课会带你认识认知行为三角，并用“情境、想法、情绪、行为”梳理一件真实的小困扰。"
    "这是一项课堂学习与研究工具，不代替心理治疗、医疗诊断或紧急救援。准备好后，我们就开始。"
)


@dataclass(frozen=True)
class CourseTurnResult:
    reply: str
    state: Dict[str, Any]
    trace: Dict[str, Any]


def course_by_id(lesson_id: str) -> Dict[str, Any] | None:
    return next((course for course in COURSE_CATALOG if course["id"] == lesson_id), None)


def require_available_course(lesson_id: str) -> Dict[str, Any]:
    course = course_by_id(lesson_id)
    if course is None:
        raise ValueError("课程不存在。")
    if not course["available"]:
        raise ValueError("这节课尚未开放。")
    return course


def new_course_state(lesson_id: str) -> Dict[str, Any]:
    require_available_course(lesson_id)
    if lesson_id != LESSON_1_ID:
        raise ValueError("这节课尚未接入学习流程。")
    return {
        "lesson_id": LESSON_1_ID,
        "lesson_version": LESSON_1_VERSION,
        "step": "welcome",
        "answers": {},
        "quiz_results": {},
        "completed": False,
    }


def course_definition_sha256() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def course_payload(state: Dict[str, Any] | None) -> Dict[str, Any]:
    if not state:
        return {}
    step = str(state.get("step", "welcome"))
    index = STEP_ORDER.index(step) if step in STEP_ORDER else 0
    phase, phase_number = STEP_PHASE.get(step, ("课程学习", 1))
    answers = dict(state.get("answers") or {})
    return {
        "lesson": course_by_id(str(state.get("lesson_id"))) or course_by_id(LESSON_1_ID),
        "lesson_version": state.get("lesson_version"),
        "current_step": step,
        "phase": phase,
        "phase_number": phase_number,
        "progress_percent": round(index / (len(STEP_ORDER) - 1) * 100),
        "input_type": INPUT_TYPES.get(step, "text"),
        "placeholder": PLACEHOLDERS.get(step, "请输入你的回答……"),
        "material": MATERIALS.get(step),
        "show_formulation": step in {"model_ack", "reflection", "practice_material_ack"} or state.get("completed", False),
        "formulation": {
            "situation": answers.get("situation", ""),
            "thought": answers.get("thought", ""),
            "thought_belief": answers.get("thought_belief"),
            "emotion": answers.get("emotion", ""),
            "emotion_intensity": answers.get("emotion_intensity"),
            "behavior": answers.get("behavior", ""),
        },
        "quiz_results": dict(state.get("quiz_results") or {}),
        "completed": bool(state.get("completed")),
    }


def _parse_scale(content: str, minimum: int, maximum: int) -> int | None:
    match = re.search(r"\d+", content)
    if not match:
        return None
    value = int(match.group())
    return value if minimum <= value <= maximum else None


def _normalized(content: str) -> str:
    return re.sub(r"[\s，。！？、；：,.!?;:\"“”'（）()]+", "", content).lower()


def _quiz_correct(kind: str, content: str) -> bool:
    text = _normalized(content)
    if kind == "situation":
        return "别人" in text and ("说话" in text or "打招呼" in text) and (
            "没有想到" in text or "没想到" in text or "想不到" in text
        )
    if kind == "thought":
        return ("不礼貌" in text or "没有兴趣" in text) and ("关系" in text or "觉得" in text)
    if kind == "emotion":
        return "紧张" in text
    if kind == "behavior":
        return "说话" in text and ("拼命" in text or "不停" in text or "努力" in text)
    return False


def _trace(step_from: str, step_to: str, **extra: Any) -> Dict[str, Any]:
    return {
        "implementation": "structured_cbt_course",
        "lesson_id": LESSON_1_ID,
        "lesson_version": LESSON_1_VERSION,
        "step_from": step_from,
        "step_to": step_to,
        **extra,
    }


def process_course_answer(state: Dict[str, Any], content: str) -> CourseTurnResult:
    next_state = copy.deepcopy(state)
    step = str(next_state.get("step", "welcome"))
    answers = next_state.setdefault("answers", {})
    quiz_results = next_state.setdefault("quiz_results", {})

    if next_state.get("lesson_id") != LESSON_1_ID:
        raise ValueError("当前课程状态无法识别。")
    if next_state.get("completed") or step == "complete":
        raise ValueError("本节课程已经完成。")

    if step == "welcome":
        next_state["step"] = "mood"
        reply = "开始之前，先大致看看你上周过得怎么样。请用 1—10 分评价整体状态：1 分代表非常糟糕，10 分代表非常好。"

    elif step == "mood":
        score = _parse_scale(content, 1, 10)
        if score is None:
            return CourseTurnResult(
                reply="请从 1—10 中选择一个分数，1 分代表非常糟糕，10 分代表非常好。",
                state=next_state,
                trace=_trace(step, step, validation="retry"),
            )
        answers["mood_score"] = score
        next_state["step"] = "problem"
        if score <= 3:
            opening = "听起来上周确实很不容易。谢谢你愿意从这个分数开始，我们会慢慢来。"
        elif score <= 6:
            opening = "谢谢你告诉我。看来上周有好有坏，我们可以从一件最想理清的事开始。"
        else:
            opening = "听起来上周整体状态不错。我们也可以从一个小困扰开始练习。"
        reply = opening + " 最近发生过哪一件让你困扰的事？请尽量说清人物、时间和发生了什么。"

    elif step == "problem":
        answers["problem"] = content
        next_state["step"] = "situation"
        reply = (
            "谢谢你把这件事说出来。我们先只看客观发生的部分，也就是“情境”：当时在哪里、和谁、发生了什么，"
            "先不加入猜测和评价。你的情境是什么？"
        )

    elif step == "situation":
        answers["situation"] = content
        next_state["step"] = "thought"
        reply = "很好，我们已经抓住了事情发生的情境。回到那一刻，你脑中最先冒出的那句话或判断是什么？"

    elif step == "thought":
        answers["thought"] = content
        next_state["step"] = "thought_belief"
        reply = "谢谢你把这个想法捕捉下来。你当时对它有多相信？请用 0—10 分表示：0 分完全不相信，10 分完全相信。"

    elif step == "thought_belief":
        score = _parse_scale(content, 0, 10)
        if score is None:
            return CourseTurnResult(
                reply="请从 0—10 中选择一个分数，0 分代表完全不相信，10 分代表完全相信。",
                state=next_state,
                trace=_trace(step, step, validation="retry"),
            )
        answers["thought_belief"] = score
        next_state["step"] = "thought_material_ack"
        reply = (
            "记录好了。想法也常被叫作“自动思维”，它是我们对事情的即时解读，不一定等同于已经确认的事实。"
            "请看下面的示例，读完后继续。"
        )

    elif step == "thought_material_ack":
        next_state["step"] = "emotion"
        reply = "现在回到你的案例：当你有这个想法时，最明显的情绪是什么？可以写一个或几个具体的感受。"

    elif step == "emotion":
        answers["emotion"] = content
        next_state["step"] = "emotion_intensity"
        reply = "我知道了。那份情绪当时有多强烈？请用 0—10 分表示：0 分完全不强烈，10 分非常强烈。"

    elif step == "emotion_intensity":
        score = _parse_scale(content, 0, 10)
        if score is None:
            return CourseTurnResult(
                reply="请从 0—10 中选择一个分数，0 分代表完全不强烈，10 分代表非常强烈。",
                state=next_state,
                trace=_trace(step, step, validation="retry"),
            )
        answers["emotion_intensity"] = score
        next_state["step"] = "emotion_material_ack"
        reply = "谢谢你认真标出了强度。情绪是我们的主观感受；下面的词汇表可以帮助你以后更准确地为感受命名。"

    elif step == "emotion_material_ack":
        next_state["step"] = "behavior"
        reply = "最后看行为：在那种情绪下，你具体做了什么，或刻意没有做什么？"

    elif step == "behavior":
        answers["behavior"] = content
        next_state["step"] = "model_ack"
        reply = (
            "很好，你已经完成了自己的认知行为模型。情境触发我们的解读；想法、情绪和行为又会彼此影响。"
            "请看下面由你的回答组成的四要素图。"
        )

    elif step == "model_ack":
        next_state["step"] = "reflection"
        reply = (
            f"在“{answers.get('situation', '')}”这个情境中，你出现了“{answers.get('thought', '')}”的想法，"
            f"感到“{answers.get('emotion', '')}”，随后做了“{answers.get('behavior', '')}”。"
            "这样连起来看，你现在对这件事有没有新的理解或感受？"
        )

    elif step == "reflection":
        answers["reflection"] = content
        next_state["step"] = "practice_material_ack"
        reply = "谢谢你的回看。接下来用一个简短例子检验四个概念。请先读完材料，再依次作答。"

    elif step == "practice_material_ack":
        next_state["step"] = "quiz_situation"
        reply = "这段材料中，哪部分是在描述“情境”？请用自己的话写出来。"

    elif step == "quiz_situation":
        correct = _quiz_correct("situation", content)
        quiz_results["situation"] = {"answer": content, "correct": correct}
        next_state["step"] = "quiz_thought"
        feedback = (
            "答对了：情境是“别人和我说话或打招呼时，我没有想到合适的话”。"
            if correct
            else "这里的情境是“别人和我说话或打招呼时，我没有想到合适的话”。情境只描述具体发生了什么。"
        )
        reply = feedback + " 接着，哪部分是在描述“想法”？"

    elif step == "quiz_thought":
        correct = _quiz_correct("thought", content)
        quiz_results["thought"] = {"answer": content, "correct": correct}
        next_state["step"] = "quiz_emotion"
        feedback = (
            "答对了：关于“不回应会显得不礼貌、影响关系”的判断是想法。"
            if correct
            else "想法是“如果不回应，对方会觉得我不礼貌、没兴趣聊天，还会影响关系”。它是对情境的解读。"
        )
        reply = feedback + " 接着，哪部分是在描述“情绪”？"

    elif step == "quiz_emotion":
        correct = _quiz_correct("emotion", content)
        quiz_results["emotion"] = {"answer": content, "correct": correct}
        next_state["step"] = "quiz_behavior"
        feedback = "答对了：这里的情绪是“紧张”。" if correct else "这里的情绪是“我会感到紧张”，它描述的是主观感受。"
        reply = feedback + " 最后，哪部分是在描述“行为”？"

    elif step == "quiz_behavior":
        correct = _quiz_correct("behavior", content)
        quiz_results["behavior"] = {"answer": content, "correct": correct}
        next_state["step"] = "quiz_summary_ack"
        correct_count = sum(1 for result in quiz_results.values() if result.get("correct"))
        if correct_count == 4:
            reply = "四题全部正确！你已经能准确地区分情境、想法、情绪和行为。请对照答案表再快速回顾一次。"
        else:
            reply = (
                f"你答对了 {correct_count}/4 题。第一次接触时出现混淆很正常；"
                "重点是分清“发生了什么、我怎么理解、我有什么感受、我做了什么”。请对照答案表再看一次。"
            )

    elif step == "quiz_summary_ack":
        next_state["step"] = "goal"
        reply = "最后设定一个方向：完成全部课程后，你希望自己的生活中哪一部分有所改善？"

    elif step == "goal":
        answers["goal"] = content
        next_state["step"] = "complete"
        next_state["completed"] = True
        reply = (
            "好的，这会成为后续课程持续关注的目标。第 1 课完成了：你学习了认知行为模型，并用情境、想法、"
            "情绪和行为梳理了一个个人案例。课后可以选一天，用同样的四栏记录一件小事。下次见。"
        )

    else:
        raise ValueError("当前课程步骤无法识别。")

    return CourseTurnResult(
        reply=reply,
        state=next_state,
        trace=_trace(step, str(next_state["step"]), completed=bool(next_state.get("completed"))),
    )
