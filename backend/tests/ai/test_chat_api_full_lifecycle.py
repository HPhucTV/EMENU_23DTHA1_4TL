"""Kiểm thử tự động WBS 1.9.5.2: Vòng đời đầy đủ `/api/v1/chat/*` (sessions, messages, history, feedback, expiry, JWT tùy chọn & rate-limit)."""

from datetime import timedelta
import json
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.config import AISettings
from app.ai.guardrails import SlidingWindowRateLimiter
from app.ai.ollama_client import OllamaClient
from app.ai.pii_masker import MASK_PHONE
from app.api.v1.chat_router import get_ollama_client, get_rate_limiter
from app.core.database import build_engine, get_db
from app.core.security import create_access_token, hash_password
from app.core.timezone import now_gmt7
from app.main import app
from app.models.ai_models import ChatMessage, ChatSession
from app.models.core_models import User
from scripts.seed_ai import seed_knowledge_docs
from scripts.seed_core import seed_all_core

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_test_env(
    tmp_path: Path, db_name: str = "chat_lifecycle_1952.db"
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


def _make_mock_ollama_client(reply_text: str = "Dạ nhà hàng gợi ý món chay thanh đạm phù hợp ngân sách ạ.") -> OllamaClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            return httpx.Response(
                200,
                json={
                    "model": "gemma3:4b",
                    "message": {"role": "assistant", "content": reply_text},
                },
            )
        return httpx.Response(200, json={"models": [{"name": "gemma3:4b"}]})

    transport = httpx.MockTransport(handler)
    settings = AISettings(
        ollama_base_url="http://mock-ollama:11434",
        ollama_model="gemma3:4b",
        ollama_fallback_model="llama3.1:8b",
    )
    return OllamaClient(settings=settings, transport=transport)


def test_chat_full_lifecycle_sessions_messages_feedback_and_history(tmp_path: Path) -> None:
    client, session_factory = _setup_test_env(tmp_path, "lifecycle_full.db")
    mock_ollama = _make_mock_ollama_client()
    app.dependency_overrides[get_ollama_client] = lambda: mock_ollama
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

        # 1. Tạo session mới
        sess_res = client.post(
            "/api/v1/chat/sessions",
            json={"channel": "web", "locale": "vi-VN"},
        )
        assert sess_res.status_code == 201
        sess_data = sess_res.json()
        session_id = sess_data["session_id"]
        assert sess_data["user_id"] is None

        # 2. Gửi tin nhắn tư vấn món -> nhận dish_cards[] + message_id
        menu_res = client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": session_id,
                "message": "Nhà hàng có món chay nào giá dưới 100 nghìn không?",
            },
        )
        assert menu_res.status_code == 200
        menu_payload = menu_res.json()
        menu_msg_id = menu_payload["message_id"]
        assert menu_payload["session_id"] == session_id
        assert menu_payload["is_ai_assistant"] is True
        assert menu_payload["is_fallback"] is False
        assert len(menu_payload["dish_cards"]) >= 1

        # 3. Gửi tin nhắn đặt bàn -> booking_prefill_url & lưu booking_slots vào session
        booking_res = client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": session_id,
                "message": "Đặt bàn 4 người tối mai lúc 19h",
            },
        )
        assert booking_res.status_code == 200
        booking_payload = booking_res.json()
        assert booking_payload["booking_prefill_url"] is not None
        assert booking_payload["booking_prefill_url"].startswith("/booking?")

        # 4. Gửi feedback helpful kèm ghi chú có PII -> note được che SĐT khi lưu
        fb_res = client.post(
            f"/api/v1/chat/messages/{menu_msg_id}/feedback",
            json={
                "feedback": "helpful",
                "session_id": session_id,
                "note": "Gợi ý rất chuẩn, liên hệ mình 0901234567 nếu cần.",
            },
        )
        assert fb_res.status_code == 200
        fb_payload = fb_res.json()
        assert fb_payload["message_id"] == menu_msg_id
        assert fb_payload["session_id"] == session_id
        assert fb_payload["feedback"] == "helpful"
        assert "0901234567" not in (fb_payload["note"] or "")
        assert MASK_PHONE in (fb_payload["note"] or "")

        # Cho phép đổi lại đánh giá sang unhelpful không có note
        fb_update = client.post(
            f"/api/v1/chat/messages/{menu_msg_id}/feedback",
            json={"feedback": "unhelpful", "session_id": session_id},
        )
        assert fb_update.status_code == 200
        assert fb_update.json()["feedback"] == "unhelpful"
        assert fb_update.json()["note"] is None

        # 5. Xem chi tiết phiên
        detail_res = client.get(f"/api/v1/chat/sessions/{session_id}")
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert detail["session_id"] == session_id
        assert detail["message_count"] == 4
        assert detail["is_expired"] is False
        assert detail["booking_slots"] is not None
        assert detail["booking_slots"]["guests"] == 4

        # 6. Lấy lịch sử tin nhắn đã che PII & hydrate metadata
        history_res = client.get(f"/api/v1/chat/sessions/{session_id}/messages")
        assert history_res.status_code == 200
        history = history_res.json()
        assert history["total_messages"] == 4
        msgs = history["messages"]
        assert len(msgs) == 4
        assert [m["sender"] for m in msgs] == ["user", "assistant", "user", "assistant"]

        first_assistant = msgs[1]
        assert first_assistant["id"] == menu_msg_id
        assert first_assistant["feedback"] == "unhelpful"
        assert len(first_assistant["dish_cards"]) >= 1

        second_assistant = msgs[3]
        assert second_assistant["booking_prefill_url"] == booking_payload["booking_prefill_url"]

        # Kiểm chứng trực tiếp trong DB
        with session_factory() as db:
            db_msg = db.get(ChatMessage, menu_msg_id)
            assert db_msg is not None
            assert db_msg.feedback == "unhelpful"
    finally:
        app.dependency_overrides.clear()


