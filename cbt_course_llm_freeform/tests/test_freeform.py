from __future__ import annotations

import unittest
import uuid

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from cbt_course_llm_freeform.agent import FreeformCourseAgent
from cbt_course_llm_freeform.azure_chat_client import ChatCompletionResult
from cbt_course_llm_freeform.runtime import (
    FreeformCourseRuntime,
    course_payload,
    new_course_state,
    parse_control_markers,
)
from cbt_course_llm_freeform.schemas import AgentResult, TurnResult
from cbt_course_llm_freeform.services import AGENT_VERSION, create_or_resume_course, process_course_turn
from webapp.database import Base
from webapp.models import Conversation, Message, Participant, TurnEvent
from webapp.security import decrypt_json, hash_secret


class CapturingClient:
    def __init__(self, text: str):
        self.text = text
        self.messages = []
        self.kwargs = {}

    def complete_with_metadata(self, messages, **kwargs):
        self.messages = messages
        self.kwargs = kwargs
        return ChatCompletionResult(text=self.text, model="freeform-test")


class FakeAgent:
    def __init__(self, reply: str):
        self.reply_text = reply
        self.history = None

    def reply(self, history):
        self.history = history
        return AgentResult(
            reply=self.reply_text,
            completion=ChatCompletionResult(text=self.reply_text, model="freeform-test"),
        )


class FreeformAgentRuntimeTest(unittest.TestCase):
    def test_agent_sends_complete_course_history_without_structured_format(self):
        client = CapturingClient("我们继续。")
        history = [
            {"role": "agent", "content": "欢迎来到第一课"},
            {"role": "learner", "content": "5"},
            {"role": "agent", "content": "最近发生了什么？"},
            {"role": "learner", "content": "女儿没有回电话"},
        ]
        FreeformCourseAgent(client=client).reply(history)
        self.assertEqual([item["role"] for item in client.messages], ["system", "assistant", "user", "assistant", "user"])
        sent = "\n".join(item["content"] for item in client.messages)
        self.assertIn("女儿没有回电话", sent)
        self.assertNotIn("scenario_id", sent)
        self.assertNotIn("response_format", client.kwargs)
        self.assertEqual(client.kwargs["temperature"], 1.0)

    def test_control_markers_are_removed_and_whitelisted(self):
        reply, attachment, completed, key = parse_control_markers(
            "请看这份材料。[[CBT_ATTACHMENT:practice_scenario]][[CBT_COURSE_COMPLETE]]"
        )
        self.assertEqual(reply, "请看这份材料。")
        self.assertEqual(attachment["kind"], "image")
        self.assertEqual(key, "practice_scenario")
        self.assertTrue(completed)

        reply, attachment, completed, key = parse_control_markers(
            "继续课程。[[CBT_ATTACHMENT:../../secret]]"
        )
        self.assertEqual(reply, "继续课程。")
        self.assertEqual(attachment, {})
        self.assertIsNone(key)
        self.assertFalse(completed)

    def test_runtime_has_only_started_and_completed_progress(self):
        state = new_course_state("lesson-1")
        fake = FakeAgent("我们继续梳理。")
        result = FreeformCourseRuntime(agent=fake).process(state, [{"role": "learner", "content": "回答"}])
        self.assertEqual(course_payload(result.state)["progress_percent"], 0)
        self.assertEqual(course_payload(result.state)["phase"], "LLM 自由引导")
        self.assertEqual(fake.history[-1]["content"], "回答")

        result = FreeformCourseRuntime(agent=FakeAgent("本课结束。[[CBT_COURSE_COMPLETE]]")).process(
            result.state, [{"role": "learner", "content": "目标不用修改"}]
        )
        self.assertTrue(result.state["completed"])
        self.assertEqual(course_payload(result.state)["progress_percent"], 100)
        with self.assertRaisesRegex(ValueError, "仅支持查看"):
            FreeformCourseRuntime(agent=FakeAgent("不应调用")).process(result.state, [])

    def test_marker_only_reply_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "控制标记"):
            parse_control_markers("[[CBT_COURSE_COMPLETE]]")


class FreeformServiceTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        self.participant = Participant(
            label=f"freeform-{uuid.uuid4()}",
            invite_hash=hash_secret("test-code"),
        )
        self.db.add(self.participant)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_create_resume_and_foreign_course_is_read_only(self):
        conversation, resumed = create_or_resume_course(
            self.db, participant_id=self.participant.id, lesson_id="lesson-1"
        )
        self.assertFalse(resumed)
        same, resumed = create_or_resume_course(
            self.db, participant_id=self.participant.id, lesson_id="lesson-1"
        )
        self.assertTrue(resumed)
        self.assertEqual(same.id, conversation.id)
        self.assertEqual(conversation.agent_version, AGENT_VERSION)
        self.assertIn("llm-freeform", conversation.active_course_key)
        self.assertIsNone(conversation.scenario_snapshot_encrypted)

        conversation.agent_version = "course-v1"
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "仅支持查看"):
            process_course_turn(
                self.db,
                conversation,
                content="不能继续",
                idempotency_key="foreign-freeform-001",
            )

    def test_full_history_success_idempotency_and_completion(self):
        conversation, _ = create_or_resume_course(
            self.db, participant_id=self.participant.id, lesson_id="lesson-1"
        )
        captured_histories = []

        class CompletingRuntime:
            def process(self, state, history):
                captured_histories.append(history)
                updated = dict(state)
                updated.update({"turn_count": 1, "completed": True})
                return TurnResult(
                    reply="本课结束，请按四要素记录日记。",
                    state=updated,
                    trace={"turn_count": 1, "completed": True},
                )

        first = process_course_turn(
            self.db,
            conversation,
            content="目标不用修改",
            idempotency_key="freeform-idempotent-001",
            runtime_factory=CompletingRuntime,
        )
        second = process_course_turn(
            self.db,
            conversation,
            content="不会重复保存",
            idempotency_key="freeform-idempotent-001",
            runtime_factory=CompletingRuntime,
        )
        self.assertEqual(captured_histories[0][0]["role"], "agent")
        self.assertEqual(captured_histories[0][-1], {"role": "learner", "content": "目标不用修改"})
        self.assertTrue(first["course"]["completed"])
        self.assertTrue(second["deduplicated"])
        self.assertIsNone(first["safety_event"])
        self.db.expire_all()
        stored = self.db.get(Conversation, conversation.id)
        self.assertEqual(stored.status, "completed")
        self.assertIsNone(stored.active_course_key)
        self.assertTrue(decrypt_json(stored.agent_state_encrypted)["completed"])

    def test_failure_keeps_user_message_and_state(self):
        conversation, _ = create_or_resume_course(
            self.db, participant_id=self.participant.id, lesson_id="lesson-1"
        )
        initial = decrypt_json(conversation.agent_state_encrypted)

        class ErrorRuntime:
            def process(self, state, history):
                raise RuntimeError("provider unavailable")

        with self.assertRaisesRegex(RuntimeError, "provider unavailable"):
            process_course_turn(
                self.db,
                conversation,
                content="需要保留的回答",
                idempotency_key="freeform-error-001",
                runtime_factory=ErrorRuntime,
            )
        self.db.expire_all()
        stored = self.db.get(Conversation, conversation.id)
        self.assertEqual(decrypt_json(stored.agent_state_encrypted), initial)
        messages = self.db.scalars(select(Message).where(Message.conversation_id == conversation.id)).all()
        self.assertEqual(len(messages), 2)
        event = self.db.scalar(select(TurnEvent).where(TurnEvent.conversation_id == conversation.id))
        self.assertEqual(event.status, "error")
        self.assertEqual(event.error_type, "RuntimeError")


if __name__ == "__main__":
    unittest.main()
