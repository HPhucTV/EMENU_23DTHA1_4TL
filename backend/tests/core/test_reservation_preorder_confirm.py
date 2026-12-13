"""Kiểm thử tự động cho US-22 (MC-32): Chốt món, lưu giá chốt unit_price_locked, tính cọc & chính sách hủy (FR-06)."""

from datetime import timedelta
from pathlib import Path
import secrets

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import build_engine, get_db
from app.core.security import create_access_token, hash_password
from app.core.timezone import now_gmt7
from app.main import app
from app.models.core_models import (
    Area,
    BusinessConfig,
    Category,
    DiningTable,
    Dish,
    Reservation,
    ReservationAuditLog,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us22_confirm.db"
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


def _seed_us22_world(db: Session) -> dict[str, int]:
    ephemeral_hash = hash_password(secrets.token_urlsafe(12))

    c1 = User(
        full_name="Nguyễn Minh Khang",
        email="c1.us22@vuonpho.vn",
        phone="0903330001",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    manager = User(
        full_name="Quản lý Vườn Phố",
        email="mgr.us22@vuonpho.vn",
        phone="0903330009",
        password_hash=ephemeral_hash,
        role="manager",
        email_verified=True,
        is_active=True,
    )
    db.add_all([c1, manager])
    db.flush()

    area = Area(code="KV-SV", name="Sân vườn", sort_order=1, is_active=True)
    db.add(area)
    db.flush()

    t1 = DiningTable(
        area_id=area.id, code="SV-04", capacity=4, can_combine=True, status="active"
    )
    t2 = DiningTable(
        area_id=area.id, code="SV-05", capacity=4, can_combine=True, status="active"
    )
    db.add_all([t1, t2])
    db.flush()

    cat = Category(name="Món Vườn Phố", sort_order=1)
    db.add(cat)
    db.flush()

    mc01 = Dish(
        category_id=cat.id,
        code="VP-MC01",
        name="Bò cuốn lá lốt nướng than",
        price=185000,
        status="available",
    )
    kv01 = Dish(
        category_id=cat.id,
        code="VP-KV01",
        name="Gỏi ngó sen tôm thịt",
        price=145000,
        status="available",
    )
    mc02 = Dish(
        category_id=cat.id,
        code="VP-MC02",
        name="Cơm chiên trái thơm hạt điều",
        price=125000,
        status="available",
    )
    ch01 = Dish(
        category_id=cat.id,
        code="VP-CH01",
        name="Nấm kho tiêu xanh niêu đất",
        price=95000,
        status="available",
    )
    db.add_all([mc01, kv01, mc02, ch01])
    db.flush()

    now_vn = now_gmt7()
    start_at = now_vn + timedelta(days=3)
    res_with_food = Reservation(
        code="VP-US22-FOOD",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=t1.id,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        guest_count=4,
        status="pending_deposit",
        hold_expires_at=now_vn + timedelta(minutes=10),
        deposit_required=200000,
        created_at=now_vn,
        updated_at=now_vn,
    )
    res_no_food = Reservation(
        code="VP-US22-NOFOOD",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=t2.id,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        guest_count=4,
        status="pending_deposit",
        hold_expires_at=now_vn + timedelta(minutes=10),
        deposit_required=200000,
        created_at=now_vn,
        updated_at=now_vn,
    )
    db.add_all([res_with_food, res_no_food])

    db.add_all(
        [
            BusinessConfig(key="deposit_percent_with_food", value=30),
            BusinessConfig(key="deposit_min_per_guest_vnd", value=50000),
            BusinessConfig(key="refund_full_hours", value=24),
            BusinessConfig(key="refund_half_hours", value=2),
            BusinessConfig(key="preorder_edit_cutoff_hours", value=2),
        ]
    )
    db.commit()

    return {
        "c1": c1.id,
        "manager": manager.id,
        "mc01": mc01.id,
        "kv01": kv01.id,
        "mc02": mc02.id,
        "ch01": ch01.id,
        "res_with_food": res_with_food.id,
        "res_no_food": res_no_food.id,
    }


def test_price_locked_at_confirmation_unchanged_after_manager_updates_dish_price(
    tmp_path: Path,
) -> None:
    """TC-S3-29: Lưu unit_price_locked tại thời điểm xác nhận; quản lý đổi giá sau đó không ảnh hưởng đơn đã chốt."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_us22_world(db)

        c1_headers = _auth_header(ids["c1"], "customer")
        mgr_headers = _auth_header(ids["manager"], "manager")
        rid = ids["res_with_food"]

        # 1. Khách thêm 1× VP-MC01 (185.000đ) và xác nhận chốt món
        add_resp = client.post(
            f"/api/v1/reservations/{rid}/items",
            headers=c1_headers,
            json={"dish_id": ids["mc01"], "quantity": 1},
        )
        assert add_resp.status_code == 201

        confirm_resp = client.post(
            f"/api/v1/reservations/{rid}/confirm-preorder",
            headers=c1_headers,
            json={"accepted_cancellation_policy": True},
        )
        assert confirm_resp.status_code == 200
        locked_data = confirm_resp.json()
        assert locked_data["preorder_confirmed"] is True
        assert locked_data["items"][0]["unit_price_locked"] == 185000
        assert locked_data["total_food_amount"] == 185000
        assert locked_data["deposit_required"] == 55500

        # 2. Quản lý đổi giá VP-MC01 từ 185.000đ -> 215.000đ qua FR-03
        update_price_resp = client.patch(
            f"/api/v1/menu/admin/dishes/{ids['mc01']}",
            headers=mgr_headers,
            json={"price_vnd": 215000},
        )
        assert update_price_resp.status_code == 200

        # 3. Xem lại summary & gọi lại confirm-preorder -> giá chốt vẫn giữ nguyên 185.000đ
        summary_after = client.get(
            f"/api/v1/reservations/{rid}/summary", headers=c1_headers
        )
        assert summary_after.status_code == 200
        s_data = summary_after.json()
        assert s_data["items"][0]["unit_price_locked"] == 185000
        assert s_data["total_food_amount"] == 185000
        assert s_data["deposit_required"] == 55500

        reconfirm = client.post(
            f"/api/v1/reservations/{rid}/confirm-preorder",
            headers=c1_headers,
            json={"accepted_cancellation_policy": True},
        )
        assert reconfirm.status_code == 200
        assert reconfirm.json()["items"][0]["unit_price_locked"] == 185000
        assert reconfirm.json()["total_food_amount"] == 185000
    finally:
        app.dependency_overrides.clear()


def test_4_dishes_total_550k_30_percent_deposit_and_cancellation_policy(
    tmp_path: Path,
) -> None:
    """TC-S3-30 & TC-S3-32: 4 món 550.000đ -> cọc 30% = 165.000đ; trả đủ 3 mốc chính sách hủy & hoàn cọc."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_us22_world(db)

        headers = _auth_header(ids["c1"], "customer")
        rid = ids["res_with_food"]

        for dish_key in ("mc01", "kv01", "mc02", "ch01"):
            r = client.post(
                f"/api/v1/reservations/{rid}/items",
                headers=headers,
                json={"dish_id": ids[dish_key], "quantity": 1},
            )
            assert r.status_code == 201

        confirm = client.post(
            f"/api/v1/reservations/{rid}/confirm-preorder",
            headers=headers,
            json={"accepted_cancellation_policy": True},
        )
        assert confirm.status_code == 200
        data = confirm.json()
        assert data["has_preorder_food"] is True
        assert data["total_item_lines"] == 4
        assert data["total_food_amount"] == 550000
        assert data["deposit_rule_type"] == "percentage_of_food"
        assert data["deposit_required"] == 165000

        # Kiểm tra đủ 3 mốc chính sách hủy & hoàn cọc (24h / 2h–24h / <2h)
        policy = data["cancellation_policy"]
        assert policy["refund_full_hours"] == 24
        assert policy["refund_half_hours"] == 2
        assert [t["refund_percent"] for t in policy["tiers"]] == [100, 50, 0]
        assert len(policy["notes"]) >= 2

        with session_factory() as db:
            logs = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == rid,
                    ReservationAuditLog.action == "reservation_preorder_confirmed",
                )
            ).all()
            assert len(logs) == 1
    finally:
        app.dependency_overrides.clear()


