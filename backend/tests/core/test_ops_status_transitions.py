"""Kiểm thử tự động cho US-32 (MC-42): Check-in, hoàn thành, cảnh báo quá 15p & đánh dấu không đến (FR-08)."""

from __future__ import annotations

from datetime import datetime, time, timedelta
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
    BusinessConfig,
    DiningTable,
    Notification,
    Reservation,
    ReservationAuditLog,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us32_ops_transitions.db"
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


def _seed_us32_world(db: Session) -> dict[str, int]:
    pw = hash_password(secrets.token_urlsafe(12))
    customer = User(
        full_name="Nguyễn Minh Khang",
        email="khang.us32@vuonpho.vn",
        phone="0908880001",
        password_hash=pw,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    staff = User(
        full_name="Lễ tân Lan Anh",
        email="staff.us32@vuonpho.vn",
        phone="0908880008",
        password_hash=pw,
        role="staff",
        email_verified=True,
        is_active=True,
    )
    manager = User(
        full_name="Quản lý Hoàng Nam",
        email="manager.us32@vuonpho.vn",
        phone="0908880009",
        password_hash=pw,
        role="manager",
        email_verified=True,
        is_active=True,
    )
    db.add_all([customer, staff, manager])
    db.flush()

    area = Area(code="SV", name="Sân vườn", sort_order=1, is_active=True)
    db.add(area)
    db.flush()

    tables = [
        DiningTable(area_id=area.id, code=f"SV-32-{i}", capacity=4, status="active")
        for i in range(1, 9)
    ]
    db.add_all(tables)
    db.add(BusinessConfig(key="noshow_grace_minutes", value=15))
    db.commit()

    return {
        "customer": customer.id,
        "staff": staff.id,
        "manager": manager.id,
        "area": area.id,
        **{f"t{i}": tables[i - 1].id for i in range(1, 9)},
    }


def _make_reservation(
    db: Session,
    *,
    user_id: int,
    table_id: int,
    code: str,
    status: str,
    start_at: datetime,
    hold_expires_at: datetime | None = None,
    deposit_paid: int = 200_000,
    with_reminder: bool = False,
) -> int:
    now_vn = now_gmt7()
    res = Reservation(
        code=code,
        user_id=user_id,
        customer_name="Nguyễn Minh Khang",
        customer_phone="0908880001",
        customer_email="khang.us32@vuonpho.vn",
        table_id=table_id,
        guest_count=4,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        status=status,
        hold_expires_at=hold_expires_at,
        checked_in_at=now_vn - timedelta(minutes=20) if status == "checked_in" else None,
        completed_at=now_vn - timedelta(minutes=5) if status == "completed" else None,
        source="web",
        total_food_amount=0,
        deposit_required=200_000,
        deposit_paid=deposit_paid,
        refund_amount=0,
        created_at=now_vn - timedelta(hours=3),
        updated_at=now_vn - timedelta(hours=1),
    )
    db.add(res)
    db.flush()
    if with_reminder:
        db.add(
            Notification(
                reservation_id=res.id,
                channel="email",
                recipient="khang.us32@vuonpho.vn",
                event_type="reminder_2h",
                status="pending",
                retry_count=0,
                scheduled_at=start_at - timedelta(hours=2),
                created_at=now_vn - timedelta(hours=2),
            )
        )
    db.commit()
    return res.id


def test_checkin_then_complete_syncs_floor_map_skips_reminders_and_logs_audit(
    tmp_path: Path,
) -> None:
    """US-32 AC #1: Check-in -> Đã đến (sơ đồ bàn: Đang phục vụ); Hoàn thành -> Hoàn thành (giải phóng bàn)."""
    client, session_factory = _setup_env(tmp_path)
    try:
        slot_day = (now_gmt7() + timedelta(days=1)).date()
        slot_start = datetime.combine(slot_day, time(19, 0), tzinfo=VN_TZ)

        with session_factory() as db:
            ids = _seed_us32_world(db)
            res_id = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t1"],
                code="VP-US32-FLOW01",
                status="confirmed",
                start_at=slot_start,
                with_reminder=True,
            )

        staff_h = _auth_header(ids["staff"], "staff")

        # 1. Check-in khách
        r_in = client.post(
            f"/api/v1/reservations/ops/{res_id}/check-in",
            headers=staff_h,
            json={"note": "Khách đến đủ 4 người đúng giờ"},
        )
        assert r_in.status_code == 200, r_in.text
        d_in = r_in.json()
        assert d_in["action"] == "check_in"
        assert d_in["previous_status"] == "confirmed"
        assert d_in["new_status"] == "checked_in"
        assert d_in["table_released"] is False
        res_in = d_in["detail"]["reservation"]
        assert res_in["status"] == "checked_in"
        assert res_in["checked_in_at"] is not None
        assert res_in["can_check_in"] is False
        assert res_in["can_complete"] is True
        assert res_in["can_mark_no_show"] is False
        assert res_in["is_terminal"] is False

        # Kiểm tra đồng bộ sơ đồ bàn US-23 -> bàn SV-32-1 chuyển sang Đang phục vụ (occupied)
        map_in = client.get(
            f"/api/v1/tables/status-map?date={slot_day.isoformat()}&time=19:00",
            headers=staff_h,
        )
        assert map_in.status_code == 200
        tbl_in = next(t for t in map_in.json()["items"] if t["code"] == "SV-32-1")
        assert tbl_in["operational_status"] == "occupied"

        # 2. Hoàn thành phục vụ
        r_done = client.post(
            f"/api/v1/reservations/ops/{res_id}/complete",
            headers=staff_h,
            json={"note": "Đã thanh toán hóa đơn tại bàn"},
        )
        assert r_done.status_code == 200, r_done.text
        d_done = r_done.json()
        assert d_done["action"] == "complete"
        assert d_done["previous_status"] == "checked_in"
        assert d_done["new_status"] == "completed"
        assert d_done["table_released"] is True
        res_done = d_done["detail"]["reservation"]
        assert res_done["status"] == "completed"
        assert res_done["completed_at"] is not None
        assert res_done["is_terminal"] is True
        assert res_done["can_check_in"] is False
        assert res_done["can_complete"] is False
        assert res_done["can_mark_no_show"] is False

        # Sơ đồ bàn US-23 giải phóng bàn về Trống (available)
        map_done = client.get(
            f"/api/v1/tables/status-map?date={slot_day.isoformat()}&time=19:00",
            headers=staff_h,
        )
        assert map_done.status_code == 200
        tbl_done = next(t for t in map_done.json()["items"] if t["code"] == "SV-32-1")
        assert tbl_done["operational_status"] == "available"

        # Kiểm tra audit logs & nhắc lịch đã chuyển sang skipped
        with session_factory() as db:
            actions = list(
                db.scalars(
                    select(ReservationAuditLog.action)
                    .where(ReservationAuditLog.reservation_id == res_id)
                    .order_by(ReservationAuditLog.id.asc())
                ).all()
            )
            assert actions == ["reservation_checked_in", "reservation_completed"]
            notif = db.scalar(
                select(Notification).where(Notification.reservation_id == res_id)
            )
            assert notif is not None and notif.status == "skipped"
    finally:
        app.dependency_overrides.clear()


