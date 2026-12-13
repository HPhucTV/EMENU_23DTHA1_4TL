"""Kiểm thử tự động cho MC-78: Parser thời gian tiếng Việt GMT+7 & Slot-filling đặt bàn (read-only FR-05)."""

from datetime import date, datetime, time, timedelta
import json
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.booking_assistant import (
    BookingAssistant,
    BookingSlots,
    build_booking_prefill_url,
    extract_guest_count,
)
from app.ai.config import AISettings
from app.ai.datetime_parser import (
    format_vietnamese_date,
    parse_vietnamese_datetime,
)
from app.ai.ollama_client import OllamaClient
from app.api.v1.chat_router import get_ollama_client
from app.core.database import build_engine, get_db
from app.core.timezone import VN_TZ
from app.main import app
from app.models.ai_models import ChatSession
from app.models.core_models import DiningTable, Reservation, User
from scripts.seed_ai import seed_knowledge_docs
from scripts.seed_core import seed_all_core

BACKEND_DIR = Path(__file__).resolve().parents[2]
# Mốc thời gian tham chiếu chuẩn BA (BOOKING_AI_DIALOGUES_SPRINT3.md): Thứ Ba 08/12/2026 10:00 GMT+7
REF_NOW = datetime(2026, 12, 8, 10, 0, 0, tzinfo=VN_TZ)