def test_chat_feedback_validation_and_error_cases(tmp_path: Path) -> None:
    client, session_factory = _setup_test_env(tmp_path, "feedback_errors.db")
    mock_ollama = _make_mock_ollama_client()
    app.dependency_overrides[get_ollama_client] = lambda: mock_ollama
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

        msg_res = client.post(
            "/api/v1/chat/messages",
            json={"message": "Nhà hàng mở cửa mấy giờ?"},
        )
        assert msg_res.status_code == 200
        session_id = msg_res.json()["session_id"]
        assistant_msg_id = msg_res.json()["message_id"]

        with session_factory() as db:
            user_msg = db.scalar(
                select(ChatMessage).where(
                    ChatMessage.session_id == uuid.UUID(session_id),
                    ChatMessage.sender == "user",
                )
            )
            assert user_msg is not None
            user_msg_id = user_msg.id

        # 1. Message không tồn tại -> 404
        not_found_res = client.post(
            "/api/v1/chat/messages/999999/feedback",
            json={"feedback": "helpful"},
        )
        assert not_found_res.status_code == 404
        assert not_found_res.json()["error"]["code"] == "MESSAGE_NOT_FOUND"

        # 2. Đánh giá nhầm tin nhắn của user -> 400
        user_target_res = client.post(
            f"/api/v1/chat/messages/{user_msg_id}/feedback",
            json={"feedback": "helpful"},
        )
        assert user_target_res.status_code == 400
        assert user_target_res.json()["error"]["code"] == "INVALID_FEEDBACK_TARGET"

        # 3. Sai session_id -> 404 MESSAGE_SESSION_MISMATCH
        mismatch_res = client.post(
            f"/api/v1/chat/messages/{assistant_msg_id}/feedback",
            json={"feedback": "helpful", "session_id": str(uuid.uuid4())},
        )
        assert mismatch_res.status_code == 404
        assert mismatch_res.json()["error"]["code"] == "MESSAGE_SESSION_MISMATCH"

        # 4. Giá trị feedback sai enum -> 422
        invalid_enum_res = client.post(
            f"/api/v1/chat/messages/{assistant_msg_id}/feedback",
            json={"feedback": "awesome"},
        )
        assert invalid_enum_res.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_chat_session_not_found_and_expired_handling(tmp_path: Path) -> None:
    client, session_factory = _setup_test_env(tmp_path, "session_expiry.db")
    try:
        missing_uuid = str(uuid.uuid4())
        assert client.get(f"/api/v1/chat/sessions/{missing_uuid}").status_code == 404
        assert client.get(f"/api/v1/chat/sessions/{missing_uuid}/messages").status_code == 404

        with session_factory() as db:
            expired_session = ChatSession(
                context_json={"channel": "web", "locale": "vi-VN"},
                expires_at=now_gmt7() - timedelta(days=1),
            )
            db.add(expired_session)
            db.commit()
            db.refresh(expired_session)
            expired_id = str(expired_session.id)

        detail_res = client.get(f"/api/v1/chat/sessions/{expired_id}")
        assert detail_res.status_code == 200
        assert detail_res.json()["is_expired"] is True

        msg_res = client.post(
            "/api/v1/chat/messages",
            json={"session_id": expired_id, "message": "Xin chào"},
        )
        assert msg_res.status_code == 410
        assert msg_res.json()["error"]["code"] == "SESSION_EXPIRED"
    finally:
        app.dependency_overrides.clear()


