"""Kiểm thử tự động WBS 1.9.5.1: Đóng gói `docker-compose.ollama.yml` Staging & Fallback `is_fallback: true`."""

import asyncio
import json
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
import yaml

from app.ai.config import AISettings
from app.ai.ollama_client import OllamaCircuitBreaker, OllamaClient
from app.api.v1.chat_router import get_ollama_client
from app.core.database import build_engine, get_db
from app.main import app
from app.models.ai_models import ChatMessage
from scripts.seed_ai import seed_knowledge_docs
from scripts.seed_core import seed_all_core

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


def _setup_test_env(
    tmp_path: Path, db_name: str = "staging_fallback_1951.db"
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


# ==============================================================================
# 1. Xác minh cấu trúc `docker-compose.ollama.yml` & tài liệu Staging `ollama/`
# ==============================================================================


def test_docker_compose_ollama_and_staging_artifacts_are_valid() -> None:
    compose_path = REPO_ROOT / "docker-compose.ollama.yml"
    init_script_path = REPO_ROOT / "ollama" / "scripts" / "init_ollama.sh"
    env_example_path = REPO_ROOT / "ollama" / ".env.ollama.example"
    verify_script_path = REPO_ROOT / "ollama" / "scripts" / "verify_staging_fallback.py"
    guide_path = REPO_ROOT / "ollama" / "HUONG_DAN_CHAY_OLLAMA.txt"

    assert compose_path.is_file()
    assert init_script_path.is_file()
    assert env_example_path.is_file()
    assert verify_script_path.is_file()
    assert guide_path.is_file()

    data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    assert "services" in data
    assert "ollama" in data["services"]
    assert "ollama-init" in data["services"]

    ollama_svc = data["services"]["ollama"]
    assert ollama_svc["image"].startswith("ollama/ollama")
    assert ollama_svc["container_name"] == "emenu_ollama"
    assert ollama_svc["environment"]["TZ"] == "Asia/Ho_Chi_Minh"
    assert ollama_svc["environment"]["OLLAMA_HOST"] == "0.0.0.0:11434"
    assert "healthcheck" in ollama_svc
    assert "mem_limit" in ollama_svc
    assert "emenu_network" in ollama_svc["networks"]

    init_svc = data["services"]["ollama-init"]
    assert init_svc["depends_on"]["ollama"]["condition"] == "service_healthy"
    assert "tr -d '\\r'" in " ".join(init_svc["entrypoint"])

    assert data["volumes"]["ollama_models"]["name"] == "emenu_ollama_models"
    assert data["networks"]["emenu_network"]["name"] == "emenu_network"

    # Script shell chạy trong container Alpine/Linux không được chứa CRLF
    raw_init_bytes = init_script_path.read_bytes()
    assert b"\r\n" not in raw_init_bytes
    init_text = raw_init_bytes.decode("utf-8")
    assert "ollama pull" in init_text
    assert "OLLAMA_MODEL" in init_text
    assert "OLLAMA_WARMUP" in init_text

    guide_text = guide_path.read_text(encoding="utf-8")
    assert "docker-compose.ollama.yml" in guide_text
    assert "is_fallback" in guide_text


# ==============================================================================
# 2. Kiểm thử Unit OllamaClient: Retry, Circuit Breaker, Disabled, Empty/Error
# ==============================================================================


def test_ollama_client_chat_with_fallback_handles_offline_timeout_empty_and_bad_json() -> None:
    fallback_msg = "Dạ hiện AI đang bận, mời xem thực đơn (/menu) ạ."

    # 1. Mất kết nối (Connection Refused)
    def _offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    offline_client = OllamaClient(
        settings=AISettings(ollama_max_retries=1, ollama_retry_backoff_seconds=0.0),
        transport=httpx.MockTransport(_offline),
    )
    offline_res = asyncio.run(
        offline_client.chat_with_fallback(
            [{"role": "user", "content": "Xin chào"}], fallback_reply=fallback_msg
        )
    )
    assert offline_res.is_fallback is True
    assert offline_res.fallback_reason == "MODEL_UNAVAILABLE"
    assert offline_res.content == fallback_msg

    # 2. Quá thời gian chờ (ReadTimeout)
    def _timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    timeout_client = OllamaClient(
        settings=AISettings(ollama_max_retries=0),
        transport=httpx.MockTransport(_timeout),
    )
    timeout_res = asyncio.run(
        timeout_client.chat_with_fallback(
            [{"role": "user", "content": "Xin chào"}], fallback_reply=fallback_msg
        )
    )
    assert timeout_res.is_fallback is True
    assert timeout_res.fallback_reason == "MODEL_TIMEOUT"
    assert timeout_res.content == fallback_msg

    # 3. HTTP 200 nhưng content rỗng -> EMPTY_RESPONSE fallback sạch sẽ
    def _empty_content(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"model": "gemma3:4b", "message": {"role": "assistant", "content": "   "}},
        )

    empty_client = OllamaClient(
        settings=AISettings(),
        transport=httpx.MockTransport(_empty_content),
    )
    empty_res = asyncio.run(
        empty_client.chat_with_fallback(
            [{"role": "user", "content": "Xin chào"}], fallback_reply=fallback_msg
        )
    )
    assert empty_res.is_fallback is True
    assert empty_res.fallback_reason == "EMPTY_RESPONSE"
    assert empty_res.content == fallback_msg

    # 4. HTTP 200 kèm payload {"error": ...} -> fallback MODEL_UNAVAILABLE
    def _json_error(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"error": "out of memory"})

    err_json_client = OllamaClient(
        settings=AISettings(),
        transport=httpx.MockTransport(_json_error),
    )
    err_json_res = asyncio.run(
        err_json_client.chat_with_fallback(
            [{"role": "user", "content": "Xin chào"}], fallback_reply=fallback_msg
        )
    )
    assert err_json_res.is_fallback is True
    assert err_json_res.fallback_reason == "MODEL_UNAVAILABLE"

    # 5. OLLAMA_BASE_URL rỗng / sai định dạng -> không văng exception
    bad_url_client = OllamaClient(
        settings=AISettings(ollama_base_url="not-a-valid-url"),
    )
    bad_health = asyncio.run(bad_url_client.check_health())
    assert bad_health.is_fallback is True
    assert bad_health.status == "unavailable"
    bad_chat = asyncio.run(
        bad_url_client.chat_with_fallback(
            [{"role": "user", "content": "Xin chào"}], fallback_reply=fallback_msg
        )
    )
    assert bad_chat.is_fallback is True


