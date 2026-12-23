"""Kiểm thử tự động cho US-31 (MC-41): Danh sách, lọc và chi tiết đơn đặt chỗ cho NV & QL (FR-08)."""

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

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us31_ops_reservations.db"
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


def _seed_ops_world(db: Session) -> dict[str, object]:
    ephemeral_hash = hash_password(secrets.token_urlsafe(12))

    c1 = User(
        full_name="Nguyễn Minh Khang",
        email="khang.us31@vuonpho.vn",
        phone="0907770001",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    c2 = User(
        full_name="Trần Thảo Vy",
        email="vy.us31@vuonpho.vn",
        phone="0907770002",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    staff = User(
        full_name="Lễ tân Lan Anh",
        email="staff.us31@vuonpho.vn",
        phone="0907770008",
        password_hash=ephemeral_hash,
        role="staff",
        email_verified=True,
        is_active=True,
    )
    manager = User(
        full_name="Quản lý Hoàng Nam",
        email="manager.us31@vuonpho.vn",
        phone="0907770009",
        password_hash=ephemeral_hash,
        role="manager",
        email_verified=True,
        is_active=True,
    )
    db.add_all([c1, c2, staff, manager])
    db.flush()

    area_sv = Area(code="SV", name="Sân vườn", sort_order=1, is_active=True)
    area_vip = Area(code="VIP", name="Phòng riêng VIP", sort_order=2, is_active=True)
    db.add_all([area_sv, area_vip])
    db.flush()

    tbl_sv = DiningTable(
        area_id=area_sv.id,
        code="SV-04",
        capacity=4,
        can_combine=True,
        status="active",
        is_deleted=False,
    )
    tbl_vip = DiningTable(
        area_id=area_vip.id,
        code="VIP-01",
        capacity=8,
        can_combine=False,
        status="active",
        is_deleted=False,
    )
    db.add_all([tbl_sv, tbl_vip])
    db.flush()

    cat = Category(name="Món chính", sort_order=1)
    db.add(cat)
    db.flush()

    dish1 = Dish(
        category_id=cat.id,
        code="VP-MC01",
        name="Bò cuốn lá lốt nướng than",
        price=185_000,
        status="available",
        is_deleted=False,
    )
    dish2 = Dish(
        category_id=cat.id,
        code="VP-MC02",
        name="Cá lóc nướng trui cuốn bánh tráng",
        price=265_000,
        status="available",
        is_deleted=False,
    )
    db.add_all([dish1, dish2])
    db.flush()

    now_vn = now_gmt7()
    day1 = (now_vn + timedelta(days=2)).date()
    day2 = (now_vn + timedelta(days=3)).date()

    # Đơn 1: Đã xác nhận, khu Sân vườn, ngày day1, có 2 món + 1 giao dịch cọc thành công + 2 audit logs + 1 email
    r1_start = datetime.combine(day1, time(19, 0), tzinfo=VN_TZ)
    r1 = Reservation(
        code="VP-261225-001",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=tbl_sv.id,
        guest_count=4,
        start_at=r1_start,
        end_at=r1_start + timedelta(minutes=90),
        status="confirmed",
        note="Ít cay, để nước chấm riêng.",
        source="web",
        total_food_amount=635_000,
        deposit_required=190_500,
        deposit_paid=190_500,
        refund_amount=0,
        created_at=now_vn - timedelta(hours=3),
        updated_at=now_vn - timedelta(hours=2),
    )
    # Đơn 2: Đã đến (checked_in), khu VIP, ngày day1
    r2_start = datetime.combine(day1, time(18, 0), tzinfo=VN_TZ)
    r2 = Reservation(
        code="VP-261225-002",
        user_id=c2.id,
        customer_name=c2.full_name,
        customer_phone=c2.phone,
        customer_email=c2.email,
        table_id=tbl_vip.id,
        guest_count=6,
        start_at=r2_start,
        end_at=r2_start + timedelta(minutes=90),
        status="checked_in",
        checked_in_at=now_vn - timedelta(minutes=20),
        source="chat",
        total_food_amount=0,
        deposit_required=300_000,
        deposit_paid=300_000,
        refund_amount=0,
        created_at=now_vn - timedelta(hours=4),
        updated_at=now_vn - timedelta(minutes=20),
    )
    # Đơn 3: Chờ cọc đã quá hạn giữ chỗ (hold_expires_at < now) trên day1 -> phải tự expire
    r3_start = datetime.combine(day1, time(20, 30), tzinfo=VN_TZ)
    r3 = Reservation(
        code="VP-261225-003",
        user_id=c2.id,
        customer_name=c2.full_name,
        customer_phone=c2.phone,
        customer_email=c2.email,
        table_id=tbl_sv.id,
        guest_count=2,
        start_at=r3_start,
        end_at=r3_start + timedelta(minutes=90),
        status="pending_deposit",
        hold_expires_at=now_vn - timedelta(minutes=5),
        source="web",
        total_food_amount=0,
        deposit_required=100_000,
        deposit_paid=0,
        refund_amount=0,
        created_at=now_vn - timedelta(minutes=20),
        updated_at=now_vn - timedelta(minutes=20),
    )
    # Đơn 4: Ngày khác (day2), khu VIP, trạng thái Đã hủy
    r4_start = datetime.combine(day2, time(19, 30), tzinfo=VN_TZ)
    r4 = Reservation(
        code="VP-261226-004",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=tbl_vip.id,
        guest_count=8,
        start_at=r4_start,
        end_at=r4_start + timedelta(minutes=90),
        status="cancelled",
        cancel_reason="Khách đổi lịch công tác.",
        cancelled_at=now_vn - timedelta(hours=1),
        source="phone",
        total_food_amount=0,
        deposit_required=400_000,
        deposit_paid=400_000,
        refund_amount=400_000,
        created_at=now_vn - timedelta(hours=5),
        updated_at=now_vn - timedelta(hours=1),
    )
    db.add_all([r1, r2, r3, r4])
    db.flush()

    # Món đặt trước cho r1
    db.add_all(
        [
            ReservationItem(
                reservation_id=r1.id,
                dish_id=dish1.id,
                quantity=2,
                unit_price_locked=185_000,
                note="Ít tiêu",
            ),
            ReservationItem(
                reservation_id=r1.id,
                dish_id=dish2.id,
                quantity=1,
                unit_price_locked=265_000,
                note=None,
            ),
        ]
    )

    # Giao dịch đặt cọc cho r1 & r2
    db.add_all(
        [
            DepositTransaction(
                reservation_id=r1.id,
                provider="vnpay",
                txn_ref="DEP1202612230001",
                provider_txn_id="14890001",
                amount=190_500,
                txn_type="deposit",
                status="success",
                hmac_verified=True,
                response_code="00",
                processed_at=now_vn - timedelta(hours=2),
                created_at=now_vn - timedelta(hours=2, minutes=2),
            ),
            DepositTransaction(
                reservation_id=r2.id,
                provider="vnpay",
                txn_ref="DEP2202612230002",
                provider_txn_id="14890002",
                amount=300_000,
                txn_type="deposit",
                status="success",
                hmac_verified=True,
                response_code="00",
                processed_at=now_vn - timedelta(hours=3),
                created_at=now_vn - timedelta(hours=3, minutes=2),
            ),
        ]
    )

    # Lịch sử thay đổi (audit logs) cho r1
    db.add_all(
        [
            ReservationAuditLog(
                reservation_id=r1.id,
                actor_id=c1.id,
                action="reservation_hold_created",
                old_value=None,
                new_value={"status": "pending_deposit", "table_code": "SV-04"},
                reason="Khách tạo đơn giữ bàn tạm thời 10 phút.",
                created_at=now_vn - timedelta(hours=3),
            ),
            ReservationAuditLog(
                reservation_id=r1.id,
                actor_id=None,
                action="deposit_payment_confirmed",
                old_value={"status": "pending_deposit", "deposit_paid": 0},
                new_value={"status": "confirmed", "deposit_paid": 190_500},
                reason="VNPay Sandbox xác thực HMAC-SHA512 thành công.",
                created_at=now_vn - timedelta(hours=2),
            ),
        ]
    )

    # Thông báo email cho r1
    db.add(
        Notification(
            reservation_id=r1.id,
            channel="email",
            recipient=c1.email,
            event_type="deposit_confirmed",
            status="sent",
            retry_count=0,
            provider_message_id="console-msg-us31-1",
            sent_at=now_vn - timedelta(hours=2),
            created_at=now_vn - timedelta(hours=2),
        )
    )

    db.commit()
    return {
        "customer_id": c1.id,
        "staff_id": staff.id,
        "manager_id": manager.id,
        "area_sv_id": area_sv.id,
        "area_vip_id": area_vip.id,
        "r1_id": r1.id,
        "r2_id": r2.id,
        "r3_id": r3.id,
        "r4_id": r4.id,
        "day1": day1.isoformat(),
        "day2": day2.isoformat(),
    }


def test_ops_reservations_rbac_allows_only_staff_and_manager(tmp_path: Path) -> None:
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            world = _seed_ops_world(db)

        r1_id = world["r1_id"]

        # 1. Khách vãng lai (chưa đăng nhập) -> 401
        assert client.get("/api/v1/reservations/ops").status_code == 401
        assert client.get(f"/api/v1/reservations/ops/{r1_id}").status_code == 401

        # 2. Khách hàng (customer) -> 403 + ghi audit log rbac_access_denied
        cust_headers = _auth_header(int(world["customer_id"]), "customer")
        resp_list = client.get("/api/v1/reservations/ops", headers=cust_headers)
        assert resp_list.status_code == 403
        resp_detail = client.get(
            f"/api/v1/reservations/ops/{r1_id}", headers=cust_headers
        )
        assert resp_detail.status_code == 403

        with session_factory() as db:
            denied_logs = list(
                db.scalars(
                    select(ReservationAuditLog).where(
                        ReservationAuditLog.actor_id == int(world["customer_id"]),
                        ReservationAuditLog.action == "rbac_access_denied",
                    )
                ).all()
            )
            assert len(denied_logs) >= 2

        # 3. Nhân viên & Quản lý đều truy cập được -> 200
        staff_headers = _auth_header(int(world["staff_id"]), "staff")
        manager_headers = _auth_header(int(world["manager_id"]), "manager")

        assert client.get("/api/v1/reservations/ops", headers=staff_headers).status_code == 200
        assert (
            client.get(
                f"/api/v1/reservations/ops/{r1_id}", headers=staff_headers
            ).status_code
            == 200
        )
        assert (
            client.get("/api/v1/reservations/ops", headers=manager_headers).status_code
            == 200
        )
        assert (
            client.get(
                f"/api/v1/reservations/ops/{r1_id}", headers=manager_headers
            ).status_code
            == 200
        )
    finally:
        app.dependency_overrides.clear()


def test_ops_reservations_filters_by_date_status_area_code_phone_and_kpi(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            world = _seed_ops_world(db)

        staff_headers = _auth_header(int(world["staff_id"]), "staff")
        day1 = str(world["day1"])
        day2 = str(world["day2"])
        area_sv_id = int(world["area_sv_id"])
        area_vip_id = int(world["area_vip_id"])

        # Lọc theo ngày day1: trả về 3 đơn (r2 18:00, r1 19:00, r3 20:00 đã tự expire) + KPI chuẩn
        resp_day1 = client.get(
            "/api/v1/reservations/ops",
            params={"date": day1},
            headers=staff_headers,
        )
        assert resp_day1.status_code == 200
        data_day1 = resp_day1.json()
        assert data_day1["total"] == 3
        assert [item["code"] for item in data_day1["items"]] == [
            "VP-261225-002",
            "VP-261225-001",
            "VP-261225-003",
        ]
        # Đơn quá hạn giữ chỗ phải được quét tự động sang expired
        assert data_day1["items"][2]["status"] == "expired"
        assert data_day1["summary"]["total_count"] == 3
        assert data_day1["summary"]["confirmed_count"] == 1
        assert data_day1["summary"]["checked_in_count"] == 1
        assert data_day1["summary"]["expired_count"] == 1
        assert data_day1["summary"]["total_deposit_paid"] == 490_500
        assert data_day1["summary"]["successful_deposit_count"] == 2

        # Lọc theo trạng thái confirmed trên day1: chỉ trả r1, nhưng KPI ngày vẫn giữ tổng 3 đơn
        resp_status = client.get(
            "/api/v1/reservations/ops",
            params={"date": day1, "status": "confirmed"},
            headers=staff_headers,
        )
        assert resp_status.status_code == 200
        data_status = resp_status.json()
        assert data_status["total"] == 1
        assert data_status["items"][0]["code"] == "VP-261225-001"
        assert data_status["summary"]["total_count"] == 3

        # Lọc theo khu vực VIP trên day1 -> chỉ trả r2
        resp_area = client.get(
            "/api/v1/reservations/ops",
            params={"date": day1, "area_id": area_vip_id},
            headers=staff_headers,
        )
        assert resp_area.status_code == 200
        data_area = resp_area.json()
        assert data_area["total"] == 1
        assert data_area["items"][0]["code"] == "VP-261225-002"
        assert data_area["items"][0]["area_id"] == area_vip_id

        # Lọc theo mã đơn (không phân biệt hoa/thường)
        resp_code = client.get(
            "/api/v1/reservations/ops",
            params={"code": "vp-261226-004"},
            headers=staff_headers,
        )
        assert resp_code.status_code == 200
        data_code = resp_code.json()
        assert data_code["total"] == 1
        assert data_code["items"][0]["booking_date"] == day2
        assert data_code["items"][0]["status"] == "cancelled"

        # Lọc theo số điện thoại khách hàng (chuỗi chuẩn hóa không dấu cách)
        resp_phone = client.get(
            "/api/v1/reservations/ops",
            params={"date": day1, "phone": "0907770001"},
            headers=staff_headers,
        )
        assert resp_phone.status_code == 200
        data_phone = resp_phone.json()
        assert data_phone["total"] == 1
        assert data_phone["items"][0]["code"] == "VP-261225-001"
        assert data_phone["items"][0]["area_id"] == area_sv_id

        # Kiểm tra phân trang page_size=2
        resp_page2 = client.get(
            "/api/v1/reservations/ops",
            params={"date": day1, "page": 2, "page_size": 2},
            headers=staff_headers,
        )
        assert resp_page2.status_code == 200
        data_page2 = resp_page2.json()
        assert data_page2["total"] == 3
        assert data_page2["total_pages"] == 2
        assert data_page2["page"] == 2
        assert len(data_page2["items"]) == 1
    finally:
        app.dependency_overrides.clear()


def test_ops_reservation_full_detail_includes_customer_table_items_deposit_and_audit_logs(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            world = _seed_ops_world(db)

        manager_headers = _auth_header(int(world["manager_id"]), "manager")
        r1_id = int(world["r1_id"])

        resp = client.get(
            f"/api/v1/reservations/ops/{r1_id}", headers=manager_headers
        )
        assert resp.status_code == 200
        body = resp.json()

        # 1. Khách hàng
        assert body["customer"]["full_name"] == "Nguyễn Minh Khang"
        assert body["customer"]["phone"] == "0907770001"
        assert body["customer"]["email"] == "khang.us31@vuonpho.vn"
        assert body["customer"]["account_role"] == "customer"

        # 2. Bàn & khu vực
        assert body["table"]["table_code"] == "SV-04"
        assert body["table"]["table_capacity"] == 4
        assert body["table"]["area_name"] == "Sân vườn"
        assert body["table"]["can_combine"] is True

        # 3. Món đặt trước (giá chốt)
        assert len(body["items"]) == 2
        assert body["items"][0]["dish_name"] == "Bò cuốn lá lốt nướng than"
        assert body["items"][0]["quantity"] == 2
        assert body["items"][0]["unit_price_locked"] == 185_000
        assert body["items"][0]["line_total"] == 370_000
        assert body["items"][0]["note"] == "Ít tiêu"

        # 4. Khoản cọc & danh sách giao dịch
        dep = body["deposit_summary"]
        assert dep["total_food_amount"] == 635_000
        assert dep["deposit_required"] == 190_500
        assert dep["deposit_paid"] == 190_500
        assert dep["remaining_food_balance"] == 444_500
        assert len(dep["transactions"]) == 1
        assert dep["transactions"][0]["txn_ref"] == "DEP1202612230001"
        assert dep["transactions"][0]["hmac_verified"] is True

        # 5. Lịch sử thay đổi (audit_logs mới nhất lên trên) & thông báo email
        logs = body["audit_logs"]
        assert len(logs) == 2
        assert logs[0]["action"] == "deposit_payment_confirmed"
        assert logs[0]["actor_role_label"] == "Hệ thống"
        assert logs[1]["action"] == "reservation_hold_created"
        assert logs[1]["actor_name"] == "Nguyễn Minh Khang"
        assert logs[1]["actor_role_label"] == "Khách hàng"

        assert len(body["notifications"]) == 1
        assert body["notifications"][0]["event_type"] == "deposit_confirmed"
        assert body["notifications"][0]["status"] == "sent"

        # Không tồn tại -> 404
        resp_404 = client.get(
            "/api/v1/reservations/ops/999999", headers=manager_headers
        )
        assert resp_404.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_ops_reservations_phone_filter_normalizes_vn_formats_and_q(
    tmp_path: Path,
) -> None:
    """Kiểm thử hồi quy: lọc SĐT qua `phone` và `q` khớp cả dấu cách, gạch ngang, dấu chấm và +84/84."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            world = _seed_ops_world(db)

        staff_headers = _auth_header(int(world["staff_id"]), "staff")
        day1 = str(world["day1"])

        phone_variants = [
            "0907 770 001",
            "0907-770-001",
            "0907.770.001",
            "(0907) 770 001",
            "+84907770001",
            "+84 907-770.001",
            "84907770001",
            "770 001",
        ]
        for variant in phone_variants:
            resp = client.get(
                "/api/v1/reservations/ops",
                params={"date": day1, "phone": variant},
                headers=staff_headers,
            )
            assert resp.status_code == 200, f"Variant failed: {variant}"
            data = resp.json()
            assert data["total"] == 1, f"Expected 1 match for phone={variant!r}"
            assert data["items"][0]["code"] == "VP-261225-001"

        # Từ khóa nhanh `q` cũng khớp SĐT định dạng +84 / gạch ngang
        for q_variant in ("+84 907 770 001", "0907-770-001"):
            resp_q = client.get(
                "/api/v1/reservations/ops",
                params={"date": day1, "q": q_variant},
                headers=staff_headers,
            )
            assert resp_q.status_code == 200
            data_q = resp_q.json()
            assert data_q["total"] == 1
            assert data_q["items"][0]["code"] == "VP-261225-001"
    finally:
        app.dependency_overrides.clear()
