"""Kiểm thử tự động cho US-21 (MC-31): Giỏ món đặt trước (thêm/sửa/xóa SL 1–20, ghi chú, chặn món Tạm hết, khóa trước 2h, tạm tính ngay — FR-06)."""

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
    db_file = tmp_path / "us21_cart.db"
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


def _seed_cart_world(db: Session) -> dict[str, int]:
    ephemeral_hash = hash_password(secrets.token_urlsafe(12))

    c1 = User(
        full_name="Nguyễn Minh Khang",
        email="c1.us21@vuonpho.vn",
        phone="0902220001",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    c2 = User(
        full_name="Trần Bảo Ngọc",
        email="c2.us21@vuonpho.vn",
        phone="0902220002",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    db.add_all([c1, c2])
    db.flush()

    area = Area(code="KV-SV", name="Sân vườn", sort_order=1, is_active=True)
    db.add(area)
    db.flush()

    table = DiningTable(
        area_id=area.id, code="SV-04", capacity=4, can_combine=True, status="active"
    )
    db.add(table)
    db.flush()

    cat = Category(name="Món Việt", sort_order=1)
    db.add(cat)
    db.flush()

    mc01 = Dish(
        category_id=cat.id,
        code="VP-MC01",
        name="Bò cuốn lá lốt nướng than",
        price=185000,
        status="available",
        is_deleted=False,
    )
    kv01 = Dish(
        category_id=cat.id,
        code="VP-KV01",
        name="Gỏi ngó sen tôm thịt",
        price=145000,
        status="available",
        is_deleted=False,
    )
    hs02 = Dish(
        category_id=cat.id,
        code="VP-HS02",
        name="Tôm càng xanh nướng muối ớt",
        price=320000,
        status="out_of_stock",
        is_deleted=False,
    )
    old01 = Dish(
        category_id=cat.id,
        code="VP-OLD01",
        name="Lẩu cua đồng mùa cũ",
        price=290000,
        status="discontinued",
        is_deleted=False,
    )
    deleted_dish = Dish(
        category_id=cat.id,
        code="VP-DEL01",
        name="Món đã xóa mềm",
        price=100000,
        status="available",
        is_deleted=True,
    )
    db.add_all([mc01, kv01, hs02, old01, deleted_dish])
    db.flush()

    now_vn = now_gmt7()
    future_start = now_vn + timedelta(days=2)
    res_pending = Reservation(
        code="VP-US21-PENDING",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=table.id,
        start_at=future_start,
        end_at=future_start + timedelta(minutes=90),
        guest_count=4,
        status="pending_deposit",
        hold_expires_at=now_vn + timedelta(minutes=10),
        deposit_required=200000,
        created_at=now_vn,
        updated_at=now_vn,
    )
    # Đơn confirmed còn 5 giờ (>= 2h -> được sửa món, TC-S3-28)
    confirmed_5h_start = now_vn + timedelta(hours=5)
    res_confirmed_5h = Reservation(
        code="VP-US21-CONF5H",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=table.id,
        start_at=confirmed_5h_start,
        end_at=confirmed_5h_start + timedelta(minutes=90),
        guest_count=4,
        status="confirmed",
        deposit_required=200000,
        deposit_paid=200000,
        created_at=now_vn,
        updated_at=now_vn,
    )
    # Đơn confirmed còn 1h30p (< 2h -> khóa sửa món, TC-S3-27)
    confirmed_90m_start = now_vn + timedelta(minutes=90)
    res_confirmed_locked = Reservation(
        code="VP-US21-LOCKED",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=table.id,
        start_at=confirmed_90m_start,
        end_at=confirmed_90m_start + timedelta(minutes=90),
        guest_count=4,
        status="confirmed",
        deposit_required=200000,
        deposit_paid=200000,
        created_at=now_vn,
        updated_at=now_vn,
    )
    db.add_all([res_pending, res_confirmed_5h, res_confirmed_locked])

    db.add_all(
        [
            BusinessConfig(key="preorder_edit_cutoff_hours", value=2),
            BusinessConfig(key="max_quantity_per_dish", value=20),
            BusinessConfig(key="deposit_percent_with_food", value=30),
            BusinessConfig(key="deposit_min_per_guest_vnd", value=50000),
        ]
    )
    db.commit()

    return {
        "c1": c1.id,
        "c2": c2.id,
        "mc01": mc01.id,
        "kv01": kv01.id,
        "hs02": hs02.id,
        "old01": old01.id,
        "deleted_dish": deleted_dish.id,
        "res_pending": res_pending.id,
        "res_confirmed_5h": res_confirmed_5h.id,
        "res_confirmed_locked": res_confirmed_locked.id,
    }


def test_preorder_cart_add_update_note_delete_and_live_subtotal(
    tmp_path: Path,
) -> None:
    """TC-S3-24: Thêm, tăng/giảm số lượng, ghi chú từng món, xóa món và tạm tính cập nhật ngay."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_cart_world(db)

        headers = _auth_header(ids["c1"], "customer")
        rid = ids["res_pending"]

        # 1. Thêm 1× VP-MC01 (185.000đ, ghi chú "Ít cay")
        r1 = client.post(
            f"/api/v1/reservations/{rid}/items",
            headers=headers,
            json={"dish_id": ids["mc01"], "quantity": 1, "note": "Ít cay"},
        )
        assert r1.status_code == 201
        d1 = r1.json()
        assert d1["subtotal_vnd"] == 185000
        assert d1["deposit_required"] == 55500
        assert d1["total_quantity"] == 1
        assert d1["items"][0]["note"] == "Ít cay"
        mc01_item_id = d1["items"][0]["id"]

        # 2. Tăng lên 2 phần (không truyền note -> giữ nguyên ghi chú "Ít cay") -> 370.000đ
        r2 = client.patch(
            f"/api/v1/reservations/{rid}/items/{mc01_item_id}",
            headers=headers,
            json={"quantity": 2},
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["subtotal_vnd"] == 370000
        assert d2["items"][0]["quantity"] == 2
        assert d2["items"][0]["note"] == "Ít cay"

        # 3. Sửa ghi chú món
        r2_note = client.patch(
            f"/api/v1/reservations/{rid}/items/{mc01_item_id}",
            headers=headers,
            json={"note": "Ít cay, để nước chấm riêng"},
        )
        assert r2_note.status_code == 200
        assert r2_note.json()["items"][0]["note"] == "Ít cay, để nước chấm riêng"

        # 4. Thêm 1× VP-KV01 (145.000đ) -> 515.000đ
        r3 = client.post(
            f"/api/v1/reservations/{rid}/items",
            headers=headers,
            json={"dish_id": ids["kv01"], "quantity": 1},
        )
        assert r3.status_code == 201
        d3 = r3.json()
        assert d3["subtotal_vnd"] == 515000
        assert d3["total_item_lines"] == 2
        assert d3["total_quantity"] == 3
        kv01_item_id = next(
            it["id"] for it in d3["items"] if it["dish_id"] == ids["kv01"]
        )

        # 5. Xóa VP-KV01 -> về lại 370.000đ
        r4 = client.delete(
            f"/api/v1/reservations/{rid}/items/{kv01_item_id}", headers=headers
        )
        assert r4.status_code == 200
        assert r4.json()["subtotal_vnd"] == 370000
        assert r4.json()["total_item_lines"] == 1

        # 6. Xóa nốt VP-MC01 -> tạm tính 0đ, tiền cọc về mức tối thiểu theo 4 khách (200.000đ)
        r5 = client.delete(
            f"/api/v1/reservations/{rid}/items/{mc01_item_id}", headers=headers
        )
        assert r5.status_code == 200
        assert r5.json()["subtotal_vnd"] == 0
        assert r5.json()["deposit_required"] == 200000

        # 7. Kiểm tra audit log & phân quyền khách hàng khác bị chặn 403
        with session_factory() as db:
            logs = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == rid,
                    ReservationAuditLog.action == "reservation_items_updated",
                )
            ).all()
            assert len(logs) >= 5

        other_resp = client.get(
            f"/api/v1/reservations/{rid}/items",
            headers=_auth_header(ids["c2"], "customer"),
        )
        assert other_resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_preorder_cart_quantity_bounds_1_to_20(tmp_path: Path) -> None:
    """TC-S3-25: Chặn số lượng <= 0 hoặc > 20; cho phép tối đa 20 phần mỗi món."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_cart_world(db)

        headers = _auth_header(ids["c1"], "customer")
        rid = ids["res_pending"]

        for bad_qty in (0, -1, 21):
            bad_resp = client.post(
                f"/api/v1/reservations/{rid}/items",
                headers=headers,
                json={"dish_id": ids["mc01"], "quantity": bad_qty},
            )
            assert bad_resp.status_code == 422

        ok_20 = client.post(
            f"/api/v1/reservations/{rid}/items",
            headers=headers,
            json={"dish_id": ids["mc01"], "quantity": 20},
        )
        assert ok_20.status_code == 201
        assert ok_20.json()["items"][0]["quantity"] == 20

        # Cộng dồn vượt quá 20 phần -> 400 ITEM_QUANTITY_LIMIT_EXCEEDED
        overflow = client.post(
            f"/api/v1/reservations/{rid}/items",
            headers=headers,
            json={"dish_id": ids["mc01"], "quantity": 1},
        )
        assert overflow.status_code == 400
        assert overflow.json()["code"] == "ITEM_QUANTITY_LIMIT_EXCEEDED"
    finally:
        app.dependency_overrides.clear()


def test_preorder_cart_blocks_out_of_stock_discontinued_and_soft_deleted(
    tmp_path: Path,
) -> None:
    """TC-S3-26: Chặn thêm món Tạm hết, Ngừng bán và đã xóa mềm với mã 409 DISH_UNAVAILABLE_FOR_ORDER."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_cart_world(db)

        headers = _auth_header(ids["c1"], "customer")
        rid = ids["res_pending"]

        for unavailable_key in ("hs02", "old01", "deleted_dish"):
            resp = client.post(
                f"/api/v1/reservations/{rid}/items",
                headers=headers,
                json={"dish_id": ids[unavailable_key], "quantity": 1},
            )
            assert resp.status_code == 409
            assert resp.json()["code"] == "DISH_UNAVAILABLE_FOR_ORDER"

        # Nếu món đã có trong giỏ sau đó chuyển Tạm hết -> chặn tăng SL, nhưng vẫn cho phép xóa
        added = client.post(
            f"/api/v1/reservations/{rid}/items",
            headers=headers,
            json={"dish_id": ids["mc01"], "quantity": 1},
        )
        assert added.status_code == 201
        item_id = added.json()["items"][0]["id"]

        with session_factory() as db:
            dish = db.get(Dish, ids["mc01"])
            assert dish is not None
            dish.status = "out_of_stock"
            db.commit()

        inc_resp = client.patch(
            f"/api/v1/reservations/{rid}/items/{item_id}",
            headers=headers,
            json={"quantity": 2},
        )
        assert inc_resp.status_code == 409
        assert inc_resp.json()["code"] == "DISH_UNAVAILABLE_FOR_ORDER"

        del_resp = client.delete(
            f"/api/v1/reservations/{rid}/items/{item_id}", headers=headers
        )
        assert del_resp.status_code == 200
        assert del_resp.json()["total_item_lines"] == 0
    finally:
        app.dependency_overrides.clear()


def test_preorder_cart_2_hour_cutoff_and_confirmed_reservation(
    tmp_path: Path,
) -> None:
    """TC-S3-27 & TC-S3-28: Khóa sửa/xóa món khi còn < 2 giờ; cho phép sửa khi còn >= 2 giờ."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_cart_world(db)

        headers = _auth_header(ids["c1"], "customer")

        # 1. Đơn confirmed còn 5 giờ (>= 2h) -> được sửa món và tính lại chênh lệch cọc (TC-S3-28)
        rid_5h = ids["res_confirmed_5h"]
        cart_5h = client.get(f"/api/v1/reservations/{rid_5h}/items", headers=headers)
        assert cart_5h.status_code == 200
        assert cart_5h.json()["can_edit_items"] is True

        add_5h = client.post(
            f"/api/v1/reservations/{rid_5h}/items",
            headers=headers,
            json={"dish_id": ids["mc01"], "quantity": 4},
        )
        assert add_5h.status_code == 201
        # 4 * 185.000 = 740.000 -> cọc 30% = 222.000; đã cọc 200.000 -> chênh lệch +22.000
        assert add_5h.json()["subtotal_vnd"] == 740000
        assert add_5h.json()["deposit_required"] == 222000
        assert add_5h.json()["deposit_difference"] == 22000

        # 2. Đơn confirmed còn 1 giờ 30 phút (< 2h) -> khóa thêm/sửa/xóa món (TC-S3-27)
        rid_locked = ids["res_confirmed_locked"]
        cart_locked = client.get(
            f"/api/v1/reservations/{rid_locked}/items", headers=headers
        )
        assert cart_locked.status_code == 200
        assert cart_locked.json()["can_edit_items"] is False
        assert "2 giờ" in (cart_locked.json()["edit_locked_reason"] or "")

        blocked_add = client.post(
            f"/api/v1/reservations/{rid_locked}/items",
            headers=headers,
            json={"dish_id": ids["mc01"], "quantity": 1},
        )
        assert blocked_add.status_code == 409
        assert blocked_add.json()["code"] == "PREORDER_EDIT_CUTOFF_PASSED"
    finally:
        app.dependency_overrides.clear()
