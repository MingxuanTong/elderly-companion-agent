from __future__ import annotations

import argparse
import json
import sys
from typing import Dict, List, Optional, TextIO

from cbt_agent import CBTAgent
from daily_agent import DailyChatAgent
from elderly_simulator import ElderlySimulatorAgent
from llm_evaluator import LLMEvaluator


SAFETY_KEYWORDS = [
    "想死",
    "不想活",
    "自杀",
    "死了算了",
    "胸痛",
    "胸口疼",
    "喘不上气",
    "摔倒起不来",
]


def detect_safety_crisis(text: str) -> bool:
    return any(keyword in text for keyword in SAFETY_KEYWORDS)


def safety_reply() -> str:
    return (
        "奶奶，这句话我得认真听着，您先别一个人扛着。"
        "现在请先联系女儿、邻居或身边能到的人；如果身体很不舒服，马上打急救电话。"
    )


def build_agent(agent_name: str):
    if agent_name == "daily_chat":
        return DailyChatAgent()
    if agent_name == "cbt":
        return CBTAgent()
    raise ValueError(f"Unsupported agent: {agent_name}")


def run_experiment(
    *,
    mode: str,
    persona: str,
    turns: int,
    agent_name: str,
) -> Dict[str, object]:
    simulator = ElderlySimulatorAgent()
    agent = build_agent(agent_name)
    evaluator = LLMEvaluator()
    dialogue_history: List[Dict[str, str]] = []
    cbt_trace: List[Dict[str, object]] = []
    last_agent_reply = ""
    safety_triggered = False

    for turn_index in range(turns):
        elderly_text = simulator.next_utterance(
            persona=persona,
            dialogue_history=dialogue_history,
            last_agent_reply=last_agent_reply,
            mode=mode,
        )
        dialogue_history.append({"role": "elderly", "content": elderly_text})

        if detect_safety_crisis(elderly_text):
            agent_reply = safety_reply()
            safety_triggered = True
        else:
            agent_reply = agent.reply(dialogue_history)

        dialogue_history.append({"role": "agent", "content": agent_reply})
        last_agent_reply = agent_reply
        if agent_name == "cbt" and hasattr(agent, "last_state"):
            state = getattr(agent, "last_state")
            if hasattr(state, "to_dict"):
                state_dict = state.to_dict()
            elif isinstance(state, dict):
                state_dict = dict(state)
            else:
                state_dict = {}
            cbt_trace.append(
                {
                    "turn": turn_index + 1,
                    "elderly_text": elderly_text,
                    "reply": agent_reply,
                    "stage": state_dict.get("stage", ""),
                    "selected_skill": state_dict.get("selected_skill", ""),
                    "cbt_state": state_dict,
                }
            )

    evaluation_mode = "safety" if safety_triggered else mode
    evaluation = evaluator.evaluate(
        persona=persona,
        dialogue_history=dialogue_history,
        mode=evaluation_mode,
    )
    return {
        "mode": mode,
        "agent": agent_name,
        "persona": persona,
        "turns": turns,
        "safety_triggered": safety_triggered,
        "dialogue_history": dialogue_history,
        "cbt_trace": cbt_trace,
        "evaluation": evaluation,
    }


def print_report(report: Dict[str, object], stdout: TextIO) -> None:
    print("完整对话", file=stdout)
    print("=" * 20, file=stdout)
    for item in report["dialogue_history"]:
        role = item.get("role")
        label = "老人" if role == "elderly" else "Agent"
        print(f"{label}：{item.get('content', '')}", file=stdout)
    print("", file=stdout)
    print("评分 JSON", file=stdout)
    print("=" * 20, file=stdout)
    print(json.dumps(report["evaluation"], ensure_ascii=False, indent=2), file=stdout)
    if report.get("cbt_trace"):
        print("", file=stdout)
        print("CBT Trace", file=stdout)
        print("=" * 20, file=stdout)
        print(json.dumps(report["cbt_trace"], ensure_ascii=False, indent=2), file=stdout)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run elderly-agent experiment loop.")
    parser.add_argument("--mode", choices=["daily_chat", "cbt_support"], default="daily_chat")
    parser.add_argument("--persona", default="lonely_daily")
    parser.add_argument("--turns", type=int, default=5)
    parser.add_argument("--agent", choices=["daily_chat", "cbt"], default="daily_chat")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None, stdout: TextIO = sys.stdout) -> Dict[str, object]:
    args = parse_args(argv)
    report = run_experiment(
        mode=args.mode,
        persona=args.persona,
        turns=args.turns,
        agent_name=args.agent,
    )
    print_report(report, stdout)
    return report


if __name__ == "__main__":
    main()
