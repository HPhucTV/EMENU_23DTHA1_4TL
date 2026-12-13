"""Kiểm thử tự động cho US-20 (MC-30): Cấu hình tham số nghiệp vụ động, RBAC, audit log & tính bất biến với đơn cũ."""

from collections.abc import Iterator
from contextlib import contextmanager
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
    BusinessConfig,
    Category,
    DiningTable,
    Dish,
    ReservationAuditLog,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]


@contextmanager
def _test_env(tmp_path: Path) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    db_file = tmp_path / "us20_configs.db"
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
    try:
        yield TestClient(app), session_factory
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(user_id=user.id, role=user.role).access_token
    return {"Authorization": f"Bearer {token}"}


def _seed_roles(db: Session) -> dict[str, User]:
    hashed = hash_password(secrets.token_urlsafe(12))
    customer = User(
        full_name="Khách Hàng Config",
        email="cust.us20@vuonpho.vn",
        phone="0904440001",
        password_hash=hashed,
        role="customer",
        is_active=True,
        email_verified=True,
    )
    staff = User(
        full_name="Nhân Viên Config",
        email="staff.us20@vuonpho.vn",
        phone="0904440002",
        password_hash=hashed,
        role="staff",
        is_active=True,
        email_verified=True,
    )
    manager = User(
        full_name="Quản Lý Config",
        email="mgr.us20@vuonpho.vn",
        phone="0904440003",
        password_hash=hashed,
        role="manager",
        is_active=True,
        email_verified=True,
    )
    db.add_all([customer, staff, manager])
    db.commit()
    for user in (customer, staff, manager):
        db.refresh(user)
    return {"customer": customer, "staff": staff, "manager": manager}


def test_public_configs_returns_srs_defaults_without_auth(tmp_path: Path) -> None:
    with _test_env(tmp_path) as (client, _):
        resp = client.get("/api/v1/configs/public")
        assert resp.status_code == 200
        body = resp.json()
        assert body["timezone"] == "Asia/Ho_Chi_Minh"
        assert body["currency"] == "VND"
        assert body["opening_hour"] == "10:00"
        assert body["closing_hour"] == "22:00"
        assert body["slot_step_minutes"] == 30
        assert body["serving_duration_minutes"] == 90
        assert body["temp_hold_minutes"] == 10
        assert body["deposit_percent_with_food"] == 30
        assert body["deposit_min_per_guest_vnd"] == 50000
        assert body["refund_full_hours"] == 24
        assert body["refund_half_hours"] == 2


def test_configs_rbac_blocks_anonymous_customer_staff_with_audit_log(
    tmp_path: Path,
) -> None:
    with _test_env(tmp_path) as (client, session_factory):
        with session_factory() as db:
            roles = _seed_roles(db)

        assert client.get("/api/v1/configs").status_code == 401
        assert client.put("/api/v1/configs", json={"temp_hold_minutes": 12}).status_code == 401

        for role_key in ("customer", "staff"):
            headers = _auth_header(roles[role_key])
            r_get = client.get("/api/v1/configs", headers=headers)
            assert r_get.status_code == 403
            assert r_get.json()["detail"]["code"] == "FORBIDDEN"

            r_put = client.put(
                "/api/v1/configs",
                headers=headers,
                json={"temp_hold_minutes": 12},
            )
            assert r_put.status_code == 403
            assert r_put.json()["detail"]["code"] == "FORBIDDEN"

            r_reset = client.post("/api/v1/configs/reset-defaults", headers=headers)
            assert r_reset.status_code == 403

            r_logs = client.get("/api/v1/configs/audit-logs", headers=headers)
            assert r_logs.status_code == 403

        with session_factory() as db:
            denied_logs = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.action == "rbac_access_denied"
                )
            ).all()
            assert len(denied_logs) == 8