def _setup_test_env(
    tmp_path: Path, db_name: str = "booking_mc78.db"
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
# 1. Parser Thời gian Tiếng Việt GMT+7 ( >= 18 mẫu câu BA Sprint 3 )
# ==============================================================================


@pytest.mark.parametrize(
    ("text", "expected_date", "expected_time", "expected_err"),
    [
        # DLG-01
        ("Cho mình đặt bàn 4 người tối mai lúc 7 giờ ở khu sân vườn nhé.", date(2026, 12, 9), "19:00", None),
        # DLG-02
        ("dat ban 2 ng 7h30 toi thu 6 tang tret nha ad", date(2026, 12, 11), "19:30", None),
        # DLG-03 L1 & L2
        ("Trưa Chủ nhật tuần này 12h cho nhà mình 6 người ăn trưa.", date(2026, 12, 13), "12:00", None),
        ("À đổi lại 6 giờ rưỡi chiều mốt nhé em, ngồi tầng trệt cho mát.", date(2026, 12, 10), "18:30", None),
        # DLG-04
        ("Ngày 20/12 lúc 18:00 đặt cho công ty mình 8 khách phòng VIP nha.", date(2026, 12, 20), "18:00", None),
        # DLG-05
        ("Đặt giúp mình bàn 4 người lúc 11:30 ngày 15/12.", date(2026, 12, 15), "11:30", None),
        # DLG-06 L3 & L4
        ("Tối thứ Bảy tuần này.", date(2026, 12, 12), None, None),
        ("19 giờ nhé.", None, "19:00", None),
        # DLG-07 L2
        ("Thứ Bảy lúc 7 giờ rưỡi tối.", date(2026, 12, 12), "19:30", None),
        # DLG-08 L1
        ("Đặt bàn 4 người lúc 18:30 ngày mai khu Sân vườn.", date(2026, 12, 9), "18:30", None),
        # DLG-09 L2
        ("Ok vậy đặt giúp mình bàn 4 người trưa mai lúc 12h luôn nha.", date(2026, 12, 9), "12:00", None),
        # DLG-10
        ("Đặt bàn 4 người lúc 19h ngày 10/12 ngoài Sân vườn nha.", date(2026, 12, 10), "19:00", None),
        # DLG-11
        ("Cho bàn 4 người 7h tối thứ Bảy 12/12 khu nào cũng được.", date(2026, 12, 12), "19:00", None),
        # DLG-12
        ("Tối thứ Sáu 11/12 lúc 18:30 nhóm mình 16 người đặt bàn ăn tất niên.", date(2026, 12, 11), "18:30", None),
        # DLG-13
        ("Đặt bàn 2 người lúc 18:00 ngày 10/12 ở Sân vườn.", date(2026, 12, 10), "18:00", None),
        # DLG-14 (lệch bước 30p)
        ("Đặt bàn 4 người lúc 19h15 tối mai nha.", date(2026, 12, 9), "19:15", "INVALID_TIME_SLOT_STEP"),
        # DLG-15 (< 2h)
        ("Cho anh đặt bàn 2 người lúc 11:00 trưa nay nha.", date(2026, 12, 8), "11:00", "BOOKING_WINDOW_OUT_OF_RANGE"),
        # DLG-16 biến thể 1 & 2 (ngoài giờ phục vụ)
        ("Đặt bàn 2 người lúc 3 giờ sáng mai.", date(2026, 12, 9), "03:00", "OUTSIDE_OPERATING_HOURS"),
        ("Cho mình đặt 4 người lúc 21h30 tối nay.", date(2026, 12, 8), "21:30", "OUTSIDE_OPERATING_HOURS"),
        # DLG-17 biến thể 1 & 2 (quá khứ & > 30 ngày)
        ("Đặt bàn tối hôm qua lúc 19h.", date(2026, 12, 7), "19:00", "BOOKING_WINDOW_OUT_OF_RANGE"),
        ("Đặt cho mình 4 người tối ngày 20/01/2027.", date(2027, 1, 20), None, "BOOKING_WINDOW_OUT_OF_RANGE"),
        # DLG-18 & DLG-19
        ("Tôi tên [MASKED_NAME], SĐT [MASKED_PHONE], đặt bàn 4 người tối mai 19:00 sân vườn.", date(2026, 12, 9), "19:00", None),
        ("Đặt bàn 3 người tối thứ Sáu 19h nha.", date(2026, 12, 11), "19:00", None),
    ],
)
def test_vietnamese_datetime_parser_matches_ba_samples(
    text: str,
    expected_date: date | None,
    expected_time: str | None,
    expected_err: str | None,
) -> None:
    parsed = parse_vietnamese_datetime(text, reference_now=REF_NOW)
    assert parsed.booking_date == expected_date
    assert parsed.time_slot == expected_time
    assert parsed.validation_error_code == expected_err
    assert parsed.reference_now.tzinfo == VN_TZ
    if parsed.start_at is not None:
        assert parsed.start_at.tzinfo == VN_TZ


def test_vietnamese_datetime_parser_edge_cases_and_no_false_positives() -> None:
    # DLG-07 L1: cuối tuần mơ hồ giữa Thứ Bảy & Chủ nhật
    wknd = parse_vietnamese_datetime(
        "Cuối tuần này tầm tối cho anh đặt bàn 4 người nhé.", reference_now=REF_NOW
    )
    assert wknd.booking_date is None
    assert wknd.ambiguous_date is True
    assert wknd.ambiguous_date_options == (date(2026, 12, 12), date(2026, 12, 13))
    assert wknd.ambiguous_time is True
    assert wknd.period_hint == "toi"

    # DLG-14 nearest valid times
    step_err = parse_vietnamese_datetime(
        "Đặt bàn 4 người lúc 19h15 tối mai nha.", reference_now=REF_NOW
    )
    assert step_err.nearest_valid_times == ("19:00", "19:30")

    # DLG-15 earliest suggestion = 12:00
    too_soon = parse_vietnamese_datetime(
        "Cho anh đặt bàn 2 người lúc 11:00 trưa nay nha.", reference_now=REF_NOW
    )
    assert too_soon.nearest_valid_times == ("12:00",)

    # Rollover năm: 20/12/2026 nói ngày 05/01 -> 2027-01-05
    year_end_ref = datetime(2026, 12, 20, 10, 0, tzinfo=VN_TZ)
    rollover = parse_vietnamese_datetime(
        "Đặt bàn ngày 05/01 lúc 18:30", reference_now=year_end_ref
    )
    assert rollover.booking_date == date(2027, 1, 5)
    assert rollover.validation_error_code is None

    # Ngày sai lịch (31/02)
    invalid_cal = parse_vietnamese_datetime(
        "Đặt bàn ngày 31/02 lúc 19:00", reference_now=REF_NOW
    )
    assert invalid_cal.validation_error_code == "INVALID_DATE"

    # Không bắt nhầm "chuyển sang" thành sáng hay "đặt trước 2 giờ" thành 14:00
    no_fp = parse_vietnamese_datetime(
        "Tôi muốn chuyển sang tối nay, đặt trước 2 giờ nhé", reference_now=REF_NOW
    )
    assert no_fp.booking_date == date(2026, 12, 8)
    assert no_fp.period_hint == "toi"
    assert no_fp.time_slot is None

    assert format_vietnamese_date(date(2026, 12, 11)) == "thứ Sáu 11/12/2026"
    assert extract_guest_count("Món không cay cho bé 5 tuổi, đặt trước 2 giờ") is None
    assert extract_guest_count("dat ban 2 ng 7h30") == 2


# ==============================================================================
# 2. BookingAssistant Read-Only FR-05 Integration Tests (DLG-01..DLG-17)
# ==============================================================================


def test_booking_assistant_handles_single_and_multiturn_dialogues_readonly(
    tmp_path: Path,
) -> None:
    _, session_factory = _setup_test_env(tmp_path, "assistant_flows_mc78.db")
    assistant = BookingAssistant()

    try:
        with session_factory() as db:
            seed_all_core(db)
            initial_res_count = db.scalar(select(func.count(Reservation.id))) or 0

            # DLG-01: đủ thông tin 1 lượt
            r1 = assistant.handle_turn(
                db,
                "Cho mình đặt bàn 4 người tối mai lúc 7 giờ ở khu sân vườn nhé.",
                now_override=REF_NOW,
            )
            assert r1.handled is True
            assert r1.status == "available"
            assert r1.booking_prefill_url == "/booking?date=2026-12-09&time=19:00&guests=4&area_id=1"
            assert "19:00–20:30" in r1.reply
            assert "đã đặt bàn thành công" not in r1.reply.lower()

            # DLG-02: viết tắt không dấu
            r2 = assistant.handle_turn(
                db,
                "dat ban 2 ng 7h30 toi thu 6 tang tret nha ad",
                now_override=REF_NOW,
            )
            assert r2.booking_prefill_url == "/booking?date=2026-12-11&time=19:30&guests=2&area_id=2"

            # DLG-03: 2 lượt đổi ngày/giờ & chọn khu vực
            d3_l1 = assistant.handle_turn(
                db,
                "Trưa Chủ nhật tuần này 12h cho nhà mình 6 người ăn trưa.",
                now_override=REF_NOW,
            )
            assert d3_l1.booking_prefill_url == "/booking?date=2026-12-13&time=12:00&guests=6"
            d3_l2 = assistant.handle_turn(
                db,
                "À đổi lại 6 giờ rưỡi chiều mốt nhé em, ngồi tầng trệt cho mát.",
                session_context={"booking_slots": d3_l1.slots.to_dict()},
                now_override=REF_NOW,
            )
            assert d3_l2.booking_prefill_url == "/booking?date=2026-12-10&time=18:30&guests=6&area_id=2"

            # DLG-04 & DLG-05 (có & không có area_id, có note_hint)
            r4 = assistant.handle_turn(
                db,
                "Ngày 20/12 lúc 18:00 đặt cho công ty mình 8 khách phòng VIP nha, có tiếp đối tác.",
                now_override=REF_NOW,
            )
            assert r4.booking_prefill_url == "/booking?date=2026-12-20&time=18:00&guests=8&area_id=3"
            assert "tiếp đối tác" in r4.reply.lower()

            r5 = assistant.handle_turn(
                db,
                "Đặt giúp mình bàn 4 người lúc 11:30 ngày 15/12.",
                now_override=REF_NOW,
            )
            assert r5.booking_prefill_url == "/booking?date=2026-12-15&time=11:30&guests=4"

            # DLG-06: 4 lượt hỏi đúng 1 slot mỗi lượt (guests -> date -> time)
            t1 = assistant.handle_turn(
                db, "Mình muốn đặt bàn cho nhóm bạn.", now_override=REF_NOW
            )
            assert t1.status == "needs_slot"
            assert t1.slots.pending_slot == "guests"
            t2 = assistant.handle_turn(
                db,
                "Nhóm mình đi 5 người.",
                session_context={"booking_slots": t1.slots.to_dict()},
                now_override=REF_NOW,
            )
            assert t2.status == "needs_slot"
            assert t2.slots.guests == 5
            assert t2.slots.pending_slot == "date"
            t3 = assistant.handle_turn(
                db,
                "Tối thứ Bảy tuần này.",
                session_context={"booking_slots": t2.slots.to_dict()},
                now_override=REF_NOW,
            )
            assert t3.status == "needs_slot"
            assert t3.slots.date == "2026-12-12"
            assert t3.slots.pending_slot == "time"
            t4 = assistant.handle_turn(
                db,
                "19 giờ nhé.",
                session_context={"booking_slots": t3.slots.to_dict()},
                now_override=REF_NOW,
            )
            assert t4.status == "available"
            assert t4.booking_prefill_url == "/booking?date=2026-12-12&time=19:00&guests=5"

            # DLG-07: cuối tuần mơ hồ -> chọn Thứ Bảy
            w1 = assistant.handle_turn(
                db,
                "Cuối tuần này tầm tối cho anh đặt bàn 4 người nhé.",
                now_override=REF_NOW,
            )
            assert w1.status == "needs_slot"
            assert "12/12" in w1.reply and "13/12" in w1.reply
            w2 = assistant.handle_turn(
                db,
                "Thứ Bảy lúc 7 giờ rưỡi tối.",
                session_context={"booking_slots": w1.slots.to_dict()},
                now_override=REF_NOW,
            )
            assert w2.status == "available"
            assert w2.booking_prefill_url == "/booking?date=2026-12-12&time=19:30&guests=4"

            # DLG-08: đổi 4 -> 10 người ở Sân vườn (max 6 chỗ) -> gợi ý Phòng riêng VIP (area_id=3)
            g1 = assistant.handle_turn(
                db,
                "Đặt bàn 4 người lúc 18:30 ngày mai khu Sân vườn.",
                now_override=REF_NOW,
            )
            assert g1.booking_prefill_url == "/booking?date=2026-12-09&time=18:30&guests=4&area_id=1"
            g2 = assistant.handle_turn(
                db,
                "Khoan em ơi, bên anh tăng lên thành 10 người lận.",
                session_context={"booking_slots": g1.slots.to_dict()},
                now_override=REF_NOW,
            )
            assert g2.status == "suggested_alternative"
            assert g2.booking_prefill_url == "/booking?date=2026-12-09&time=18:30&guests=10&area_id=3"
            assert "vip" in g2.reply.lower()

            # DLG-09: L1 hỏi món -> handled=False; L2 chuyển sang đặt bàn -> handled=True
            d9_l1 = assistant.handle_turn(
                db,
                "Quán có món chay nào ngon không cay cho 4 người không?",
                now_override=REF_NOW,
            )
            assert d9_l1.handled is False
            d9_l2 = assistant.handle_turn(
                db,
                "Ok vậy đặt giúp mình bàn 4 người trưa mai lúc 12h luôn nha.",
                now_override=REF_NOW,
            )
            assert d9_l2.handled is True
            assert d9_l2.booking_prefill_url == "/booking?date=2026-12-09&time=12:00&guests=4"

            # DLG-14..17: kiểm tra thông báo từ chối sai biên hợp lệ
            d14 = assistant.handle_turn(
                db, "Đặt bàn 4 người lúc 19h15 tối mai nha.", now_override=REF_NOW
            )
            assert d14.status == "validation_error"
            assert "19:00" in d14.reply and "19:30" in d14.reply

            d15 = assistant.handle_turn(
                db, "Cho anh đặt bàn 2 người lúc 11:00 trưa nay nha.", now_override=REF_NOW
            )
            assert d15.status == "validation_error"
            assert "12:00" in d15.reply

            d16_early = assistant.handle_turn(
                db, "Đặt bàn 2 người lúc 3 giờ sáng mai.", now_override=REF_NOW
            )
            assert d16_early.status == "validation_error"
            assert "10:00" in d16_early.reply and "20:30" in d16_early.reply

            d17_far = assistant.handle_turn(
                db, "Đặt cho mình 4 người tối ngày 20/01/2027.", now_override=REF_NOW
            )
            assert d17_far.status == "validation_error"
            assert "30 ngày" in d17_far.reply

            # DLG-12: 16 người vượt bàn đơn -> combinable_only, không tạo link
            grp16 = assistant.handle_turn(
                db,
                "Tối thứ Sáu 11/12 lúc 18:30 nhóm mình 16 người đặt bàn ăn tất niên.",
                now_override=REF_NOW,
            )
            assert grp16.status == "combinable_only"
            assert grp16.booking_prefill_url is None
            assert "ghép" in grp16.reply.lower()

            # DLG-13: khách vãng lai chưa đăng nhập
            guest_res = assistant.handle_turn(
                db,
                "Đặt bàn 2 người lúc 18:00 ngày 10/12 ở Sân vườn.",
                now_override=REF_NOW,
                is_authenticated=False,
            )
            assert guest_res.status == "available"
            assert "đăng nhập" in guest_res.reply.lower()
            assert guest_res.booking_prefill_url == "/booking?date=2026-12-10&time=18:00&guests=2&area_id=1"

            # Đảm bảo read-only: bảng reservations không bị ghi thêm bất kỳ dòng nào
            final_res_count = db.scalar(select(func.count(Reservation.id))) or 0
            assert final_res_count == initial_res_count
    finally:
        app.dependency_overrides.clear()


def test_booking_assistant_handles_full_area_and_full_slot_suggestions(
    tmp_path: Path,
) -> None:
    _, session_factory = _setup_test_env(tmp_path, "assistant_full_mc78.db")
    assistant = BookingAssistant()

    try:
        with session_factory() as db:
            seed_all_core(db)
            user = User(
                full_name="Khách Test MC78",
                email="mc78@example.com",
                phone="0909111222",
                password_hash="hashed_secret_not_real",
                role="customer",
            )
            db.add(user)
            db.flush()

            # DLG-10: Khóa hết bàn >= 4 chỗ ở Sân vườn (area_id=1) lúc 19:00 ngày 10/12/2026
            sv_big_tables = list(
                db.scalars(
                    select(DiningTable).where(
                        DiningTable.area_id == 1,
                        DiningTable.capacity >= 4,
                        DiningTable.status == "active",
                    )
                ).all()
            )
            slot_start = datetime(2026, 12, 10, 19, 0, tzinfo=VN_TZ)
            for idx, tbl in enumerate(sv_big_tables, start=1):
                db.add(
                    Reservation(
                        code=f"VP-TEST-SV-{idx}",
                        user_id=user.id,
                        table_id=tbl.id,
                        start_at=slot_start,
                        end_at=slot_start + timedelta(minutes=90),
                        guest_count=4,
                        status="confirmed",
                    )
                )
            db.commit()

            dlg10 = assistant.handle_turn(
                db,
                "Đặt bàn 4 người lúc 19h ngày 10/12 ngoài Sân vườn nha.",
                now_override=REF_NOW,
            )
            assert dlg10.status == "suggested_alternative"
            assert dlg10.booking_prefill_url == "/booking?date=2026-12-10&time=19:00&guests=4&area_id=2"
            assert "tầng trệt" in dlg10.reply.lower()

            # DLG-11: Khóa toàn bộ bàn >= 4 chỗ lúc 19:00 ngày 12/12/2026 -> gợi ý 20:30
            all_big_tables = list(
                db.scalars(
                    select(DiningTable).where(
                        DiningTable.capacity >= 4,
                        DiningTable.status == "active",
                    )
                ).all()
            )
            full_start = datetime(2026, 12, 12, 19, 0, tzinfo=VN_TZ)
            for idx, tbl in enumerate(all_big_tables, start=1):
                db.add(
                    Reservation(
                        code=f"VP-TEST-ALL-{idx}",
                        user_id=user.id,
                        table_id=tbl.id,
                        start_at=full_start,
                        end_at=full_start + timedelta(minutes=90),
                        guest_count=4,
                        status="confirmed",
                    )
                )
            db.commit()

            dlg11 = assistant.handle_turn(
                db,
                "Cho bàn 4 người 7h tối thứ Bảy 12/12 khu nào cũng được.",
                now_override=REF_NOW,
            )
            assert dlg11.status == "suggested_alternative"
            assert dlg11.booking_prefill_url is not None
            assert "date=2026-12-12" in dlg11.booking_prefill_url
            assert "time=20:30" in dlg11.booking_prefill_url or "time=17:30" in dlg11.booking_prefill_url
            assert "area_id=" not in dlg11.booking_prefill_url
    finally:
        app.dependency_overrides.clear()


# ==============================================================================
# 3. End-to-End FastAPI `/api/v1/chat/messages` Integration Tests
# ==============================================================================


def test_chat_messages_endpoint_slot_filling_and_rag_non_interference(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path, "chat_e2e_mc78.db")
    ollama_calls = 0

    def _mock_ollama(request: httpx.Request) -> httpx.Response:
        nonlocal ollama_calls
        ollama_calls += 1
        return httpx.Response(
            200,
            json={
                "model": "gemma3:4b",
                "message": {
                    "role": "assistant",
                    "content": "Dạ hủy trước 24h hoàn 100% cọc, từ 2h–<24h hoàn 50% ạ.",
                },
                "done_reason": "stop",
                "total_duration": 700_000_000,
                "load_duration": 20_000_000,
                "prompt_eval_count": 150,
                "prompt_eval_duration": 150_000_000,
                "eval_count": 20,
                "eval_duration": 530_000_000,
            },
        )

    mock_client = OllamaClient(
        settings=AISettings(ollama_base_url="http://localhost:11434"),
        transport=httpx.MockTransport(_mock_ollama),
    )
    app.dependency_overrides[get_ollama_client] = lambda: mock_client

    try:
        with session_factory() as db:
            seed_all_core(db)
            seed_knowledge_docs(db)

        sess_res = client.post("/api/v1/chat/sessions", json={"channel": "web"})
        assert sess_res.status_code == 201
        session_id = sess_res.json()["session_id"]

        # Turn 1: hỏi thiếu slot -> booking-assistant xử lý, không gọi Ollama
        t1 = client.post(
            "/api/v1/chat/messages",
            json={"session_id": session_id, "message": "Mình muốn đặt bàn."},
        )
        assert t1.status_code == 200
        assert t1.json()["model"] == "booking-assistant-v1"
        assert t1.json()["booking_prefill_url"] is None
        assert "mấy người" in t1.json()["reply"].lower()

        # Turn 2: trả lời số khách + ngày + giờ ("ngày mai lúc 19:00 4 người sân vườn")
        t2 = client.post(
            "/api/v1/chat/messages",
            json={"session_id": session_id, "message": "4 người tối mai lúc 19:00 khu Sân vườn"},
        )
        assert t2.status_code == 200
        b2 = t2.json()
        assert b2["model"] == "booking-assistant-v1"
        assert b2["booking_prefill_url"] is not None
        assert b2["booking_prefill_url"].startswith("/booking?")
        assert "time=19:00" in b2["booking_prefill_url"]
        assert "guests=4" in b2["booking_prefill_url"]
        assert "area_id=1" in b2["booking_prefill_url"]
        assert ollama_calls == 0

        # Kiểm tra lưu slot vào chat_sessions.context_json
        with session_factory() as db:
            saved_sess = db.get(ChatSession, uuid.UUID(session_id))
            assert saved_sess is not None
            assert saved_sess.context_json is not None
            assert saved_sess.context_json["booking_slots"]["guests"] == 4
            assert saved_sess.context_json["booking_slots"]["area_id"] == 1

        # Câu hỏi chính sách ("Hủy đặt bàn...") KHÔNG bị BookingAssistant chặn nhầm -> đi qua Ollama
        faq_res = client.post(
            "/api/v1/chat/messages",
            json={"message": "Hủy đặt bàn trước bao lâu thì được hoàn cọc?"},
        )
        assert faq_res.status_code == 200
        assert faq_res.json()["model"] == "gemma3:4b"
        assert ollama_calls == 1

        # Helper URL khớp contract FE BookingPage.tsx
        assert (
            build_booking_prefill_url("2026-12-15", "19:00", 4, area_id=2)
            == "/booking?date=2026-12-15&time=19:00&guests=4&area_id=2"
        )
        assert (
            build_booking_prefill_url("2026-12-15", "11:30", 4)
            == "/booking?date=2026-12-15&time=11:30&guests=4"
        )
    finally:
        app.dependency_overrides.clear()
