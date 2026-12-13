"""Kiểm thử tự động cho US-18 (MC-28): Giữ chỗ tạm thời 10p, chống trùng bàn (Concurrent Test) & tự hết hạn (FR-05)."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import os
from pathlib import Path
import secrets
import threading

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import build_engine, get_db
from app.core.scheduler import (
    HOLD_EXPIRATION_JOB_ID,
    create_background_scheduler,
    run_hold_expiration_job,
)
from app.core.security import create_access_token, hash_password
from app.core.timezone import VN_TZ, now_gmt7
from app.main import app
from app.models.core_models import (
    Area,
    BusinessConfig,
    DiningTable,
    Reservation,
    ReservationAuditLog,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_sqlite_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us18_hold.db"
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


def _auth_header(user_id: int, role: str) -> dict[str, str]:
    bundle = create_access_token(user_id=user_id, role=role)
    return {"Authorization": f"Bearer {bundle.access_token}"}


def _seed_floor_and_users(db: Session) -> dict[str, int]:
    ephemeral_hash = hash_password(secrets.token_urlsafe(12))

    c1 = User(
        full_name="Nguyễn Minh Khang",
        email="customer1.us18@vuonpho.vn",
        phone="0901110001",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    c2 = User(
        full_name="Trần Bảo Ngọc",
        email="customer2.us18@vuonpho.vn",
        phone="0901110002",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    staff = User(
        full_name="Lê Thu Hà",
        email="staff.us18@vuonpho.vn",
        phone="0901110003",
        password_hash=ephemeral_hash,
        role="staff",
        email_verified=True,
        is_active=True,
    )
    db.add_all([c1, c2, staff])
    db.flush()

    area_sv = Area(code="KV-SV", name="Sân vườn", sort_order=1, is_active=True)
    area_tt = Area(code="KV-TT", name="Tầng trệt", sort_order=2, is_active=True)
    area_vip = Area(code="KV-VIP", name="Phòng VIP", sort_order=3, is_active=True)
    db.add_all([area_sv, area_tt, area_vip])
    db.flush()

    sv01 = DiningTable(
        area_id=area_sv.id, code="SV-01", capacity=2, can_combine=False, status="active"
    )
    sv03 = DiningTable(
        area_id=area_sv.id, code="SV-03", capacity=4, can_combine=True, status="active"
    )
    sv04 = DiningTable(
        area_id=area_sv.id, code="SV-04", capacity=4, can_combine=True, status="active"
    )
    sv08 = DiningTable(
        area_id=area_sv.id,
        code="SV-08",
        capacity=4,
        can_combine=False,
        status="inactive",
    )
    tt03 = DiningTable(
        area_id=area_tt.id, code="TT-03", capacity=4, can_combine=True, status="active"
    )
    vip01 = DiningTable(
        area_id=area_vip.id,
        code="VIP-01",
        capacity=8,
        can_combine=False,
        status="active",
    )
    db.add_all([sv01, sv03, sv04, sv08, tt03, vip01])

    db.add_all(
        [
            BusinessConfig(key="temp_hold_minutes", value=10),
            BusinessConfig(key="deposit_min_per_guest_vnd", value=50000),
            BusinessConfig(key="serving_duration_minutes", value=90),
            BusinessConfig(key="slot_step_minutes", value=30),
        ]
    )
    db.commit()

    return {
        "c1": c1.id,
        "c2": c2.id,
        "staff": staff.id,
        "area_sv": area_sv.id,
        "area_tt": area_tt.id,
        "area_vip": area_vip.id,
        "sv01": sv01.id,
        "sv03": sv03.id,
        "sv04": sv04.id,
        "sv08": sv08.id,
        "tt03": tt03.id,
        "vip01": vip01.id,
    }


def test_create_hold_pending_deposit_10m_rbac_and_unauthenticated_401(
    tmp_path: Path,
) -> None:
    """TC-S3-09 & TC-S3-15: Tạo đơn Chờ cọc giữ 10p, yêu cầu đăng nhập và phân quyền xem đơn."""
    client, session_factory = _setup_sqlite_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_floor_and_users(db)

        target_day = (now_gmt7() + timedelta(days=2)).date()

        # 1. Khách vãng lai chưa đăng nhập -> 401
        unauth_resp = client.post(
            "/api/v1/reservations",
            json={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["sv04"],
            },
        )
        assert unauth_resp.status_code == 401

        # 2. Khách hàng đăng nhập tạo đơn giữ bàn SV-04 lúc 19:00 -> 201 Created
        c1_headers = _auth_header(ids["c1"], "customer")
        create_resp = client.post(
            "/api/v1/reservations",
            headers=c1_headers,
            json={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["sv04"],
                "area_id": ids["area_sv"],
                "note": "Sinh nhật bé, cần ghế trẻ em",
            },
        )
        assert create_resp.status_code == 201
        body = create_resp.json()
        res = body["reservation"]
        assert res["code"].startswith(f"VP-{target_day.strftime('%y%m%d')}-")
        assert res["status"] == "pending_deposit"
        assert res["status_label"] == "Chờ cọc"
        assert res["table_id"] == ids["sv04"]
        assert res["table_code"] == "SV-04"
        assert res["start_time"] == "19:00"
        assert res["end_time"] == "20:30"
        assert res["serving_duration_minutes"] == 90
        assert res["temp_hold_minutes"] == 10
        assert res["deposit_required"] == 200000
        assert res["note"] == "Sinh nhật bé, cần ghế trẻ em"

        created_at = datetime.fromisoformat(res["created_at"])
        hold_expires_at = datetime.fromisoformat(res["hold_expires_at"])
        assert hold_expires_at - created_at == timedelta(minutes=10)
        assert 550 <= res["remaining_hold_seconds"] <= 600

        # 3. Audit log ghi nhận reservation_hold_created
        with session_factory() as db:
            logs = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res["id"],
                    ReservationAuditLog.action == "reservation_hold_created",
                )
            ).all()
            assert len(logs) == 1

        # 4. Bàn SV-04 đã bị khóa trong kết quả tra cứu bàn trống
        avail_resp = client.get(
            "/api/v1/availability",
            params={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "area_id": ids["area_sv"],
            },
        )
        assert avail_resp.status_code == 200
        avail_codes = [t["code"] for t in avail_resp.json()["available_tables"]]
        assert "SV-04" not in avail_codes
        assert "SV-03" in avail_codes

        # 5. Chủ đơn và Nhân viên xem được chi tiết; khách hàng khác bị chặn 403 + audit log
        owner_get = client.get(
            f"/api/v1/reservations/{res['id']}", headers=c1_headers
        )
        assert owner_get.status_code == 200
        assert owner_get.json()["code"] == res["code"]

        staff_get = client.get(
            f"/api/v1/reservations/{res['id']}",
            headers=_auth_header(ids["staff"], "staff"),
        )
        assert staff_get.status_code == 200

        other_get = client.get(
            f"/api/v1/reservations/{res['id']}",
            headers=_auth_header(ids["c2"], "customer"),
        )
        assert other_get.status_code == 403
        assert other_get.json()["code"] == "FORBIDDEN"

        # 6. Danh sách đơn của tôi
        my_list = client.get("/api/v1/reservations/me", headers=c1_headers)
        assert my_list.status_code == 200
        assert my_list.json()["total"] == 1
        assert my_list.json()["items"][0]["code"] == res["code"]
    finally:
        app.dependency_overrides.clear()


def test_concurrent_hold_requests_same_table_only_one_succeeds(
    tmp_path: Path,
) -> None:
    """TC-S3-10 & TC-S3-11: 2 luồng và 10 luồng đồng thời tranh 1 bàn -> chỉ duy nhất 1 thành công (201), còn lại 409."""
    client, session_factory = _setup_sqlite_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_floor_and_users(db)

        target_day = (now_gmt7() + timedelta(days=3)).date()
        c1_headers = _auth_header(ids["c1"], "customer")
        c2_headers = _auth_header(ids["c2"], "customer")

        # --- Kịch bản A: 2 khách hàng tranh đúng 1 bàn SV-04 lúc 19:00 ---
        barrier_2 = threading.Barrier(2)

        def _book_sv04(headers: dict[str, str]):
            local_client = TestClient(app)
            barrier_2.wait(timeout=5)
            return local_client.post(
                "/api/v1/reservations",
                headers=headers,
                json={
                    "date": target_day.isoformat(),
                    "time": "19:00",
                    "guests": 4,
                    "table_id": ids["sv04"],
                    "area_id": ids["area_sv"],
                },
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_book_sv04, c1_headers)
            f2 = pool.submit(_book_sv04, c2_headers)
            responses_2 = [f1.result(), f2.result()]

        statuses_2 = [r.status_code for r in responses_2]
        assert statuses_2.count(201) == 1
        assert statuses_2.count(409) == 1

        conflict_resp = next(r for r in responses_2 if r.status_code == 409)
        conflict_json = conflict_resp.json()
        assert conflict_json["code"] == "TABLE_SLOT_CONFLICT"
        # SV-03 cùng khu vực vẫn trống nên phải có bàn gợi ý thay thế
        assert any(
            t["code"] == "SV-03" for t in conflict_json.get("alternative_tables", [])
        )

        # --- Kịch bản B: Stress test 10 request song song tranh duy nhất 1 bàn SV-03 ---
        worker_count = 10
        barrier_10 = threading.Barrier(worker_count)

        def _book_sv03(idx: int):
            headers = c1_headers if idx % 2 == 0 else c2_headers
            local_client = TestClient(app)
            barrier_10.wait(timeout=5)
            return local_client.post(
                "/api/v1/reservations",
                headers=headers,
                json={
                    "date": target_day.isoformat(),
                    "time": "19:00",
                    "guests": 4,
                    "table_id": ids["sv03"],
                    "area_id": ids["area_sv"],
                },
            )

        with ThreadPoolExecutor(max_workers=worker_count) as pool:
            futures = [pool.submit(_book_sv03, i) for i in range(worker_count)]
            responses_10 = [f.result() for f in futures]

        statuses_10 = [r.status_code for r in responses_10]
        assert statuses_10.count(201) == 1
        assert statuses_10.count(409) == worker_count - 1
        assert 500 not in statuses_10

        # Kiểm chứng trực tiếp trong CSDL: mỗi bàn chỉ có duy nhất 1 bản ghi
        with session_factory() as db:
            sv04_count = db.scalar(
                select(func.count(Reservation.id)).where(
                    Reservation.table_id == ids["sv04"],
                    Reservation.status == "pending_deposit",
                )
            )
            sv03_count = db.scalar(
                select(func.count(Reservation.id)).where(
                    Reservation.table_id == ids["sv03"],
                    Reservation.status == "pending_deposit",
                )
            )
            assert sv04_count == 1
            assert sv03_count == 1

        # --- Kịch bản C: 5 request song song KHÔNG truyền table_id (tự chọn bàn VIP duy nhất) ---
        barrier_5 = threading.Barrier(5)

        def _book_vip_auto(idx: int):
            headers = c1_headers if idx % 2 == 0 else c2_headers
            local_client = TestClient(app)
            barrier_5.wait(timeout=5)
            return local_client.post(
                "/api/v1/reservations",
                headers=headers,
                json={
                    "date": target_day.isoformat(),
                    "time": "19:00",
                    "guests": 8,
                    "area_id": ids["area_vip"],
                },
            )

        with ThreadPoolExecutor(max_workers=5) as pool:
            auto_resps = [f.result() for f in [pool.submit(_book_vip_auto, i) for i in range(5)]]

        auto_statuses = [r.status_code for r in auto_resps]
        assert auto_statuses.count(201) == 1
        assert auto_statuses.count(409) == 4
    finally:
        app.dependency_overrides.clear()


def test_partial_overlap_blocked_and_adjacent_half_open_allowed(
    tmp_path: Path,
) -> None:
    """TC-S3-12 & TC-S3-13: Chặn mọi khung giờ giao nhau và cho phép đặt sát biên [start_at, end_at)."""
    client, session_factory = _setup_sqlite_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_floor_and_users(db)

        target_day = (now_gmt7() + timedelta(days=4)).date()
        c1_headers = _auth_header(ids["c1"], "customer")
        c2_headers = _auth_header(ids["c2"], "customer")

        # Giữ SV-04 khung 19:00–20:30
        base_resp = client.post(
            "/api/v1/reservations",
            headers=c1_headers,
            json={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["sv04"],
            },
        )
        assert base_resp.status_code == 201

        # Các khung giờ giao một phần: 18:00–19:30, 18:30–20:00, 19:30–21:00, 20:00–21:30 -> đều 409
        for overlapping_time in ("18:00", "18:30", "19:30", "20:00"):
            resp = client.post(
                "/api/v1/reservations",
                headers=c2_headers,
                json={
                    "date": target_day.isoformat(),
                    "time": overlapping_time,
                    "guests": 4,
                    "table_id": ids["sv04"],
                },
            )
            assert resp.status_code == 409, f"Expected 409 for overlapping {overlapping_time}"
            assert resp.json()["code"] == "TABLE_SLOT_CONFLICT"

        # Các khung giờ nối tiếp sát biên: 17:30–19:00 và 20:30–22:00 -> đều hợp lệ (201)
        for adjacent_time in ("17:30", "20:30"):
            resp = client.post(
                "/api/v1/reservations",
                headers=c2_headers,
                json={
                    "date": target_day.isoformat(),
                    "time": adjacent_time,
                    "guests": 4,
                    "table_id": ids["sv04"],
                },
            )
            assert resp.status_code == 201, f"Expected 201 for adjacent slot {adjacent_time}"
    finally:
        app.dependency_overrides.clear()


def test_expired_hold_transitions_to_expired_and_releases_table(
    tmp_path: Path,
) -> None:
    """TC-S3-14: Hết 10 phút tự động chuyển Hết hạn, ghi audit log và giải phóng bàn cho khách mới."""
    client, session_factory = _setup_sqlite_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_floor_and_users(db)

        target_day = (now_gmt7() + timedelta(days=5)).date()
        c1_headers = _auth_header(ids["c1"], "customer")
        c2_headers = _auth_header(ids["c2"], "customer")
        staff_headers = _auth_header(ids["staff"], "staff")

        # 1. Tạo 2 đơn giữ chỗ trên SV-04 và SV-03 lúc 19:00
        r1 = client.post(
            "/api/v1/reservations",
            headers=c1_headers,
            json={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["sv04"],
            },
        )
        r2 = client.post(
            "/api/v1/reservations",
            headers=c1_headers,
            json={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["sv03"],
            },
        )
        assert r1.status_code == 201 and r2.status_code == 201
        res1_id = r1.json()["reservation"]["id"]
        res2_id = r2.json()["reservation"]["id"]

        # Đẩy hold_expires_at của cả 2 đơn về quá khứ (giả lập đã quá 10 phút)
        past_exp = now_gmt7() - timedelta(minutes=2)
        with session_factory() as db:
            for rid in (res1_id, res2_id):
                row = db.get(Reservation, rid)
                assert row is not None
                row.hold_expires_at = past_exp
            db.commit()

        # 2. Kiểm tra cơ chế tự giải phóng inline trong transaction khi khách khác đặt SV-03 trước lúc job chạy
        takeover_resp = client.post(
            "/api/v1/reservations",
            headers=c2_headers,
            json={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["sv03"],
            },
        )
        assert takeover_resp.status_code == 201
        assert takeover_resp.json()["reservation"]["table_code"] == "SV-03"

        with session_factory() as db:
            old_r2 = db.get(Reservation, res2_id)
            assert old_r2 is not None and old_r2.status == "expired"

        # 3. Kiểm tra job nền APScheduler chuyển đơn SV-04 còn lại sang `expired` & ghi audit log
        scheduler = create_background_scheduler(
            interval_seconds=30, session_factory=session_factory
        )
        assert scheduler.get_job(HOLD_EXPIRATION_JOB_ID) is not None

        expired_by_job = run_hold_expiration_job(session_factory=session_factory)
        assert expired_by_job == 1

        with session_factory() as db:
            old_r1 = db.get(Reservation, res1_id)
            assert old_r1 is not None and old_r1.status == "expired"
            expire_logs = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res1_id,
                    ReservationAuditLog.action == "reservation_hold_expired",
                )
            ).all()
            assert len(expire_logs) == 1

        # 4. Bàn SV-04 đã được giải phóng, khách khác đặt thành công
        rebook_sv04 = client.post(
            "/api/v1/reservations",
            headers=c2_headers,
            json={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["sv04"],
            },
        )
        assert rebook_sv04.status_code == 201

        # 5. RBAC cho endpoint /expire-holds: khách hàng bị chặn 403, nhân viên gọi được 200
        cust_expire = client.post(
            "/api/v1/reservations/expire-holds", headers=c1_headers
        )
        assert cust_expire.status_code == 403
        staff_expire = client.post(
            "/api/v1/reservations/expire-holds", headers=staff_headers
        )
        assert staff_expire.status_code == 200
        assert staff_expire.json()["expired_count"] == 0
    finally:
        app.dependency_overrides.clear()


def test_hold_rejects_inactive_table_insufficient_capacity_and_bad_window(
    tmp_path: Path,
) -> None:
    """Chặn bàn ngưng sử dụng, không đủ chỗ ngồi, sai bước 30p và ngoài cửa sổ 2h–30 ngày."""
    client, session_factory = _setup_sqlite_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_floor_and_users(db)

        c1_headers = _auth_header(ids["c1"], "customer")
        target_day = (now_gmt7() + timedelta(days=2)).date()

        # Bàn SV-08 đang inactive -> 409 TABLE_UNAVAILABLE
        inactive_resp = client.post(
            "/api/v1/reservations",
            headers=c1_headers,
            json={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["sv08"],
            },
        )
        assert inactive_resp.status_code == 409
        assert inactive_resp.json()["code"] == "TABLE_UNAVAILABLE"

        # Bàn SV-01 chỉ 2 chỗ nhưng đặt 6 khách -> 400 TABLE_CAPACITY_INSUFFICIENT
        small_resp = client.post(
            "/api/v1/reservations",
            headers=c1_headers,
            json={
                "date": target_day.isoformat(),
                "time": "19:00",
                "guests": 6,
                "table_id": ids["sv01"],
            },
        )
        assert small_resp.status_code == 400
        assert small_resp.json()["code"] == "TABLE_CAPACITY_INSUFFICIENT"

        # Sai bước 30p (19:15) -> 400 INVALID_TIME_SLOT_STEP
        bad_step = client.post(
            "/api/v1/reservations",
            headers=c1_headers,
            json={
                "date": target_day.isoformat(),
                "time": "19:15",
                "guests": 4,
                "table_id": ids["sv04"],
            },
        )
        assert bad_step.status_code == 400
        assert bad_step.json()["code"] == "INVALID_TIME_SLOT_STEP"

        # Quá 30 ngày -> 400 BOOKING_WINDOW_OUT_OF_RANGE
        far_day = (now_gmt7() + timedelta(days=35)).date()
        too_far = client.post(
            "/api/v1/reservations",
            headers=c1_headers,
            json={
                "date": far_day.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["sv04"],
            },
        )
        assert too_far.status_code == 400
        assert too_far.json()["code"] == "BOOKING_WINDOW_OUT_OF_RANGE"
    finally:
        app.dependency_overrides.clear()


def test_postgresql_16_concurrent_10_threads_and_btree_gist_constraint() -> None:
    """Chạy tự động trên PostgreSQL 16 (GitHub Actions CI / Docker):
    - 10 luồng song song tranh 1 bàn duy nhất bằng PostgreSQL FOR UPDATE (không dùng lock Python).
    - Xác minh trực tiếp constraint `ex_reservations_no_overlapping_table_slot` (`btree_gist`) ở tầng CSDL.
    """
    pg_url = os.environ.get("DATABASE_URL", "").strip()
    if not pg_url.startswith("postgresql"):
        pytest.skip("Bỏ qua test PostgreSQL 16 vì DATABASE_URL không trỏ tới PostgreSQL.")

    pg_engine = build_engine(pg_url)
    pg_session_factory = sessionmaker(
        bind=pg_engine, autoflush=False, autocommit=False
    )

    tag = secrets.token_hex(3).upper()
    created_area_id: int | None = None
    created_table_id: int | None = None
    created_user_ids: list[int] = []

    def _override_pg_db():
        db = pg_session_factory()
        try:
            yield db
        finally:
            db.close()

    try:
        with pg_session_factory() as db:
            ephemeral_hash = hash_password(secrets.token_urlsafe(12))
            u1 = User(
                full_name=f"PG Khách 1 {tag}",
                email=f"pg_c1_{tag.lower()}@vuonpho.vn",
                phone=f"098{int(tag, 16) % 10000000:07d}",
                password_hash=ephemeral_hash,
                role="customer",
                email_verified=True,
                is_active=True,
            )
            u2 = User(
                full_name=f"PG Khách 2 {tag}",
                email=f"pg_c2_{tag.lower()}@vuonpho.vn",
                phone=f"097{int(tag, 16) % 10000000:07d}",
                password_hash=ephemeral_hash,
                role="customer",
                email_verified=True,
                is_active=True,
            )
            db.add_all([u1, u2])
            db.flush()
            created_user_ids = [u1.id, u2.id]

            area = Area(
                code=f"PG-{tag}",
                name=f"Khu PG Concurrent {tag}",
                sort_order=99,
                is_active=True,
            )
            db.add(area)
            db.flush()
            created_area_id = area.id

            table = DiningTable(
                area_id=area.id,
                code=f"PGC-{tag}",
                capacity=4,
                can_combine=False,
                status="active",
            )
            db.add(table)
            db.commit()
            created_table_id = table.id

        app.dependency_overrides[get_db] = _override_pg_db

        target_day = (now_gmt7() + timedelta(days=6)).date()
        h1 = _auth_header(created_user_ids[0], "customer")
        h2 = _auth_header(created_user_ids[1], "customer")

        # 1. 10 luồng song song đồng thời trên PostgreSQL 16 (TC-S3-11)
        n_workers = 10
        barrier = threading.Barrier(n_workers)

        def _fire(idx: int):
            local_client = TestClient(app)
            barrier.wait(timeout=10)
            return local_client.post(
                "/api/v1/reservations",
                headers=h1 if idx % 2 == 0 else h2,
                json={
                    "date": target_day.isoformat(),
                    "time": "19:00",
                    "guests": 4,
                    "table_id": created_table_id,
                    "area_id": created_area_id,
                },
            )

        with ThreadPoolExecutor(max_workers=n_workers) as pool:
            responses = [f.result() for f in [pool.submit(_fire, i) for i in range(n_workers)]]

        statuses = [r.status_code for r in responses]
        assert statuses.count(201) == 1
        assert statuses.count(409) == n_workers - 1
        assert 500 not in statuses

        # 2. Xác minh trực tiếp btree_gist EXCLUDE constraint ở tầng PostgreSQL
        with pg_session_factory() as db:
            active_count = db.scalar(
                select(func.count(Reservation.id)).where(
                    Reservation.table_id == created_table_id,
                    Reservation.status == "pending_deposit",
                )
            )
            assert active_count == 1

            overlap_start = datetime(
                target_day.year, target_day.month, target_day.day, 19, 30, tzinfo=VN_TZ
            )
            db.add(
                Reservation(
                    code=f"VP-RAW-{tag}",
                    user_id=created_user_ids[1],
                    customer_name="Kiểm tra trực tiếp constraint",
                    customer_phone="0900000099",
                    table_id=created_table_id,
                    start_at=overlap_start,
                    end_at=overlap_start + timedelta(minutes=90),
                    guest_count=4,
                    status="pending_deposit",
                    hold_expires_at=now_gmt7() + timedelta(minutes=10),
                )
            )
            with pytest.raises(IntegrityError) as exc_info:
                db.commit()
            assert "ex_reservations_no_overlapping_table_slot" in str(exc_info.value)
            db.rollback()
    finally:
        app.dependency_overrides.clear()
        with pg_session_factory() as db:
            if created_table_id is not None:
                res_ids = list(
                    db.scalars(
                        select(Reservation.id).where(
                            Reservation.table_id == created_table_id
                        )
                    ).all()
                )
                if res_ids:
                    db.execute(
                        delete(ReservationAuditLog).where(
                            ReservationAuditLog.reservation_id.in_(res_ids)
                        )
                    )
                    db.execute(
                        delete(Reservation).where(Reservation.id.in_(res_ids))
                    )
                db.execute(
                    delete(DiningTable).where(DiningTable.id == created_table_id)
                )
            if created_area_id is not None:
                db.execute(delete(Area).where(Area.id == created_area_id))
            if created_user_ids:
                db.execute(
                    delete(ReservationAuditLog).where(
                        ReservationAuditLog.actor_id.in_(created_user_ids)
                    )
                )
                db.execute(delete(User).where(User.id.in_(created_user_ids)))
            db.commit()
        pg_engine.dispose()
