"""Kiểm thử tự động cho US-13 (MC-23): Quản lý khu vực & bàn, mã bàn duy nhất, ngưng sử dụng & chặn xóa/ngưng bàn có đơn tương lai (FR-04)."""

from datetime import timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import build_engine, get_db
from app.core.security import create_access_token, hash_password
from app.core.timezone import now_gmt7
from app.main import app
from app.models.core_models import Area, DiningTable, Reservation, User
from scripts.seed_core import SAMPLE_AREAS, SAMPLE_TABLES, seed_areas_and_tables

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _sample_cred(tag: str) -> str:
    return f"TableAdmin_{tag}_2026"


def _setup_test_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us13_areas_tables.db"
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


def _create_role_headers(
    session_factory: sessionmaker[Session],
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    hashed = hash_password(_sample_cred("Role"))
    with session_factory() as db:
        manager = User(
            full_name="Quản lý Sơ đồ",
            email="ql_table@vuonpho.vn",
            phone="0903000001",
            password_hash=hashed,
            role="manager",
            is_active=True,
            email_verified=True,
        )
        staff = User(
            full_name="Nhân viên Lễ tân",
            email="nv_table@vuonpho.vn",
            phone="0903000002",
            password_hash=hashed,
            role="staff",
            is_active=True,
            email_verified=True,
        )
        customer = User(
            full_name="Khách hàng Test",
            email="kh_table@vuonpho.vn",
            phone="0903000003",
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


def test_area_and_table_crud_unique_code_bookable_and_rbac(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        mgr_hdr, staff_hdr, cust_hdr = _create_role_headers(session_factory)

        # RBAC: Khách hàng bị chặn 403; Nhân viên chỉ xem, không được tạo/sửa/xóa
        assert (
            client.get("/api/v1/tables/areas", headers=cust_hdr).status_code
            == 403
        )
        assert (
            client.get("/api/v1/tables", headers=staff_hdr).status_code == 200
        )
        assert (
            client.post(
                "/api/v1/tables/areas",
                headers=staff_hdr,
                json={"name": "Sân vườn"},
            ).status_code
            == 403
        )

        # 1. Quản lý tạo khu vực mới
        area_resp = client.post(
            "/api/v1/tables/areas",
            headers=mgr_hdr,
            json={
                "name": "Sân vườn",
                "code": "SV",
                "description": "Không gian thoáng mát nhiều cây xanh.",
                "sort_order": 1,
            },
        )
        assert area_resp.status_code == 201
        area_id = area_resp.json()["area"]["id"]

        # 2. Thêm bàn mới (mã, số chỗ, khu vực, có thể ghép)
        tbl_resp = client.post(
            "/api/v1/tables",
            headers=mgr_hdr,
            json={
                "area_id": area_id,
                "code": "sv-01",
                "capacity": 4,
                "can_combine": True,
                "status": "active",
            },
        )
        assert tbl_resp.status_code == 201
        tbl_data = tbl_resp.json()["table"]
        assert tbl_data["code"] == "SV-01"
        assert tbl_data["capacity"] == 4
        assert tbl_data["can_combine"] is True
        assert tbl_data["can_accept_new_orders"] is True
        table_id = tbl_data["id"]

        # 3. Chặn mã bàn trùng (không phân biệt hoa/thường) -> 409 DUPLICATE_TABLE_CODE
        dup_resp = client.post(
            "/api/v1/tables",
            headers=mgr_hdr,
            json={
                "area_id": area_id,
                "code": "SV-01",
                "capacity": 6,
                "can_combine": False,
            },
        )
        assert dup_resp.status_code == 409
        assert dup_resp.json()["code"] == "DUPLICATE_TABLE_CODE"

        # 4. Validate sức chứa >= 1 -> 422
        bad_cap = client.post(
            "/api/v1/tables",
            headers=mgr_hdr,
            json={
                "area_id": area_id,
                "code": "SV-02",
                "capacity": 0,
                "can_combine": False,
            },
        )
        assert bad_cap.status_code == 422

        # 5. Chuyển bàn sang Ngưng sử dụng -> không nhận đơn mới
        inact_resp = client.patch(
            f"/api/v1/tables/{table_id}",
            headers=mgr_hdr,
            json={"capacity": 6, "status": "inactive"},
        )
        assert inact_resp.status_code == 200
        assert inact_resp.json()["table"]["status"] == "inactive"
        assert inact_resp.json()["table"]["status_label"] == "Ngưng sử dụng"
        assert inact_resp.json()["table"]["can_accept_new_orders"] is False

        bookable_resp = client.get(f"/api/v1/tables/{table_id}/bookable-check")
        assert bookable_resp.status_code == 200
        assert bookable_resp.json()["bookable"] is False
        assert bookable_resp.json()["code"] == "TABLE_INACTIVE"

        # 6. Xóa mềm bàn chưa có đơn & khôi phục
        del_resp = client.delete(f"/api/v1/tables/{table_id}", headers=mgr_hdr)
        assert del_resp.status_code == 200
        assert del_resp.json()["table"]["is_deleted"] is True

        with session_factory() as db:
            db_tbl = db.get(DiningTable, table_id)
            assert db_tbl is not None
            assert db_tbl.is_deleted is True

        rest_resp = client.patch(
            f"/api/v1/tables/{table_id}/restore", headers=mgr_hdr
        )
        assert rest_resp.status_code == 200
        assert rest_resp.json()["table"]["is_deleted"] is False
        assert rest_resp.json()["table"]["can_accept_new_orders"] is True
    finally:
        app.dependency_overrides.clear()


def test_block_deactivating_or_deleting_table_with_future_reservations(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        mgr_hdr, _, _ = _create_role_headers(session_factory)

        with session_factory() as db:
            area = Area(code="SV", name="Sân vườn", sort_order=1, is_active=True)
            db.add(area)
            db.flush()

            future_tbl = DiningTable(
                area_id=area.id,
                code="SV-01",
                capacity=4,
                can_combine=True,
                status="active",
            )
            past_tbl = DiningTable(
                area_id=area.id,
                code="SV-02",
                capacity=4,
                can_combine=False,
                status="active",
            )
            db.add_all([future_tbl, past_tbl])
            db.flush()

            future_start = now_gmt7() + timedelta(hours=4)
            past_start = now_gmt7() - timedelta(days=2)
            db.add_all(
                [
                    Reservation(
                        code="VP-FUTURE-001",
                        customer_name="Khách tương lai",
                        customer_phone="0908111222",
                        table_id=future_tbl.id,
                        start_at=future_start,
                        end_at=future_start + timedelta(minutes=90),
                        guest_count=4,
                        status="confirmed",
                    ),
                    Reservation(
                        code="VP-PAST-001",
                        customer_name="Khách đã xong",
                        customer_phone="0908333444",
                        table_id=past_tbl.id,
                        start_at=past_start,
                        end_at=past_start + timedelta(minutes=90),
                        guest_count=2,
                        status="completed",
                    ),
                ]
            )
            db.commit()
            area_id = area.id
            future_tbl_id = future_tbl.id
            past_tbl_id = past_tbl.id

        # 1. Chặn chuyển Ngưng sử dụng bàn đang có đơn tương lai -> 409
        block_inact = client.patch(
            f"/api/v1/tables/{future_tbl_id}",
            headers=mgr_hdr,
            json={"status": "inactive"},
        )
        assert block_inact.status_code == 409
        assert block_inact.json()["code"] == "TABLE_HAS_FUTURE_RESERVATIONS"

        # 2. Chặn xóa bàn đang có đơn tương lai -> 409
        block_del = client.delete(
            f"/api/v1/tables/{future_tbl_id}", headers=mgr_hdr
        )
        assert block_del.status_code == 409
        assert block_del.json()["code"] == "TABLE_HAS_FUTURE_RESERVATIONS"

        # 3. Chặn ngưng khu vực có bàn mang đơn tương lai -> 409
        block_area = client.patch(
            f"/api/v1/tables/areas/{area_id}",
            headers=mgr_hdr,
            json={"is_active": False},
        )
        assert block_area.status_code == 409
        assert block_area.json()["code"] == "AREA_HAS_FUTURE_RESERVATIONS"

        # 4. Bàn chỉ có đơn quá khứ: được phép chuyển Ngưng sử dụng, nhưng vẫn chặn xóa để giữ lịch sử
        ok_inact_past = client.patch(
            f"/api/v1/tables/{past_tbl_id}",
            headers=mgr_hdr,
            json={"status": "inactive"},
        )
        assert ok_inact_past.status_code == 200
        assert ok_inact_past.json()["table"]["status"] == "inactive"

        block_del_past = client.delete(
            f"/api/v1/tables/{past_tbl_id}", headers=mgr_hdr
        )
        assert block_del_past.status_code == 409
        assert block_del_past.json()["code"] == "TABLE_HAS_RESERVATIONS"
    finally:
        app.dependency_overrides.clear()


def test_seed_areas_and_tables_is_idempotent(tmp_path: Path) -> None:
    _, session_factory = _setup_test_env(tmp_path)
    try:
        with session_factory() as db:
            first = seed_areas_and_tables(db)
            second = seed_areas_and_tables(db)

            assert first.areas_created == len(SAMPLE_AREAS)
            assert first.tables_created == len(SAMPLE_TABLES)
            assert second.areas_created == 0
            assert second.tables_created == 0
            assert db.scalar(select(func.count(Area.id))) == len(SAMPLE_AREAS)
            assert db.scalar(select(func.count(DiningTable.id))) == len(
                SAMPLE_TABLES
            )
    finally:
        app.dependency_overrides.clear()


def test_us14_area_layout_drag_drop_save_and_staff_readonly_rbac(
    tmp_path: Path,
) -> None:
    client, session_factory = _setup_test_env(tmp_path)
    try:
        mgr_hdr, staff_hdr, cust_hdr = _create_role_headers(session_factory)

        area_sv_id = client.post(
            "/api/v1/tables/areas",
            headers=mgr_hdr,
            json={"name": "Sân vườn", "code": "SV", "sort_order": 1},
        ).json()["area"]["id"]
        area_t1_id = client.post(
            "/api/v1/tables/areas",
            headers=mgr_hdr,
            json={"name": "Tầng trệt", "code": "T1", "sort_order": 2},
        ).json()["area"]["id"]

        sv01_id = client.post(
            "/api/v1/tables",
            headers=mgr_hdr,
            json={"area_id": area_sv_id, "code": "SV-01", "capacity": 4},
        ).json()["table"]["id"]
        sv02_id = client.post(
            "/api/v1/tables",
            headers=mgr_hdr,
            json={"area_id": area_sv_id, "code": "SV-02", "capacity": 6},
        ).json()["table"]["id"]
        t101_id = client.post(
            "/api/v1/tables",
            headers=mgr_hdr,
            json={"area_id": area_t1_id, "code": "T1-01", "capacity": 4},
        ).json()["table"]["id"]

        # 1. Khách hàng bị chặn 403; Nhân viên chỉ xem được layout, không được lưu sửa (403)
        assert (
            client.get(
                f"/api/v1/tables/areas/{area_sv_id}/layout", headers=cust_hdr
            ).status_code
            == 403
        )
        staff_view = client.get(
            f"/api/v1/tables/areas/{area_sv_id}/layout", headers=staff_hdr
        )
        assert staff_view.status_code == 200
        assert staff_view.json()["total_tables"] == 2

        staff_edit = client.put(
            f"/api/v1/tables/areas/{area_sv_id}/layout",
            headers=staff_hdr,
            json={"positions": [{"table_id": sv01_id, "pos_x": 150, "pos_y": 120}]},
        )
        assert staff_edit.status_code == 403

        # 2. Chặn gửi bàn thuộc khu vực khác vào layout Sân vườn -> 400 TABLE_NOT_IN_AREA
        wrong_area = client.put(
            f"/api/v1/tables/areas/{area_sv_id}/layout",
            headers=mgr_hdr,
            json={"positions": [{"table_id": t101_id, "pos_x": 100, "pos_y": 100}]},
        )
        assert wrong_area.status_code == 400
        assert wrong_area.json()["code"] == "TABLE_NOT_IN_AREA"

        # 3. Quản lý lưu vị trí mới sau kéo thả -> phản ánh chính xác khi Nhân viên xem lại
        save_resp = client.put(
            f"/api/v1/tables/areas/{area_sv_id}/layout",
            headers=mgr_hdr,
            json={
                "positions": [
                    {"table_id": sv01_id, "pos_x": 140.0, "pos_y": 110.0},
                    {"table_id": sv02_id, "pos_x": 420.0, "pos_y": 260.0},
                ]
            },
        )
        assert save_resp.status_code == 200
        assert save_resp.json()["updated_count"] == 2

        reloaded = client.get(
            f"/api/v1/tables/areas/{area_sv_id}/layout", headers=staff_hdr
        ).json()
        by_code = {item["code"]: item for item in reloaded["items"]}
        assert by_code["SV-01"]["pos_x"] == 140.0
        assert by_code["SV-01"]["pos_y"] == 110.0
        assert by_code["SV-02"]["pos_x"] == 420.0
        assert by_code["SV-02"]["pos_y"] == 260.0
    finally:
        app.dependency_overrides.clear()
