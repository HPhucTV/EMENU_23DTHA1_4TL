"""Kiểm thử tự động cho US-23 (MC-33): Xem trạng thái 5 mức của bàn theo ngày, giờ (FR-04)."""

from datetime import datetime, timedelta
from pathlib import Path
import secrets

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import build_engine, get_db
from app.core.security import create_access_token, hash_password
from app.core.timezone import VN_TZ, now_gmt7
from app.main import app
from app.models.core_models import (
    Area,
    DiningTable,
    Reservation,
    ReservationAuditLog,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us23_status_map.db"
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


def _seed_five_status_floor(db: Session) -> dict[str, int]:
    ephemeral_hash = hash_password(secrets.token_urlsafe(12))
    customer = User(
        full_name="Khách hàng A",
        email="cust.us23@vuonpho.vn",
        phone="0904440001",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    staff = User(
        full_name="Nhân viên Lễ tân",
        email="staff.us23@vuonpho.vn",
        phone="0904440002",
        password_hash=ephemeral_hash,
        role="staff",
        email_verified=True,
        is_active=True,
    )
    manager = User(
        full_name="Quản lý Vườn Phố",
        email="mgr.us23@vuonpho.vn",
        phone="0904440003",
        password_hash=ephemeral_hash,
        role="manager",
        email_verified=True,
        is_active=True,
    )
    db.add_all([customer, staff, manager])
    db.flush()

    area_sv = Area(code="KV-SV", name="Sân vườn", sort_order=1, is_active=True)
    db.add(area_sv)
    db.flush()

    tables = {}
    for code, status in (
        ("SV-01", "active"),
        ("SV-02", "active"),
        ("SV-03", "active"),
        ("SV-04", "active"),
        ("SV-05", "inactive"),
    ):
        tbl = DiningTable(
            area_id=area_sv.id,
            code=code,
            capacity=4,
            can_combine=(code in ("SV-01", "SV-02")),
            status=status,
        )
        db.add(tbl)
        db.flush()
        tables[code] = tbl.id

    now_vn = now_gmt7()
    target_day = (now_vn + timedelta(days=2)).date()
    slot_1900 = datetime(
        target_day.year, target_day.month, target_day.day, 19, 0, tzinfo=VN_TZ
    )
    slot_2030 = slot_1900 + timedelta(minutes=90)

    # SV-01: chỉ có đơn đã hủy, đã hoàn thành và giữ chỗ hết hạn -> phải hiển thị Trống
    db.add_all(
        [
            Reservation(
                code="VP-EXPIRED-01",
                user_id=customer.id,
                customer_name="Khách quá hạn",
                customer_phone="0904440010",
                table_id=tables["SV-01"],
                start_at=slot_1900,
                end_at=slot_2030,
                guest_count=2,
                status="pending_deposit",
                hold_expires_at=now_vn - timedelta(minutes=5),
            ),
            Reservation(
                code="VP-CANCEL-01",
                user_id=customer.id,
                customer_name="Khách đã hủy",
                customer_phone="0904440011",
                table_id=tables["SV-01"],
                start_at=slot_1900,
                end_at=slot_2030,
                guest_count=2,
                status="cancelled",
            ),
        ]
    )

    # SV-02: Đang giữ (pending_deposit còn hạn)
    r_hold = Reservation(
        code="VP-HOLD-02",
        user_id=customer.id,
        customer_name="Trần Minh Anh",
        customer_phone="0904440012",
        table_id=tables["SV-02"],
        start_at=slot_1900,
        end_at=slot_2030,
        guest_count=4,
        status="pending_deposit",
        hold_expires_at=now_vn + timedelta(minutes=8),
        deposit_required=200000,
        deposit_paid=0,
    )
    # SV-03: Đã đặt (confirmed)
    r_booked = Reservation(
        code="VP-BOOK-03",
        user_id=customer.id,
        customer_name="Nguyễn Hoàng Nam",
        customer_phone="0904440013",
        table_id=tables["SV-03"],
        start_at=slot_1900,
        end_at=slot_2030,
        guest_count=4,
        status="confirmed",
        deposit_required=165000,
        deposit_paid=165000,
        note="Sinh nhật bé, cần ghế trẻ em",
    )
    # SV-04: Đang phục vụ (checked_in)
    r_occ = Reservation(
        code="VP-OCC-04",
        user_id=customer.id,
        customer_name="Lê Thu Trang",
        customer_phone="0904440014",
        table_id=tables["SV-04"],
        start_at=slot_1900,
        end_at=slot_2030,
        guest_count=3,
        status="checked_in",
        deposit_required=150000,
        deposit_paid=150000,
    )
    db.add_all([r_hold, r_booked, r_occ])
    db.commit()

    return {
        "customer": customer.id,
        "staff": staff.id,
        "manager": manager.id,
        "area_sv": area_sv.id,
        "r_hold": r_hold.id,
        "r_booked": r_booked.id,
        "r_occ": r_occ.id,
        **tables,
    }


def test_table_status_map_five_statuses_and_live_updates(tmp_path: Path) -> None:
    """Hiển thị đủ 5 trạng thái (Trống, Đang giữ, Đã đặt, Đang phục vụ, Ngưng sử dụng) và cập nhật theo đơn."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_five_status_floor(db)

        target_day = (now_gmt7() + timedelta(days=2)).date()
        staff_headers = _auth_header(ids["staff"], "staff")

        resp = client.get(
            "/api/v1/tables/status-map",
            headers=staff_headers,
            params={
                "date": target_day.isoformat(),
                "time": "19:00",
                "area_id": ids["area_sv"],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["start_time"] == "19:00"
        assert data["end_time"] == "20:30"
        assert data["serving_duration_minutes"] == 90
        assert len(data["time_slots"]) == 22
        assert data["counts"] == {
            "available": 1,
            "holding": 1,
            "booked": 1,
            "occupied": 1,
            "inactive": 1,
        }

        by_code = {item["code"]: item for item in data["items"]}
        assert by_code["SV-01"]["operational_status"] == "available"
        assert by_code["SV-01"]["operational_status_label"] == "Trống"
        assert by_code["SV-01"]["current_reservation"] is None

        assert by_code["SV-02"]["operational_status"] == "holding"
        assert by_code["SV-02"]["operational_status_label"] == "Đang giữ"
        assert by_code["SV-02"]["current_reservation"]["code"] == "VP-HOLD-02"
        assert by_code["SV-02"]["current_reservation"]["remaining_hold_seconds"] > 400
        assert "Chờ cọc" in by_code["SV-02"]["current_reservation"]["deposit_status_label"]

        assert by_code["SV-03"]["operational_status"] == "booked"
        assert by_code["SV-03"]["operational_status_label"] == "Đã đặt"
        assert by_code["SV-03"]["current_reservation"]["code"] == "VP-BOOK-03"
        assert by_code["SV-03"]["current_reservation"]["customer_name"] == "Nguyễn Hoàng Nam"
        assert "165.000" in by_code["SV-03"]["current_reservation"]["deposit_status_label"]
        assert by_code["SV-03"]["current_reservation"]["note"] == "Sinh nhật bé, cần ghế trẻ em"

        assert by_code["SV-04"]["operational_status"] == "occupied"
        assert by_code["SV-04"]["operational_status_label"] == "Đang phục vụ"
        assert by_code["SV-04"]["current_reservation"]["code"] == "VP-OCC-04"

        assert by_code["SV-05"]["operational_status"] == "inactive"
        assert by_code["SV-05"]["operational_status_label"] == "Ngưng sử dụng"

        # Cập nhật trạng thái đơn: SV-02 thanh toán cọc -> confirmed; SV-03 check-in -> checked_in
        with session_factory() as db:
            r_hold = db.get(Reservation, ids["r_hold"])
            r_booked = db.get(Reservation, ids["r_booked"])
            assert r_hold is not None and r_booked is not None
            r_hold.status = "confirmed"
            r_hold.deposit_paid = 200000
            r_booked.status = "checked_in"
            db.commit()

        refreshed = client.get(
            "/api/v1/tables/status-map",
            headers=staff_headers,
            params={
                "date": target_day.isoformat(),
                "time": "19:00",
                "area_id": ids["area_sv"],
            },
        ).json()
        assert refreshed["counts"] == {
            "available": 1,
            "holding": 0,
            "booked": 1,
            "occupied": 2,
            "inactive": 1,
        }
    finally:
        app.dependency_overrides.clear()


def test_table_status_map_overlap_boundaries_and_validation(tmp_path: Path) -> None:
    """Kiểm tra chồng lấn half-open [start_at, end_at), sát biên và lỗi tham số giờ/khu vực."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_five_status_floor(db)

        target_day = (now_gmt7() + timedelta(days=2)).date()
        headers = _auth_header(ids["manager"], "manager")

        # Khung 18:30–20:00 giao với 19:00–20:30 -> SV-03 vẫn là Đã đặt
        overlap_resp = client.get(
            "/api/v1/tables/status-map",
            headers=headers,
            params={"date": target_day.isoformat(), "time": "18:30", "area_id": ids["area_sv"]},
        ).json()
        sv03_overlap = next(i for i in overlap_resp["items"] if i["code"] == "SV-03")
        assert sv03_overlap["operational_status"] == "booked"

        # Khung sát biên 17:30–19:00 và 20:30–22:00 -> SV-03 là Trống, nhưng day_reservation_count == 1
        for edge_time in ("17:30", "20:30"):
            edge_resp = client.get(
                "/api/v1/tables/status-map",
                headers=headers,
                params={"date": target_day.isoformat(), "time": edge_time, "area_id": ids["area_sv"]},
            ).json()
            sv03_edge = next(i for i in edge_resp["items"] if i["code"] == "SV-03")
            assert sv03_edge["operational_status"] == "available"
            assert sv03_edge["day_reservation_count"] == 1

        # Sai định dạng giờ -> 400; khu vực không tồn tại -> 404
        bad_time = client.get(
            "/api/v1/tables/status-map",
            headers=headers,
            params={"date": target_day.isoformat(), "time": "25:99"},
        )
        assert bad_time.status_code == 400
        assert bad_time.json()["code"] == "INVALID_TIME_FORMAT"

        bad_area = client.get(
            "/api/v1/tables/status-map",
            headers=headers,
            params={"date": target_day.isoformat(), "time": "19:00", "area_id": 999},
        )
        assert bad_area.status_code == 404
        assert bad_area.json()["code"] == "AREA_NOT_FOUND"
    finally:
        app.dependency_overrides.clear()


def test_table_status_map_rbac_staff_manager_only(tmp_path: Path) -> None:
    """Chỉ Nhân viên và Quản lý xem được; chưa đăng nhập -> 401; Khách hàng -> 403 + ghi audit log."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_five_status_floor(db)

        unauth = client.get("/api/v1/tables/status-map")
        assert unauth.status_code == 401

        cust_resp = client.get(
            "/api/v1/tables/status-map",
            headers=_auth_header(ids["customer"], "customer"),
        )
        assert cust_resp.status_code == 403

        with session_factory() as db:
            denied_logs = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.actor_id == ids["customer"],
                    ReservationAuditLog.action == "rbac_access_denied",
                )
            ).all()
            assert len(denied_logs) >= 1

        assert (
            client.get(
                "/api/v1/tables/status-map",
                headers=_auth_header(ids["staff"], "staff"),
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/api/v1/tables/status-map",
                headers=_auth_header(ids["manager"], "manager"),
            ).status_code
            == 200
        )
    finally:
        app.dependency_overrides.clear()