def test_confirm_without_food_uses_min_per_guest_and_blocks_suddenly_out_of_stock_dish(
    tmp_path: Path,
) -> None:
    """TC-S3-31: Không đặt món vẫn chốt hợp lệ (4 khách × 50.000 = 200.000đ); chặn chốt nếu món vừa hết hàng."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_us22_world(db)

        headers = _auth_header(ids["c1"], "customer")

        # 1. Đơn KHÔNG đặt món trước -> vẫn chốt hợp lệ, cọc = 4 × 50.000 = 200.000 VNĐ
        rid_empty = ids["res_no_food"]
        confirm_empty = client.post(
            f"/api/v1/reservations/{rid_empty}/confirm-preorder",
            headers=headers,
            json={"accepted_cancellation_policy": True},
        )
        assert confirm_empty.status_code == 200
        empty_data = confirm_empty.json()
        assert empty_data["preorder_confirmed"] is True
        assert empty_data["has_preorder_food"] is False
        assert empty_data["total_food_amount"] == 0
        assert empty_data["deposit_rule_type"] == "min_per_guest"
        assert empty_data["deposit_required"] == 200000

        # 2. Đơn có món nhưng món đó vừa chuyển Tạm hết trước khi chốt -> trả 409 DISH_UNAVAILABLE_FOR_ORDER
        rid_food = ids["res_with_food"]
        add_r = client.post(
            f"/api/v1/reservations/{rid_food}/items",
            headers=headers,
            json={"dish_id": ids["kv01"], "quantity": 1},
        )
        assert add_r.status_code == 201

        with session_factory() as db:
            dish = db.get(Dish, ids["kv01"])
            assert dish is not None
            dish.status = "out_of_stock"
            db.commit()

        blocked = client.post(
            f"/api/v1/reservations/{rid_food}/confirm-preorder",
            headers=headers,
            json={"accepted_cancellation_policy": True},
        )
        assert blocked.status_code == 409
        assert blocked.json()["code"] == "DISH_UNAVAILABLE_FOR_ORDER"
        assert "Gỏi ngó sen tôm thịt" in blocked.json()["message"]
    finally:
        app.dependency_overrides.clear()