def test_overdue_15m_reminder_and_dynamic_noshow_grace_config(
    tmp_path: Path,
) -> None:
    """US-32 AC #2: Nhắc đơn Đã xác nhận quá 15 phút chưa check-in & đồng bộ tham số noshow_grace_minutes."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        with session_factory() as db:
            ids = _seed_us32_world(db)
            r_late_25 = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t1"],
                code="VP-US32-LATE25",
                status="confirmed",
                start_at=now_vn - timedelta(minutes=25),
            )
            r_late_10 = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t2"],
                code="VP-US32-LATE10",
                status="confirmed",
                start_at=now_vn - timedelta(minutes=10),
            )
            _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t3"],
                code="VP-US32-FUTURE",
                status="confirmed",
                start_at=now_vn + timedelta(hours=2),
            )
            # Đơn đã check-in không được nằm trong danh sách nhắc
            _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t4"],
                code="VP-US32-ARRIVED",
                status="checked_in",
                start_at=now_vn - timedelta(minutes=30),
            )

        staff_h = _auth_header(ids["staff"], "staff")

        # Mặc định 15 phút -> chỉ r_late_25 bị nhắc
        ov_resp = client.get(
            "/api/v1/reservations/ops/overdue-checkins", headers=staff_h
        )
        assert ov_resp.status_code == 200
        ov_data = ov_resp.json()
        assert ov_data["noshow_grace_minutes"] == 15
        assert ov_data["total"] == 1
        assert ov_data["items"][0]["id"] == r_late_25
        assert ov_data["items"][0]["is_overdue_checkin"] is True
        assert ov_data["items"][0]["overdue_minutes"] >= 25

        # Lọc overdue_only=true trên GET /ops
        list_ov = client.get(
            "/api/v1/reservations/ops?overdue_only=true", headers=staff_h
        )
        assert list_ov.status_code == 200
        assert list_ov.json()["total"] == 1
        assert list_ov.json()["items"][0]["code"] == "VP-US32-LATE25"
        assert list_ov.json()["summary"]["overdue_checkin_count"] == 1
        assert list_ov.json()["summary"]["noshow_grace_minutes"] == 15

        # Đổi cấu hình noshow_grace_minutes = 5 -> cả r_late_25 và r_late_10 đều bị nhắc (trễ lâu nhất lên đầu)
        with session_factory() as db:
            cfg = db.get(BusinessConfig, "noshow_grace_minutes")
            assert cfg is not None
            cfg.value = 5
            db.commit()

        ov_resp_5 = client.get(
            "/api/v1/reservations/ops/overdue-checkins", headers=staff_h
        )
        assert ov_resp_5.status_code == 200
        assert ov_resp_5.json()["noshow_grace_minutes"] == 5
        assert [it["id"] for it in ov_resp_5.json()["items"]] == [
            r_late_25,
            r_late_10,
        ]
    finally:
        app.dependency_overrides.clear()


def test_mark_no_show_releases_table_forfeits_deposit_and_clears_overdue_alert(
    tmp_path: Path,
) -> None:
    """US-32 AC #3: Đánh dấu Không đến -> no_show (hoàn cọc 0%, giải phóng bàn, xóa khỏi nhắc quá hạn)."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        with session_factory() as db:
            ids = _seed_us32_world(db)
            res_id = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t1"],
                code="VP-US32-NOSHOW",
                status="confirmed",
                start_at=now_vn - timedelta(minutes=22),
                deposit_paid=200_000,
                with_reminder=True,
            )

        staff_h = _auth_header(ids["staff"], "staff")
        r_ns = client.post(
            f"/api/v1/reservations/ops/{res_id}/no-show",
            headers=staff_h,
            json={"note": "Đã gọi 2 lần sau 20 phút không liên lạc được"},
        )
        assert r_ns.status_code == 200, r_ns.text
        data = r_ns.json()
        assert data["action"] == "no_show"
        assert data["previous_status"] == "confirmed"
        assert data["new_status"] == "no_show"
        assert data["table_released"] is True
        assert data["detail"]["reservation"]["status"] == "no_show"
        assert data["detail"]["reservation"]["is_terminal"] is True
        assert data["detail"]["reservation"]["refund_amount"] == 0

        # Không còn trong danh sách nhắc quá hạn
        ov_after = client.get(
            "/api/v1/reservations/ops/overdue-checkins", headers=staff_h
        )
        assert ov_after.status_code == 200
        assert ov_after.json()["total"] == 0

        # Kiểm tra audit log & bỏ qua nhắc lịch
        with session_factory() as db:
            audit = db.scalar(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res_id,
                    ReservationAuditLog.action == "reservation_marked_no_show",
                )
            )
            assert audit is not None
            assert audit.actor_id == ids["staff"]
            assert audit.new_value["is_overdue_at_mark"] is True  # type: ignore[index]
            assert audit.new_value["deposit_forfeited"] == 200_000  # type: ignore[index]
            notif = db.scalar(
                select(Notification).where(Notification.reservation_id == res_id)
            )
            assert notif is not None and notif.status == "skipped"
    finally:
        app.dependency_overrides.clear()