def test_ollama_client_retries_transient_503_and_supports_warmup() -> None:
    calls = 0

    def _transient_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if request.url.path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        if calls == 1:
            return httpx.Response(503, json={"error": "loading model"})
        return httpx.Response(
            200,
            json={
                "model": "gemma3:4b",
                "message": {"role": "assistant", "content": "Dạ quán mở 10:00–22:00 ạ."},
            },
        )

    client = OllamaClient(
        settings=AISettings(ollama_max_retries=1, ollama_retry_backoff_seconds=0.0),
        transport=httpx.MockTransport(_transient_handler),
    )
    res = asyncio.run(
        client.chat_with_fallback(
            [{"role": "user", "content": "Mấy giờ mở cửa?"}],
            fallback_reply="fallback",
        )
    )
    assert calls == 2
    assert res.is_fallback is False
    assert "10:00" in res.content
    assert asyncio.run(client.warmup()) is True


def test_ollama_disabled_mode_and_circuit_breaker_short_circuit() -> None:
    network_calls = 0

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal network_calls
        network_calls += 1
        if network_calls <= 2:
            raise httpx.ConnectError("Connection refused", request=request)
        return httpx.Response(
            200,
            json={
                "model": "gemma3:4b",
                "message": {"role": "assistant", "content": "Dạ Ollama đã hồi phục ạ."},
            },
        )

    # 1. OLLAMA_ENABLED=false -> 0 HTTP calls
    disabled_client = OllamaClient(
        settings=AISettings(ollama_enabled=False),
        transport=httpx.MockTransport(_handler),
    )
    health_disabled = asyncio.run(disabled_client.check_health())
    assert health_disabled.is_fallback is True
    assert health_disabled.status == "unavailable"
    chat_disabled = asyncio.run(
        disabled_client.chat_with_fallback(
            [{"role": "user", "content": "Xin chào"}], fallback_reply="fallback"
        )
    )
    assert chat_disabled.is_fallback is True
    assert chat_disabled.fallback_reason == "OLLAMA_DISABLED"
    assert network_calls == 0

    # 2. Circuit Breaker mở sau 2 lỗi liên tiếp, lượt 3 ngắn mạch tức thì với CIRCUIT_OPEN
    now = [100.0]
    breaker = OllamaCircuitBreaker(
        failure_threshold=2, cooldown_seconds=30.0, clock=lambda: now[0]
    )
    cb_client = OllamaClient(
        settings=AISettings(ollama_max_retries=0),
        transport=httpx.MockTransport(_handler),
        circuit_breaker=breaker,
    )
    r1 = asyncio.run(cb_client.chat_with_fallback([{"role": "user", "content": "1"}], fallback_reply="fb"))
    r2 = asyncio.run(cb_client.chat_with_fallback([{"role": "user", "content": "2"}], fallback_reply="fb"))
    assert r1.fallback_reason == "MODEL_UNAVAILABLE"
    assert r2.fallback_reason == "MODEL_UNAVAILABLE"
    assert network_calls == 2
    assert breaker.is_open is True

    # Lượt 3 không đụng tới transport
    r3 = asyncio.run(cb_client.chat_with_fallback([{"role": "user", "content": "3"}], fallback_reply="fb"))
    assert r3.is_fallback is True
    assert r3.fallback_reason == "CIRCUIT_OPEN"
    assert network_calls == 2

    # Hết cooldown 30s -> tự động thử lại và đóng mạch khi thành công
    now[0] = 135.0
    r4 = asyncio.run(cb_client.chat_with_fallback([{"role": "user", "content": "4"}], fallback_reply="fb"))
    assert r4.is_fallback is False
    assert "hồi phục" in r4.content
    assert breaker.is_open is False


