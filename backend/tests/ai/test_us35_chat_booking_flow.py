"""Kiểm thử nghiệm thu US-35 (MC-45, WBS 1.13.2.2.1–2): Đặt bàn qua chat GMT+7, read-only FR-05 & giữ thông tin qua đăng nhập."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.config import AISettings
from app.ai.datetime_parser import parse_vietnamese_datetime
from app.ai.guardrails import ChatGuardrails, SlidingWindowRateLimiter
from app.ai.ollama_client import OllamaClient
from app.api.v1.chat_router import (
    get_client_rate_limiter,
    get_ollama_client,
    get_rate_limiter,
)
from app.core.database import build_engine, get_db
from app.core.security import create_access_token, hash_password
from app.core.timezone import VN_TZ, now_gmt7
from app.main import app
from app.models.core_models import DiningTable, Reservation, User
from scripts.seed_ai import seed_knowledge_docs
from scripts.seed_core import seed_all_core

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_test_env(
    tmp_path: Path, db_name: str = "us35_chat_booking.db"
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


def test_us35_multiturn_slot_filling_proposes_real_readonly_time_slots_and_gmt7(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us35_multiturn.db")
    ollama_calls = 0

    def _fail_if_called(_req: httpx.Request) -> httpx.Response:
        nonlocal ollama_calls
        ollama_calls += 1
        return httpx.Response(500)

    mock_ollama = OllamaClient(
        settings=AISettings(_env_file=None, ollama_max_retries=0),
        transport=httpx.MockTransport(_fail_if_called),
    )
    sess_lim = SlidingWindowRateLimiter(max_requests=50, window_seconds=60.0)
    ip_lim = SlidingWindowRateLimiter(max_requests=100, window_seconds=60.0)
    app.dependency_overrides[get_ollama_client] = lambda: mock_ollama
    app.dependency_overrides[get_rate_limiter] = lambda: sess_lim
    app.dependency_overrides[get_client_rate_limiter] = lambda: ip_lim
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)
            initial_reservations = int(
                db.scalar(select(func.count(Reservation.id))) or 0
            )

        tomorrow_iso = (now_gmt7().date() + timedelta(days=1)).isoformat()

        # Lượt 1: Chưa đủ thông tin -> hỏi số khách
        r1 = client.post("/api/v1/chat/messages", json={"message": "Mình muốn đặt bàn"})
        assert r1.status_code == 200
        b1 = r1.json()
        session_id = b1["session_id"]
        assert b1["model"] == "booking-assistant-v1"
        assert b1["booking_prefill_url"] is None
        assert "mấy người" in b1["reply"].lower()

        # Lượt 2: Trả lời số khách -> hỏi ngày (kèm GMT+7)
        r2 = client.post(
            "/api/v1/chat/messages",
            json={"session_id": session_id, "message": "4 người"},
        )
        assert r2.status_code == 200
        b2 = r2.json()
        assert b2["booking_prefill_url"] is None
        assert "ngày" in b2["reply"].lower()
        assert "GMT+7" in b2["reply"]

        # Lượt 3: Trả lời ngày -> gọi read-only FR-05 đề xuất các khung giờ còn bàn thực tế
        r3 = client.post(
            "/api/v1/chat/messages",
            json={"session_id": session_id, "message": "Ngày mai"},
        )
        assert r3.status_code == 200
        b3 = r3.json()
        assert b3["booking_prefill_url"] is None
        assert "GMT+7" in b3["reply"]
        assert "còn bàn các khung giờ" in b3["reply"].lower()
        assert "19:00" in b3["suggested_actions"]

        # Lượt 4: Chọn khung giờ -> sinh link /booking điền sẵn & không báo đã đặt
        r4 = client.post(
            "/api/v1/chat/messages",
            json={"session_id": session_id, "message": "19:00"},
        )
        assert r4.status_code == 200
        b4 = r4.json()
        assert b4["booking_prefill_url"] == f"/booking?date={tomorrow_iso}&time=19:00&guests=4"
        assert "GMT+7" in b4["reply"]
        assert "đăng nhập" in b4["reply"].lower()
        assert "đã đặt bàn thành công" not in b4["reply"].lower()

        # Lượt 5 & 6: Các nút "Chọn khung giờ khác" và "Đặt bàn ngày khác" ở lại booking-assistant-v1
        r5 = client.post(
            "/api/v1/chat/messages",
            json={"session_id": session_id, "message": "Chọn khung giờ khác"},
        )
        assert r5.status_code == 200
        assert r5.json()["model"] == "booking-assistant-v1"
        assert r5.json()["booking_prefill_url"] is None
        assert "khung giờ" in r5.json()["reply"].lower()

        r6 = client.post(
            "/api/v1/chat/messages",
            json={"session_id": session_id, "message": "Đặt bàn ngày khác"},
        )
        assert r6.status_code == 200
        assert r6.json()["model"] == "booking-assistant-v1"
        assert r6.json()["booking_prefill_url"] is None
        assert "ngày nào" in r6.json()["reply"].lower()

        # 0 gọi Ollama & 0 ghi thêm bảng reservations
        assert ollama_calls == 0
        with session_factory() as db:
            final_reservations = int(
                db.scalar(select(func.count(Reservation.id))) or 0
            )
        assert final_reservations == initial_reservations
    finally:
        app.dependency_overrides.clear()


def test_us35_guest_vs_authenticated_prefill_url_and_no_fake_booking_confirmation(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "us35_guest_auth.db")
    sess_lim = SlidingWindowRateLimiter(max_requests=50, window_seconds=60.0)
    ip_lim = SlidingWindowRateLimiter(max_requests=100, window_seconds=60.0)
    app.dependency_overrides[get_rate_limiter] = lambda: sess_lim
    app.dependency_overrides[get_client_rate_limiter] = lambda: ip_lim
    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)
            customer = User(
                full_name="Khách US35",
                email="khach.us35@example.com",
                phone="0903555666",
                password_hash=hash_password("MatKhau123!"),
                role="customer",
                is_active=True,
                email_verified=True,
            )
            db.add(customer)
            db.flush()

            # Khóa hết bàn >= 4 chỗ khu Sân vườn (area_id=1) vào ngày mai lúc 19:00 để kiểm chứng alternative_areas
            target_date = now_gmt7().date() + timedelta(days=2)
            slot_start = datetime.combine(
                target_date, datetime.strptime("19:00", "%H:%M").time(), tzinfo=VN_TZ
            )
            sv_tables = list(
                db.scalars(
                    select(DiningTable).where(
                        DiningTable.area_id == 1,
                        DiningTable.capacity >= 4,
                        DiningTable.status == "active",
                    )
                ).all()
            )
            for idx, tbl in enumerate(sv_tables, start=1):
                db.add(
                    Reservation(
                        code=f"VP-US35-{idx}",
                        user_id=customer.id,
                        table_id=tbl.id,
                        guest_count=4,
                        start_at=slot_start,
                        end_at=slot_start + timedelta(minutes=90),
                        status="confirmed",
                    )
                )
            db.commit()
            token = create_access_token(
                user_id=customer.id, role="customer"
            ).access_token

        target_str = target_date.strftime("%d/%m/%Y")
        target_iso = target_date.isoformat()

        # 1. Khách vãng lai: nhánh còn bàn & nhánh alternative_areas đều nhắc đăng nhập + GMT+7 + không báo đã đặt
        guest_ok = client.post(
            "/api/v1/chat/messages",
            json={
                "message": f"Đặt bàn 2 người lúc 18:00 ngày {target_str} ở Tầng trệt"
            },
        )
        assert guest_ok.status_code == 200
        go_body = guest_ok.json()
        assert go_body["booking_prefill_url"] == f"/booking?date={target_iso}&time=18:00&guests=2&area_id=2"
        assert "đăng nhập" in go_body["reply"].lower()
        assert "GMT+7" in go_body["reply"]
        assert "đã đặt bàn thành công" not in go_body["reply"].lower()

        guest_alt = client.post(
            "/api/v1/chat/messages",
            json={
                "message": f"Đặt bàn 4 người lúc 19:00 ngày {target_str} ở Sân vườn"
            },
        )
        assert guest_alt.status_code == 200
        ga_body = guest_alt.json()
        assert ga_body["booking_prefill_url"] is not None
        assert f"date={target_iso}&time=19:00&guests=4&area_id=" in ga_body["booking_prefill_url"]
        assert "đăng nhập" in ga_body["reply"].lower()
        assert "GMT+7" in ga_body["reply"]
        assert "bàn đã được đặt" not in ga_body["reply"].lower()

        # 2. Khách đã đăng nhập: không còn nhắc đăng nhập lại
        auth_ok = client.post(
            "/api/v1/chat/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "message": f"Đặt bàn 2 người lúc 18:00 ngày {target_str} ở Tầng trệt"
            },
        )
        assert auth_ok.status_code == 200
        ao_body = auth_ok.json()
        assert ao_body["booking_prefill_url"] == f"/booking?date={target_iso}&time=18:00&guests=2&area_id=2"
        assert "cần đăng nhập" not in ao_body["reply"].lower()
        assert "GMT+7" in ao_body["reply"]

        # 3. Hậu kiểm Guardrails chặn mọi biến thể báo "đã đặt" giả mạo
        guardrails = ChatGuardrails()
        for fake_phrase in (
            "Bàn đã được đặt cho anh/chị lúc 19:00 ạ.",
            "Dạ em đã xác nhận đặt bàn 4 người nhé!",
            "Em đã đặt bàn cho anh/chị rồi ạ.",
            "Đã đặt chỗ thành công!",
        ):
            checked = guardrails.enforce_output(fake_phrase)
            assert checked.was_modified is True, fake_phrase
            assert "fake_booking_confirmation" in checked.violations, fake_phrase
    finally:
        app.dependency_overrides.clear()


def test_us35_gmt7_normalization_and_booking_window_boundaries() -> None:
    ref_now = datetime(2026, 12, 8, 10, 0, 0, tzinfo=VN_TZ)

    cases = [
        ("tối mai 7h", date(2026, 12, 9), "19:00", None),
        ("7h30 tối thứ 6", date(2026, 12, 11), "19:30", None),
        ("6 giờ rưỡi chiều mốt", date(2026, 12, 10), "18:30", None),
        ("12h trưa Chủ nhật", date(2026, 12, 13), "12:00", None),
        ("11:00 trưa nay", date(2026, 12, 8), "11:00", "BOOKING_WINDOW_OUT_OF_RANGE"),
        ("19h15 tối mai", date(2026, 12, 9), "19:15", "INVALID_TIME_SLOT_STEP"),
        ("21:30 tối mai", date(2026, 12, 9), "21:30", "OUTSIDE_OPERATING_HOURS"),
        ("20/01/2027 lúc 19:00", date(2027, 1, 20), "19:00", "BOOKING_WINDOW_OUT_OF_RANGE"),
    ]
    for raw, exp_date, exp_time, exp_err in cases:
        parsed = parse_vietnamese_datetime(raw, reference_now=ref_now)
        assert parsed.booking_date == exp_date, raw
        assert parsed.time_slot == exp_time, raw
        assert parsed.validation_error_code == exp_err, raw
        assert parsed.start_at is not None and parsed.start_at.tzinfo == VN_TZ
        if exp_err is not None:
            assert parsed.validation_message is not None
            assert "GMT+7" in parsed.validation_message or "bước 30" in parsed.validation_message
