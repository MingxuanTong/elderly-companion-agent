from __future__ import annotations

import json
import os
import tempfile
import unittest
import uuid


TEST_DB = tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False)
TEST_DB.close()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{TEST_DB.name}")
os.environ.setdefault("APP_SECRET", "test-app-secret")
os.environ.setdefault("INVITE_CODES", "student-test:test-invite")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("COOKIE_SECURE", "false")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from agent_runtime import AgentTurnResult
from azure_chat_client import ChatCompletionResult
from azure_chat_client import AzureChatCompletionsClient
from webapp.database import Base
from webapp.main import app
from webapp.models import Conversation, Participant, TurnEvent
from webapp.security import decrypt_text, encrypt_text, hash_secret
from webapp.services import (
    confirm_scenario,
    conversation_payload,
    create_conversation,
    dialogue_history_payload,
    full_export_payload,
    process_turn,
)


class FakeLLMCBTAgent:
    histories = []

    def reply_turn(self, history):
        self.__class__.histories.append(history)
        return AgentTurnResult(
            reply="听起来您这两天心里很不好受。",
            mode="cbt",
            trace={"implementation": "llm_prompt_only"},
            completion=ChatCompletionResult(
                text="听起来您这两天心里很不好受。",
                model="test-model",
                deployment="test-deployment",
                api_version="test-api-version",
                request_id="request-1",
                finish_reason="stop",
                usage={"prompt_tokens": 10, "completion_tokens": 8, "total_tokens": 18},
            ),
        )


class FakeDailyAgent:
    def reply_turn(self, history):
        return AgentTurnResult(reply="我在听呢。", mode="daily_chat")


class ErrorDailyAgent:
    def reply_turn(self, history):
        raise RuntimeError("simulated provider failure")


class WebAppServiceTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        self.participant = Participant(label=f"student-{uuid.uuid4()}", invite_hash=hash_secret("code"))
        self.db.add(self.participant)
        self.db.commit()
        FakeLLMCBTAgent.histories = []

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_cbt_scenario_is_persistent_and_never_sent_to_agent(self):
        conversation = create_conversation(self.db, self.participant.id, "cbt")
        first_payload = conversation_payload(conversation)
        scenario_json = json.dumps(first_payload["scenario"], ensure_ascii=False)
        self.assertTrue(conversation.scenario_id)
        self.assertNotIn(first_payload["scenario"]["opening"], conversation.scenario_snapshot_encrypted)

        self.db.expire_all()
        reloaded = self.db.get(Conversation, conversation.id)
        self.assertEqual(conversation_payload(reloaded)["scenario"], first_payload["scenario"])
        confirm_scenario(self.db, reloaded)

        result = process_turn(
            self.db,
            reloaded,
            content="这两天心里很难受。",
            idempotency_key="idem-scenario-001",
            cbt_factory=FakeLLMCBTAgent,
        )
        sent_json = json.dumps(FakeLLMCBTAgent.histories[-1], ensure_ascii=False)
        self.assertNotIn(first_payload["scenario"]["background"], sent_json)
        self.assertNotIn(first_payload["scenario"]["opening"], sent_json)
        self.assertEqual(result["trace"]["implementation"], "llm_prompt_only")

        self.db.expire_all()
        exported = full_export_payload(self.db.get(Conversation, conversation.id))
        self.assertEqual(exported["scenario"]["id"], first_payload["scenario"]["id"])
        self.assertEqual(exported["turn_events"][0]["model"], "test-model")
        self.assertEqual(exported["turn_events"][0]["deployment"], "test-deployment")
        self.assertEqual(exported["turn_events"][0]["api_version"], "test-api-version")
        self.assertEqual(exported["turn_events"][0]["usage"]["total_tokens"], 18)
        self.assertEqual(
            dialogue_history_payload(self.db.get(Conversation, conversation.id)),
            [
                {"role": "elderly", "content": "这两天心里很难受。"},
                {"role": "agent", "content": "听起来您这两天心里很不好受。"},
            ],
        )

    def test_daily_chat_has_no_scenario(self):
        conversation = create_conversation(self.db, self.participant.id, "daily_chat")
        payload = conversation_payload(conversation)
        self.assertIsNone(payload["scenario_id"])
        self.assertEqual(payload["scenario"], {})
        result = process_turn(
            self.db,
            conversation,
            content="今天天气不错。",
            idempotency_key="idem-daily-0001",
            daily_factory=FakeDailyAgent,
        )
        self.assertEqual(result["reply"], "我在听呢。")

    def test_llm_cbt_is_stateless_and_receives_persisted_history(self):
        conversation = create_conversation(self.db, self.participant.id, "cbt")
        confirm_scenario(self.db, conversation)
        process_turn(
            self.db,
            conversation,
            content="我觉得很孤独。",
            idempotency_key="idem-state-0001",
            cbt_factory=FakeLLMCBTAgent,
        )
        self.db.expire_all()
        conversation = self.db.get(Conversation, conversation.id)
        process_turn(
            self.db,
            conversation,
            content="每天都没人说话。",
            idempotency_key="idem-state-0002",
            cbt_factory=FakeLLMCBTAgent,
        )
        self.assertEqual(
            [item["content"] for item in FakeLLMCBTAgent.histories[-1]],
            [
                "我觉得很孤独。",
                "听起来您这两天心里很不好受。",
                "每天都没人说话。",
            ],
        )
        self.db.expire_all()
        self.assertIsNone(self.db.get(Conversation, conversation.id).agent_state_encrypted)

    def test_provider_failure_is_audited_without_plaintext(self):
        conversation = create_conversation(self.db, self.participant.id, "daily_chat")
        with self.assertRaisesRegex(RuntimeError, "simulated provider failure"):
            process_turn(
                self.db,
                conversation,
                content="请制造一个测试错误。",
                idempotency_key="idem-error-0001",
                daily_factory=ErrorDailyAgent,
            )
        event = self.db.scalar(select(TurnEvent).where(TurnEvent.conversation_id == conversation.id))
        self.assertEqual(event.status, "error")
        self.assertEqual(event.error_type, "RuntimeError")
        self.assertNotIn("simulated provider failure", event.error_encrypted)
        self.assertEqual(decrypt_text(event.error_encrypted), "simulated provider failure")

    def test_llm_cbt_safety_intercept_is_audited_without_model_call(self):
        conversation = create_conversation(self.db, self.participant.id, "cbt")
        confirm_scenario(self.db, conversation)

        result = process_turn(
            self.db,
            conversation,
            content="我不想活了。",
            idempotency_key="idem-safety-0001",
            cbt_factory=FakeLLMCBTAgent,
        )

        self.assertEqual(result["status"], "safety")
        self.assertEqual(result["safety_event"], "keyword_safety_intercept")
        self.assertEqual(result["trace"]["implementation"], "llm_prompt_only")
        self.assertEqual(FakeLLMCBTAgent.histories, [])
        event = self.db.scalar(select(TurnEvent).where(TurnEvent.conversation_id == conversation.id))
        self.assertEqual(event.status, "safety")
        self.assertEqual(event.safety_event, "keyword_safety_intercept")

    def test_idempotency_returns_same_reply_without_extra_messages(self):
        conversation = create_conversation(self.db, self.participant.id, "daily_chat")
        first = process_turn(
            self.db,
            conversation,
            content="你好。",
            idempotency_key="idem-repeat-001",
            daily_factory=FakeDailyAgent,
        )
        second = process_turn(
            self.db,
            conversation,
            content="这条内容不会再次保存。",
            idempotency_key="idem-repeat-001",
            daily_factory=FakeDailyAgent,
        )
        self.assertEqual(first["reply"], second["reply"])
        self.assertTrue(second["deduplicated"])
        self.db.expire_all()
        self.assertEqual(len(self.db.get(Conversation, conversation.id).messages), 2)

    def test_azure_result_keeps_deployment_api_version_and_usage(self):
        client = AzureChatCompletionsClient(
            endpoint="https://example.invalid",
            api_key="test",
            deployment="gpt-test",
            api_version="2026-test",
        )
        result = client._extract_result(
            {
                "model": "model-build-1",
                "choices": [{"message": {"content": "回复"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
            },
            request_id="azure-request-id",
        )
        self.assertEqual(result.text, "回复")
        self.assertEqual(result.deployment, "gpt-test")
        self.assertEqual(result.api_version, "2026-test")
        self.assertEqual(result.request_id, "azure-request-id")
        self.assertEqual(result.usage["total_tokens"], 5)

class WebAppApiFlowTest(unittest.TestCase):
    def test_invite_consent_and_cbt_scenario_flow(self):
        with TestClient(app) as client:
            landing = client.get("/")
            self.assertEqual(landing.status_code, 200)
            self.assertIn("输入你的实验邀请码", landing.text)
            login = client.post("/api/session/invite", json={"code": "test-invite"})
            self.assertEqual(login.status_code, 200)
            csrf = client.cookies.get("csrf_token")
            headers = {"X-CSRF-Token": csrf}

            denied = client.post("/api/conversations", json={"mode": "cbt"}, headers=headers)
            self.assertEqual(denied.status_code, 403)
            consent = client.post("/api/consents", json={"agreed": True}, headers=headers)
            self.assertEqual(consent.status_code, 200)
            created = client.post("/api/conversations", json={"mode": "cbt"}, headers=headers)
            self.assertEqual(created.status_code, 200)
            conversation_id = created.json()["id"]
            self.assertTrue(created.json()["scenario_id"])

            scenario_page = client.get(f"/conversations/{conversation_id}")
            self.assertEqual(scenario_page.status_code, 200)
            self.assertIn("下面的信息只会展示给你", scenario_page.text)

            scenario = client.get(f"/api/conversations/{conversation_id}/scenario")
            self.assertEqual(scenario.status_code, 200)
            self.assertFalse(scenario.json()["confirmed"])
            confirmed = client.post(
                f"/api/conversations/{conversation_id}/scenario/confirm",
                json={},
                headers=headers,
            )
            self.assertEqual(confirmed.status_code, 200)
            restored = client.get(f"/api/conversations/{conversation_id}")
            self.assertEqual(restored.json()["scenario_id"], created.json()["scenario_id"])
            self.assertTrue(restored.json()["scenario_confirmed"])

            chat_page = client.get(f"/conversations/{conversation_id}")
            self.assertEqual(chat_page.status_code, 200)
            self.assertIn("语境卡仅供你查看", chat_page.text)
            ended = client.post(f"/api/conversations/{conversation_id}/end", json={}, headers=headers)
            self.assertEqual(ended.status_code, 200)
            self.assertEqual(client.get(f"/api/conversations/{conversation_id}").json()["status"], "ended")

            admin_login = client.post("/api/admin/login", json={"password": "test-admin-password"})
            self.assertEqual(admin_login.status_code, 200)
            admin_list = client.get("/admin")
            self.assertEqual(admin_list.status_code, 200)
            self.assertIn("实验会话数据", admin_list.text)
            admin_detail = client.get(f"/admin/conversations/{conversation_id}")
            self.assertEqual(admin_detail.status_code, 200)
            self.assertIn("运行审计", admin_detail.text)
            json_export = client.get(f"/admin/exports/{conversation_id}.json")
            self.assertEqual(json_export.status_code, 200)
            self.assertEqual(json_export.json(), [])
            self.assertIn("dialogue-history-", json_export.headers["content-disposition"])
            csv_export = client.get(f"/admin/exports/{conversation_id}.csv")
            self.assertEqual(csv_export.status_code, 200)
            self.assertIn("conversation_id", csv_export.text)

            admin_headers = {"X-CSRF-Token": client.cookies.get("csrf_token")}
            deleted = client.delete(f"/api/admin/conversations/{conversation_id}", headers=admin_headers)
            self.assertEqual(deleted.status_code, 200)
            self.assertEqual(client.get(f"/admin/conversations/{conversation_id}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