def test_manager_get_update_audit_and_reset_business_configs(tmp_path: Path) -> None:
    with _test_env(tmp_path) as (client, session_factory):
        with session_factory() as db:
            roles = _seed_roles(db)
        mgr_headers = _auth_header(roles["manager"])

        initial = client.get("/api/v1/configs", headers=mgr_headers)
        assert initial.status_code == 200
        init_body = initial.json()
        assert len(init_body["items"]) == 19
        assert len(init_body["groups"]) == 4
        assert init_body["values"]["timezone"] == "Asia/Ho_Chi_Minh"
        assert init_body["values"]["sms_reminder_2h_enabled"] is False

        update_resp = client.put(
            "/api/v1/configs",
            headers=mgr_headers,
            json={
                "opening_hour": "09:30",
                "closing_hour": "22:30",
                "slot_step_minutes": 15,
                "serving_duration_minutes": 120,
                "temp_hold_minutes": 15,
                "deposit_percent_with_food": 40,
                "deposit_min_per_guest_vnd": 80000,
                "refund_full_hours": 36,
                "refund_half_hours": 4,
                "reminder_first_hours": 18,
                "reminder_second_hours": 3,
                "sms_reminder_2h_enabled": True,
                "noshow_grace_minutes": 20,
                "reason": "Điều chỉnh chính sách dịp cuối tuần",
            },
        )
        assert update_resp.status_code == 200
        upd_body = update_resp.json()
        assert len(upd_body["updated_keys"]) == 13
        assert upd_body["config"]["values"]["opening_hour"] == "09:30"
        assert upd_body["config"]["values"]["sms_reminder_2h_enabled"] is True

        with session_factory() as db:
            row = db.get(BusinessConfig, "deposit_percent_with_food")
            assert row is not None
            assert row.value == 40
            assert row.updated_by == roles["manager"].id

        logs_resp = client.get("/api/v1/configs/audit-logs", headers=mgr_headers)
        assert logs_resp.status_code == 200
        logs_body = logs_resp.json()
        assert logs_body["total"] == 1
        assert logs_body["items"][0]["action"] == "business_config_updated"
        assert logs_body["items"][0]["actor_name"] == "Quản Lý Config"
        assert logs_body["items"][0]["old_value"]["deposit_percent_with_food"] == 30
        assert logs_body["items"][0]["new_value"]["deposit_percent_with_food"] == 40
        assert logs_body["items"][0]["reason"] == "Điều chỉnh chính sách dịp cuối tuần"

        pub_resp = client.get("/api/v1/configs/public")
        assert pub_resp.status_code == 200
        assert pub_resp.json()["deposit_percent_with_food"] == 40
        assert pub_resp.json()["serving_duration_minutes"] == 120

        reset_resp = client.post(
            "/api/v1/configs/reset-defaults",
            headers=mgr_headers,
            json={"reason": "Khôi phục chuẩn SRS sau sự kiện"},
        )
        assert reset_resp.status_code == 200
        reset_body = reset_resp.json()
        assert len(reset_body["updated_keys"]) == 13
        assert reset_body["config"]["values"]["opening_hour"] == "10:00"
        assert reset_body["config"]["values"]["deposit_percent_with_food"] == 30
        assert reset_body["config"]["values"]["sms_reminder_2h_enabled"] is False

        logs_after = client.get("/api/v1/configs/audit-logs", headers=mgr_headers).json()
        assert logs_after["total"] == 2
        assert logs_after["items"][0]["action"] == "business_config_reset"


def test_config_validation_rejects_invalid_and_cross_field_violations(
    tmp_path: Path,
) -> None:
    with _test_env(tmp_path) as (client, session_factory):
        with session_factory() as db:
            roles = _seed_roles(db)
        mgr_headers = _auth_header(roles["manager"])

        bad_cases = [
            {"opening_hour": "22:00", "closing_hour": "10:00"},
            {
                "opening_hour": "10:00",
                "closing_hour": "11:00",
                "serving_duration_minutes": 90,
            },
            {"refund_full_hours": 12, "refund_half_hours": 12},
            {"reminder_first_hours": 4, "reminder_second_hours": 6},
            {"slot_step_minutes": 25},
            {"max_quantity_per_dish": 25},
            {"deposit_min_per_guest_vnd": -5000},
            {"timezone": "UTC"},
        ]
        for payload in bad_cases:
            res = client.put("/api/v1/configs", headers=mgr_headers, json=payload)
            assert res.status_code == 422, f"Expected 422 for {payload}, got {res.status_code}"

        empty_res = client.put("/api/v1/configs", headers=mgr_headers, json={})
        assert empty_res.status_code == 422
        assert empty_res.json()["detail"]["code"] == "NO_CONFIG_CHANGES"