def test_blocks_all_actions_on_terminal_states_and_invalid_transitions(
    tmp_path: Path,
) -> None:
    """US-32 AC #3: Chặn tuyệt đối thao tác trên 4 trạng thái cuối và các chuyển trạng thái sai luồng."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        future_start = now_vn + timedelta(days=2)
        with session_factory() as db:
            ids = _seed_us32_world(db)
            r_completed = _make_reservation(
                db, user_id=ids["customer"], table_id=ids["t1"], code="VP-TERM-COMP",
                status="completed", start_at=future_start,
            )
            r_cancelled = _make_reservation(
                db, user_id=ids["customer"], table_id=ids["t2"], code="VP-TERM-CANC",
                status="cancelled", start_at=future_start,
            )
            r_noshow = _make_reservation(
                db, user_id=ids["customer"], table_id=ids["t3"], code="VP-TERM-NS",
                status="no_show", start_at=future_start,
            )
            r_expired = _make_reservation(
                db, user_id=ids["customer"], table_id=ids["t4"], code="VP-TERM-EXP",
                status="expired", start_at=future_start, deposit_paid=0,
            )
            # Đơn pending_deposit quá hạn giữ chỗ -> phải tự expire và bị chặn như trạng thái cuối
            r_overdue_hold = _make_reservation(
                db, user_id=ids["customer"], table_id=ids["t5"], code="VP-TERM-HOLDEXP",
                status="pending_deposit", start_at=future_start,
                hold_expires_at=now_vn - timedelta(minutes=3), deposit_paid=0,
            )
            r_pending = _make_reservation(
                db, user_id=ids["customer"], table_id=ids["t6"], code="VP-PEND-OK",
                status="pending_deposit", start_at=future_start,
                hold_expires_at=now_vn + timedelta(minutes=8), deposit_paid=0,
            )
            r_confirmed = _make_reservation(
                db, user_id=ids["customer"], table_id=ids["t7"], code="VP-CONF-OK",
                status="confirmed", start_at=future_start,
            )
            r_checkedin = _make_reservation(
                db, user_id=ids["customer"], table_id=ids["t8"], code="VP-IN-OK",
                status="checked_in", start_at=future_start,
            )

        mgr_h = _auth_header(ids["manager"], "manager")

        # 1. Cả 4 trạng thái cuối (+ hold quá hạn) bị chặn 409 RESERVATION_TERMINAL_STATUS trên cả 3 endpoint
        for rid in (r_completed, r_cancelled, r_noshow, r_expired, r_overdue_hold):
            for ep in ("check-in", "complete", "no-show"):
                resp = client.post(
                    f"/api/v1/reservations/ops/{rid}/{ep}", headers=mgr_h
                )
                assert resp.status_code == 409, f"rid={rid} ep={ep}: {resp.text}"
                assert resp.json()["code"] == "RESERVATION_TERMINAL_STATUS"

        # 2. Chuyển trạng thái sai luồng bị chặn 409 INVALID_STATUS_TRANSITION
        for ep in ("check-in", "complete", "no-show"):
            resp = client.post(
                f"/api/v1/reservations/ops/{r_pending}/{ep}", headers=mgr_h
            )
            assert resp.status_code == 409
            assert resp.json()["code"] == "INVALID_STATUS_TRANSITION"

        # confirmed -> complete trực tiếp (chưa check-in) bị chặn
        c_done = client.post(
            f"/api/v1/reservations/ops/{r_confirmed}/complete", headers=mgr_h
        )
        assert c_done.status_code == 409
        assert c_done.json()["code"] == "INVALID_STATUS_TRANSITION"

        # checked_in -> check-in lại hoặc no-show bị chặn
        for ep in ("check-in", "no-show"):
            ci_bad = client.post(
                f"/api/v1/reservations/ops/{r_checkedin}/{ep}", headers=mgr_h
            )
            assert ci_bad.status_code == 409
            assert ci_bad.json()["code"] == "INVALID_STATUS_TRANSITION"

        # ID không tồn tại -> 404
        assert (
            client.post("/api/v1/reservations/ops/999999/check-in", headers=mgr_h).status_code
            == 404
        )
    finally:
        app.dependency_overrides.clear()


def test_rbac_blocks_customer_and_openapi_includes_us32_endpoints(
    tmp_path: Path,
) -> None:
    """RBAC: Chưa đăng nhập -> 401; Khách hàng -> 403 + audit rbac_access_denied; OpenAPI đủ 4 route mới."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_us32_world(db)
            res_id = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t1"],
                code="VP-US32-RBAC",
                status="confirmed",
                start_at=now_gmt7() + timedelta(days=1),
            )

        cust_h = _auth_header(ids["customer"], "customer")

        # Chưa đăng nhập -> 401
        assert client.get("/api/v1/reservations/ops/overdue-checkins").status_code == 401
        for ep in ("check-in", "complete", "no-show"):
            assert client.post(f"/api/v1/reservations/ops/{res_id}/{ep}").status_code == 401

        # Khách hàng -> 403 + ghi audit log rbac_access_denied
        assert (
            client.get("/api/v1/reservations/ops/overdue-checkins", headers=cust_h).status_code
            == 403
        )
        for ep in ("check-in", "complete", "no-show"):
            resp = client.post(
                f"/api/v1/reservations/ops/{res_id}/{ep}", headers=cust_h
            )
            assert resp.status_code == 403

        with session_factory() as db:
            denied = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.actor_id == ids["customer"],
                    ReservationAuditLog.action == "rbac_access_denied",
                )
            ).all()
            assert len(denied) == 4

        openapi = client.get("/openapi.json")
        assert openapi.status_code == 200
        paths = openapi.json()["paths"]
        assert "/api/v1/reservations/ops/overdue-checkins" in paths
        assert "/api/v1/reservations/ops/{reservation_id}/check-in" in paths
        assert "/api/v1/reservations/ops/{reservation_id}/complete" in paths
        assert "/api/v1/reservations/ops/{reservation_id}/no-show" in paths
    finally:
        app.dependency_overrides.clear()
