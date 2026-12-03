"""Kiểm thử tự động cho US-11 (MC-21): Quản lý danh mục & món, validate, upload ảnh, xóa mềm & chặn xóa món có đơn (FR-03)."""

from datetime import timedelta
from pathlib import Path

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
    Category,
    DiningTable,
    Dish,
    DishPriceHistory,
    Reservation,
    ReservationItem,
    User,
)
from app.services.menu_service import DEFAULT_DISH_UPLOAD_DIR

BACKEND_DIR = Path(__file__).resolve().parents[2]
MINIMAL_VALID_PNG = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
    b"\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00\x00\x04\x00\x01\xf6\x178U"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _sample_cred(tag: str) -> str:
    return f"MenuAdmin_{tag}_2026"


def _setup_test_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us11_menu_admin.db"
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


def _create_users(
    session_factory: sessionmaker[Session],
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    hashed = hash_password(_sample_cred("Role"))
    with session_factory() as db:
        manager = User(
            full_name="Quản lý Thực đơn",
            email="ql_menu@vuonpho.vn",
            phone="0902000001",
            password_hash=hashed,
            role="manager",
            is_active=True,
            email_verified=True,
        )
        staff = User(
            full_name="Nhân viên Thực đơn",
            email="nv_menu@vuonpho.vn",
            phone="0902000002",
            password_hash=hashed,
            role="staff",
            is_active=True,
            email_verified=True,
        )
        customer = User(
            full_name="Khách hàng Thực đơn",
            email="kh_menu@vuonpho.vn",
            phone="0902000003",
            password_hash=hashed,
            role="customer",
            is_active=True,
            email_verified=True,
        )
        db.add_all([manager, staff, customer])
        db.commit()
        db.refresh(manager)
        db.refresh(staff)
        db.refresh(customer)

        mgr_hdr = {
            "Authorization": f"Bearer {create_access_token(user_id=manager.id, role=manager.role).access_token}"
        }
        staff_hdr = {
            "Authorization": f"Bearer {create_access_token(user_id=staff.id, role=staff.role).access_token}"
        }
        cust_hdr = {
            "Authorization": f"Bearer {create_access_token(user_id=customer.id, role=customer.role).access_token}"
        }
        return mgr_hdr, staff_hdr, cust_hdr


def test_manager_crud_soft_delete_and_immediate_public_sync(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        mgr_hdr, staff_hdr, cust_hdr = _create_users(session_factory)

        # RBAC: chỉ Quản lý được thêm/sửa/xóa danh mục & món
        assert (
            client.post(
                "/api/v1/menu/admin/categories",
                json={"name": "Món nướng"},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/v1/menu/admin/categories",
                headers=cust_hdr,
                json={"name": "Món nướng"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/menu/admin/categories",
                headers=staff_hdr,
                json={"name": "Món nướng"},
            ).status_code
            == 403
        )

        # 1. Quản lý tạo danh mục mới -> xuất hiện ngay ở API công khai
        cat_resp = client.post(
            "/api/v1/menu/admin/categories",
            headers=mgr_hdr,
            json={
                "name": "Món nướng than hoa",
                "description": "Nướng trực tiếp trên than hồng.",
                "sort_order": 1,
            },
        )
        assert cat_resp.status_code == 201
        cat_id = cat_resp.json()["category"]["id"]

        pub_cats = client.get("/api/v1/menu/categories")
        assert pub_cats.status_code == 200
        assert [c["name"] for c in pub_cats.json()["items"]] == [
            "Món nướng than hoa"
        ]

        # 2. Quản lý thêm món ăn -> hiển thị ngay cho khách
        dish_resp = client.post(
            "/api/v1/menu/admin/dishes",
            headers=mgr_hdr,
            json={
                "category_id": cat_id,
                "name": "Sườn nướng mật ong rừng",
                "code": "VP-NR01",
                "description": "Sườn non ướp mật ong nướng thơm lừng.",
                "price_vnd": 210000,
                "image_url": "https://example.com/suon-nuong.jpg",
                "tags": ["Đặc sản", "Mới"],
                "status": "available",
            },
        )
        assert dish_resp.status_code == 201
        dish_id = dish_resp.json()["dish"]["id"]

        pub_menu = client.get("/api/v1/menu/dishes")
        assert pub_menu.status_code == 200
        assert pub_menu.json()["total_dishes"] == 1
        assert pub_menu.json()["items"][0]["name"] == "Sườn nướng mật ong rừng"
        assert pub_menu.json()["items"][0]["price_vnd"] == 210000

        # 3. Quản lý sửa tên & giá -> cập nhật ngay ở thực đơn khách & lưu lịch sử giá
        upd_resp = client.patch(
            f"/api/v1/menu/admin/dishes/{dish_id}",
            headers=mgr_hdr,
            json={
                "name": "Sườn nướng mật ong Vườn Phố",
                "price_vnd": 225000,
            },
        )
        assert upd_resp.status_code == 200
        assert upd_resp.json()["dish"]["price_vnd"] == 225000

        pub_menu_after = client.get("/api/v1/menu/dishes").json()
        assert (
            pub_menu_after["items"][0]["name"] == "Sườn nướng mật ong Vườn Phố"
        )
        assert pub_menu_after["items"][0]["price_formatted"] == "225.000 ₫"

        with session_factory() as db:
            price_logs = db.scalars(
                select(DishPriceHistory).where(
                    DishPriceHistory.dish_id == dish_id
                )
            ).all()
            assert len(price_logs) == 1
            assert price_logs[0].old_price == 210000
            assert price_logs[0].new_price == 225000

        # 4. Chặn ẩn danh mục khi vẫn còn món đang hoạt động
        blocked_cat_del = client.delete(
            f"/api/v1/menu/admin/categories/{cat_id}",
            headers=mgr_hdr,
        )
        assert blocked_cat_del.status_code == 409
        assert blocked_cat_del.json()["code"] == "CATEGORY_HAS_ACTIVE_DISHES"

        # 5. Xóa mềm món chưa có đơn -> giữ bản ghi trong DB (is_deleted=True) & ẩn ngay ở khách
        del_dish = client.delete(
            f"/api/v1/menu/admin/dishes/{dish_id}",
            headers=mgr_hdr,
        )
        assert del_dish.status_code == 200
        assert del_dish.json()["dish"]["is_deleted"] is True

        with session_factory() as db:
            db_dish = db.get(Dish, dish_id)
            assert db_dish is not None
            assert db_dish.is_deleted is True

        assert client.get("/api/v1/menu/dishes").json()["total_dishes"] == 0

        # 6. Danh mục đã hết món hoạt động -> cho phép xóa mềm & khôi phục lại
        del_cat = client.delete(
            f"/api/v1/menu/admin/categories/{cat_id}",
            headers=mgr_hdr,
        )
        assert del_cat.status_code == 200
        assert del_cat.json()["category"]["is_deleted"] is True
        assert (
            client.get("/api/v1/menu/categories").json()["total_categories"]
            == 0
        )

        restore_cat = client.patch(
            f"/api/v1/menu/admin/categories/{cat_id}/restore",
            headers=mgr_hdr,
        )
        assert restore_cat.status_code == 200
        assert restore_cat.json()["category"]["is_deleted"] is False
        assert (
            client.get("/api/v1/menu/categories").json()["total_categories"]
            == 1
        )
    finally:
        app.dependency_overrides.clear()


def test_validation_checks_name_price_and_image_format_and_size(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    created_uploaded_file: Path | None = None
    try:
        mgr_hdr, _, _ = _create_users(session_factory)

        # Tên danh mục rỗng -> 422
        empty_cat = client.post(
            "/api/v1/menu/admin/categories",
            headers=mgr_hdr,
            json={"name": "   "},
        )
        assert empty_cat.status_code == 422

        cat_id = client.post(
            "/api/v1/menu/admin/categories",
            headers=mgr_hdr,
            json={"name": "Khai vị"},
        ).json()["category"]["id"]

        # Tên món rỗng -> 422
        empty_dish_name = client.post(
            "/api/v1/menu/admin/dishes",
            headers=mgr_hdr,
            json={
                "category_id": cat_id,
                "name": "   ",
                "price_vnd": 90000,
            },
        )
        assert empty_dish_name.status_code == 422

        # Giá bằng 0 hoặc âm -> 422
        zero_price = client.post(
            "/api/v1/menu/admin/dishes",
            headers=mgr_hdr,
            json={
                "category_id": cat_id,
                "name": "Gỏi cuốn tôm",
                "price_vnd": 0,
            },
        )
        assert zero_price.status_code == 422

        negative_price = client.post(
            "/api/v1/menu/admin/dishes",
            headers=mgr_hdr,
            json={
                "category_id": cat_id,
                "name": "Gỏi cuốn tôm",
                "price_vnd": -50000,
            },
        )
        assert negative_price.status_code == 422

        # Upload file sai định dạng (nội dung text giả làm .jpg) -> 400
        fake_img = client.post(
            "/api/v1/menu/admin/upload-image",
            headers=mgr_hdr,
            files={"file": ("not_an_image.jpg", b"plain text", "image/jpeg")},
        )
        assert fake_img.status_code == 400
        assert fake_img.json()["code"] == "INVALID_IMAGE_FORMAT"

        # Upload file vượt quá 2 MB -> 400
        oversized_png = MINIMAL_VALID_PNG + (b"\x00" * (2 * 1024 * 1024 + 10))
        large_img = client.post(
            "/api/v1/menu/admin/upload-image",
            headers=mgr_hdr,
            files={"file": ("big.png", oversized_png, "image/png")},
        )
        assert large_img.status_code == 400
        assert large_img.json()["code"] == "IMAGE_TOO_LARGE"

        # Upload PNG hợp lệ -> 201 và truy cập được đường dẫn /uploads/dishes/...
        ok_img = client.post(
            "/api/v1/menu/admin/upload-image",
            headers=mgr_hdr,
            files={"file": ("valid.png", MINIMAL_VALID_PNG, "image/png")},
        )
        assert ok_img.status_code == 201
        upload_payload = ok_img.json()
        assert upload_payload["image_url"].startswith("/uploads/dishes/")
        assert upload_payload["content_type"] == "image/png"
        created_uploaded_file = DEFAULT_DISH_UPLOAD_DIR / upload_payload["filename"]
        assert created_uploaded_file.exists()

        static_resp = client.get(upload_payload["image_url"])
        assert static_resp.status_code == 200
    finally:
        app.dependency_overrides.clear()
        if created_uploaded_file and created_uploaded_file.exists():
            created_uploaded_file.unlink()


def test_block_deleting_dish_and_category_with_existing_orders(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        mgr_hdr, _, _ = _create_users(session_factory)

        with session_factory() as db:
            cat = Category(name="Món chính", sort_order=1)
            area = Area(name="Sân vườn", sort_order=1)
            db.add_all([cat, area])
            db.flush()

            table = DiningTable(
                area_id=area.id, code="SV-01", capacity=4, status="active"
            )
            dish = Dish(
                category_id=cat.id,
                code="VP-ORD01",
                name="Bò cuốn lá lốt",
                price=185000,
                tags=["Đặc sản"],
                status="available",
            )
            db.add_all([table, dish])
            db.flush()

            start_at = now_gmt7() + timedelta(hours=5)
            reservation = Reservation(
                code="VP202612030001",
                customer_name="Nguyễn Văn A",
                customer_phone="0909111222",
                table_id=table.id,
                start_at=start_at,
                end_at=start_at + timedelta(minutes=90),
                guest_count=4,
                status="confirmed",
                total_food_amount=370000,
                deposit_required=111000,
                deposit_paid=111000,
            )
            db.add(reservation)
            db.flush()

            db.add(
                ReservationItem(
                    reservation_id=reservation.id,
                    dish_id=dish.id,
                    quantity=2,
                    unit_price_locked=185000,
                )
            )
            db.commit()
            cat_id = cat.id
            dish_id = dish.id

        # Danh sách quản trị báo rõ has_orders=True
        admin_list = client.get(
            "/api/v1/menu/admin/dishes", headers=mgr_hdr
        ).json()
        assert admin_list["items"][0]["has_orders"] is True
        assert admin_list["items"][0]["order_item_count"] == 1

        # Chặn xóa món đã phát sinh đơn -> 409 DISH_HAS_ORDERS
        del_dish_resp = client.delete(
            f"/api/v1/menu/admin/dishes/{dish_id}", headers=mgr_hdr
        )
        assert del_dish_resp.status_code == 409
        assert del_dish_resp.json()["code"] == "DISH_HAS_ORDERS"

        # Chặn xóa danh mục có món đã phát sinh đơn -> 409 CATEGORY_HAS_ORDERED_DISHES
        del_cat_resp = client.delete(
            f"/api/v1/menu/admin/categories/{cat_id}", headers=mgr_hdr
        )
        assert del_cat_resp.status_code == 409
        assert del_cat_resp.json()["code"] == "CATEGORY_HAS_ORDERED_DISHES"

        # Quản lý vẫn có thể chuyển món sang Ngừng bán để ẩn ngay khỏi khách
        stop_resp = client.patch(
            f"/api/v1/menu/admin/dishes/{dish_id}",
            headers=mgr_hdr,
            json={"status": "discontinued"},
        )
        assert stop_resp.status_code == 200
        assert client.get("/api/v1/menu/dishes").json()["total_dishes"] == 0
    finally:
        app.dependency_overrides.clear()


def test_us12_status_rbac_price_history_and_block_unavailable_selection(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        mgr_hdr, staff_hdr, cust_hdr = _create_users(session_factory)

        cat_id = client.post(
            "/api/v1/menu/admin/categories",
            headers=mgr_hdr,
            json={"name": "Món chính"},
        ).json()["category"]["id"]

        dish_available_id = client.post(
            "/api/v1/menu/admin/dishes",
            headers=mgr_hdr,
            json={
                "category_id": cat_id,
                "name": "Bò cuốn lá lốt",
                "code": "VP-US12-1",
                "price_vnd": 185000,
                "status": "available",
            },
        ).json()["dish"]["id"]

        dish_second_id = client.post(
            "/api/v1/menu/admin/dishes",
            headers=mgr_hdr,
            json={
                "category_id": cat_id,
                "name": "Cơm chiên trái thơm",
                "code": "VP-US12-2",
                "price_vnd": 125000,
                "status": "available",
            },
        ).json()["dish"]["id"]

        # 1. Khách hàng không được truy cập /admin/dishes hoặc đổi trạng thái -> 403
        assert (
            client.get("/api/v1/menu/admin/dishes", headers=cust_hdr).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/menu/admin/dishes/{dish_available_id}/status",
                headers=cust_hdr,
                json={"status": "out_of_stock"},
            ).status_code
            == 403
        )

        # 2. Nhân viên xem được danh sách vận hành và chuyển Đang bán <-> Tạm hết
        assert (
            client.get("/api/v1/menu/admin/dishes", headers=staff_hdr).status_code
            == 200
        )
        to_out = client.patch(
            f"/api/v1/menu/admin/dishes/{dish_available_id}/status",
            headers=staff_hdr,
            json={"status": "out_of_stock"},
        )
        assert to_out.status_code == 200
        assert to_out.json()["dish"]["status"] == "out_of_stock"
        assert to_out.json()["dish"]["status_label"] == "Tạm hết"

        # 3. Nhân viên KHÔNG được chuyển sang Ngừng bán -> 403
        staff_discontinue = client.patch(
            f"/api/v1/menu/admin/dishes/{dish_available_id}/status",
            headers=staff_hdr,
            json={"status": "discontinued"},
        )
        assert staff_discontinue.status_code == 403
        assert staff_discontinue.json()["code"] == "STAFF_STATUS_FORBIDDEN"

        # 4. Món Tạm hết KHÔNG thể thêm vào đơn mới -> 409 DISH_UNAVAILABLE_FOR_ORDER
        blocked_out = client.post(
            "/api/v1/menu/validate-selection",
            json={"items": [{"dish_id": dish_available_id, "quantity": 2}]},
        )
        assert blocked_out.status_code == 409
        assert blocked_out.json()["code"] == "DISH_UNAVAILABLE_FOR_ORDER"
        assert blocked_out.json()["unavailable_items"][0]["status"] == "out_of_stock"

        # 5. Quản lý chuyển món thứ 2 sang Ngừng bán -> ẩn khỏi khách & chặn thêm vào đơn mới
        mgr_discontinue = client.patch(
            f"/api/v1/menu/admin/dishes/{dish_second_id}/status",
            headers=mgr_hdr,
            json={"status": "discontinued"},
        )
        assert mgr_discontinue.status_code == 200
        assert mgr_discontinue.json()["dish"]["status_label"] == "Ngừng bán"

        # Nhân viên không thể tự mở bán lại món đang Ngừng bán -> 403
        staff_reopen = client.patch(
            f"/api/v1/menu/admin/dishes/{dish_second_id}/status",
            headers=staff_hdr,
            json={"status": "available"},
        )
        assert staff_reopen.status_code == 403

        blocked_stopped = client.post(
            "/api/v1/menu/validate-selection",
            json={"items": [{"dish_id": dish_second_id, "quantity": 1}]},
        )
        assert blocked_stopped.status_code == 409
        assert blocked_stopped.json()["unavailable_items"][0]["status"] == "discontinued"

        # Mở lại món 1 sang Đang bán -> kiểm chứng validate-selection hợp lệ (200)
        reopen_ok = client.patch(
            f"/api/v1/menu/admin/dishes/{dish_available_id}/status",
            headers=staff_hdr,
            json={"status": "available"},
        )
        assert reopen_ok.status_code == 200

        # 6. Quản lý đổi giá 2 lần -> lưu lịch sử đầy đủ người sửa, thời điểm, giá cũ, giá mới
        p1 = client.patch(
            f"/api/v1/menu/admin/dishes/{dish_available_id}/price",
            headers=mgr_hdr,
            json={"price_vnd": 195000},
        )
        assert p1.status_code == 200
        assert p1.json()["dish"]["price_vnd"] == 195000

        p2 = client.patch(
            f"/api/v1/menu/admin/dishes/{dish_available_id}/price",
            headers=mgr_hdr,
            json={"price_vnd": 205000},
        )
        assert p2.status_code == 200

        # Nhân viên không được sửa giá -> 403
        assert (
            client.patch(
                f"/api/v1/menu/admin/dishes/{dish_available_id}/price",
                headers=staff_hdr,
                json={"price_vnd": 150000},
            ).status_code
            == 403
        )

        hist_resp = client.get(
            f"/api/v1/menu/admin/dishes/{dish_available_id}/price-history",
            headers=mgr_hdr,
        )
        assert hist_resp.status_code == 200
        hist_items = hist_resp.json()["items"]
        assert len(hist_items) == 2
        assert hist_items[0]["old_price_vnd"] == 195000
        assert hist_items[0]["new_price_vnd"] == 205000
        assert hist_items[0]["price_diff_vnd"] == 10000
        assert hist_items[0]["changed_by_name"] == "Quản lý Thực đơn"
        assert hist_items[0]["changed_at"] is not None
        assert hist_items[1]["old_price_vnd"] == 185000
        assert hist_items[1]["new_price_vnd"] == 195000

        all_hist = client.get(
            "/api/v1/menu/admin/price-history", headers=mgr_hdr
        )
        assert all_hist.status_code == 200
        assert all_hist.json()["total"] == 2

        valid_sel = client.post(
            "/api/v1/menu/validate-selection",
            json={"items": [{"dish_id": dish_available_id, "quantity": 2}]},
        )
        assert valid_sel.status_code == 200
        assert valid_sel.json()["valid"] is True
        assert valid_sel.json()["subtotal_vnd"] == 410000
    finally:
        app.dependency_overrides.clear()