def test_config_changes_are_non_retroactive_for_existing_reservations(
    tmp_path: Path,
) -> None:
    with _test_env(tmp_path) as (client, session_factory):
        with session_factory() as db:
            roles = _seed_roles(db)
            area = Area(code="KV-TT", name="Tầng trệt", sort_order=1, is_active=True)
            db.add(area)
            db.flush()

            table1 = DiningTable(
                area_id=area.id, code="TT-03", capacity=4, can_combine=True, status="active"
            )
            table2 = DiningTable(
                area_id=area.id, code="TT-04", capacity=4, can_combine=True, status="active"
            )
            cat = Category(name="Món chính", sort_order=1, is_deleted=False)
            db.add_all([table1, table2, cat])
            db.flush()

            dish = Dish(
                category_id=cat.id,
                code="VP-MC01",
                name="Bò cuốn lá lốt",
                price=200_000,
                status="available",
                is_deleted=False,
            )
            db.add(dish)
            db.commit()
            dish_id = dish.id
            cust_headers = _auth_header(roles["customer"])
            mgr_headers = _auth_header(roles["manager"])

        target_day = (now_gmt7().date() + timedelta(days=3)).isoformat()

        # 1. Tạo & chốt đơn #1 theo cấu hình mặc định (lượt 90p, giữ chỗ 10p, cọc 30%)
        hold1_resp = client.post(
            "/api/v1/reservations",
            headers=cust_headers,
            json={
                "date": target_day,
                "time": "18:00",
                "guests": 4,
            },
        )
        assert hold1_resp.status_code == 201
        res1 = hold1_resp.json()["reservation"]
        res1_id = res1["id"]
        assert res1["serving_duration_minutes"] == 90
        assert res1["temp_hold_minutes"] == 10

        add1_resp = client.post(
            f"/api/v1/reservations/{res1_id}/items",
            headers=cust_headers,
            json={"dish_id": dish_id, "quantity": 1},
        )
        assert add1_resp.status_code == 201

        conf1_resp = client.post(
            f"/api/v1/reservations/{res1_id}/confirm-preorder",
            headers=cust_headers,
            json={"accept_cancellation_policy": True},
        )
        assert conf1_resp.status_code == 200
        conf1 = conf1_resp.json()
        assert conf1["deposit_required"] == 60_000  # 30% of 200,000

        # 2. Quản lý đổi cấu hình: lượt 120p, giữ chỗ 15p, cọc 50%
        upd_resp = client.put(
            "/api/v1/configs",
            headers=mgr_headers,
            json={
                "serving_duration_minutes": 120,
                "temp_hold_minutes": 15,
                "deposit_percent_with_food": 50,
                "deposit_min_per_guest_vnd": 100_000,
            },
        )
        assert upd_resp.status_code == 200

        # 3. Đơn #1 vẫn giữ nguyên tham số cũ đã chốt (non-retroactive)
        detail1 = client.get(
            f"/api/v1/reservations/{res1_id}", headers=cust_headers
        ).json()
        assert detail1["serving_duration_minutes"] == 90
        assert detail1["temp_hold_minutes"] == 10
        assert detail1["deposit_required"] == 60_000

        sum1 = client.get(
            f"/api/v1/reservations/{res1_id}/summary", headers=cust_headers
        ).json()
        assert sum1["deposit_required"] == 60_000
        assert sum1["end_at"] == res1["end_at"]
        assert sum1["hold_expires_at"] == res1["hold_expires_at"]

        # 4. Đơn #2 tạo mới sau thời điểm lưu áp dụng cấu hình mới (120p, giữ 15p, cọc 50%)
        hold2_resp = client.post(
            "/api/v1/reservations",
            headers=cust_headers,
            json={
                "date": target_day,
                "time": "18:00",
                "guests": 4,
            },
        )
        assert hold2_resp.status_code == 201
        res2 = hold2_resp.json()["reservation"]
        res2_id = res2["id"]
        assert res2["serving_duration_minutes"] == 120
        assert res2["temp_hold_minutes"] == 15

        add2_resp = client.post(
            f"/api/v1/reservations/{res2_id}/items",
            headers=cust_headers,
            json={"dish_id": dish_id, "quantity": 1},
        )
        assert add2_resp.status_code == 201
        assert add2_resp.json()["deposit_required"] == 100_000  # 50% of 200,000

        # Kiểm tra thêm quy đổi múi giờ VN_TZ trên start_at/end_at
        start_dt = datetime.fromisoformat(res1["start_at"]).astimezone(VN_TZ)
        end_dt = datetime.fromisoformat(res1["end_at"]).astimezone(VN_TZ)
        assert int((end_dt - start_dt).total_seconds() // 60) == 90
