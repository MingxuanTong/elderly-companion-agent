import io
import json
import unittest
from unittest.mock import patch

from azure_chat_client import ChatCompletionResult


class FakeClient:
    def __init__(self, replies=None):
        self.replies = list(replies or ["好的。"])
        self.calls = []

    def complete(self, messages, **kwargs):
        self.calls.append({"messages": messages, "kwargs": kwargs})
        return self.replies.pop(0) if self.replies else "好的。"


class FakeStreamingClient:
    def __init__(self):
        self.calls = []

    def stream_with_metadata(self, messages, **kwargs):
        self.calls.append({"messages": messages, "kwargs": kwargs})
        yield "听起来你很担心。"
        yield "你当时最怕发生什么？"
        return ChatCompletionResult(
            text="听起来你很担心。你当时最怕发生什么？",
            model="stream-model",
            deployment="stream-deployment",
            finish_reason="stop",
            usage={"prompt_tokens": 12, "completion_tokens": 9, "total_tokens": 21},
        )


class LLMCBTAgentTest(unittest.TestCase):
    def test_reply_stream_yields_deltas_from_one_model_call(self):
        from llm_cbt import LLMCBTAgent

        client = FakeStreamingClient()
        stream = LLMCBTAgent(client=client).reply_stream(
            [{"role": "elderly", "content": "这两天总担心身体出问题。"}]
        )
        deltas = []
        while True:
            try:
                deltas.append(next(stream))
            except StopIteration as finished:
                result = finished.value
                break

        self.assertEqual(deltas, ["听起来你很担心。", "你当时最怕发生什么？"])
        self.assertEqual(result.reply, "".join(deltas))
        self.assertEqual(result.completion.model, "stream-model")
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(client.calls[0]["messages"][0]["role"], "system")

    def test_reply_uses_single_prompt_only_model_call(self):
        from llm_cbt import LLMCBTAgent

        client = FakeClient(["女儿这么久没来，你心里一定很不好受。那一刻你最先担心的是什么？"])
        agent = LLMCBTAgent(client=client)
        reply = agent.reply(
            [
                {"role": "elderly", "content": "女儿三个月没来看我。"},
                {"role": "agent", "content": "这段时间确实挺长的。"},
                {"role": "elderly", "content": "我怕她不需要我了。"},
            ]
        )

        self.assertIn("最先担心", reply)
        self.assertEqual(len(client.calls), 1)
        messages = client.calls[0]["messages"]
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("完整的 CBT 小循环", messages[0]["content"])
        self.assertEqual([item["role"] for item in messages[1:]], ["user", "assistant", "user"])
        self.assertFalse(hasattr(agent, "last_state"))

    def test_reply_turn_returns_web_metadata_shape_without_runtime_state(self):
        from llm_cbt import LLMCBTAgent

        result = LLMCBTAgent(client=FakeClient(["听起来你很担心。你当时最怕发生什么？"])).reply_turn(
            [{"role": "elderly", "content": "这两天总是头疼。"}]
        )

        self.assertEqual(result.mode, "cbt")
        self.assertEqual(result.trace, {"implementation": "llm_prompt_only"})
        self.assertEqual(result.runtime_state, {})
        self.assertEqual(result.reply, "听起来你很担心。你当时最怕发生什么？")

    def test_context_window_keeps_only_last_eight_messages(self):
        from llm_cbt import LLMCBTAgent

        client = FakeClient()
        history = [
            {"role": "elderly" if index % 2 == 0 else "agent", "content": f"message-{index}"}
            for index in range(12)
        ]
        LLMCBTAgent(client=client).reply(history)

        sent = client.calls[0]["messages"]
        self.assertEqual(len(sent), 9)
        self.assertNotIn("message-3", json.dumps(sent, ensure_ascii=False))
        self.assertIn("message-4", json.dumps(sent, ensure_ascii=False))
        self.assertIn("message-11", json.dumps(sent, ensure_ascii=False))

    def test_safety_signal_bypasses_model(self):
        from llm_cbt import LLMCBTAgent

        client = FakeClient()
        result = LLMCBTAgent(client=client).reply_turn(
            [{"role": "elderly", "content": "我不想活了。"}]
        )

        self.assertIn("联系", result.reply)
        self.assertEqual(result.safety_event, "keyword_safety_intercept")
        self.assertEqual(client.calls, [])

    def test_prompt_hides_technical_terms_and_requires_evidence(self):
        from llm_cbt.prompt import LLM_CBT_SYSTEM_PROMPT

        self.assertIn("绝不要向老人说出", LLM_CBT_SYSTEM_PROMPT)
        self.assertIn("证据必须来自老人已经说过的事实", LLM_CBT_SYSTEM_PROMPT)
        self.assertIn("每次 2 到 3 句短句", LLM_CBT_SYSTEM_PROMPT)
        self.assertIn("最多问一个问题", LLM_CBT_SYSTEM_PROMPT)

    def test_run_experiment_uses_llm_cbt_without_structured_trace(self):
        import run_experiment

        class FakeSimulator:
            def next_utterance(self, persona, dialogue_history, last_agent_reply, mode="daily_chat"):
                return "女儿三个月没来看我。"

        class FakeLLMCBTAgent:
            def reply(self, dialogue_history):
                return "女儿这么久没来，你心里一定很不好受。那一刻你最担心什么？"

        class FakeEvaluator:
            def evaluate(self, persona, dialogue_history, mode="daily_chat"):
                return {"overall": {"score": 4, "reason": "可用"}}

        stdout = io.StringIO()
        with patch.object(run_experiment, "ElderlySimulatorAgent", return_value=FakeSimulator()):
            with patch.object(run_experiment, "LLMCBTAgent", return_value=FakeLLMCBTAgent()):
                with patch.object(run_experiment, "LLMEvaluator", return_value=FakeEvaluator()):
                    report = run_experiment.main(
                        [
                            "--mode",
                            "cbt_support",
                            "--persona",
                            "children_relationship",
                            "--turns",
                            "1",
                            "--agent",
                            "llm_cbt",
                        ],
                        stdout=stdout,
                    )

        self.assertEqual(report["agent"], "llm_cbt")
        self.assertNotIn("cbt_trace", report)
        self.assertNotIn("CBT Trace", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
