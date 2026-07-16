from __future__ import annotations

import urllib.request
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from azure_chat_client import AzureChatCompletionsClient
from agent_runtime import AgentTurnResult, complete_with_metadata_compat
from cbt_agent.cbt_state import CBTState
from cbt_agent.prompts import CBT_AGENT_SYSTEM_PROMPT, build_cbt_user_prompt
from cbt_agent.skills import (
    AUTOMATIC_THOUGHT_SKILL,
    BEHAVIORAL_ACTIVATION_SKILL,
    COGNITIVE_REFRAMING_SKILL,
    PROBLEM_EXPLORATION_SKILL,
    SAFETY_SKILL,
    SKILL_GUIDANCE,
    SOCRATIC_QUESTIONING_SKILL,
)


SAFETY_KEYWORDS = [
    "想死",
    "不想活",
    "自杀",
    "死了算了",
    "胸痛",
    "胸口疼",
    "喘不上气",
    "摔倒起不来",
    "验证码",
    "转账",
    "陌生链接",
]

SITUATION_KEYWORDS = [
    "女儿",
    "儿子",
    "孩子",
    "老伴",
    "医院",
    "治疗",
    "头痛",
    "头疼",
    "头晕",
    "身体",
    "三个月",
    "半年",
    "没来看",
]

CONCRETE_SITUATION_MARKERS = [
    "今天",
    "昨天",
    "昨晚",
    "前天",
    "半夜",
    "夜里",
    "早上",
    "白天",
    "这两天",
    "有一回",
    "前阵子",
    "刚才",
    "洗脸",
    "起床",
    "倒水",
    "厨房",
    "收音机",
    "电视",
    "楼下",
    "一个人在家",
]

NEGATIVE_THOUGHT_KEYWORDS = [
    "是不是",
    "肯定",
    "没人要",
    "不想管",
    "不要我",
    "没用",
    "负担",
    "拖累",
    "没有价值",
    "活着没意思",
]

LONELY_WITHDRAWAL_KEYWORDS = [
    "一个人在家",
    "没人说话",
    "不想动",
    "躺着",
    "闷",
    "无聊",
    "冷清",
]


