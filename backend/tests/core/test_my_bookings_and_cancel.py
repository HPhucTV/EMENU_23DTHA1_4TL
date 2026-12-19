"""Kiểm thử tự động cho US-26 (MC-36): Đặt chỗ của tôi, hủy đơn & yêu cầu hoàn cọc (FR-09)."""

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
    Category,
    DepositTransaction,
    DiningTable,
    Dish,
    Notification,
    Reservation,
    ReservationAuditLog,
    ReservationItem,
    User,
)
from app.schemas.reservation_schemas import ReservationCancelRequest
from app.services.reservation_service import (
    cancel_reservation,
    get_reservation_cancel_preview,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us26_cancel.db"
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


def _seed_world(db: Session) -> dict[str, int]:
    ephemeral_hash = hash_password(secrets.token_urlsafe(12))

    c1 = User(
        full_name="Nguyễn Minh Khang",
        email="c1.us26@vuonpho.vn",
        phone="0906660001",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    c2 = User(
        full_name="Trần Thảo Vy",
        email="c2.us26@vuonpho.vn",
        phone="0906660002",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    staff = User(
        full_name="Lễ tân Vườn Phố",
        email="staff.us26@vuonpho.vn",
        phone="0906660008",
        password_hash=ephemeral_hash,
        role="staff",
        email_verified=True,
        is_active=True,
    )
    manager = User(
        full_name="Quản lý Vườn Phố",
        email="mgr.us26@vuonpho.vn",
        phone="0906660009",
        password_hash=ephemeral_hash,
        role="manager",
        email_verified=True,
        is_active=True,
    )
    db.add_all([c1, c2, staff, manager])
    db.flush()

    area = Area(code="KV-SV", name="Sân vườn", sort_order=1, is_active=True)
    db.add(area)
    db.flush()

    t1 = DiningTable(
        area_id=area.id, code="SV-04", capacity=4, can_combine=True, status="active"
    )
    t2 = DiningTable(
        area_id=area.id, code="SV-05", capacity=4, can_combine=False, status="active"
    )
    db.add_all([t1, t2])
    db.flush()

    cat = Category(name="Món Vườn Phố", sort_order=1)
    db.add(cat)
    db.flush()

    dish = Dish(
        category_id=cat.id,
        code="VP-MC01",
        name="Bò cuốn lá lốt nướng than",
        price=185000,
        status="available",
    )
    db.add(dish)
    db.commit()

    return {
        "c1": c1.id,
        "c2": c2.id,
        "staff": staff.id,
        "manager": manager.id,
        "area": area.id,
        "t1": t1.id,
        "t2": t2.id,
        "dish": dish.id,
    }


def _create_reservation(
    db: Session,
    *,
    code: str,
    user_id: int,
    table_id: int,
    start_at: datetime,
    status: str = "confirmed",
    deposit_required: int = 165000,
    deposit_paid: int = 165000,
    total_food_amount: int = 550000,
    hold_expires_at: datetime | None = None,
    with_deposit_txn: bool = True,
    with_dish_id: int | None = None,
) -> Reservation:
    now_vn = now_gmt7()
    res = Reservation(
        code=code,
        user_id=user_id,
        customer_name="Nguyễn Minh Khang",
        customer_phone="0906660001",
        customer_email="c1.us26@vuonpho.vn",
        table_id=table_id,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        guest_count=4,
        status=status,
        hold_expires_at=hold_expires_at,
        note="Ít cay, để nước chấm riêng.",
        source="web",
        total_food_amount=total_food_amount,
        deposit_required=deposit_required,
        deposit_paid=deposit_paid,
        refund_amount=0,
        created_at=now_vn - timedelta(hours=1),
        updated_at=now_vn - timedelta(hours=1),
    )
    db.add(res)
    db.flush()

    if with_dish_id is not None:
        db.add(
            ReservationItem(
                reservation_id=res.id,
                dish_id=with_dish_id,
                quantity=2,
                unit_price_locked=185000,
                note="Ít cay",
                created_at=now_vn - timedelta(hours=1),
                updated_at=now_vn - timedelta(hours=1),
            )
        )

    if with_deposit_txn and deposit_paid > 0:
        db.add(
            DepositTransaction(
                reservation_id=res.id,
                provider="vnpay",
                txn_ref=f"DEP{res.id}{secrets.token_hex(4).upper()}",
                provider_txn_id=f"VNP{secrets.token_hex(5).upper()}",
                amount=deposit_paid,
                txn_type="deposit",
                status="success",
                hmac_verified=True,
                response_code="00",
                processed_at=now_vn - timedelta(minutes=55),
                created_at=now_vn - timedelta(minutes=58),
            )
        )

    return res


def test_list_my_reservations_and_cancel_preview_tiers(tmp_path: Path) -> None:
    """Xem danh sách đơn của riêng mình và xem trước 3 mốc hoàn cọc 100% / 50% / 0% + đơn chưa cọc."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        with session_factory() as db:
            ids = _seed_world(db)
            r_full = _create_reservation(
                db,
                code="VP-261222-F100",
                user_id=ids["c1"],
                table_id=ids["t1"],
                start_at=now_vn + timedelta(hours=40),
                deposit_paid=165000,
                with_dish_id=ids["dish"],
            )
            r_half = _create_reservation(
                db,
                code="VP-261220-H050",
                user_id=ids["c1"],
                table_id=ids["t2"],
                start_at=now_vn + timedelta(hours=12),
                deposit_paid=165000,
            )
            r_zero = _create_reservation(
                db,
                code="VP-261219-Z000",
                user_id=ids["c1"],
                table_id=ids["t1"],
                start_at=now_vn + timedelta(minutes=60),
                deposit_paid=165000,
            )
            r_pending = _create_reservation(
                db,
                code="VP-261223-P000",
                user_id=ids["c1"],
                table_id=ids["t2"],
                start_at=now_vn + timedelta(hours=72),
                status="pending_deposit",
                deposit_required=200000,
                deposit_paid=0,
                total_food_amount=0,
                hold_expires_at=now_vn + timedelta(minutes=8),
                with_deposit_txn=False,
            )
            # Đơn của khách c2 không được xuất hiện trong /me của c1
            _create_reservation(
                db,
                code="VP-261224-OTHER",
                user_id=ids["c2"],
                table_id=ids["t1"],
                start_at=now_vn + timedelta(hours=96),
            )
            db.commit()
            r_ids = (r_full.id, r_half.id, r_zero.id, r_pending.id)

        headers_c1 = _auth_header(ids["c1"], "customer")

        me_resp = client.get("/api/v1/reservations/me", headers=headers_c1)
        assert me_resp.status_code == 200
        me_data = me_resp.json()
        assert me_data["total"] == 4
        codes = {item["code"] for item in me_data["items"]}
        assert "VP-261224-OTHER" not in codes
        full_item = next(
            item for item in me_data["items"] if item["code"] == "VP-261222-F100"
        )
        assert full_item["item_lines_count"] == 1
        assert full_item["total_item_quantity"] == 2
        assert full_item["can_cancel"] is True
        assert full_item["latest_payment_provider_label"] == "VNPay Sandbox"

        # Mốc 100% (>= 24h)
        p_full = client.get(
            f"/api/v1/reservations/{r_ids[0]}/cancel-preview", headers=headers_c1
        )
        assert p_full.status_code == 200
        d_full = p_full.json()
        assert d_full["can_cancel"] is True
        assert d_full["refund_percent"] == 100
        assert d_full["refund_amount"] == 165000
        assert d_full["retained_amount"] == 0
        assert d_full["will_create_refund_request"] is True
        assert d_full["is_forfeiting_deposit"] is False
        assert len(d_full["policy"]["tiers"]) == 3

        # Mốc 50% (2h - < 24h)
        p_half = client.get(
            f"/api/v1/reservations/{r_ids[1]}/cancel-preview", headers=headers_c1
        )
        assert p_half.status_code == 200
        d_half = p_half.json()
        assert d_half["refund_percent"] == 50
        assert d_half["refund_amount"] == 82500
        assert d_half["retained_amount"] == 82500
        assert d_half["will_create_refund_request"] is True

        # Mốc 0% (< 2h) -> cảnh báo mất cọc
        p_zero = client.get(
            f"/api/v1/reservations/{r_ids[2]}/cancel-preview", headers=headers_c1
        )
        assert p_zero.status_code == 200
        d_zero = p_zero.json()
        assert d_zero["refund_percent"] == 0
        assert d_zero["refund_amount"] == 0
        assert d_zero["retained_amount"] == 165000
        assert d_zero["will_create_refund_request"] is False
        assert d_zero["is_forfeiting_deposit"] is True

        # Đơn chờ cọc chưa thanh toán -> không phát sinh hoàn tiền
        p_pending = client.get(
            f"/api/v1/reservations/{r_ids[3]}/cancel-preview", headers=headers_c1
        )
        assert p_pending.status_code == 200
        d_pending = p_pending.json()
        assert d_pending["can_cancel"] is True
        assert d_pending["deposit_paid"] == 0
        assert d_pending["refund_amount"] == 0
        assert d_pending["will_create_refund_request"] is False
        assert d_pending["is_forfeiting_deposit"] is False
    finally:
        app.dependency_overrides.clear()


def test_cancel_confirmed_releases_table_and_creates_refund_request(
    tmp_path: Path,
) -> None:
    """Hủy đơn Đã xác nhận: chuyển Đã hủy, giải phóng bàn ngay, tạo yêu cầu hoàn cọc, xếp hàng email & bỏ qua nhắc lịch."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        target_date = (now_vn + timedelta(days=3)).date()
        target_start = datetime.combine(target_date, time(19, 0), tzinfo=VN_TZ)

        with session_factory() as db:
            ids = _seed_world(db)
            r_full = _create_reservation(
                db,
                code="VP-261222-OK01",
                user_id=ids["c1"],
                table_id=ids["t1"],
                start_at=target_start,
                deposit_paid=165000,
            )
            r_half = _create_reservation(
                db,
                code="VP-261220-OK02",
                user_id=ids["c1"],
                table_id=ids["t2"],
                start_at=now_vn + timedelta(hours=10),
                deposit_paid=165000,
            )
            r_zero = _create_reservation(
                db,
                code="VP-261219-OK03",
                user_id=ids["c1"],
                table_id=ids["t2"],
                start_at=now_vn + timedelta(minutes=50),
                deposit_paid=165000,
            )
            # Tạo sẵn thông báo nhắc lịch 24h & 2h đang pending cho r_full
            db.add_all(
                [
                    Notification(
                        reservation_id=r_full.id,
                        channel="email",
                        recipient="c1.us26@vuonpho.vn",
                        event_type="reminder_24h",
                        status="pending",
                        scheduled_at=target_start - timedelta(hours=24),
                    ),
                    Notification(
                        reservation_id=r_full.id,
                        channel="email",
                        recipient="c1.us26@vuonpho.vn",
                        event_type="reminder_2h",
                        status="pending",
                        scheduled_at=target_start - timedelta(hours=2),
                    ),
                ]
            )
            db.commit()
            r_full_id, r_half_id, r_zero_id = r_full.id, r_half.id, r_zero.id

        headers_c1 = _auth_header(ids["c1"], "customer")
        headers_c2 = _auth_header(ids["c2"], "customer")
        headers_mgr = _auth_header(ids["manager"], "manager")

        # 1. Trước khi hủy: khách c2 không thể đặt bàn t1 khung 19:00 ngày target_date
        blocked = client.post(
            "/api/v1/reservations",
            headers=headers_c2,
            json={
                "date": target_date.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["t1"],
            },
        )
        assert blocked.status_code == 409

        # 2. Khách c1 hủy r_full (hoàn 100%)
        cancel_full = client.post(
            f"/api/v1/reservations/{r_full_id}/cancel",
            headers=headers_c1,
            json={"reason": "  Thay đổi lịch công tác  "},
        )
        assert cancel_full.status_code == 200
        cf = cancel_full.json()
        assert cf["table_released"] is True
        assert cf["refund_percent"] == 100
        assert cf["refund_amount"] == 165000
        assert cf["retained_amount"] == 0
        assert cf["reservation"]["status"] == "cancelled"
        assert cf["reservation"]["cancel_reason"] == "Thay đổi lịch công tác"
        assert cf["reservation"]["cancelled_at"] is not None
        assert cf["reservation"]["can_cancel"] is False
        assert cf["refund_request"] is not None
        assert cf["refund_request"]["status"] == "need_refund"
        assert cf["refund_request"]["amount"] == 165000
        assert cf["refund_request"]["txn_ref"].startswith(f"REF{r_full_id}")

        # 3. Ngay sau khi hủy: bàn t1 đã được giải phóng, khách c2 đặt thành công
        rebooked = client.post(
            "/api/v1/reservations",
            headers=headers_c2,
            json={
                "date": target_date.isoformat(),
                "time": "19:00",
                "guests": 4,
                "table_id": ids["t1"],
            },
        )
        assert rebooked.status_code == 201

        # 4. Hủy r_half (hoàn 50% -> 82.500đ) và r_zero (hoàn 0% -> không tạo refund txn)
        cancel_half = client.post(
            f"/api/v1/reservations/{r_half_id}/cancel",
            headers=headers_c1,
            json={"reason": "Có việc gia đình"},
        )
        assert cancel_half.status_code == 200
        ch = cancel_half.json()
        assert ch["refund_percent"] == 50
        assert ch["refund_amount"] == 82500
        assert ch["retained_amount"] == 82500
        assert ch["refund_request"]["status"] == "need_refund"

        cancel_zero = client.post(
            f"/api/v1/reservations/{r_zero_id}/cancel",
            headers=headers_c1,
            json={},
        )
        assert cancel_zero.status_code == 200
        cz = cancel_zero.json()
        assert cz["refund_percent"] == 0
        assert cz["refund_amount"] == 0
        assert cz["refund_request"] is None

        # 5. Kiểm tra trực tiếp DB: giao dịch gốc giữ success, audit log & notifications đúng
        with session_factory() as db:
            txns_full = list(
                db.scalars(
                    select(DepositTransaction).where(
                        DepositTransaction.reservation_id == r_full_id
                    )
                ).all()
            )
            assert any(
                t.txn_type == "deposit" and t.status == "success" for t in txns_full
            )
            assert any(
                t.txn_type == "refund"
                and t.status == "need_refund"
                and t.amount == 165000
                for t in txns_full
            )

            refund_zero = db.scalar(
                select(DepositTransaction).where(
                    DepositTransaction.reservation_id == r_zero_id,
                    DepositTransaction.txn_type == "refund",
                )
            )
            assert refund_zero is None

            notifs_full = list(
                db.scalars(
                    select(Notification).where(Notification.reservation_id == r_full_id)
                ).all()
            )
            by_event = {n.event_type: n.status for n in notifs_full}
            assert by_event["reminder_24h"] == "skipped"
            assert by_event["reminder_2h"] == "skipped"
            assert by_event["reservation_cancelled"] == "pending"
            assert by_event["refund_notice"] == "pending"

            audit_actions = set(
                db.scalars(
                    select(ReservationAuditLog.action).where(
                        ReservationAuditLog.reservation_id == r_full_id
                    )
                ).all()
            )
            assert {"reservation_cancelled", "refund_request_created"}.issubset(
                audit_actions
            )

        # 6. Quản lý nhìn thấy đúng 2 yêu cầu hoàn cọc chờ xử lý (r_full & r_half)
        mgr_resp = client.get(
            "/api/v1/reservations/refund-requests",
            headers=headers_mgr,
            params={"status": "need_refund"},
        )
        assert mgr_resp.status_code == 200
        mgr_data = mgr_resp.json()
        assert mgr_data["total"] == 2
        assert {item["reservation_code"] for item in mgr_data["items"]} == {
            "VP-261222-OK01",
            "VP-261220-OK02",
        }
    finally:
        app.dependency_overrides.clear()


def test_cancel_pending_deposit_and_invalid_state_guards(tmp_path: Path) -> None:
    """Hủy đơn Chờ cọc giải phóng bàn không tạo refund; chặn hủy trùng/hết hạn/đã đến/đã qua giờ hẹn."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        pending_date = (now_vn + timedelta(days=4)).date()
        pending_start = datetime.combine(pending_date, time(18, 0), tzinfo=VN_TZ)

        with session_factory() as db:
            ids = _seed_world(db)
            r_pending = _create_reservation(
                db,
                code="VP-261223-PEND",
                user_id=ids["c1"],
                table_id=ids["t1"],
                start_at=pending_start,
                status="pending_deposit",
                deposit_required=200000,
                deposit_paid=0,
                total_food_amount=0,
                hold_expires_at=now_vn + timedelta(minutes=9),
                with_deposit_txn=False,
            )
            r_expired = _create_reservation(
                db,
                code="VP-261223-EXP1",
                user_id=ids["c1"],
                table_id=ids["t2"],
                start_at=pending_start,
                status="pending_deposit",
                deposit_paid=0,
                hold_expires_at=now_vn - timedelta(minutes=2),
                with_deposit_txn=False,
            )
            r_checked_in = _create_reservation(
                db,
                code="VP-261219-IN01",
                user_id=ids["c1"],
                table_id=ids["t1"],
                start_at=now_vn + timedelta(hours=5),
                status="checked_in",
                deposit_paid=165000,
            )
            r_started = _create_reservation(
                db,
                code="VP-261219-PAST",
                user_id=ids["c1"],
                table_id=ids["t2"],
                start_at=now_vn - timedelta(minutes=5),
                status="confirmed",
                deposit_paid=165000,
            )
            db.commit()
            rp_id, re_id, ri_id, rs_id = (
                r_pending.id,
                r_expired.id,
                r_checked_in.id,
                r_started.id,
            )

        headers_c1 = _auth_header(ids["c1"], "customer")
        headers_c2 = _auth_header(ids["c2"], "customer")

        # Hủy đơn Chờ cọc thành công, không tạo refund request
        res_ok = client.post(
            f"/api/v1/reservations/{rp_id}/cancel", headers=headers_c1
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["refund_request"] is None
        assert res_ok.json()["reservation"]["status"] == "cancelled"
        assert res_ok.json()["reservation"]["hold_expires_at"] is None

        # Khách khác đặt lại ngay được
        rebook = client.post(
            "/api/v1/reservations",
            headers=headers_c2,
            json={
                "date": pending_date.isoformat(),
                "time": "18:00",
                "guests": 4,
                "table_id": ids["t1"],
            },
        )
        assert rebook.status_code == 201

        # Hủy lặp lại -> 409 RESERVATION_ALREADY_CANCELLED
        res_dup = client.post(
            f"/api/v1/reservations/{rp_id}/cancel", headers=headers_c1
        )
        assert res_dup.status_code == 409
        assert res_dup.json()["code"] == "RESERVATION_ALREADY_CANCELLED"

        # Đơn giữ chỗ đã quá hạn -> tự chuyển expired và trả 409
        res_exp = client.post(
            f"/api/v1/reservations/{re_id}/cancel", headers=headers_c1
        )
        assert res_exp.status_code == 409
        assert res_exp.json()["code"] == "RESERVATION_HOLD_EXPIRED"

        # Đơn Đã đến -> 409 RESERVATION_NOT_CANCELLABLE
        res_in = client.post(
            f"/api/v1/reservations/{ri_id}/cancel", headers=headers_c1
        )
        assert res_in.status_code == 409
        assert res_in.json()["code"] == "RESERVATION_NOT_CANCELLABLE"

        # Đơn đã qua giờ hẹn -> 409 RESERVATION_ALREADY_STARTED
        res_started = client.post(
            f"/api/v1/reservations/{rs_id}/cancel", headers=headers_c1
        )
        assert res_started.status_code == 409
        assert res_started.json()["code"] == "RESERVATION_ALREADY_STARTED"
    finally:
        app.dependency_overrides.clear()


def test_cancel_and_refund_queue_rbac_and_openapi(tmp_path: Path) -> None:
    """Chặn khách khác hủy/xem preview (403 + audit log), chặn NV/KH xem hàng đợi hoàn cọc, OpenAPI không trùng ID."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        with session_factory() as db:
            ids = _seed_world(db)
            res = _create_reservation(
                db,
                code="VP-261225-RBAC",
                user_id=ids["c1"],
                table_id=ids["t1"],
                start_at=now_vn + timedelta(hours=48),
            )
            db.commit()
            res_id = res.id

        # Chưa đăng nhập -> 401
        assert client.get(f"/api/v1/reservations/{res_id}/cancel-preview").status_code == 401
        assert client.post(f"/api/v1/reservations/{res_id}/cancel").status_code == 401

        headers_c2 = _auth_header(ids["c2"], "customer")
        headers_staff = _auth_header(ids["staff"], "staff")
        headers_mgr = _auth_header(ids["manager"], "manager")

        # Khách khác không xem preview hoặc hủy đơn của c1 được
        assert (
            client.get(
                f"/api/v1/reservations/{res_id}/cancel-preview", headers=headers_c2
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/reservations/{res_id}/cancel", headers=headers_c2
            ).status_code
            == 403
        )

        # Hàng đợi yêu cầu hoàn cọc: chỉ manager (200), customer/staff -> 403
        assert (
            client.get(
                "/api/v1/reservations/refund-requests", headers=headers_c2
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/reservations/refund-requests", headers=headers_staff
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/reservations/refund-requests", headers=headers_mgr
            ).status_code
            == 200
        )

        with session_factory() as db:
            denied_logs = list(
                db.scalars(
                    select(ReservationAuditLog).where(
                        ReservationAuditLog.reservation_id == res_id,
                        ReservationAuditLog.action == "rbac_access_denied",
                    )
                ).all()
            )
            assert len(denied_logs) >= 2

        # OpenAPI không trùng operationId
        schema = client.get("/openapi.json").json()
        op_ids: list[str] = []
        for path_item in schema["paths"].values():
            for method_obj in path_item.values():
                if isinstance(method_obj, dict) and "operationId" in method_obj:
                    op_ids.append(method_obj["operationId"])
        assert len(op_ids) == len(set(op_ids))
    finally:
        app.dependency_overrides.clear()


def test_refund_policy_exact_boundary_thresholds_without_rounding(
    tmp_path: Path,
) -> None:
    """Kiểm thử biên chính xác tại mốc 24h và 2h (không làm tròn round sang giờ kế tiếp)."""
    _, session_factory = _setup_env(tmp_path)
    try:
        start_at = datetime(2026, 12, 25, 19, 0, 0, tzinfo=VN_TZ)
        with session_factory() as db:
            ids = _seed_world(db)
            customer = db.get(User, ids["c1"])
            assert customer is not None

            res_24_boundary = _create_reservation(
                db,
                code="VP-261225-B24H",
                user_id=ids["c1"],
                table_id=ids["t1"],
                start_at=start_at,
                deposit_paid=165000,
            )
            res_2h_boundary = _create_reservation(
                db,
                code="VP-261225-B02H",
                user_id=ids["c1"],
                table_id=ids["t2"],
                start_at=start_at,
                deposit_paid=165000,
            )
            db.commit()

            # Đúng mốc 24h 00m 00s -> hoàn 100%
            p_exact_24 = get_reservation_cancel_preview(
                db,
                current_user=customer,
                reservation_id=res_24_boundary.id,
                now_override=start_at - timedelta(hours=24),
            )
            assert p_exact_24.refund_percent == 100
            assert p_exact_24.refund_amount == 165000

            # 23h 59m 59s & 23h 35m 00s (dưới 24h) -> phải là 50%, KHÔNG bị làm tròn lên 100%
            p_just_under_24 = get_reservation_cancel_preview(
                db,
                current_user=customer,
                reservation_id=res_24_boundary.id,
                now_override=start_at - timedelta(hours=23, minutes=59, seconds=59),
            )
            assert p_just_under_24.refund_percent == 50
            assert p_just_under_24.refund_amount == 82500

            p_23h35 = get_reservation_cancel_preview(
                db,
                current_user=customer,
                reservation_id=res_24_boundary.id,
                now_override=start_at - timedelta(hours=23, minutes=35),
            )
            assert p_23h35.remaining_label == "23 giờ 35 phút"
            assert p_23h35.refund_percent == 50
            assert p_23h35.refund_amount == 82500

            # Đúng mốc 2h 00m 00s -> hoàn 50%
            p_exact_2 = get_reservation_cancel_preview(
                db,
                current_user=customer,
                reservation_id=res_2h_boundary.id,
                now_override=start_at - timedelta(hours=2),
            )
            assert p_exact_2.refund_percent == 50
            assert p_exact_2.refund_amount == 82500

            # 1h 59m 59s & 1h 45m 00s (dưới 2h) -> phải là 0% + cảnh báo mất cọc, KHÔNG làm tròn lên 50%
            p_just_under_2 = get_reservation_cancel_preview(
                db,
                current_user=customer,
                reservation_id=res_2h_boundary.id,
                now_override=start_at - timedelta(hours=1, minutes=59, seconds=59),
            )
            assert p_just_under_2.refund_percent == 0
            assert p_just_under_2.refund_amount == 0
            assert p_just_under_2.is_forfeiting_deposit is True
            assert p_just_under_2.will_create_refund_request is False

            p_1h45 = get_reservation_cancel_preview(
                db,
                current_user=customer,
                reservation_id=res_2h_boundary.id,
                now_override=start_at - timedelta(hours=1, minutes=45),
            )
            assert p_1h45.remaining_label == "1 giờ 45 phút"
            assert p_1h45.refund_percent == 0
            assert p_1h45.refund_amount == 0
            assert p_1h45.is_forfeiting_deposit is True

            # Xác nhận hủy thật tại 23h 35m -> lưu đúng 50% (82.500đ) và tạo yêu cầu hoàn 82.500đ
            c_23h35 = cancel_reservation(
                db,
                current_user=customer,
                reservation_id=res_24_boundary.id,
                payload=ReservationCancelRequest(reason="Hủy trước 23h35"),
                now_override=start_at - timedelta(hours=23, minutes=35),
            )
            assert c_23h35.refund_percent == 50
            assert c_23h35.refund_amount == 82500
            assert c_23h35.refund_request is not None
            assert c_23h35.refund_request.amount == 82500

            # Xác nhận hủy thật tại 1h 45m -> hoàn 0đ, KHÔNG tạo yêu cầu hoàn
            c_1h45 = cancel_reservation(
                db,
                current_user=customer,
                reservation_id=res_2h_boundary.id,
                payload=ReservationCancelRequest(reason="Hủy trước 1h45"),
                now_override=start_at - timedelta(hours=1, minutes=45),
            )
            assert c_1h45.refund_percent == 0
            assert c_1h45.refund_amount == 0
            assert c_1h45.refund_request is None
    finally:
        app.dependency_overrides.clear()
