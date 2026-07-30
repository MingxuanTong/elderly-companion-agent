from __future__ import annotations

import json
import hashlib
import os
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch


TEST_DB = tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False)
TEST_DB.close()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{TEST_DB.name}")
os.environ.setdefault("APP_SECRET", "test-app-secret")
os.environ.setdefault("INVITE_CODES", "student-test:test-invite")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("COOKIE_SECURE", "false")

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from agent_runtime import AgentTurnResult
from azure_chat_client import ChatCompletionResult
from azure_chat_client import AzureChatCompletionsClient
from webapp.config import _database_url
from webapp.courses import COURSE_CATALOG, INITIAL_MESSAGE, LESSON_1_VERSION, process_course_answer
from webapp.database import Base, engine_options_for
from webapp.main import app, startup
from webapp.models import Conversation, Participant, RateLimitBucket, TurnEvent
from webapp.rate_limit import _increment_bucket, _key_hash, enforce_rate_limit
from webapp.security import decrypt_json, decrypt_text, encrypt_text, hash_secret
from webapp.scenarios import SCENARIOS
from webapp.services import (
    confirm_scenario,
    conversation_payload,
    create_conversation,
    dialogue_history_payload,
    full_export_payload,
    process_turn,
)
from webapp.timezone import format_utc8, isoformat_utc8
from llm_cbt.prompt import LLM_CBT_SYSTEM_PROMPT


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
        self.assertEqual(conversation.agent_version, "cbt-v1")
        self.assertEqual(
            conversation.agent_prompt_hash,
            hashlib.sha256(LLM_CBT_SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
        )
        first_payload = conversation_payload(conversation)
        self.assertTrue(conversation.scenario_id)
        self.assertEqual(conversation.scenario_version, "2.0")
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
        for private_field in (
            "background",
            "recent_event",
            "automatic_thought",
            "deeper_meaning",
            "intermediate_belief",
            "emotion",
            "coping_strategy",
            "resources",
            "opening",
        ):
            self.assertNotIn(first_payload["scenario"][private_field], sent_json)
        self.assertEqual(result["trace"]["implementation"], "llm_prompt_only")

        self.db.expire_all()
        exported = full_export_payload(self.db.get(Conversation, conversation.id))
        self.assertEqual(exported["scenario"]["id"], first_payload["scenario"]["id"])
        self.assertEqual(exported["turn_events"][0]["model"], "test-model")
        self.assertEqual(exported["turn_events"][0]["deployment"], "test-deployment")
        self.assertEqual(exported["turn_events"][0]["api_version"], "test-api-version")
        self.assertEqual(exported["turn_events"][0]["usage"]["total_tokens"], 18)
        self.assertEqual(exported["turn_events"][0]["agent_version"], "cbt-v1")
        self.assertEqual(exported["turn_events"][0]["agent_prompt_hash"], conversation.agent_prompt_hash)
        self.assertEqual(
            dialogue_history_payload(self.db.get(Conversation, conversation.id)),
            [
                {"role": "elderly", "content": "这两天心里很难受。"},
                {"role": "agent", "content": "听起来您这两天心里很不好受。"},
            ],
        )
    def test_all_cbt_scenarios_use_ccd_inspired_version_two_schema(self):
        expected_fields = {
            "background",
            "recent_event",
            "automatic_thought",
            "deeper_meaning",
            "intermediate_belief",
            "emotion",
            "behavior",
            "coping_strategy",
            "resources",
            "opening",
        }
        self.assertEqual(
            set(SCENARIOS),
            {
                "loneliness",
                "loneliness_after_move",
                "loneliness_activity_withdrawal",
                "children_relationship",
                "children_relationship_cancelled_visit",
                "children_relationship_disagreement",
                "health_anxiety",
                "health_anxiety_palpitations",
                "health_anxiety_test_result",
            },
        )
        for scenario in SCENARIOS.values():
            self.assertEqual(scenario["version"], "2.0")
            self.assertTrue(expected_fields.issubset(scenario))
            for field in expected_fields:
                self.assertIsInstance(scenario[field], str)
                self.assertTrue(scenario[field].strip())
        expected_titles = {
            "loneliness": "独居与孤独",
            "children_relationship": "子女关系担忧",
            "health_anxiety": "身体不适与健康担忧",
        }
        for scenario_id, scenario in SCENARIOS.items():
            theme = next(theme for theme in expected_titles if scenario_id.startswith(theme))
            self.assertEqual(scenario["title"], expected_titles[theme])

    def test_course_catalog_and_lesson_one_structured_flow(self):
        self.assertEqual(len(COURSE_CATALOG), 8)
        self.assertTrue(COURSE_CATALOG[0]["available"])
        self.assertTrue(all(not item["available"] for item in COURSE_CATALOG[1:]))

        conversation = create_conversation(
            self.db,
            self.participant.id,
            "cbt",
            lesson_id="lesson-1",
        )
        payload = conversation_payload(conversation)
        self.assertEqual(payload["lesson_id"], "lesson-1")
        self.assertEqual(payload["lesson_version"], LESSON_1_VERSION)
        self.assertIsNone(payload["scenario_id"])
        self.assertEqual(payload["scenario"], {})
        self.assertEqual(payload["course"]["current_step"], "welcome")
        self.assertEqual(payload["messages"][0]["content"], INITIAL_MESSAGE)
        self.assertNotIn("welcome", conversation.agent_state_encrypted)
        self.assertEqual(decrypt_json(conversation.agent_state_encrypted)["step"], "welcome")

        result = process_turn(
            self.db,
            conversation,
            content="已看完，继续",
            idempotency_key="idem-course-0001",
            cbt_factory=FakeLLMCBTAgent,
        )
        self.assertEqual(result["trace"]["implementation"], "structured_cbt_course")
        self.assertEqual(result["course"]["current_step"], "mood")
        self.assertEqual(FakeLLMCBTAgent.histories, [])
        self.db.expire_all()
        reloaded = self.db.get(Conversation, conversation.id)
        self.assertEqual(decrypt_json(reloaded.agent_state_encrypted)["step"], "mood")
        self.assertEqual([message.role for message in reloaded.messages], ["agent", "learner", "agent"])

    def test_lesson_one_engine_completes_all_xmind_sections(self):
        state = {
            "lesson_id": "lesson-1",
            "lesson_version": LESSON_1_VERSION,
            "step": "welcome",
            "answers": {},
            "quiz_results": {},
            "completed": False,
        }
        answers = [
            "继续",
            "6",
            "开会时被同事打断。",
            "开会时，同事在我发言中途打断了我。",
            "他觉得我的意见不重要。",
            "8",
            "继续",
            "生气和难过",
            "7",
            "继续",
            "我不再发言，会后也避开了他。",
            "继续",
            "我发现是自己的解读让情绪更强。",
            "继续",
            "别人和我打招呼时，我没有想到合适的话。",
            "不回应会显得不礼貌，也会影响关系。",
            "我感到紧张。",
            "我会拼命想和人说话。",
            "继续",
            "我希望能更平静地表达需要。",
        ]
        for answer in answers:
            result = process_course_answer(state, answer)
            state = result.state
        self.assertTrue(state["completed"])
        self.assertEqual(state["step"], "complete")
        self.assertEqual(sum(item["correct"] for item in state["quiz_results"].values()), 4)
        self.assertEqual(state["answers"]["goal"], answers[-1])

    def test_course_safety_intercept_does_not_advance_progress(self):
        conversation = create_conversation(
            self.db,
            self.participant.id,
            "cbt",
            lesson_id="lesson-1",
        )
        before = decrypt_json(conversation.agent_state_encrypted)
        result = process_turn(
            self.db,
            conversation,
            content="我不想活了。",
            idempotency_key="idem-course-safety-001",
            cbt_factory=FakeLLMCBTAgent,
        )
        self.assertEqual(result["status"], "safety")
        self.assertEqual(result["trace"]["implementation"], "structured_cbt_course")
        self.assertEqual(result["course"]["current_step"], "welcome")
        self.assertEqual(FakeLLMCBTAgent.histories, [])
        self.db.expire_all()
        reloaded = self.db.get(Conversation, conversation.id)
        self.assertEqual(decrypt_json(reloaded.agent_state_encrypted), before)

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

    def test_conversation_time_is_displayed_in_utc8(self):
        self.assertEqual(
            format_utc8("2026-07-23T02:03:00+00:00"),
            "2026-07-23 10:03",
        )
        self.assertEqual(
            format_utc8("2026-07-22T18:03:00+00:00", "%Y-%m-%d"),
            "2026-07-23",
        )
        self.assertEqual(
            isoformat_utc8(datetime(2026, 7, 23, 2, 3, tzinfo=timezone.utc)),
            "2026-07-23T10:03:00+08:00",
        )

    def test_api_and_export_times_use_utc8_offset(self):
        conversation = create_conversation(self.db, self.participant.id, "daily_chat")
        conversation.started_at = datetime(2026, 7, 23, 2, 3, tzinfo=timezone.utc)
        self.db.commit()
        process_turn(
            self.db,
            conversation,
            content="今天想聊聊天。",
            idempotency_key="idem-timezone-0001",
            daily_factory=FakeDailyAgent,
        )
        self.db.expire_all()
        conversation = self.db.get(Conversation, conversation.id)

        payload = conversation_payload(conversation)
        self.assertEqual(payload["started_at"], "2026-07-23T10:03:00+08:00")
        self.assertTrue(payload["messages"])
        self.assertTrue(all(message["created_at"].endswith("+08:00") for message in payload["messages"]))

        exported = full_export_payload(conversation)
        self.assertEqual(exported["started_at"], "2026-07-23T10:03:00+08:00")
        self.assertTrue(exported["turn_events"])
        self.assertTrue(all(event["created_at"].endswith("+08:00") for event in exported["turn_events"]))
        self.assertTrue(all(event["completed_at"].endswith("+08:00") for event in exported["turn_events"]))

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

    def test_database_rate_limit_is_shared_and_hashes_the_key(self):
        raw_key = "invite:203.0.113.8"
        key_hash = _key_hash(raw_key)
        window_start = datetime.now(timezone.utc).replace(second=0, microsecond=0)

        self.assertNotIn(raw_key, key_hash)
        self.assertEqual(_increment_bucket(self.db, key_hash, window_start), 1)
        self.assertEqual(_increment_bucket(self.db, key_hash, window_start), 2)
        self.assertEqual(self.db.get(RateLimitBucket, key_hash).request_count, 2)

        next_window = window_start + timedelta(minutes=1)
        self.assertEqual(_increment_bucket(self.db, key_hash, next_window), 1)

    def test_database_rate_limit_rejects_requests_over_limit(self):
        rate_settings = SimpleNamespace(app_secret="rate-test-secret", rate_limit_per_minute=1)
        with patch("webapp.rate_limit.settings", rate_settings):
            enforce_rate_limit(self.db, "admin-login:203.0.113.9")
            with self.assertRaises(HTTPException) as raised:
                enforce_rate_limit(self.db, "admin-login:203.0.113.9")
        self.assertEqual(raised.exception.status_code, 429)


class VercelDeploymentTest(unittest.TestCase):
    def test_supabase_postgres_url_uses_psycopg_driver(self):
        with patch.dict(os.environ, {"POSTGRES_URL": "postgres://user:pass@pooler.invalid:6543/postgres"}):
            os.environ.pop("DATABASE_URL", None)
            self.assertEqual(
                _database_url(),
                "postgresql+psycopg://user:pass@pooler.invalid:6543/postgres",
            )

    def test_supabase_postgres_url_removes_platform_only_query_options(self):
        url = (
            "postgres://user:pass@pooler.invalid:6543/postgres"
            "?supa=base-pooler.x&workaround=supabase-pooler.vercel&sslmode=require"
        )
        with patch.dict(os.environ, {"POSTGRES_URL": url}):
            os.environ.pop("DATABASE_URL", None)
            self.assertEqual(
                _database_url(),
                "postgresql+psycopg://user:pass@pooler.invalid:6543/postgres?sslmode=require",
            )

    def test_transaction_pool_disables_client_pool_and_prepared_statements(self):
        options = engine_options_for("postgresql+psycopg://example.invalid/postgres", "transaction")
        self.assertIs(options["poolclass"], NullPool)
        self.assertIsNone(options["connect_args"]["prepare_threshold"])

    def test_vercel_startup_does_not_run_schema_or_invite_bootstrap(self):
        vercel_settings = SimpleNamespace(is_production=False, is_vercel=True)
        with (
            patch("webapp.main.settings", vercel_settings),
            patch("webapp.main.init_database") as init_database,
            patch("webapp.main.bootstrap_invites") as bootstrap_invites,
        ):
            startup()
        init_database.assert_not_called()
        bootstrap_invites.assert_not_called()

    def test_root_entrypoint_exports_fastapi_app(self):
        from app import app as vercel_app

        self.assertIs(vercel_app, app)


class WebAppApiFlowTest(unittest.TestCase):
    def test_home_navigation_and_participant_logout(self):
        with TestClient(app) as client:
            login = client.post("/api/session/invite", json={"code": "test-invite"})
            self.assertEqual(login.status_code, 200)
            csrf = client.cookies.get("csrf_token")

            home = client.get("/app")
            self.assertEqual(home.status_code, 200)
            self.assertIn('href="#conversation-history"', home.text)
            self.assertIn('id="conversation-history"', home.text)
            self.assertIn('id="logout-button"', home.text)
            self.assertIn("/static/app.js?v=20260730-1", home.text)

            rejected = client.post("/api/session/logout")
            self.assertEqual(rejected.status_code, 403)
            logged_out = client.post(
                "/api/session/logout",
                json={},
                headers={"X-CSRF-Token": csrf},
            )
            self.assertEqual(logged_out.status_code, 200)
            self.assertTrue(logged_out.json()["ok"])
            self.assertIsNone(client.cookies.get("participant_session"))
            self.assertIsNone(client.cookies.get("csrf_token"))
            self.assertEqual(client.get("/app").status_code, 401)
            self.assertIn("输入你的实验邀请码", client.get("/").text)

    def test_invite_consent_and_cbt_course_flow(self):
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

            catalog = client.get("/courses")
            self.assertEqual(catalog.status_code, 200)
            self.assertIn("把复杂的改变", catalog.text)
            self.assertIn("LESSON 08", catalog.text)
            self.assertIn('data-start-lesson="lesson-1"', catalog.text)
            self.assertIn("内容接入后开放", catalog.text)

            created = client.post(
                "/api/conversations",
                json={"mode": "cbt", "lesson_id": "lesson-1"},
                headers=headers,
            )
            self.assertEqual(created.status_code, 200)
            created_json = created.json()
            conversation_id = created_json["id"]
            course_version = created_json["agent_version"]
            self.assertEqual(created_json["lesson_id"], "lesson-1")
            self.assertIsNone(created_json["scenario_id"])
            self.assertEqual(created_json["course"]["current_step"], "welcome")
            self.assertEqual(len(created_json["messages"]), 1)

            lesson_page = client.get(f"/conversations/{conversation_id}")
            self.assertEqual(lesson_page.status_code, 200)
            self.assertIn("认知行为三角", lesson_page.text)
            self.assertIn("/static/course/lesson-1/course-overview.png", lesson_page.text)
            self.assertIn('data-input-type="ack"', lesson_page.text)
            self.assertIn("/static/app.js?v=20260730-1", lesson_page.text)

            scenario = client.get(f"/api/conversations/{conversation_id}/scenario")
            self.assertEqual(scenario.status_code, 404)
            first_turn = client.post(
                f"/api/conversations/{conversation_id}/messages",
                json={"content": "已看完，继续", "idempotency_key": "api-course-turn-001"},
                headers=headers,
            )
            self.assertEqual(first_turn.status_code, 200)
            self.assertEqual(first_turn.json()["trace"]["implementation"], "structured_cbt_course")
            self.assertEqual(first_turn.json()["course"]["current_step"], "mood")
            restored = client.get(f"/api/conversations/{conversation_id}").json()
            self.assertEqual([message["role"] for message in restored["messages"]], ["agent", "learner", "agent"])
            lesson_page = client.get(f"/conversations/{conversation_id}")
            self.assertIn('data-input-type="scale-1-10"', lesson_page.text)

            abandoned = client.post(
                "/api/conversations",
                json={"mode": "cbt", "lesson_id": "lesson-1"},
                headers=headers,
            )
            self.assertEqual(abandoned.status_code, 200)
            abandoned_id = abandoned.json()["id"]
            discarded = client.delete(f"/api/conversations/{abandoned_id}", headers=headers)
            self.assertEqual(discarded.status_code, 200)
            self.assertEqual(client.get(f"/api/conversations/{abandoned_id}").status_code, 404)
            self.assertNotIn(abandoned_id, client.get("/app").text)

            ended = client.post(f"/api/conversations/{conversation_id}/end", json={}, headers=headers)
            self.assertEqual(ended.status_code, 200)
            self.assertEqual(client.get(f"/api/conversations/{conversation_id}").json()["status"], "ended")

            daily_created = client.post("/api/conversations", json={"mode": "daily_chat"}, headers=headers)
            self.assertEqual(daily_created.status_code, 200)
            daily_conversation_id = daily_created.json()["id"]
            client.post(f"/api/conversations/{daily_conversation_id}/end", json={}, headers=headers)
            active_cbt = client.post(
                "/api/conversations",
                json={"mode": "cbt", "lesson_id": "lesson-1"},
                headers=headers,
            )
            self.assertEqual(active_cbt.status_code, 200)
            active_cbt_id = active_cbt.json()["id"]

            admin_login = client.post("/api/admin/login", json={"password": "test-admin-password"})
            self.assertEqual(admin_login.status_code, 200)
            admin_list = client.get("/admin")
            self.assertEqual(admin_list.status_code, 200)
            self.assertIn("实验会话数据", admin_list.text)
            self.assertIn("导出全部已结束会话 JSON", admin_list.text)
            self.assertIn('formaction="/admin/exports/bulk/ended.json"', admin_list.text)
            self.assertIn("导出对话 JSON", admin_list.text)
            self.assertIn(
                'formaction="/admin/exports/bulk/ended-dialogues.json"',
                admin_list.text,
            )
            admin_detail = client.get(f"/admin/conversations/{conversation_id}")
            self.assertEqual(admin_detail.status_code, 200)
            self.assertIn("运行审计", admin_detail.text)
            self.assertIn("结构化课程流程", admin_detail.text)
            json_export = client.get(f"/admin/exports/{conversation_id}.json")
            self.assertEqual(json_export.status_code, 200)
            self.assertIn("dialogue-history-", json_export.headers["content-disposition"])
            self.assertEqual(
                [message["role"] for message in json_export.json()],
                ["agent", "learner", "agent"],
            )
            full_json_export = client.get(f"/admin/exports/{conversation_id}/full.json")
            self.assertEqual(full_json_export.status_code, 200)
            self.assertEqual(full_json_export.json()["agent_version"], course_version)
            self.assertTrue(full_json_export.json()["agent_prompt_hash"])
            self.assertEqual(full_json_export.json()["lesson_id"], "lesson-1")
            self.assertEqual(full_json_export.json()["course"]["current_step"], "mood")
            csv_export = client.get(f"/admin/exports/{conversation_id}.csv")
            self.assertEqual(csv_export.status_code, 200)
            self.assertIn("conversation_id", csv_export.text)
            self.assertIn("agent_version", csv_export.text)
            self.assertIn("turn_agent_version", csv_export.text)
            self.assertIn("lesson_id", csv_export.text)
            dialogue_json_export = client.get(
                "/admin/exports/bulk/ended-dialogues.json",
                params={"mode": "cbt", "agent_version": course_version},
            )
            self.assertEqual(dialogue_json_export.status_code, 200)
            history_key = "history_dialogue_lesson-1"
            self.assertEqual(
                dialogue_json_export.json(),
                [{history_key: json_export.json()}],
            )
            self.assertEqual(
                list(dialogue_json_export.json()[0]),
                [history_key],
            )
            self.assertNotIn("history_dialogue", dialogue_json_export.json()[0])
            self.assertNotIn(conversation_id, dialogue_json_export.text)
            self.assertNotIn(daily_conversation_id, dialogue_json_export.text)
            self.assertNotIn(active_cbt_id, dialogue_json_export.text)
            daily_dialogue_json_export = client.get(
                "/admin/exports/bulk/ended-dialogues.json",
                params={
                    "mode": "daily_chat",
                    "agent_version": daily_created.json()["agent_version"],
                },
            )
            self.assertEqual(daily_dialogue_json_export.status_code, 200)
            self.assertEqual(
                daily_dialogue_json_export.json(),
                [{"history_dialogue_daily_chat": []}],
            )
            bulk_json_export = client.get(
                "/admin/exports/bulk/ended.json",
                params={"mode": "cbt", "agent_version": course_version},
            )
            self.assertEqual(bulk_json_export.status_code, 200)
            self.assertEqual([item["id"] for item in bulk_json_export.json()], [conversation_id])
            self.assertEqual(bulk_json_export.json()[0]["status"], "ended")
            self.assertEqual(bulk_json_export.json()[0]["agent_version"], course_version)

            admin_headers = {"X-CSRF-Token": client.cookies.get("csrf_token")}
            deleted = client.delete(f"/api/admin/conversations/{conversation_id}", headers=admin_headers)
            self.assertEqual(deleted.status_code, 200)
            self.assertEqual(client.get(f"/admin/conversations/{conversation_id}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