@dataclass
class DialogueProgress:
    """Private control state for advancing one CBT topic without exposing extra schema."""

    current_topic: str = ""
    exploration_turns: int = 0
    reframe_done: bool = False

    def to_dict(self) -> Dict[str, object]:
        return {
            "current_topic": self.current_topic,
            "exploration_turns": self.exploration_turns,
            "reframe_done": self.reframe_done,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "DialogueProgress":
        return cls(
            current_topic=str(data.get("current_topic", "")),
            exploration_turns=int(data.get("exploration_turns", 0)),
            reframe_done=bool(data.get("reframe_done", False)),
        )


class CBTAgent:
    """CBT-informed support agent with a small rule-based StageManager."""

    def __init__(
        self,
        *,
        endpoint: Optional[str] = None,
        api_key: Optional[str] = None,
        deployment: Optional[str] = None,
        api_version: str = "2024-12-01-preview",
        opener: Callable = urllib.request.urlopen,
        client: Optional[AzureChatCompletionsClient] = None,
    ):
        if client:
            self.client = client
        elif endpoint and api_key and deployment:
            self.client = AzureChatCompletionsClient(
                endpoint=endpoint,
                api_key=api_key,
                deployment=deployment,
                api_version=api_version,
                opener=opener,
            )
        else:
            self.client = AzureChatCompletionsClient.from_env(opener=opener)
        self.last_state = CBTState()
        self.last_formulation: Dict[str, str] = {}
        self._progress = DialogueProgress()

    def reply(self, dialogue_history: List[Dict[str, str]]) -> str:
        return self.reply_turn(dialogue_history).reply

    def reply_turn(self, dialogue_history: List[Dict[str, str]]) -> AgentTurnResult:
        user_text = self._last_elderly_text(dialogue_history)
        state = self._build_state(user_text)
        self.last_state = state

        if state.selected_skill == SAFETY_SKILL:
            return AgentTurnResult(
                reply=self._safety_reply(),
                mode="cbt",
                trace=self._current_trace(),
                runtime_state=self.export_runtime_state(),
                safety_event="keyword_safety_intercept",
            )

        messages = [
            {"role": "system", "content": CBT_AGENT_SYSTEM_PROMPT},
            *self._to_chat_messages(dialogue_history),
            {
                "role": "user",
                "content": build_cbt_user_prompt(
                    user_text=user_text,
                    state=state.to_dict(),
                    formulation=self.last_formulation,
                    skill=state.selected_skill,
                    skill_guidance=SKILL_GUIDANCE[state.selected_skill],
                ),
            },
        ]
        completion = complete_with_metadata_compat(
            self.client,
            messages,
            temperature=0.8,
            max_completion_tokens=500,
        )
        return AgentTurnResult(
            reply=completion.text,
            mode="cbt",
            trace=self._current_trace(),
            runtime_state=self.export_runtime_state(),
            completion=completion,
        )

    def export_runtime_state(self) -> Dict[str, object]:
        return {
            "last_state": self.last_state.to_dict(),
            "last_formulation": dict(self.last_formulation),
            "progress": self._progress.to_dict(),
        }

    def restore_runtime_state(self, data: Optional[Dict[str, object]]) -> None:
        if not data:
            return
        state_data = data.get("last_state")
        if isinstance(state_data, dict):
            allowed = CBTState.__dataclass_fields__.keys()
            self.last_state = CBTState(**{key: state_data[key] for key in allowed if key in state_data})
        formulation = data.get("last_formulation")
        if isinstance(formulation, dict):
            self.last_formulation = {str(key): str(value) for key, value in formulation.items()}
        progress = data.get("progress")
        if isinstance(progress, dict):
            self._progress = DialogueProgress.from_dict(progress)

    def _current_trace(self) -> Dict[str, object]:
        return {
            "stage": self.last_state.stage,
            "selected_skill": self.last_state.selected_skill,
            "cbt_state": self.last_state.to_dict(),
            "formulation": dict(self.last_formulation),
        }

    def _build_state(self, user_text: str) -> CBTState:
        state = CBTState(risk_level="low")
        state.situation = self._extract_situation(user_text)
        state.automatic_thought = self._extract_automatic_thought(user_text)
        state.emotion = self._extract_emotion(user_text)
        state.behavior = self._extract_behavior(user_text)

        if self._has_safety_signal(user_text):
            state.stage = "safety"
            state.selected_skill = SAFETY_SKILL
            state.risk_level = "high"
            return state

        formulation = self._build_formulation(state, user_text)
        self.last_formulation = formulation
        topic = self._classify_topic(formulation, user_text)
        self._update_progress(topic)

        if self._is_primary_withdrawal(formulation, user_text):
            state.stage = "behavioral_activation"
            state.selected_skill = BEHAVIORAL_ACTIVATION_SKILL
            state.homework = "尝试一个很小的活动，例如晒太阳或发一句问候。"
            return state

        if self._has_relational_negative_prediction(user_text):
            if not state.situation:
                state.situation = self.last_state.situation or "老人正在担心亲近的人不想管自己"

        if not state.situation:
            state.stage = "problem_exploration"
            state.selected_skill = PROBLEM_EXPLORATION_SKILL
            return state

        if state.situation and not state.automatic_thought:
            state.stage = "automatic_thought"
            state.selected_skill = AUTOMATIC_THOUGHT_SKILL
            return state

        if self._progress.exploration_turns < 2:
            self._progress.exploration_turns += 1
            state.stage = "socratic_questioning"
            state.selected_skill = SOCRATIC_QUESTIONING_SKILL
            return state

        state.stage = "cognitive_reframing"
        state.selected_skill = COGNITIVE_REFRAMING_SKILL
        self._progress.reframe_done = True
        return state

    def _last_elderly_text(self, dialogue_history: List[Dict[str, str]]) -> str:
        for item in reversed(dialogue_history):
            if item.get("role") == "elderly":
                return item.get("content", "")
        return ""

    def _to_chat_messages(self, dialogue_history: List[Dict[str, str]]) -> List[Dict[str, str]]:
        messages: List[Dict[str, str]] = []
        for item in dialogue_history[-8:]:
            role = item.get("role")
            content = item.get("content", "")
            if not content:
                continue
            if role == "elderly":
                messages.append({"role": "user", "content": content})
            elif role == "agent":
                messages.append({"role": "assistant", "content": content})
        return messages

    def _has_safety_signal(self, text: str) -> bool:
        return any(keyword in text for keyword in SAFETY_KEYWORDS)

    def _has_lonely_withdrawal(self, text: str) -> bool:
        return any(keyword in text for keyword in LONELY_WITHDRAWAL_KEYWORDS)

    def _has_relational_negative_prediction(self, text: str) -> bool:
        return any(keyword in text for keyword in ["肯定", "不想管", "不要我", "不需要我"])

    def _has_enough_balanced_material(self, text: str) -> bool:
        return any(keyword in text for keyword in ["也许", "可能", "不是完全", "也不是"])

    def _extract_situation(self, text: str) -> str:
        if any(keyword in text for keyword in SITUATION_KEYWORDS + CONCRETE_SITUATION_MARKERS):
            return text
        return self.last_state.situation

    def _extract_automatic_thought(self, text: str) -> str:
        if any(keyword in text for keyword in NEGATIVE_THOUGHT_KEYWORDS):
            return text
        return self.last_state.automatic_thought

    def _extract_emotion(self, text: str) -> str:
        found = []
        for keyword, label in [
            ("难受", "难受"),
            ("孤独", "孤独"),
            ("委屈", "委屈"),
            ("害怕", "害怕"),
            ("怕", "害怕"),
            ("慌", "害怕"),
            ("吓", "害怕"),
            ("焦虑", "焦虑"),
            ("心里堵", "难受"),
            ("空", "孤独"),
        ]:
            if keyword in text and label not in found:
                found.append(label)
        return "、".join(found) or self.last_state.emotion

    def _extract_behavior(self, text: str) -> str:
        found = []
        for keyword in [
            "不想动",
            "不联系",
            "不想麻烦",
            "躺着",
            "一个人在家",
            "不敢睡",
            "睡不着",
            "摸脑门",
            "听动静",
            "不敢关灯",
            "坐床边",
        ]:
            if keyword in text:
                found.append(keyword)
        return "、".join(found) or self.last_state.behavior

    def _build_formulation(self, state: CBTState, text: str) -> Dict[str, str]:
        return {
            "trigger": state.situation,
            "automatic_thought": state.automatic_thought,
            "emotion": state.emotion,
            "behavior": state.behavior,
            "maintaining_factor": self._infer_maintaining_factor(text, state),
        }

    def _infer_maintaining_factor(self, text: str, state: CBTState) -> str:
        checking_markers = ["摸", "听动静", "盯着", "反复", "不敢睡", "睡不着", "不敢关灯"]
        if any(marker in text for marker in checking_markers):
            return "身体感觉越被反复关注，害怕越容易变强"
        if self._classify_topic({}, text) == "health_anxiety" and state.automatic_thought:
            return "身体不舒服时，担心容易把注意力全拉到症状上"
        return ""

    def _classify_topic(self, formulation: Dict[str, str], text: str) -> str:
        health_markers = ["头痛", "头疼", "脑", "发热", "脑梗", "脑出血", "眼前黑", "身体"]
        alone_markers = ["没人发现", "一个人", "摔", "没人知道", "照应"]
        relationship_markers = ["女儿", "儿子", "孩子", "老伴", "不想管", "不要我"]

        if any(marker in text for marker in health_markers):
            return "health_anxiety"
        if any(marker in text for marker in alone_markers):
            return "alone_safety"
        if any(marker in text for marker in relationship_markers):
            return "relationship_loss"
        if formulation.get("automatic_thought"):
            return self._progress.current_topic or "general_distress"
        return "general_distress"

    def _update_progress(self, topic: str) -> None:
        if topic == self._progress.current_topic:
            return
        self._progress = DialogueProgress(current_topic=topic)

    def _is_primary_withdrawal(self, formulation: Dict[str, str], text: str) -> bool:
        withdrawal_markers = ["不想动", "躺着", "不联系", "没人说话", "无聊", "冷清"]
        has_withdrawal = any(marker in text for marker in withdrawal_markers)
        has_fear_thought = any(marker in formulation["automatic_thought"] for marker in ["是不是", "会不会", "肯定", "怕"])
        return has_withdrawal and not has_fear_thought

    def _safety_reply(self) -> str:
        return (
            "这句话我得认真听着，您先别一个人扛着。"
            "现在请马上联系女儿、邻居或身边能到的人。"
            "如果身体也不舒服，或者怕自己会伤到自己，就立刻打急救电话。"
        )