# ==============================================================================
# 3. Kiểm thử End-to-End API `/api/v1/chat/*` khi ngắt Ollama trên Staging
# ==============================================================================


def test_staging_api_clean_fallback_when_ollama_stopped_without_breaking_booking_or_guardrails(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)

    def _stopped_ollama(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused (container stopped)", request=request)

    offline_client = OllamaClient(
        settings=AISettings(
            ollama_base_url="http://ollama:11434",
            ollama_max_retries=0,
            ollama_circuit_breaker_threshold=2,
        ),
        transport=httpx.MockTransport(_stopped_ollama),
    )
    app.dependency_overrides[get_ollama_client] = lambda: offline_client

    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

        # 1. /health báo 503 + is_fallback=true sạch sẽ
        health_res = client.get("/api/v1/chat/health")
        assert health_res.status_code == 503
        health_body = health_res.json()
        assert health_body["status"] == "unavailable"
        assert health_body["ollama_reachable"] is False
        assert health_body["is_fallback"] is True

        # 2. Tư vấn món khi Ollama ngắt -> 200 OK, is_fallback=true, fallback_reason & dish_cards[] đầy đủ
        menu_res = client.post(
            "/api/v1/chat/messages",
            json={
                "message": "Tôi tên Nguyễn Văn An, SĐT 0909111222 gợi ý món chay dưới 100k giúp mình?"
            },
        )
        assert menu_res.status_code == 200
        menu_body = menu_res.json()
        assert menu_body["is_fallback"] is True
        assert menu_body["fallback_reason"] == "MODEL_UNAVAILABLE"
        assert menu_body["pii_masked"] is True
        assert len(menu_body["dish_cards"]) >= 1
        assert "/menu" in menu_body["reply"] or "/booking" in menu_body["reply"]

        # 3. Lỗi tiếp theo kích hoạt Circuit Breaker -> fallback_reason="CIRCUIT_OPEN", vẫn trả 200 OK
        faq_res = client.post(
            "/api/v1/chat/messages",
            json={"message": "Hủy đặt bàn trước bao lâu thì được hoàn cọc?"},
        )
        assert faq_res.status_code == 200
        faq_body = faq_res.json()
        assert faq_body["is_fallback"] is True
        assert faq_body["fallback_reason"] == "MODEL_UNAVAILABLE"

        cb_res = client.post(
            "/api/v1/chat/messages",
            json={"message": "Giờ mở cửa của nhà hàng mấy giờ?"},
        )
        assert cb_res.status_code == 200
        cb_body = cb_res.json()
        assert cb_body["is_fallback"] is True
        assert cb_body["fallback_reason"] == "CIRCUIT_OPEN"

        # 4. Đặt bàn FR-05 & Guardrails vẫn chạy hoàn hảo khi Ollama sập
        book_res = client.post(
            "/api/v1/chat/messages",
            json={"message": "Đặt bàn 4 người tối mai lúc 19:00 khu Sân vườn"},
        )
        assert book_res.status_code == 200
        book_body = book_res.json()
        assert book_body["is_fallback"] is False
        assert book_body["booking_prefill_url"] is not None
        assert "time=19:00&guests=4&area_id=1" in book_body["booking_prefill_url"]

        oos_res = client.post(
            "/api/v1/chat/messages",
            json={"message": "Hôm nay giá vàng SJC bao nhiêu một lượng?"},
        )
        assert oos_res.status_code == 200
        assert oos_res.json()["guardrail_status"] == "blocked"
        assert oos_res.json()["is_fallback"] is False

        # Kiểm tra DB ghi nhận is_fallback & fallback_reason chính xác, PII vẫn được che sạch
        with session_factory() as db:
            rows = list(db.scalars(select(ChatMessage).order_by(ChatMessage.id.asc())).all())
            assert rows[0].sender == "user"
            assert "0909111222" not in rows[0].masked_content
            assert "Nguyễn Văn An" not in rows[0].masked_content
            assert rows[1].is_fallback is True
            assert rows[1].response_meta_json["fallback_reason"] == "MODEL_UNAVAILABLE"
    finally:
        app.dependency_overrides.clear()