def test_chat_optional_jwt_binding_without_breaking_guests(tmp_path: Path) -> None:
    client, session_factory = _setup_test_env(tmp_path, "optional_jwt.db")
    mock_ollama = _make_mock_ollama_client("Dạ em ghi nhận thông tin anh/chị ạ.")
    app.dependency_overrides[get_ollama_client] = lambda: mock_ollama
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)
            customer = User(
                full_name="Lê Thị Thảo",
                email="thao.chat@example.com",
                phone="0908887776",
                password_hash=hash_password("MatKhau123!"),
                role="customer",
                is_active=True,
                email_verified=True,
            )
            db.add(customer)
            db.commit()
            db.refresh(customer)
            customer_id = customer.id

        token = create_access_token(user_id=customer_id, role="customer").access_token

        # 1. Token hợp lệ trên POST /sessions -> gắn user_id tự động
        auth_sess = client.post(
            "/api/v1/chat/sessions",
            json={"channel": "web", "locale": "vi-VN"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert auth_sess.status_code == 201
        assert auth_sess.json()["user_id"] == customer_id

        # 2. Token rác vẫn cho phép tạo phiên khách vãng lai (KHÔNG trả 401)
        guest_sess = client.post(
            "/api/v1/chat/sessions",
            json={"channel": "web", "locale": "vi-VN"},
            headers={"Authorization": "Bearer invalid.jwt.token"},
        )
        assert guest_sess.status_code == 201
        guest_session_id = guest_sess.json()["session_id"]
        assert guest_sess.json()["user_id"] is None

        # 3. Khi khách đăng nhập và tiếp tục chat trên phiên cũ -> tự gắn user_id & che tên user
        after_login_msg = client.post(
            "/api/v1/chat/messages",
            json={
                "session_id": guest_session_id,
                "message": "Mình là Lê Thị Thảo, hỏi giờ mở cửa nhà hàng?",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert after_login_msg.status_code == 200
        assert after_login_msg.json()["pii_masked"] is True

        hist = client.get(f"/api/v1/chat/sessions/{guest_session_id}/messages").json()
        assert hist["user_id"] == customer_id
        assert "Lê Thị Thảo" not in hist["messages"][0]["content"]
    finally:
        app.dependency_overrides.clear()


def test_chat_rate_limiting_returns_429(tmp_path: Path) -> None:
    client, session_factory = _setup_test_env(tmp_path, "rate_limit.db")
    mock_ollama = _make_mock_ollama_client()
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60.0)
    app.dependency_overrides[get_ollama_client] = lambda: mock_ollama
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

        sess_id = client.post("/api/v1/chat/sessions").json()["session_id"]
        assert (
            client.post(
                "/api/v1/chat/messages",
                json={"session_id": sess_id, "message": "Giờ mở cửa?"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/chat/messages",
                json={"session_id": sess_id, "message": "Địa chỉ nhà hàng?"},
            ).status_code
            == 200
        )
        third_res = client.post(
            "/api/v1/chat/messages",
            json={"session_id": sess_id, "message": "Có bãi giữ xe không?"},
        )
        assert third_res.status_code == 429
        assert third_res.json()["error"]["code"] == "RATE_LIMITED"
        assert third_res.json()["error"]["retryable"] is True
    finally:
        app.dependency_overrides.clear()
