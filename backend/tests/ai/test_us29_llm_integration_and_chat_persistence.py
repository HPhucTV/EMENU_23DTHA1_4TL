"""Kiểm thử nghiệm thu US-29 (MC-39): Tích hợp LLM Ollama (US-15), lưu hội thoại & fallback lỗi/timeout."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.config import AISettings
from app.ai.ollama_client import OllamaClient
from app.ai.pii_masker import MASK_PHONE
from app.api.v1.chat_router import get_ollama_client
from app.core.database import build_engine, get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.ai_models import ChatMessage, ChatSession
from app.models.core_models import User
from scripts.seed_ai import seed_knowledge_docs
from scripts.seed_core import seed_all_core

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_test_env(
    tmp_path: Path, db_name: str = "us29_llm_chat.db"
) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / db_name
    db_url = f"sqlite+pysqlite:///{db_file.as_posix()}"

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "heads")

    engine = build_engine(db_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    return TestClient(app), session_factory


def test_us29_calls_ollama_with_locked_us15_config_and_ai_disclosure(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us29_config.db")
    captured_payloads: list[dict[str, Any]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            captured_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(
                200,
                json={
                    "model": "gemma3:4b",
                    "message": {
                        "role": "assistant",
                        "content": "Dạ em là trợ lý AI của Vườn Phố, nhà hàng có món chay thanh đạm phù hợp ạ.",
                    },
                },
            )
        return httpx.Response(
            200,
            json={"models": [{"name": "gemma3:4b"}]},
        )

    settings = AISettings(_env_file=None)
    mock_ollama = OllamaClient(
        settings=settings,
        transport=httpx.MockTransport(_handler),
    )
    app.dependency_overrides[get_ollama_client] = lambda: mock_ollama
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

        res = client.post(
            "/api/v1/chat/messages",
            json={"message": "Gợi ý giúp mình vài món chay dưới 100k nhé"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["is_ai_assistant"] is True
        assert body["is_fallback"] is False
        assert body["model"] == "gemma3:4b"

        assert len(captured_payloads) == 1
        sent = captured_payloads[0]
        assert sent["model"] == "gemma3:4b"
        assert sent["stream"] is False
        assert sent["keep_alive"] == "10m"
        assert sent["options"]["temperature"] == 0.2
        assert sent["options"]["num_predict"] == 220

        system_msg = sent["messages"][0]
        assert system_msg["role"] == "system"
        assert "trợ lý ảo AI" in system_msg["content"]
        assert "Nhà hàng Ẩm thực Vườn Phố" in system_msg["content"]
    finally:
        app.dependency_overrides.clear()


def test_us29_switches_to_us15_fallback_model_when_primary_missing(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us29_fallback_model.db")
    attempted_models: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llama3.1:8b"}]})
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.10.0"})
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": []})
        if request.url.path == "/api/chat":
            payload = json.loads(request.content.decode("utf-8"))
            attempted_models.append(payload["model"])
            if payload["model"] == "gemma3:4b":
                return httpx.Response(
                    404,
                    json={"error": "model 'gemma3:4b' not found"},
                )
            return httpx.Response(
                200,
                json={
                    "model": "llama3.1:8b",
                    "message": {
                        "role": "assistant",
                        "content": "Dạ nhà hàng mở cửa từ 10:00 đến 22:00 hằng ngày ạ.",
                    },
                },
            )
        return httpx.Response(404)

    settings = AISettings(_env_file=None)
    mock_ollama = OllamaClient(
        settings=settings,
        transport=httpx.MockTransport(_handler),
    )
    app.dependency_overrides[get_ollama_client] = lambda: mock_ollama
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

        health_res = client.get("/api/v1/chat/health")
        assert health_res.status_code == 200
        health = health_res.json()
        assert health["configured_model"] == "gemma3:4b"
        assert health["fallback_model"] == "llama3.1:8b"
        assert health["active_model"] == "llama3.1:8b"
        assert health["is_fallback"] is False

        chat_res = client.post(
            "/api/v1/chat/messages",
            json={"message": "Nhà hàng mở cửa mấy giờ vậy?"},
        )
        assert chat_res.status_code == 200
        data = chat_res.json()
        assert data["is_fallback"] is False
        assert data["model"] == "llama3.1:8b"
        assert attempted_models == ["gemma3:4b", "llama3.1:8b"]
    finally:
        app.dependency_overrides.clear()


def test_us29_persists_multi_turn_conversation_and_restores_history(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us29_persistence.db")
    captured_payloads: list[dict[str, Any]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            captured_payloads.append(json.loads(request.content.decode("utf-8")))
            idx = len(captured_payloads)
            return httpx.Response(
                200,
                json={
                    "model": "gemma3:4b",
                    "message": {
                        "role": "assistant",
                        "content": (
                            "Dạ em đã ghi nhận anh/chị muốn tìm món chay dưới 100k ạ."
                            if idx == 1
                            else "Dạ nhà hàng mở cửa từ 10:00 đến 22:00 hằng ngày (GMT+7) ạ."
                        ),
                    },
                },
            )
        return httpx.Response(200, json={"models": [{"name": "gemma3:4b"}]})

    settings = AISettings(_env_file=None)
    mock_ollama = OllamaClient(
        settings=settings,
        transport=httpx.MockTransport(_handler),
    )
    app.dependency_overrides[get_ollama_client] = lambda: mock_ollama
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)
            customer = User(
                email="khach.us29@example.com",
                full_name="Khách US29",
                phone="0901122334",
                password_hash=hash_password("MatKhau123!"),
                role="customer",
                is_active=True,
                email_verified=True,
            )
            db.add(customer)
            db.commit()
            db.refresh(customer)
            customer_id = customer.id
            token = create_access_token(
                user_id=customer_id,
                role="customer",
            ).access_token

        auth_headers = {"Authorization": f"Bearer {token}"}

        sess_res = client.post(
            "/api/v1/chat/sessions",
            json={"channel": "web", "locale": "vi-VN"},
            headers=auth_headers,
        )
        assert sess_res.status_code == 201
        sess_data = sess_res.json()
        session_id = sess_data["session_id"]
        assert sess_data["user_id"] == customer_id

        # Lượt 1 có SĐT -> kiểm tra che PII khi lưu DB & gửi Ollama
        turn1 = client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": session_id,
                "message": "Gợi ý món chay dưới 100k, số mình là 0909888777",
            },
            headers=auth_headers,
        )
        assert turn1.status_code == 200
        assert turn1.json()["pii_masked"] is True
        assert len(turn1.json()["dish_cards"]) >= 1

        # Lượt 2 -> kiểm tra lịch sử lượt 1 đã che PII được chuyển tiếp cho Ollama
        turn2 = client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": session_id,
                "message": "Nhà hàng mở cửa mấy giờ?",
            },
            headers=auth_headers,
        )
        assert turn2.status_code == 200
        assert len(captured_payloads) == 2

        turn2_history_text = json.dumps(
            captured_payloads[1]["messages"], ensure_ascii=False
        )
        assert "0909888777" not in turn2_history_text
        assert MASK_PHONE in turn2_history_text
        assert "món chay" in turn2_history_text

        # Khôi phục lịch sử qua REST API
        history_res = client.get(f"/api/v1/chat/sessions/{session_id}/messages")
        assert history_res.status_code == 200
        history = history_res.json()
        assert history["user_id"] == customer_id
        assert history["total_messages"] == 4
        msgs = history["messages"]
        assert [m["sender"] for m in msgs] == ["user", "assistant", "user", "assistant"]
        assert "0909888777" not in msgs[0]["content"]
        assert MASK_PHONE in msgs[0]["content"]
        assert len(msgs[1]["dish_cards"]) >= 1
        assert msgs[1]["model"] == "gemma3:4b"
        assert msgs[1]["latency_ms"] is not None
        assert msgs[3]["model"] == "gemma3:4b"

        # Kiểm chứng trực tiếp bản ghi DB
        with session_factory() as db:
            db_session = db.get(ChatSession, uuid.UUID(session_id))
            assert db_session is not None
            assert db_session.user_id == customer_id
            db_messages = list(
                db.scalars(
                    select(ChatMessage)
                    .where(ChatMessage.session_id == db_session.id)
                    .order_by(ChatMessage.id.asc())
                )
            )
            assert len(db_messages) == 4
    finally:
        app.dependency_overrides.clear()


def test_us29_timeout_and_error_return_clean_fallback_with_menu_and_booking_guidance(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us29_errors.db")
    with session_factory() as db:
        seed_all_core(db)
        seed_knowledge_docs(db)

    scenarios: list[tuple[str, Any, str, str | None]] = [
        (
            "timeout",
            lambda req: (_ for _ in ()).throw(
                httpx.ReadTimeout("Timed out", request=req)
            ),
            "MODEL_TIMEOUT",
            "quá thời gian",
        ),
        (
            "connect_error",
            lambda req: (_ for _ in ()).throw(
                httpx.ConnectError("Connection refused", request=req)
            ),
            "MODEL_UNAVAILABLE",
            None,
        ),
        (
            "http_500",
            lambda _req: httpx.Response(500, json={"error": "internal error"}),
            "MODEL_UNAVAILABLE",
            None,
        ),
    ]

    for name, handler_fn, expected_reason, expected_phrase in scenarios:
        settings = AISettings(
            _env_file=None,
            ollama_max_retries=0,
            ollama_retry_backoff_seconds=0.0,
        )
        mock_ollama = OllamaClient(
            settings=settings,
            transport=httpx.MockTransport(handler_fn),
        )

        def _override_ollama() -> OllamaClient:
            return mock_ollama

        app.dependency_overrides[get_ollama_client] = _override_ollama
        try:
            res = client.post(
                "/api/v1/chat/messages",
                json={"message": f"Gợi ý món ăn ngon ({name})"},
            )
            assert res.status_code == 200, f"Scenario {name} failed"
            body = res.json()
            assert body["is_ai_assistant"] is True
            assert body["is_fallback"] is True
            assert body["fallback_reason"] == expected_reason
            assert "/menu" in body["reply"]
            assert "/booking" in body["reply"]
            if expected_phrase:
                assert expected_phrase in body["reply"].lower()

            with session_factory() as db:
                saved = db.get(ChatMessage, body["message_id"])
                assert saved is not None
                assert saved.is_fallback is True
                assert (
                    isinstance(saved.response_meta_json, dict)
                    and saved.response_meta_json.get("fallback_reason")
                    == expected_reason
                )
        finally:
            app.dependency_overrides.pop(get_ollama_client, None)

    app.dependency_overrides.clear()
