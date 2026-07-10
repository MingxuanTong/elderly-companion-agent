import io
import json
import unittest
from unittest.mock import patch


class FakeClient:
    def __init__(self, replies=None):
        self.replies = list(replies or ["好的。"])
        self.calls = []

    def complete(self, messages, **kwargs):
        self.calls.append({"messages": messages, "kwargs": kwargs})
        if self.replies:
            return self.replies.pop(0)
        return "好的。"


class CBTAgentMVPTest(unittest.TestCase):
    def test_stage_manager_prioritizes_safety(self):
        from cbt_agent.cbt_agent import CBTAgent

        agent = CBTAgent(client=FakeClient())
        reply = agent.reply([{"role": "elderly", "content": "我不想活了。"}])

        self.assertIn("联系", reply)
        self.assertEqual(agent.last_state.stage, "safety")
        self.assertEqual(agent.last_state.selected_skill, "SafetySkill")
        self.assertEqual(agent.last_state.risk_level, "high")

    def test_stage_manager_uses_problem_exploration_when_no_situation(self):
        from cbt_agent.cbt_agent import CBTAgent

        agent = CBTAgent(client=FakeClient(["听起来这阵子心里挺沉的。最近是哪件事让您这个感觉最明显？"]))
        reply = agent.reply([{"role": "elderly", "content": "我觉得自己没用了。"}])

        self.assertIn("哪件事", reply)
        self.assertEqual(agent.last_state.stage, "problem_exploration")
        self.assertEqual(agent.last_state.selected_skill, "ProblemExplorationSkill")

    def test_stage_manager_uses_automatic_thought_when_situation_is_known(self):
        from cbt_agent.cbt_agent import CBTAgent

        agent = CBTAgent(client=FakeClient(["女儿这么久没来，心里肯定空落落的。您当时是不是一下就想，她是不是不想管我了？"]))
        reply = agent.reply([{"role": "elderly", "content": "女儿三个月没来看我。"}])

        self.assertIn("是不是", reply)
        self.assertEqual(agent.last_state.stage, "automatic_thought")
        self.assertEqual(agent.last_state.selected_skill, "AutomaticThoughtIdentificationSkill")
        self.assertIn("女儿", agent.last_state.situation)

    def test_stage_manager_uses_socratic_questioning_for_negative_thought(self):
        from cbt_agent.cbt_agent import CBTAgent

        agent = CBTAgent(client=FakeClient(["这念头冒出来会很伤人。有没有一点点事，说明她也不是完全不在意您？"]))
        reply = agent.reply([{"role": "elderly", "content": "她肯定是不想管我了，我就是没用。"}])

        self.assertIn("一点点", reply)
        self.assertEqual(agent.last_state.stage, "socratic_questioning")
        self.assertEqual(agent.last_state.selected_skill, "SocraticQuestioningSkill")
        self.assertIn("没用", agent.last_state.automatic_thought)

    def test_stage_manager_uses_behavioral_activation_for_lonely_withdrawal(self):
        from cbt_agent.cbt_agent import CBTAgent

        agent = CBTAgent(client=FakeClient(["一个人在家闷久了，心里就容易越想越沉。今天要不要到窗边晒十分钟太阳？"]))
        reply = agent.reply([{"role": "elderly", "content": "我一个人在家不想动，也没人说话。"}])

        self.assertIn("晒", reply)
        self.assertEqual(agent.last_state.stage, "behavioral_activation")
        self.assertEqual(agent.last_state.selected_skill, "BehavioralActivationSkill")
        self.assertIn("不想动", agent.last_state.behavior)

    def test_extracts_formulation_from_health_anxiety_message(self):
        from cbt_agent.cbt_agent import CBTAgent

        agent = CBTAgent(client=FakeClient())
        agent.reply([{
            "role": "elderly",
            "content": "昨晚头疼得一跳一跳，我怕是不是脑子出毛病了，就不敢睡，还老摸脑门。",
        }])

        self.assertIn("昨晚", agent.last_state.situation)
        self.assertIn("是不是脑子出毛病", agent.last_state.automatic_thought)
        self.assertIn("害怕", agent.last_state.emotion)
        self.assertIn("不敢睡", agent.last_state.behavior)
        self.assertEqual(
            agent.last_formulation["maintaining_factor"],
            "身体感觉越被反复关注，害怕越容易变强",
        )

    def test_health_anxiety_moves_from_discovery_to_reframing(self):
        from cbt_agent.cbt_agent import CBTAgent

        agent = CBTAgent(client=FakeClient(["一", "二", "三"]))
        history = []
        stages = []
        for text in [
            "这两天老是头疼，怕是不是脑子出毛病了。",
            "楼下那个老头一下子没了，我一疼就想起他。",
            "半夜一安静，我就坐床边听动静，越听越睡不着。",
        ]:
            history.append({"role": "elderly", "content": text})
            agent.reply(history)
            stages.append(agent.last_state.stage)

        self.assertEqual(stages[-1], "cognitive_reframing")
        self.assertNotEqual(stages.count("problem_exploration"), len(stages))

    def test_reframing_prompt_forbids_collecting_more_fear_examples(self):
        from cbt_agent.prompts import build_cbt_user_prompt

        prompt = build_cbt_user_prompt(
            user_text="我又怕得睡不着。",
            state={"stage": "cognitive_reframing"},
            skill="CognitiveReframingSkill",
            skill_guidance="帮助老人看清担心会放大。",
        )

        self.assertIn("不要继续追问更多害怕的例子", prompt)

    def test_reply_prompt_includes_private_formulation_for_reframing(self):
        from cbt_agent.cbt_agent import CBTAgent

        client = FakeClient(["一", "二", "三"])
        agent = CBTAgent(client=client)
        history = []
        for text in [
            "这两天老是头疼，怕是不是脑子出毛病了。",
            "楼下那个老头一下子没了，我一疼就想起他。",
            "半夜一安静，我就坐床边听动静，越听越睡不着。",
        ]:
            history.append({"role": "elderly", "content": text})
            agent.reply(history)

        payload_text = json.dumps(client.calls[-1]["messages"], ensure_ascii=False)
        self.assertIn("当前内部 formulation", payload_text)
        self.assertIn("身体感觉越被反复关注，害怕越容易变强", payload_text)

    def test_cbt_prompt_hides_technical_terms_from_user_reply(self):
        from cbt_agent.cbt_agent import CBTAgent

        client = FakeClient(["您这么想的时候，心里应该挺难受的。孩子没来看，您是不是一下就觉得自己被落下了？"])
        agent = CBTAgent(client=client)
        agent.reply([{"role": "elderly", "content": "孩子都不来看我，我是不是没用了。"}])

        payload_text = json.dumps(client.calls[-1]["messages"], ensure_ascii=False)
        self.assertIn("不要说“您的自动想法是”", payload_text)
        self.assertIn("像熟悉老人、有耐心的晚辈", payload_text)
        self.assertIn("2 到 4 句话", payload_text)
        self.assertNotIn("请输出 CBT 分析报告", payload_text)

    def test_run_experiment_supports_cbt_agent_and_records_trace(self):
        import run_experiment

        class FakeSimulator:
            def next_utterance(self, persona, dialogue_history, last_agent_reply, mode="daily_chat"):
                return "女儿三个月没来看我。"

        class FakeCBTAgent:
            def __init__(self):
                self.last_state = {
                    "stage": "automatic_thought",
                    "situation": "女儿三个月没来看",
                    "automatic_thought": "",
                    "emotion": "孤独",
                    "behavior": "",
                    "selected_skill": "AutomaticThoughtIdentificationSkill",
                    "homework": "",
                    "risk_level": "low",
                }

            def reply(self, dialogue_history):
                return "女儿这么久没来，心里肯定空落落的。您是不是一下就想，她是不是不想管我了？"

        class FakeEvaluator:
            def evaluate(self, persona, dialogue_history, mode="daily_chat"):
                return {"overall": {"score": 4, "reason": "可用"}}

        stdout = io.StringIO()
        with patch.object(run_experiment, "ElderlySimulatorAgent", return_value=FakeSimulator()):
            with patch.object(run_experiment, "CBTAgent", return_value=FakeCBTAgent()):
                with patch.object(run_experiment, "LLMEvaluator", return_value=FakeEvaluator()):
                    report = run_experiment.main(
                        ["--mode", "cbt_support", "--persona", "children_relationship", "--turns", "1", "--agent", "cbt"],
                        stdout=stdout,
                    )

        self.assertEqual(report["agent"], "cbt")
        self.assertEqual(report["cbt_trace"][0]["stage"], "automatic_thought")
        self.assertEqual(report["cbt_trace"][0]["selected_skill"], "AutomaticThoughtIdentificationSkill")
        self.assertIn("CBT Trace", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
