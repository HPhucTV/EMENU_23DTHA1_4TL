"""Kiểm thử tự động cho US-33 (MC-43): Đổi bàn/giờ, hủy bởi nhân viên, ngoại lệ quản lý & nhật ký (FR-08)."""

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
    DepositTransaction,
    DiningTable,
    Notification,
    Reservation,
    ReservationAuditLog,
    User,
)
from app.services.email_service import clear_dev_outbox, get_dev_outbox

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    clear_dev_outbox()
    db_file = tmp_path / "us33_ops_reassign_cancel.db"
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


def _seed_us33_world(db: Session) -> dict[str, int]:
    pw = hash_password(secrets.token_urlsafe(12))
    customer = User(
        full_name="Nguyễn Minh Khang",
        email="khang.us33@vuonpho.vn",
        phone="0903330001",
        password_hash=pw,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    staff = User(
        full_name="Lễ tân Lan Anh",
        email="staff.us33@vuonpho.vn",
        phone="0903330008",
        password_hash=pw,
        role="staff",
        email_verified=True,
        is_active=True,
    )
    manager = User(
        full_name="Quản lý Hoàng Nam",
        email="manager.us33@vuonpho.vn",
        phone="0903330009",
        password_hash=pw,
        role="manager",
        email_verified=True,
        is_active=True,
    )
    db.add_all([customer, staff, manager])
    db.flush()

    area_sv = Area(code="SV", name="Sân vườn", sort_order=1, is_active=True)
    area_vip = Area(code="VIP", name="Phòng VIP", sort_order=2, is_active=True)
    db.add_all([area_sv, area_vip])
    db.flush()

    t1 = DiningTable(area_id=area_sv.id, code="SV-01", capacity=4, status="active")
    t2 = DiningTable(area_id=area_sv.id, code="SV-02", capacity=4, status="active")
    t_small = DiningTable(
        area_id=area_sv.id, code="SV-2P", capacity=2, status="active"
    )
    t_inactive = DiningTable(
        area_id=area_sv.id, code="SV-OFF", capacity=6, status="inactive"
    )
    t_vip = DiningTable(area_id=area_vip.id, code="VIP-01", capacity=6, status="active")
    t_vip2 = DiningTable(
        area_id=area_vip.id, code="VIP-02", capacity=8, status="active"
    )
    db.add_all([t1, t2, t_small, t_inactive, t_vip, t_vip2])
    db.add_all(
        [
            BusinessConfig(key="refund_full_hours", value=24),
            BusinessConfig(key="refund_half_hours", value=2),
            BusinessConfig(key="noshow_grace_minutes", value=15),
        ]
    )
    db.commit()

    return {
        "customer": customer.id,
        "staff": staff.id,
        "manager": manager.id,
        "area_sv": area_sv.id,
        "area_vip": area_vip.id,
        "t1": t1.id,
        "t2": t2.id,
        "t_small": t_small.id,
        "t_inactive": t_inactive.id,
        "t_vip": t_vip.id,
        "t_vip2": t_vip2.id,
    }


def _make_reservation(
    db: Session,
    *,
    user_id: int,
    table_id: int,
    code: str,
    status: str,
    start_at: datetime,
    guest_count: int = 4,
    deposit_paid: int = 200_000,
    hold_expires_at: datetime | None = None,
    with_reminder: bool = False,
) -> int:
    now_vn = now_gmt7()
    res = Reservation(
        code=code,
        user_id=user_id,
        customer_name="Nguyễn Minh Khang",
        customer_phone="0903330001",
        customer_email="khang.us33@vuonpho.vn",
        table_id=table_id,
        guest_count=guest_count,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        status=status,
        hold_expires_at=hold_expires_at,
        checked_in_at=now_vn - timedelta(minutes=15) if status == "checked_in" else None,
        completed_at=now_vn - timedelta(minutes=5) if status == "completed" else None,
        source="web",
        total_food_amount=0,
        deposit_required=200_000,
        deposit_paid=deposit_paid,
        refund_amount=0,
        created_at=now_vn - timedelta(hours=4),
        updated_at=now_vn - timedelta(hours=1),
    )
    db.add(res)
    db.flush()
    if deposit_paid > 0:
        db.add(
            DepositTransaction(
                reservation_id=res.id,
                provider="vnpay",
                txn_ref=f"DEP{res.id}{secrets.token_hex(3).upper()}",
                provider_txn_id=f"VNP{res.id}99",
                amount=deposit_paid,
                txn_type="deposit",
                status="success",
                hmac_verified=True,
                response_code="00",
                created_at=now_vn - timedelta(hours=3),
                processed_at=now_vn - timedelta(hours=3),
            )
        )
    if with_reminder:
        db.add(
            Notification(
                reservation_id=res.id,
                channel="email",
                recipient="khang.us33@vuonpho.vn",
                event_type="reminder_2h",
                status="pending",
                retry_count=0,
                scheduled_at=start_at - timedelta(hours=2),
                created_at=now_vn - timedelta(hours=2),
            )
        )
    db.commit()
    return res.id


def test_reassign_table_and_time_logs_audit_and_notifies_customer(
    tmp_path: Path,
) -> None:
    """Đổi bàn + đổi giờ ghi đầy đủ nhật ký (người, thời điểm, giá trị cũ/mới), gửi email khách & đồng bộ sơ đồ bàn."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_us33_world(db)
            future_date = (now_gmt7() + timedelta(days=2)).date()
            start_at = datetime.combine(future_date, time(18, 0), tzinfo=VN_TZ)
            res_id = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t1"],
                code="VP-US33-001",
                status="confirmed",
                start_at=start_at,
                with_reminder=True,
            )

        staff_headers = _auth_header(ids["staff"], "staff")
        resp = client.post(
            f"/api/v1/reservations/ops/{res_id}/reassign",
            json={
                "table_id": ids["t_vip"],
                "date": future_date.isoformat(),
                "time": "19:30",
                "reason": "Khách xin chuyển vào phòng VIP và lùi giờ 90 phút",
            },
            headers=staff_headers,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["old_table_code"] == "SV-01"
        assert data["new_table_code"] == "VIP-01"
        assert data["old_area_name"] == "Sân vườn"
        assert data["new_area_name"] == "Phòng VIP"
        assert data["old_start_time"] == "18:00"
        assert data["new_start_time"] == "19:30"
        assert data["new_end_time"] == "21:00"
        assert data["customer_notified"] is True
        assert data["detail"]["table"]["table_code"] == "VIP-01"

        # Xác minh audit log ghi rõ người thực hiện, thời điểm, giá trị cũ và mới
        with session_factory() as db:
            audit = db.scalar(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res_id,
                    ReservationAuditLog.action == "reservation_reassigned",
                )
            )
            assert audit is not None
            assert audit.actor_id == ids["staff"]
            assert audit.created_at is not None
            assert audit.old_value is not None
            assert audit.old_value["table_code"] == "SV-01"
            assert audit.old_value["start_time"] == "18:00"
            assert audit.new_value is not None
            assert audit.new_value["table_code"] == "VIP-01"
            assert audit.new_value["start_time"] == "19:30"
            assert "phòng VIP" in (audit.reason or "")

            # Thông báo email reservation_updated đã gửi thành công
            notif = db.scalar(
                select(Notification).where(
                    Notification.reservation_id == res_id,
                    Notification.event_type == "reservation_updated",
                )
            )
            assert notif is not None
            assert notif.status == "sent"
            assert notif.sent_at is not None

            # Lịch nhắc 2h được cập nhật theo giờ mới (19:30 - 2h = 17:30)
            reminder = db.scalar(
                select(Notification).where(
                    Notification.reservation_id == res_id,
                    Notification.event_type == "reminder_2h",
                )
            )
            assert reminder is not None
            assert reminder.status == "pending"
            assert reminder.scheduled_at is not None
            assert reminder.scheduled_at.hour == 17 and reminder.scheduled_at.minute == 30

        # Kiểm tra nội dung email gửi khách trong dev outbox có đầy đủ giá trị cũ & mới
        outbox = get_dev_outbox()
        update_emails = [
            m for m in outbox if m.event_type == "reservation_updated"
        ]
        assert len(update_emails) == 1
        assert "VP-US33-001" in update_emails[0].subject
        assert "SV-01" in update_emails[0].text_body
        assert "VIP-01" in update_emails[0].text_body
        assert "18:00" in update_emails[0].text_body
        assert "19:30" in update_emails[0].text_body

        # Đồng bộ sơ đồ bàn: SV-01 lúc 18:00 đã trống, VIP-01 lúc 19:30 đã đặt
        map_old = client.get(
            "/api/v1/tables/status-map",
            params={"date": future_date.isoformat(), "time": "18:00"},
            headers=staff_headers,
        )
        assert map_old.status_code == 200
        old_t1 = next(t for t in map_old.json()["items"] if t["id"] == ids["t1"])
        assert old_t1["operational_status"] == "available"

        map_new = client.get(
            "/api/v1/tables/status-map",
            params={"date": future_date.isoformat(), "time": "19:30"},
            headers=staff_headers,
        )
        assert map_new.status_code == 200
        new_vip = next(t for t in map_new.json()["items"] if t["id"] == ids["t_vip"])
        assert new_vip["operational_status"] == "booked"
    finally:
        app.dependency_overrides.clear()


def test_reassign_same_table_time_shift_without_self_conflict(tmp_path: Path) -> None:
    """Dời giờ 30 phút trên CÙNG bàn không bị chặn nhầm với chính mình (loại trừ self)."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_us33_world(db)
            future_date = (now_gmt7() + timedelta(days=2)).date()
            start_at = datetime.combine(future_date, time(18, 0), tzinfo=VN_TZ)
            res_id = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t1"],
                code="VP-US33-SELF",
                status="confirmed",
                start_at=start_at,
            )

        staff_headers = _auth_header(ids["staff"], "staff")
        resp = client.post(
            f"/api/v1/reservations/ops/{res_id}/reassign",
            json={
                "date": future_date.isoformat(),
                "time": "18:30",
                "reason": "Khách báo đến trễ 30 phút",
            },
            headers=staff_headers,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["old_table_code"] == "SV-01"
        assert data["new_table_code"] == "SV-01"
        assert data["old_start_time"] == "18:00"
        assert data["new_start_time"] == "18:30"
        assert data["new_end_time"] == "20:00"
    finally:
        app.dependency_overrides.clear()


def test_reassign_blocks_conflicts_capacity_inactive_and_checked_in_time(
    tmp_path: Path,
) -> None:
    """Chặn đổi sang bàn/giờ trùng (409 + gợi ý), bàn thiếu chỗ, bàn ngưng dùng, không đổi gì, và đổi giờ khi đã check-in."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_us33_world(db)
            future_date = (now_gmt7() + timedelta(days=2)).date()
            res_a = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t1"],
                code="VP-US33-A",
                status="confirmed",
                start_at=datetime.combine(future_date, time(18, 0), tzinfo=VN_TZ),
                guest_count=4,
            )
            # Bàn SV-02 đang bị chiếm 19:00–20:30
            _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t2"],
                code="VP-US33-BUSY",
                status="confirmed",
                start_at=datetime.combine(future_date, time(19, 0), tzinfo=VN_TZ),
                guest_count=4,
            )
            res_checked_in = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t_vip"],
                code="VP-US33-IN",
                status="checked_in",
                start_at=datetime.combine(future_date, time(19, 0), tzinfo=VN_TZ),
                guest_count=4,
            )

        staff_headers = _auth_header(ids["staff"], "staff")

        # 1. GET /reassign-options phản ánh chính xác bàn trùng & bàn thiếu chỗ
        opt_resp = client.get(
            f"/api/v1/reservations/ops/{res_a}/reassign-options",
            params={"date": future_date.isoformat(), "time": "19:30"},
            headers=staff_headers,
        )
        assert opt_resp.status_code == 200, opt_resp.text
        tables_by_id = {t["table_id"]: t for t in opt_resp.json()["tables"]}
        assert tables_by_id[ids["t2"]]["is_available"] is False
        assert "VP-US33-BUSY" in (tables_by_id[ids["t2"]]["conflict_reason"] or "")
        assert tables_by_id[ids["t_small"]]["capacity_ok"] is False
        assert tables_by_id[ids["t_small"]]["is_available"] is False
        assert ids["t_inactive"] not in tables_by_id
        assert tables_by_id[ids["t_vip2"]]["is_available"] is True

        # 2. Đổi sang SV-02 lúc 19:30 (giao với 19:00–20:30) -> 409 TABLE_SLOT_CONFLICT
        conflict_resp = client.post(
            f"/api/v1/reservations/ops/{res_a}/reassign",
            json={
                "table_id": ids["t2"],
                "date": future_date.isoformat(),
                "time": "19:30",
            },
            headers=staff_headers,
        )
        assert conflict_resp.status_code == 409
        assert conflict_resp.json()["code"] == "TABLE_SLOT_CONFLICT"
        assert "VP-US33-BUSY" in conflict_resp.json()["message"]

        # 3. Đổi sang bàn chỉ có 2 chỗ cho đơn 4 khách -> 400
        cap_resp = client.post(
            f"/api/v1/reservations/ops/{res_a}/reassign",
            json={"table_id": ids["t_small"]},
            headers=staff_headers,
        )
        assert cap_resp.status_code == 400
        assert cap_resp.json()["code"] == "TABLE_CAPACITY_INSUFFICIENT"

        # 4. Đổi sang bàn ngưng sử dụng -> 409 TABLE_UNAVAILABLE
        inact_resp = client.post(
            f"/api/v1/reservations/ops/{res_a}/reassign",
            json={"table_id": ids["t_inactive"]},
            headers=staff_headers,
        )
        assert inact_resp.status_code == 409
        assert inact_resp.json()["code"] == "TABLE_UNAVAILABLE"

        # 5. Không thay đổi bàn lẫn giờ -> 400 NO_CHANGES_DETECTED
        noop_resp = client.post(
            f"/api/v1/reservations/ops/{res_a}/reassign",
            json={
                "table_id": ids["t1"],
                "date": future_date.isoformat(),
                "time": "18:00",
            },
            headers=staff_headers,
        )
        assert noop_resp.status_code == 400
        assert noop_resp.json()["code"] == "NO_CHANGES_DETECTED"

        # 6. Đơn đã check-in: chặn đổi giờ (409), nhưng cho phép đổi sang bàn trống cùng khung giờ (200)
        cin_time_resp = client.post(
            f"/api/v1/reservations/ops/{res_checked_in}/reassign",
            json={"time": "20:00"},
            headers=staff_headers,
        )
        assert cin_time_resp.status_code == 409
        assert cin_time_resp.json()["code"] == "CANNOT_CHANGE_TIME_AFTER_CHECKIN"

        cin_tbl_resp = client.post(
            f"/api/v1/reservations/ops/{res_checked_in}/reassign",
            json={"table_id": ids["t_vip2"], "reason": "Chuyển sang bàn rộng hơn"},
            headers=staff_headers,
        )
        assert cin_tbl_resp.status_code == 200, cin_tbl_resp.text
        assert cin_tbl_resp.json()["new_table_code"] == "VIP-02"
    finally:
        app.dependency_overrides.clear()


def test_staff_cancel_follows_refund_policy_tiers_and_notifies(tmp_path: Path) -> None:
    """Nhân viên hủy đơn áp dụng đúng chính sách 100% / 50% / 0%, bắt buộc lý do, tạo yêu cầu hoàn cọc & gửi email."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        with session_factory() as db:
            ids = _seed_us33_world(db)
            res_100 = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t1"],
                code="VP-CAN-100",
                status="confirmed",
                start_at=now_vn + timedelta(hours=30),
                deposit_paid=200_000,
                with_reminder=True,
            )
            res_50 = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t2"],
                code="VP-CAN-50",
                status="confirmed",
                start_at=now_vn + timedelta(hours=6),
                deposit_paid=200_000,
            )
            res_0 = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t_vip"],
                code="VP-CAN-0",
                status="confirmed",
                start_at=now_vn + timedelta(hours=1),
                deposit_paid=200_000,
            )

        staff_headers = _auth_header(ids["staff"], "staff")

        # Thiếu lý do -> 400 REASON_REQUIRED
        no_reason = client.post(
            f"/api/v1/reservations/ops/{res_100}/cancel",
            json={"reason": "   "},
            headers=staff_headers,
        )
        assert no_reason.status_code == 400
        assert no_reason.json()["code"] == "REASON_REQUIRED"

        # Mốc >= 24h -> hoàn 100%
        r100 = client.post(
            f"/api/v1/reservations/ops/{res_100}/cancel",
            json={"reason": "Khách gọi điện báo hủy sớm trên 24 giờ"},
            headers=staff_headers,
        )
        assert r100.status_code == 200, r100.text
        d100 = r100.json()
        assert d100["new_status"] == "cancelled"
        assert d100["is_exception"] is False
        assert d100["policy_refund_percent"] == 100
        assert d100["applied_refund_percent"] == 100
        assert d100["refund_amount"] == 200_000
        assert d100["refund_request"] is not None
        assert d100["refund_request"]["status"] == "need_refund"
        assert d100["customer_notified"] is True

        # Mốc 2h–24h -> hoàn 50%
        r50 = client.post(
            f"/api/v1/reservations/ops/{res_50}/cancel",
            json={"reason": "Khách đổi lịch hẹn qua điện thoại"},
            headers=staff_headers,
        )
        assert r50.status_code == 200, r50.text
        d50 = r50.json()
        assert d50["applied_refund_percent"] == 50
        assert d50["refund_amount"] == 100_000
        assert d50["retained_amount"] == 100_000
        assert d50["refund_request"]["amount"] == 100_000

        # Mốc < 2h -> hoàn 0%
        r0 = client.post(
            f"/api/v1/reservations/ops/{res_0}/cancel",
            json={"reason": "Khách hủy sát giờ hẹn dưới 2 giờ"},
            headers=staff_headers,
        )
        assert r0.status_code == 200, r0.text
        d0 = r0.json()
        assert d0["applied_refund_percent"] == 0
        assert d0["refund_amount"] == 0
        assert d0["retained_amount"] == 200_000
        assert d0["refund_request"] is None

        # Xác minh audit log & reminder skipped cho res_100
        with session_factory() as db:
            audit = db.scalar(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res_100,
                    ReservationAuditLog.action == "reservation_cancelled",
                )
            )
            assert audit is not None
            assert audit.actor_id == ids["staff"]
            assert audit.old_value["status"] == "confirmed"
            assert audit.new_value["status"] == "cancelled"
            assert audit.new_value["refund_percent"] == 100

            rem = db.scalar(
                select(Notification).where(
                    Notification.reservation_id == res_100,
                    Notification.event_type == "reminder_2h",
                )
            )
            assert rem is not None and rem.status == "skipped"
    finally:
        app.dependency_overrides.clear()


