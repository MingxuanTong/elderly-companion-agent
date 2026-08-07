from __future__ import annotations


STAGES = [
    "mood",
    "problem",
    "situation",
    "thought",
    "thought_belief",
    "emotion",
    "emotion_intensity",
    "behavior",
    "reflection",
    "quiz_situation",
    "quiz_thought",
    "quiz_emotion",
    "quiz_behavior",
    "goal_area",
    "goal_specific",
    "goal_confirm",
    "completed",
]

TRANSITIONS = {
    "mood": {"mood", "problem"},
    "problem": {"problem", "situation"},
    "situation": {"situation", "thought"},
    "thought": {"thought", "thought_belief"},
    "thought_belief": {"thought_belief", "emotion"},
    "emotion": {"emotion", "emotion_intensity"},
    "emotion_intensity": {"emotion_intensity", "behavior"},
    "behavior": {"behavior", "reflection"},
    "reflection": {"reflection", "quiz_situation"},
    "quiz_situation": {"quiz_situation", "quiz_thought"},
    "quiz_thought": {"quiz_thought", "quiz_emotion"},
    "quiz_emotion": {"quiz_emotion", "quiz_behavior"},
    "quiz_behavior": {"quiz_behavior", "goal_area"},
    "goal_area": {"goal_area", "goal_specific"},
    "goal_specific": {"goal_specific", "goal_confirm"},
    "goal_confirm": {"goal_specific", "goal_confirm", "completed"},
    "completed": set(),
}

STAGE_PHASE = {
    "mood": "心境检查",
    "problem": "我的困扰",
    "situation": "情境",
    "thought": "想法",
    "thought_belief": "想法",
    "emotion": "情绪",
    "emotion_intensity": "情绪",
    "behavior": "行为",
    "reflection": "认知行为模型",
    "quiz_situation": "概念练习",
    "quiz_thought": "概念练习",
    "quiz_emotion": "概念练习",
    "quiz_behavior": "概念练习",
    "goal_area": "练习目标",
    "goal_specific": "练习目标",
    "goal_confirm": "练习目标",
    "completed": "课程已完成",
}

STAGE_GUIDANCE = {
    "mood": "校验后的 1—10 心境分数已提供。自然回应分数，然后询问最近一件具体困扰。",
    "problem": "识别一件具体困扰；多件时请用户选择一件，无明确事件时继续追问。",
    "situation": "收集可观察的时间、地点、人物和发生的事情，不把推测当成情境。",
    "thought": "收集当时脑中出现的解释、判断、预测或一句内心话。",
    "thought_belief": "校验后的 0—10 相信程度已提供；解释想法是对事件的解读，再询问情绪。",
    "emotion": "收集具体情绪词；不知道时用紧张、难过、担心、生气、孤独等帮助命名。",
    "emotion_intensity": "校验后的 0—10 强度已提供；简短回应后询问当时做了什么或回避了什么。",
    "behavior": "收集具体动作、没有做的事或回避行为。",
    "reflection": "用已有原文纯文本总结情境、想法、情绪、行为及分数，再邀请用户分享新理解。",
    "quiz_situation": "判断回答是否覆盖：别人和我说话或打招呼时，我没有想到合适的话。",
    "quiz_thought": "判断回答是否覆盖：不回应会显得不礼貌或没兴趣聊天，并可能影响关系。",
    "quiz_emotion": "正确情绪是紧张。",
    "quiz_behavior": "正确行为是拼命想和人说话；反馈后转入练习目标。",
    "goal_area": "询问全部课程结束后，生活中希望改善的方面。",
    "goal_specific": "把改善方向变成一至五条具体、可执行的练习目标，并请用户确认。",
    "goal_confirm": "用户确认时定稿并布置四要素日记；要修改时回到具体目标继续讨论。",
}

INITIAL_MESSAGE = (
    "你好，欢迎来到第 1 课“认知行为三角”。整套课程共有 8 课，围绕认知调整和行为练习展开。"
    "本课程用于学习与课堂研究，不代替心理治疗、医疗诊断或紧急救援。\n\n"
    "开始前，请用 1—10 分评价自己上周的整体状态：1 分代表非常糟糕，10 分代表非常好。"
)

STATIC_ATTACHMENTS = {
    "course_overview": {
        "kind": "image",
        "src": "/cbt-course-assets/lesson_1/course-overview.svg",
        "alt": "八次课程内容总览",
        "caption": "八次课程内容总览",
    },
    "thought_example": {
        "kind": "image",
        "src": "/cbt-course-assets/lesson_1/thought-example.svg",
        "alt": "情境与想法的区分示例",
        "caption": "想法是我们对事情的即时解读。",
    },
    "emotion_vocabulary": {
        "kind": "image",
        "src": "/cbt-course-assets/lesson_1/emotion-vocabulary.svg",
        "alt": "常见消极情绪词汇",
        "caption": "一时找不到合适的词时，可以参考这些感受。",
    },
    "practice_scenario": {
        "kind": "image",
        "src": "/cbt-course-assets/lesson_1/practice-scenario.svg",
        "alt": "认知行为四要素练习材料",
        "caption": "请依次找出情境、想法、情绪和行为。",
    },
    "practice_answers": {
        "kind": "image",
        "src": "/cbt-course-assets/lesson_1/practice-answers.svg",
        "alt": "认知行为四要素练习答案",
        "caption": "四要素答案回顾",
    },
}

STAGE_ATTACHMENT_KEYS = {
    "thought_belief": {None, "thought_example"},
    "emotion_intensity": {None, "emotion_vocabulary"},
    "reflection": {None, "practice_scenario"},
    "quiz_behavior": {None, "practice_answers"},
}
