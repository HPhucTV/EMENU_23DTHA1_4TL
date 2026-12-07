"""Kiểm thử tự động cho US-17 (MC-27): Kiểm tra bàn trống read-only (bước 30p, lượt 90p, 2h–30 ngày, gợi ý khi hết bàn — FR-05)."""

from datetime import date, datetime, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import build_engine, get_db
from app.core.timezone import VN_TZ, now_gmt7
from app.main import app
from app.models.core_models import Area, DiningTable, Reservation
from app.services.availability_service import (
    AvailabilityError,
    check_table_availability,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_test_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us17_availability.db"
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


def _seed_sample_floor(db: Session) -> dict[str, int]:
    area_sv = Area(code="KV-SV", name="Sân vườn", sort_order=1, is_active=True)
    area_tt = Area(code="KV-TT", name="Tầng trệt", sort_order=2, is_active=True)
    db.add_all([area_sv, area_tt])
    db.flush()

    sv01 = DiningTable(
        area_id=area_sv.id, code="SV-01", capacity=2, can_combine=False, status="active"
    )
    sv03 = DiningTable(
        area_id=area_sv.id, code="SV-03", capacity=4, can_combine=True, status="active"
    )
    sv06 = DiningTable(
        area_id=area_sv.id, code="SV-06", capacity=6, can_combine=True, status="active"
    )
    sv08 = DiningTable(
        area_id=area_sv.id, code="SV-08", capacity=4, can_combine=False, status="inactive"
    )
    tt03 = DiningTable(
        area_id=area_tt.id, code="TT-03", capacity=4, can_combine=True, status="active"
    )
    db.add_all([sv01, sv03, sv06, sv08, tt03])
    db.commit()

    return {
        "area_sv": area_sv.id,
        "area_tt": area_tt.id,
        "sv01": sv01.id,
        "sv03": sv03.id,
        "sv06": sv06.id,
        "sv08": sv08.id,
        "tt03": tt03.id,
    }


def test_availability_slot_step_30m_serving_90m_and_overlap_rules(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        target_day = (now_gmt7() + timedelta(days=2)).date()
        with session_factory() as db:
            ids = _seed_sample_floor(db)

            # Đơn confirmed giữ SV-03 lúc 19:00–20:30
            start_1900 = datetime(
                target_day.year, target_day.month, target_day.day, 19, 0, tzinfo=VN_TZ
            )
            db.add(
                Reservation(
                    code="VP-AVAIL-01",
                    customer_name="Khách A",
                    customer_phone="0901111222",
                    table_id=ids["sv03"],
                    start_at=start_1900,
                    end_at=start_1900 + timedelta(minutes=90),
                    guest_count=4,
                    status="confirmed",
                )
            )
            # Đơn pending_deposit trên SV-06 nhưng ĐÃ HẾT HẠN giữ 10p -> không được chặn bàn
            db.add(
                Reservation(
                    code="VP-AVAIL-02",
                    customer_name="Khách B",
                    customer_phone="0901111333",
                    table_id=ids["sv06"],
                    start_at=start_1900,
                    end_at=start_1900 + timedelta(minutes=90),
                    guest_count=4,
                    status="pending_deposit",
                    hold_expires_at=now_gmt7() - timedelta(minutes=5),
                )
            )
            db.commit()

        # 1. Tra cứu lúc 19:00 cho 4 khách tại Sân vườn -> loại SV-01 (2 chỗ), SV-03 (trùng), SV-08 (inactive); còn SV-06
        resp = client.get(
            "/api/v1/availability",
            params={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "area_id": ids["area_sv"],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["rules"]["slot_step_minutes"] == 30
        assert data["rules"]["serving_duration_minutes"] == 90
        assert data["requested_time"] == "19:00"
        assert data["requested_end_time"] == "20:30"
        assert data["requested_slot_available"] is True
        assert [t["code"] for t in data["available_tables"]] == ["SV-06"]
        assert data["recommended_table"]["code"] == "SV-06"
        # Khung giờ trong ngày bước 30p từ 10:00 đến 20:30 (22 slot)
        assert len(data["slots"]) == 22
        assert data["slots"][0]["start_time"] == "10:00"
        assert data["slots"][0]["end_time"] == "11:30"
        assert data["slots"][-1]["start_time"] == "20:30"
        assert data["slots"][-1]["end_time"] == "22:00"

        # 2. Kiểm tra overlap half-open: 18:00–19:30 trùng với 19:00–20:30 nên loại SV-03
        overlap_resp = client.get(
            "/api/v1/availability",
            params={
                "date": target_day.isoformat(),
                "time": "18:00",
                "guests": 4,
                "area_id": ids["area_sv"],
            },
        ).json()
        assert [t["code"] for t in overlap_resp["available_tables"]] == ["SV-06"]

        # 3. Sát biên 17:30–19:00 và 20:30–22:00 KHÔNG trùng -> ưu tiên best-fit SV-03 (4 chỗ) trước SV-06 (6 chỗ)
        before_resp = client.get(
            "/api/v1/availability",
            params={
                "date": target_day.isoformat(),
                "time": "17:30",
                "guests": 4,
                "area_id": ids["area_sv"],
            },
        ).json()
        assert [t["code"] for t in before_resp["available_tables"]] == [
            "SV-03",
            "SV-06",
        ]

        after_resp = client.get(
            "/api/v1/availability",
            params={
                "date": target_day.isoformat(),
                "time": "20:30",
                "guests": 4,
                "area_id": ids["area_sv"],
            },
        ).json()
        assert [t["code"] for t in after_resp["available_tables"]] == [
            "SV-03",
            "SV-06",
        ]

        # 4. Sai bước 30p (19:15) hoặc quá giờ phục vụ (21:00 -> kết thúc 22:30 > 22:00) -> 400
        bad_step = client.get(
            "/api/v1/availability",
            params={
                "date": target_day.isoformat(),
                "time": "19:15",
                "guests": 4,
            },
        )
        assert bad_step.status_code == 400
        assert bad_step.json()["code"] == "INVALID_TIME_SLOT_STEP"

        late_slot = client.get(
            "/api/v1/availability",
            params={
                "date": target_day.isoformat(),
                "time": "21:00",
                "guests": 4,
            },
        )
        assert late_slot.status_code == 400
        assert late_slot.json()["code"] == "OUTSIDE_OPERATING_HOURS"
    finally:
        app.dependency_overrides.clear()


def test_availability_enforces_2h_to_30_days_booking_window(
    tmp_path: Path,
) -> None:
    _, session_factory = _setup_test_env(tmp_path)
    try:
        fixed_now = datetime(2026, 12, 10, 10, 0, tzinfo=VN_TZ)
        with session_factory() as db:
            _seed_sample_floor(db)

            # Quá khứ -> lỗi
            with pytest.raises(AvailabilityError) as exc_past:
                check_table_availability(
                    db,
                    booking_date=date(2026, 12, 9),
                    guests=2,
                    now_override=fixed_now,
                )
            assert exc_past.value.code == "BOOKING_WINDOW_OUT_OF_RANGE"

            # Sớm hơn 2 giờ (11:30 cách 10:00 chỉ 1.5h) -> lỗi
            with pytest.raises(AvailabilityError) as exc_too_soon:
                check_table_availability(
                    db,
                    booking_date=date(2026, 12, 10),
                    guests=2,
                    time_slot="11:30",
                    now_override=fixed_now,
                )
            assert exc_too_soon.value.code == "BOOKING_WINDOW_OUT_OF_RANGE"

            # Đúng 2 giờ (12:00) -> hợp lệ
            ok_min = check_table_availability(
                db,
                booking_date=date(2026, 12, 10),
                guests=2,
                time_slot="12:00",
                now_override=fixed_now,
            )
            assert ok_min.requested_slot_available is True

            # Đúng 30 ngày (2027-01-09 10:00) -> hợp lệ
            ok_max = check_table_availability(
                db,
                booking_date=date(2027, 1, 9),
                guests=2,
                time_slot="10:00",
                now_override=fixed_now,
            )
            assert ok_max.requested_slot_available is True

            # Quá 30 ngày (2027-01-09 10:30 hoặc ngày 2027-01-10) -> lỗi
            with pytest.raises(AvailabilityError) as exc_too_far:
                check_table_availability(
                    db,
                    booking_date=date(2027, 1, 9),
                    guests=2,
                    time_slot="10:30",
                    now_override=fixed_now,
                )
            assert exc_too_far.value.code == "BOOKING_WINDOW_OUT_OF_RANGE"

            with pytest.raises(AvailabilityError) as exc_day_far:
                check_table_availability(
                    db,
                    booking_date=date(2027, 1, 10),
                    guests=2,
                    now_override=fixed_now,
                )
            assert exc_day_far.value.code == "BOOKING_WINDOW_OUT_OF_RANGE"
    finally:
        app.dependency_overrides.clear()


def test_availability_suggests_alternative_area_nearby_slots_and_combinable_tables(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        target_day = (now_gmt7() + timedelta(days=3)).date()
        with session_factory() as db:
            ids = _seed_sample_floor(db)
            start_1900 = datetime(
                target_day.year, target_day.month, target_day.day, 19, 0, tzinfo=VN_TZ
            )
            # Lấp đầy toàn bộ bàn >= 4 chỗ tại Sân vườn lúc 19:00–20:30 (SV-03 và SV-06)
            db.add_all(
                [
                    Reservation(
                        code="VP-FULL-01",
                        customer_name="Đoàn 1",
                        customer_phone="0902000111",
                        table_id=ids["sv03"],
                        start_at=start_1900,
                        end_at=start_1900 + timedelta(minutes=90),
                        guest_count=4,
                        status="confirmed",
                    ),
                    Reservation(
                        code="VP-FULL-02",
                        customer_name="Đoàn 2",
                        customer_phone="0902000222",
                        table_id=ids["sv06"],
                        start_at=start_1900,
                        end_at=start_1900 + timedelta(minutes=90),
                        guest_count=6,
                        status="confirmed",
                    ),
                ]
            )
            db.commit()

        # 1. Hết bàn tại Sân vườn lúc 19:00 -> gợi ý Tầng trệt (TT-03) cùng giờ & khung giờ gần nhất (17:30 / 20:30)
        resp = client.get(
            "/api/v1/availability",
            params={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "area_id": ids["area_sv"],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["requested_slot_available"] is False
        assert data["available_tables"] == []

        alt_areas = data["suggestions"]["alternative_areas"]
        assert len(alt_areas) == 1
        assert alt_areas[0]["area_name"] == "Tầng trệt"
        assert alt_areas[0]["recommended_table"]["code"] == "TT-03"

        nearby = data["suggestions"]["nearby_time_slots"]
        assert len(nearby) >= 2
        assert {item["start_time"] for item in nearby[:2]} == {"17:30", "20:30"}
        assert nearby[0]["minutes_diff"] == 90
        assert data["suggestions"]["message"] is not None

        # 2. Đoàn 9 khách lúc 17:00 vượt bàn đơn lớn nhất (6 chỗ) -> trả gợi ý ghép bàn SV-06 + SV-03 (10 chỗ)
        big_resp = client.get(
            "/api/v1/availability",
            params={
                "date": target_day.isoformat(),
                "time": "17:00",
                "guests": 9,
                "area_id": ids["area_sv"],
            },
        ).json()
        assert big_resp["requested_slot_available"] is False
        hint = big_resp["suggestions"]["combinable_table_hint"]
        assert hint is not None
        assert hint["area_name"] == "Sân vườn"
        assert hint["combined_capacity"] == 10
        assert set(hint["table_codes"]) == {"SV-06", "SV-03"}
    finally:
        app.dependency_overrides.clear()
