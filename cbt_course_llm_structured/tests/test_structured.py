from __future__ import annotations

import json
import unittest
import uuid

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from cbt_course_llm_structured.agent import StructuredCourseAgent, StructuredModelResponseError
from cbt_course_llm_structured.azure_chat_client import ChatCompletionResult
from cbt_course_llm_structured.engine import StructuredCourseEngine, new_course_state
from cbt_course_llm_structured.schemas import AgentResult, StructuredDecision
from cbt_course_llm_structured.schemas import TurnResult
from cbt_course_llm_structured.services import (
    AGENT_VERSION,
    create_or_resume_course,
    process_course_turn,
)
from webapp.database import Base
from webapp.models import Conversation, Message, Participant, TurnEvent
from webapp.security import decrypt_json, hash_secret


class CapturingClient:
    def __init__(self, payload: dict):
        self.payload = payload
        self.messages = []
        self.kwargs = {}

    def complete_with_metadata(self, messages, **kwargs):
        self.messages = messages
        self.kwargs = kwargs
        return ChatCompletionResult(text=json.dumps(self.payload, ensure_ascii=False), model="test-model")


class FakeAgent:
    def __init__(self, decisions):
        self.decisions = list(decisions)
        self.calls = []

    def decide(self, **kwargs):
        self.calls.append(kwargs)
        return AgentResult(
            decision=self.decisions.pop(0),
            completion=ChatCompletionResult(text="{}", model="test-model"),
        )


def decision(
    next_stage: str,
    *,
    status: str = "accepted",
    text: str = "用户原话",
    correct=None,
    goals=None,
    attachment=None,
    completed=False,
):
    return StructuredDecision(
        reply=f"进入 {next_stage}",
        answer_status=status,
        next_stage=next_stage,
        extracted_text=text,
        quiz_correct=correct,
        goals=goals or [],
        attachment_key=attachment,
        course_completed=completed,
    )


class StructuredAgentTest(unittest.TestCase):
    def test_agent_requests_strict_schema_and_only_given_state(self):
        client = CapturingClient(
            {
                "reply": "谢谢，我们继续。",
                "answer_status": "accepted",
                "next_stage": "situation",
                "extracted_text": "昨晚和家人争执",
                "quiz_correct": None,
                "goals": [],
                "attachment_key": None,
                "course_completed": False,
            }
        )
        result = StructuredCourseAgent(client=client).decide(
            stage="problem",
            allowed_next_stages=["problem", "situation"],
            allowed_attachment_keys=[],
            content="昨晚和家人争执",
            relevant_state={"answers": {}},
        )
        self.assertEqual(result.decision.next_stage, "situation")
        self.assertEqual(client.kwargs["response_format"]["type"], "json_schema")
        prompt = client.messages[1]["content"]
        self.assertIn("昨晚和家人争执", prompt)
        self.assertNotIn("scenario_id", prompt)

    def test_invalid_json_is_rejected(self):
        client = CapturingClient({})
        client.complete_with_metadata = lambda *args, **kwargs: ChatCompletionResult(text="not-json")
        with self.assertRaises(StructuredModelResponseError):
            StructuredCourseAgent(client=client).decide(
                stage="problem",
                allowed_next_stages=["problem", "situation"],
                allowed_attachment_keys=[],
                content="回答",
                relevant_state={},
            )


class StructuredEngineTest(unittest.TestCase):
    def test_numeric_scale_is_deterministic(self):
        fake = FakeAgent([])
        state = new_course_state("lesson-1")
        result = StructuredCourseEngine(agent=fake).process(state, "十一分")
        self.assertEqual(result.state["stage"], "mood")
        self.assertEqual(fake.calls, [])

    def test_llm_advances_and_original_text_is_saved(self):
        fake = FakeAgent([decision("problem", text="")])
        state = new_course_state("lesson-1")
        result = StructuredCourseEngine(agent=fake).process(state, "5")
        self.assertEqual(result.state["stage"], "problem")
        self.assertEqual(result.state["answers"]["mood"], 5)
        self.assertEqual(fake.calls[0]["relevant_state"]["validated_score"], 5)

        fake = FakeAgent([decision("situation", text="周一我和女儿通电话时争吵了")])
        result = StructuredCourseEngine(agent=fake).process(result.state, "说了几件事，最后选周一那件")
        self.assertEqual(result.state["answers"]["problem"], "周一我和女儿通电话时争吵了")

    def test_retry_cannot_advance(self):
        state = new_course_state("lesson-1")
        state["stage"] = "problem"
        fake = FakeAgent([decision("situation", status="retry")])
        with self.assertRaisesRegex(ValueError, "重试"):
            StructuredCourseEngine(agent=fake).process(state, "不知道")

    def test_illegal_transition_and_attachment_are_rejected(self):
        state = new_course_state("lesson-1")
        state["stage"] = "problem"
        with self.assertRaisesRegex(ValueError, "不合法"):
            StructuredCourseEngine(agent=FakeAgent([decision("completed", completed=True)])).process(state, "一件事")

        state["stage"] = "situation"
        with self.assertRaisesRegex(ValueError, "课程材料"):
            StructuredCourseEngine(
                agent=FakeAgent([decision("thought", attachment="practice_answers")])
            ).process(state, "在家里")

    def test_quiz_result_goal_revision_and_completion(self):
        state = new_course_state("lesson-1")
        state["stage"] = "quiz_situation"
        result = StructuredCourseEngine(
            agent=FakeAgent([decision("quiz_thought", correct=True, text="情境答案")])
        ).process(state, "别人打招呼时没想到话")
        self.assertTrue(result.state["quiz_results"]["situation"]["correct"])

        result.state["stage"] = "goal_specific"
        result = StructuredCourseEngine(
            agent=FakeAgent([decision("goal_confirm", goals=["每周记录一次四要素"])]),
        ).process(result.state, "我希望每周练习")
        self.assertEqual(result.state["goals"], ["每周记录一次四要素"])

        result = StructuredCourseEngine(
            agent=FakeAgent([decision("completed", goals=result.state["goals"], completed=True)]),
        ).process(result.state, "不用修改")
        self.assertTrue(result.state["completed"])
        with self.assertRaisesRegex(ValueError, "仅支持查看"):
            StructuredCourseEngine(agent=FakeAgent([])).process(result.state, "记录日记")


class StructuredServiceTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        self.participant = Participant(
            label=f"structured-{uuid.uuid4()}",
            invite_hash=hash_secret("test-code"),
        )
        self.db.add(self.participant)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_create_resume_isolated_key_and_foreign_course_is_read_only(self):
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
        self.assertIn("llm-structured", conversation.active_course_key)
        self.assertIsNone(conversation.scenario_id)
        self.assertIsNone(conversation.scenario_snapshot_encrypted)

        conversation.agent_version = "course-v1"
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "仅支持查看"):
            process_course_turn(
                self.db,
                conversation,
                content="不能继续",
                idempotency_key="foreign-course-001",
            )

    def test_success_idempotency_and_encrypted_state(self):
        conversation, _ = create_or_resume_course(
            self.db, participant_id=self.participant.id, lesson_id="lesson-1"
        )

        class SuccessEngine:
            def process(self, state, content):
                updated = dict(state)
                updated["stage"] = "problem"
                updated["answers"] = {"mood": 5}
                return TurnResult(
                    reply="我们继续看一件具体的事。",
                    state=updated,
                    trace={"stage_from": "mood", "stage_to": "problem"},
                )

        first = process_course_turn(
            self.db,
            conversation,
            content="5",
            idempotency_key="structured-idempotent-001",
            engine_factory=SuccessEngine,
        )
        second = process_course_turn(
            self.db,
            conversation,
            content="不会重复保存",
            idempotency_key="structured-idempotent-001",
            engine_factory=SuccessEngine,
        )
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertIsNone(first["safety_event"])
        self.db.expire_all()
        stored = self.db.get(Conversation, conversation.id)
        self.assertEqual(decrypt_json(stored.agent_state_encrypted)["stage"], "problem")
        messages = self.db.scalars(select(Message).where(Message.conversation_id == conversation.id)).all()
        self.assertEqual(len(messages), 3)
        event = self.db.scalar(select(TurnEvent).where(TurnEvent.conversation_id == conversation.id))
        self.assertEqual(event.status, "success")
        self.assertIsNone(event.safety_event)

    def test_failure_keeps_user_message_and_state(self):
        conversation, _ = create_or_resume_course(
            self.db, participant_id=self.participant.id, lesson_id="lesson-1"
        )
        initial = decrypt_json(conversation.agent_state_encrypted)

        class ErrorEngine:
            def process(self, state, content):
                raise RuntimeError("invalid structured response")

        with self.assertRaisesRegex(RuntimeError, "invalid structured response"):
            process_course_turn(
                self.db,
                conversation,
                content="需要保留的回答",
                idempotency_key="structured-error-001",
                engine_factory=ErrorEngine,
            )
        self.db.expire_all()
        stored = self.db.get(Conversation, conversation.id)
        self.assertEqual(decrypt_json(stored.agent_state_encrypted), initial)
        messages = self.db.scalars(select(Message).where(Message.conversation_id == conversation.id)).all()
        self.assertEqual(len(messages), 2)
        event = self.db.scalar(select(TurnEvent).where(TurnEvent.conversation_id == conversation.id))
        self.assertEqual(event.status, "error")
        self.assertEqual(event.error_type, "RuntimeError")

    def test_completed_request_can_still_be_deduplicated(self):
        conversation, _ = create_or_resume_course(
            self.db, participant_id=self.participant.id, lesson_id="lesson-1"
        )

        class CompleteEngine:
            def process(self, state, content):
                updated = dict(state)
                updated.update({"stage": "completed", "completed": True})
                return TurnResult(
                    reply="本课结束，请按四要素记录日记。",
                    state=updated,
                    trace={"stage_from": "goal_confirm", "stage_to": "completed"},
                )

        first = process_course_turn(
            self.db,
            conversation,
            content="目标不用修改",
            idempotency_key="structured-complete-001",
            engine_factory=CompleteEngine,
        )
        second = process_course_turn(
            self.db,
            conversation,
            content="不会重复保存",
            idempotency_key="structured-complete-001",
            engine_factory=CompleteEngine,
        )
        self.assertTrue(first["course"]["completed"])
        self.assertTrue(second["deduplicated"])


if __name__ == "__main__":
    unittest.main()