def test_exception_cancel_manager_only_with_mandatory_reason_and_audit(
    tmp_path: Path,
) -> None:
    """Hủy ngoại lệ đơn đã cọc: chặn Nhân viên (403 + rbac_access_denied), cho phép Quản lý kèm lý do & hoàn cọc tùy chỉnh."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        with session_factory() as db:
            ids = _seed_us33_world(db)
            # Đơn sát giờ (< 2h, chính sách hoàn 0%)
            res_soon = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t1"],
                code="VP-EXC-SOON",
                status="confirmed",
                start_at=now_vn + timedelta(minutes=45),
                deposit_paid=300_000,
            )
            # Đơn đã qua giờ hẹn 10 phút nhưng vẫn confirmed
            res_started = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t2"],
                code="VP-EXC-PAST",
                status="confirmed",
                start_at=now_vn - timedelta(minutes=10),
                deposit_paid=200_000,
            )

        staff_headers = _auth_header(ids["staff"], "staff")
        manager_headers = _auth_header(ids["manager"], "manager")

        # 1. Nhân viên gửi is_exception=True -> 403 + ghi rbac_access_denied
        staff_exc = client.post(
            f"/api/v1/reservations/ops/{res_soon}/cancel",
            json={
                "reason": "Nhân viên tự ý hoàn cọc 100% sát giờ",
                "is_exception": True,
                "override_refund_percent": 100,
            },
            headers=staff_headers,
        )
        assert staff_exc.status_code == 403
        assert staff_exc.json()["code"] == "FORBIDDEN"

        # Nhân viên truyền override_refund_percent mà đặt is_exception=False cũng phải bị chặn 403
        staff_override = client.post(
            f"/api/v1/reservations/ops/{res_soon}/cancel",
            json={
                "reason": "Cố tình sửa tỷ lệ hoàn",
                "is_exception": False,
                "override_refund_percent": 100,
            },
            headers=staff_headers,
        )
        assert staff_override.status_code == 403

        with session_factory() as db:
            denied_logs = list(
                db.scalars(
                    select(ReservationAuditLog).where(
                        ReservationAuditLog.reservation_id == res_soon,
                        ReservationAuditLog.action == "rbac_access_denied",
                    )
                ).all()
            )
            assert len(denied_logs) == 2
            assert denied_logs[0].actor_id == ids["staff"]
            # Đơn vẫn giữ nguyên trạng thái confirmed
            res_obj = db.get(Reservation, res_soon)
            assert res_obj is not None and res_obj.status == "confirmed"

        # 2. Quản lý hủy ngoại lệ nhưng thiếu lý do -> 400 REASON_REQUIRED
        mgr_no_reason = client.post(
            f"/api/v1/reservations/ops/{res_soon}/cancel",
            json={"reason": "", "is_exception": True, "override_refund_percent": 100},
            headers=manager_headers,
        )
        assert mgr_no_reason.status_code == 400
        assert mgr_no_reason.json()["code"] == "REASON_REQUIRED"

        # 3. Quản lý hủy ngoại lệ hợp lệ kèm lý do -> 200, hoàn 100% (300.000 VNĐ) dù sát giờ
        mgr_ok = client.post(
            f"/api/v1/reservations/ops/{res_soon}/cancel",
            json={
                "reason": "Sự cố mất điện đột xuất tại khu vực Sân vườn, hoàn cọc 100%",
                "is_exception": True,
                "override_refund_percent": 100,
            },
            headers=manager_headers,
        )
        assert mgr_ok.status_code == 200, mgr_ok.text
        d_ok = mgr_ok.json()
        assert d_ok["is_exception"] is True
        assert d_ok["policy_refund_percent"] == 0
        assert d_ok["applied_refund_percent"] == 100
        assert d_ok["refund_amount"] == 300_000
        assert d_ok["refund_request"] is not None
        assert d_ok["refund_request"]["amount"] == 300_000
        assert d_ok["customer_notified"] is True

        with session_factory() as db:
            exc_audit = db.scalar(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res_soon,
                    ReservationAuditLog.action == "reservation_cancelled_exception",
                )
            )
            assert exc_audit is not None
            assert exc_audit.actor_id == ids["manager"]
            assert exc_audit.new_value["is_exception"] is True
            assert exc_audit.new_value["policy_refund_percent"] == 0
            assert exc_audit.new_value["refund_percent"] == 100
            assert "mất điện" in (exc_audit.reason or "")

        # 4. Đơn đã qua giờ hẹn: Nhân viên hủy thường bị chặn 409, Quản lý hủy ngoại lệ được phép
        staff_past = client.post(
            f"/api/v1/reservations/ops/{res_started}/cancel",
            json={"reason": "Hủy thường sau giờ hẹn"},
            headers=staff_headers,
        )
        assert staff_past.status_code == 409
        assert staff_past.json()["code"] == "RESERVATION_ALREADY_STARTED"

        mgr_past = client.post(
            f"/api/v1/reservations/ops/{res_started}/cancel",
            json={
                "reason": "Nhà hàng có sự cố bếp, Quản lý duyệt hủy hoàn 100%",
                "is_exception": True,
                "override_refund_percent": 100,
            },
            headers=manager_headers,
        )
        assert mgr_past.status_code == 200, mgr_past.text
        assert mgr_past.json()["refund_amount"] == 200_000
    finally:
        app.dependency_overrides.clear()


def test_terminal_checked_in_rbac_and_openapi_us33(tmp_path: Path) -> None:
    """Chặn tuyệt đối trạng thái cuối, chặn hủy khi đã check-in, kiểm soát RBAC và xác minh OpenAPI."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        future_start = datetime.combine(
            (now_vn + timedelta(days=2)).date(), time(18, 0), tzinfo=VN_TZ
        )
        with session_factory() as db:
            ids = _seed_us33_world(db)
            res_completed = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t1"],
                code="VP-TERM-DONE",
                status="completed",
                start_at=future_start,
            )
            res_cancelled = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t2"],
                code="VP-TERM-CAN",
                status="cancelled",
                start_at=future_start,
            )
            res_checked_in = _make_reservation(
                db,
                user_id=ids["customer"],
                table_id=ids["t_vip"],
                code="VP-CIN-NO-CAN",
                status="checked_in",
                start_at=future_start,
            )

        staff_headers = _auth_header(ids["staff"], "staff")
        cust_headers = _auth_header(ids["customer"], "customer")

        # Chặn thao tác trên trạng thái cuối
        for term_id in (res_completed, res_cancelled):
            r_opt = client.get(
                f"/api/v1/reservations/ops/{term_id}/reassign-options",
                headers=staff_headers,
            )
            assert r_opt.status_code == 409
            assert r_opt.json()["code"] == "RESERVATION_TERMINAL_STATUS"

            r_re = client.post(
                f"/api/v1/reservations/ops/{term_id}/reassign",
                json={"table_id": ids["t_vip2"]},
                headers=staff_headers,
            )
            assert r_re.status_code == 409
            assert r_re.json()["code"] == "RESERVATION_TERMINAL_STATUS"

            r_can = client.post(
                f"/api/v1/reservations/ops/{term_id}/cancel",
                json={"reason": "Thử hủy đơn trạng thái cuối"},
                headers=staff_headers,
            )
            assert r_can.status_code == 409
            assert r_can.json()["code"] == "RESERVATION_TERMINAL_STATUS"

        # Chặn hủy đơn đã check-in
        r_cin_can = client.post(
            f"/api/v1/reservations/ops/{res_checked_in}/cancel",
            json={"reason": "Thử hủy đơn đã check-in"},
            headers=staff_headers,
        )
        assert r_cin_can.status_code == 409
        assert r_cin_can.json()["code"] == "INVALID_STATUS_TRANSITION"

        # RBAC: chưa đăng nhập -> 401; khách hàng -> 403
        for method, path, body in (
            ("get", f"/api/v1/reservations/ops/{res_completed}/reassign-options", None),
            ("post", f"/api/v1/reservations/ops/{res_completed}/reassign", {"table_id": ids["t_vip2"]}),
            ("post", f"/api/v1/reservations/ops/{res_completed}/cancel", {"reason": "Khách thử gọi"}),
        ):
            r_unauth = getattr(client, method)(path, **({"json": body} if body else {}))
            assert r_unauth.status_code == 401

            r_cust = getattr(client, method)(
                path, headers=cust_headers, **({"json": body} if body else {})
            )
            assert r_cust.status_code == 403

        # OpenAPI có đủ 3 endpoint US-33
        openapi = client.get("/openapi.json").json()
        paths = openapi["paths"]
        assert "/api/v1/reservations/ops/{reservation_id}/reassign-options" in paths
        assert "/api/v1/reservations/ops/{reservation_id}/reassign" in paths
        assert "/api/v1/reservations/ops/{reservation_id}/cancel" in paths
    finally:
        app.dependency_overrides.clear()
