from __future__ import annotations


SAFETY_SKILL = "SafetySkill"
PROBLEM_EXPLORATION_SKILL = "ProblemExplorationSkill"
AUTOMATIC_THOUGHT_SKILL = "AutomaticThoughtIdentificationSkill"
SOCRATIC_QUESTIONING_SKILL = "SocraticQuestioningSkill"
COGNITIVE_REFRAMING_SKILL = "CognitiveReframingSkill"
BEHAVIORAL_ACTIVATION_SKILL = "BehavioralActivationSkill"


SKILL_GUIDANCE = {
    SAFETY_SKILL: "不做 CBT 探索，直接引导现实求助。",
    PROBLEM_EXPLORATION_SKILL: "先接住情绪，再问最近哪件具体事情让这种感觉最明显。",
    AUTOMATIC_THOUGHT_SKILL: "围绕具体事情，轻轻询问当时心里最先冒出来的念头。",
    SOCRATIC_QUESTIONING_SKILL: "不反驳老人，用一个具体问题帮助老人看到想法未必完全成立；不要继续收集更多恐惧事件。",
    COGNITIVE_REFRAMING_SKILL: "基于已有材料，点出越关注越害怕的循环，给出温和、现实、不强行正能量的另一种说法。",
    BEHAVIORAL_ACTIVATION_SKILL: "只在孤独、低落、退缩是主要问题时，提出一个很小、可执行且贴合当前困扰的活动。",
}
