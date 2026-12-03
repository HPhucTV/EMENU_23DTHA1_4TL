"""Kiểm thử tự động cho US-09 (MC-19): Xem thực đơn công khai theo danh mục (FR-02)."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import build_engine, get_db
from app.main import app
from app.models.core_models import Category, Dish
from scripts.seed_core import SAMPLE_CATEGORIES, SAMPLE_DISHES, seed_menu_data

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_test_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us09_public_menu.db"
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


def test_guest_can_view_menu_by_category_in_vnd_and_hides_discontinued(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        with session_factory() as db:
            cat_main = Category(
                name="Món chính",
                description="Các món chính đậm vị Việt.",
                sort_order=1,
            )
            cat_seafood = Category(
                name="Hải sản",
                description="Hải sản tươi sống.",
                sort_order=2,
            )
            cat_deleted = Category(
                name="Danh mục ẩn",
                description="Đã xóa mềm.",
                sort_order=3,
                is_deleted=True,
            )
            db.add_all([cat_main, cat_seafood, cat_deleted])
            db.flush()

            db.add_all(
                [
                    Dish(
                        category_id=cat_main.id,
                        code="VP-01",
                        name="Bò cuốn lá lốt",
                        description="Bò nướng thơm lá lốt.",
                        price=185000,
                        image_url="https://example.com/bo-la-lot.jpg",
                        tags=["Đặc sản", "Bán chạy"],
                        status="available",
                    ),
                    Dish(
                        category_id=cat_seafood.id,
                        code="VP-02",
                        name="Tôm càng xanh nướng",
                        description="Nướng muối ớt xiêm.",
                        price=320000,
                        image_url="https://example.com/tom-cang.jpg",
                        tags=["Hải sản"],
                        status="out_of_stock",
                    ),
                    Dish(
                        category_id=cat_main.id,
                        code="VP-03",
                        name="Món ngừng bán",
                        description="Không được hiển thị cho khách.",
                        price=150000,
                        tags=[],
                        status="discontinued",
                    ),
                    Dish(
                        category_id=cat_main.id,
                        code="VP-04",
                        name="Món xóa mềm",
                        description="Đã xóa mềm.",
                        price=120000,
                        tags=[],
                        status="available",
                        is_deleted=True,
                    ),
                    Dish(
                        category_id=cat_deleted.id,
                        code="VP-05",
                        name="Món trong danh mục ẩn",
                        description="Thuộc danh mục xóa mềm.",
                        price=110000,
                        tags=[],
                        status="available",
                    ),
                ]
            )
            db.commit()

        # 1. Khách vãng lai (không gửi Authorization) gọi /api/v1/menu/categories
        cat_resp = client.get("/api/v1/menu/categories")
        assert cat_resp.status_code == 200
        cat_payload = cat_resp.json()
        assert cat_payload["currency"] == "VND"
        assert cat_payload["total_categories"] == 2
        assert [c["name"] for c in cat_payload["items"]] == ["Món chính", "Hải sản"]
        assert cat_payload["items"][0]["dish_count"] == 1
        assert cat_payload["items"][0]["available_count"] == 1
        assert cat_payload["items"][1]["out_of_stock_count"] == 1

        # 2. Khách vãng lai gọi /api/v1/menu/dishes
        menu_resp = client.get("/api/v1/menu/dishes")
        assert menu_resp.status_code == 200
        payload = menu_resp.json()
        assert payload["currency"] == "VND"
        assert payload["total_dishes"] == 2
        assert payload["available_dishes"] == 1
        assert payload["out_of_stock_dishes"] == 1

        names = [item["name"] for item in payload["items"]]
        assert names == ["Bò cuốn lá lốt", "Tôm càng xanh nướng"]

        available_item = payload["items"][0]
        assert available_item["price_vnd"] == 185000
        assert available_item["price_formatted"] == "185.000 ₫"
        assert available_item["status"] == "available"
        assert available_item["status_label"] == "Đang bán"
        assert available_item["can_add_to_order"] is True

        out_item = payload["items"][1]
        assert out_item["price_vnd"] == 320000
        assert out_item["price_formatted"] == "320.000 ₫"
        assert out_item["status"] == "out_of_stock"
        assert out_item["status_label"] == "Tạm hết"
        assert out_item["can_add_to_order"] is False
    finally:
        app.dependency_overrides.clear()


def test_filter_public_menu_by_category_and_dish_detail_guard(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        with session_factory() as db:
            cat_veg = Category(name="Món chay", sort_order=1)
            cat_deleted = Category(name="Đã ẩn", sort_order=2, is_deleted=True)
            db.add_all([cat_veg, cat_deleted])
            db.flush()

            dish_ok = Dish(
                category_id=cat_veg.id,
                code="CH-01",
                name="Nấm kho tiêu",
                description="Đậm đà vị tiêu xanh.",
                price=95000,
                tags=["Chay"],
                status="available",
            )
            dish_out = Dish(
                category_id=cat_veg.id,
                code="CH-02",
                name="Đậu hũ sốt nấm",
                description="Thanh đạm.",
                price=105000,
                tags=["Chay"],
                status="out_of_stock",
            )
            dish_stopped = Dish(
                category_id=cat_veg.id,
                code="CH-03",
                name="Món đã ngưng",
                price=99000,
                tags=["Chay"],
                status="discontinued",
            )
            db.add_all([dish_ok, dish_out, dish_stopped])
            db.commit()
            cat_veg_id = cat_veg.id
            cat_deleted_id = cat_deleted.id
            dish_ok_id = dish_ok.id
            dish_out_id = dish_out.id
            dish_stopped_id = dish_stopped.id

        filtered = client.get(f"/api/v1/menu/dishes?category_id={cat_veg_id}")
        assert filtered.status_code == 200
        filtered_data = filtered.json()
        assert filtered_data["selected_category_id"] == cat_veg_id
        assert filtered_data["total_dishes"] == 2
        assert [d["code"] for d in filtered_data["items"]] == ["CH-01", "CH-02"]

        deleted_cat_resp = client.get(
            f"/api/v1/menu/dishes?category_id={cat_deleted_id}"
        )
        assert deleted_cat_resp.status_code == 404
        assert deleted_cat_resp.json()["code"] == "CATEGORY_NOT_FOUND"

        missing_cat_resp = client.get("/api/v1/menu/dishes?category_id=99999")
        assert missing_cat_resp.status_code == 404

        detail_ok = client.get(f"/api/v1/menu/dishes/{dish_ok_id}")
        assert detail_ok.status_code == 200
        assert detail_ok.json()["can_add_to_order"] is True

        detail_out = client.get(f"/api/v1/menu/dishes/{dish_out_id}")
        assert detail_out.status_code == 200
        assert detail_out.json()["status_label"] == "Tạm hết"
        assert detail_out.json()["can_add_to_order"] is False

        detail_stopped = client.get(f"/api/v1/menu/dishes/{dish_stopped_id}")
        assert detail_stopped.status_code == 404
        assert detail_stopped.json()["code"] == "DISH_NOT_FOUND"
    finally:
        app.dependency_overrides.clear()


def test_seed_core_menu_is_idempotent_and_feeds_public_menu(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        with session_factory() as db:
            first_run = seed_menu_data(db)
            second_run = seed_menu_data(db)

            assert first_run.categories_created == len(SAMPLE_CATEGORIES)
            assert first_run.dishes_created == len(SAMPLE_DISHES)
            assert second_run.categories_created == 0
            assert second_run.dishes_created == 0

            total_dishes_in_db = db.scalar(select(func.count(Dish.id)))
            assert total_dishes_in_db == len(SAMPLE_DISHES)

        resp = client.get("/api/v1/menu/dishes")
        assert resp.status_code == 200
        data = resp.json()
        expected_visible = sum(
            1
            for d in SAMPLE_DISHES
            if d["status"] in ("available", "out_of_stock")
        )
        assert data["total_dishes"] == expected_visible
        assert data["out_of_stock_dishes"] >= 1
        assert all(item["code"] != "VP-OLD01" for item in data["items"])
    finally:
        app.dependency_overrides.clear()


def test_search_and_filter_dishes_by_keyword_price_range_and_tag(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        with session_factory() as db:
            seed_menu_data(db)

        # 1. Tìm kiếm theo từ khóa không dấu tiếng Việt
        kw_resp = client.get("/api/v1/menu/dishes", params={"q": "bo cuon"})
        assert kw_resp.status_code == 200
        kw_data = kw_resp.json()
        assert kw_data["total_dishes"] == 1
        assert kw_data["items"][0]["code"] == "VP-MC01"
        assert kw_data["applied_filters"]["q"] == "bo cuon"
        assert kw_data["applied_filters"]["active_filter_count"] == 1
        assert len(kw_data["available_tags"]) >= 5

        # 2. Lọc theo nhãn món (Chay)
        tag_resp = client.get("/api/v1/menu/dishes", params={"tag": "chay"})
        assert tag_resp.status_code == 200
        tag_data = tag_resp.json()
        assert tag_data["total_dishes"] >= 3
        assert all(
            any("chay" in t.lower() for t in item["tags"])
            for item in tag_data["items"]
        )

        # 3. Lọc theo khoảng giá bao gồm đúng mốc biên (145.000 - 185.000 VNĐ) kết hợp nhãn Đặc sản
        combo_resp = client.get(
            "/api/v1/menu/dishes",
            params={
                "min_price": 145000,
                "max_price": 185000,
                "tag": "Đặc sản",
            },
        )
        assert combo_resp.status_code == 200
        combo_data = combo_resp.json()
        combo_codes = {item["code"] for item in combo_data["items"]}
        assert {"VP-KV01", "VP-MC01"}.issubset(combo_codes)
        assert all(
            145000 <= item["price_vnd"] <= 185000 for item in combo_data["items"]
        )
        assert combo_data["applied_filters"]["active_filter_count"] == 2

        # 4. Khoảng giá ngược (min_price > max_price) trả về 400 INVALID_PRICE_RANGE
        invalid_range_resp = client.get(
            "/api/v1/menu/dishes",
            params={"min_price": 250000, "max_price": 100000},
        )
        assert invalid_range_resp.status_code == 400
        assert invalid_range_resp.json()["code"] == "INVALID_PRICE_RANGE"

        # 5. Không có kết quả khớp bộ lọc
        empty_resp = client.get(
            "/api/v1/menu/dishes",
            params={"q": "sushi ca hoi", "tag": "Chay"},
        )
        assert empty_resp.status_code == 200
        empty_data = empty_resp.json()
        assert empty_data["total_dishes"] == 0
        assert empty_data["items"] == []
        assert empty_data["applied_filters"]["active_filter_count"] == 2
    finally:
        app.dependency_overrides.clear()
