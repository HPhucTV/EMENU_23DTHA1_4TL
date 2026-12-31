"""Kiểm thử tự động cho US-36 (MC-46): Báo cáo đơn, tỷ lệ hủy/không đến, doanh thu cọc & đặt ngoài giờ (FR-12)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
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
    Reservation,
    ReservationAuditLog,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _setup_env(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session]]:
    db_file = tmp_path / "us36_reports.db"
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


def _seed_users_and_tables(db: Session) -> dict[str, int]:
    pw = hash_password(secrets.token_urlsafe(12))
    customer = User(
        full_name="Khách hàng Báo cáo",
        email="cust.us36@vuonpho.vn",
        phone="0903600001",
        password_hash=pw,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    staff = User(
        full_name="Nhân viên Báo cáo",
        email="staff.us36@vuonpho.vn",
        phone="0903600002",
        password_hash=pw,
        role="staff",
        email_verified=True,
        is_active=True,
    )
    manager = User(
        full_name="Quản lý Vườn Phố",
        email="mgr.us36@vuonpho.vn",
        phone="0903600009",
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

    tables_sv = [
        DiningTable(area_id=area_sv.id, code=f"SV-{i}", capacity=4, status="active")
        for i in range(1, 7)
    ]
    tables_vip = [
        DiningTable(area_id=area_vip.id, code=f"VIP-{i}", capacity=6, status="active")
        for i in range(1, 4)
    ]
    db.add_all([*tables_sv, *tables_vip])
    db.add_all(
        [
            BusinessConfig(key="opening_hour", value="10:00"),
            BusinessConfig(key="closing_hour", value="22:00"),
        ]
    )
    db.commit()

    return {
        "customer": customer.id,
        "staff": staff.id,
        "manager": manager.id,
        "area_sv": area_sv.id,
        "area_vip": area_vip.id,
        "t_sv1": tables_sv[0].id,
        "t_sv2": tables_sv[1].id,
        "t_sv3": tables_sv[2].id,
        "t_sv4": tables_sv[3].id,
        "t_sv5": tables_sv[4].id,
        "t_vip1": tables_vip[0].id,
        "t_vip2": tables_vip[1].id,
        "t_vip3": tables_vip[2].id,
    }


def _add_res(
    db: Session,
    *,
    user_id: int,
    table_id: int,
    code: str,
    status: str,
    start_at: datetime,
    created_at: datetime,
    source: str = "web",
    guest_count: int = 4,
    total_food_amount: int = 0,
    deposit_paid: int = 0,
    refund_amount: int = 0,
    refund_txn_status: str | None = None,
    hold_expires_at: datetime | None = None,
) -> int:
    res = Reservation(
        code=code,
        user_id=user_id,
        customer_name="Khách hàng Báo cáo",
        customer_phone="0903600001",
        customer_email="cust.us36@vuonpho.vn",
        table_id=table_id,
        guest_count=guest_count,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        status=status,
        hold_expires_at=hold_expires_at,
        source=source,
        total_food_amount=total_food_amount,
        deposit_required=max(deposit_paid, 100_000),
        deposit_paid=deposit_paid,
        refund_amount=refund_amount,
        created_at=created_at,
        updated_at=created_at,
    )
    db.add(res)
    db.flush()

    if deposit_paid > 0:
        db.add(
            DepositTransaction(
                reservation_id=res.id,
                provider="vnpay",
                txn_ref=f"DEP{res.id}{secrets.token_hex(3).upper()}",
                provider_txn_id=f"VNP{res.id}{secrets.token_hex(2).upper()}",
                amount=deposit_paid,
                txn_type="deposit",
                status="success",
                hmac_verified=True,
                response_code="00",
                created_at=created_at,
                processed_at=created_at,
            )
        )
    if refund_amount > 0 and refund_txn_status is not None:
        db.add(
            DepositTransaction(
                reservation_id=res.id,
                provider="vnpay",
                txn_ref=f"REF{res.id}{secrets.token_hex(3).upper()}",
                provider_txn_id=None,
                amount=refund_amount,
                txn_type="refund",
                status=refund_txn_status,
                hmac_verified=False,
                response_code=None,
                created_at=created_at,
                processed_at=created_at if refund_txn_status == "refunded" else None,
            )
        )
    return res.id


def test_operational_report_metrics_rates_deposits_and_off_hours(
    tmp_path: Path,
) -> None:
    """US-36 AC #1–#2: Đúng số đơn 7 trạng thái, tỷ lệ hủy, tỷ lệ no-show (qua giờ hẹn), cọc/hoàn cọc & ngoài giờ."""
    client, session_factory = _setup_env(tmp_path)
    try:
        now_vn = now_gmt7()
        day_past_1 = (now_vn - timedelta(days=3)).date()
        day_past_2 = (now_vn - timedelta(days=2)).date()
        day_future = (now_vn + timedelta(days=2)).date()

        with session_factory() as db:
            ids = _seed_users_and_tables(db)

            # 1. Hoàn thành (đã qua giờ, đặt trong giờ 14:30, web, SV) -> cọc 300k
            _add_res(
                db,
                user_id=ids["customer"],
                table_id=ids["t_sv1"],
                code="VP-RPT-01",
                status="completed",
                start_at=datetime.combine(day_past_1, time(19, 0), tzinfo=VN_TZ),
                created_at=datetime.combine(day_past_1, time(14, 30), tzinfo=VN_TZ),
                source="web",
                guest_count=4,
                total_food_amount=1_000_000,
                deposit_paid=300_000,
            )
            # 2. Hoàn thành (đã qua giờ, đặt NGOÀI GIỜ 23:15, chat, VIP) -> cọc 400k
            _add_res(
                db,
                user_id=ids["customer"],
                table_id=ids["t_vip1"],
                code="VP-RPT-02",
                status="completed",
                start_at=datetime.combine(day_past_1, time(18, 0), tzinfo=VN_TZ),
                created_at=datetime.combine(day_past_1, time(23, 15), tzinfo=VN_TZ),
                source="chat",
                guest_count=6,
                total_food_amount=1_200_000,
                deposit_paid=400_000,
            )
            # 3. Đã đến (đã qua giờ, đặt trong giờ 11:00, web, SV) -> cọc 200k
            _add_res(
                db,
                user_id=ids["customer"],
                table_id=ids["t_sv2"],
                code="VP-RPT-03",
                status="checked_in",
                start_at=datetime.combine(day_past_2, time(18, 30), tzinfo=VN_TZ),
                created_at=datetime.combine(day_past_2, time(11, 0), tzinfo=VN_TZ),
                source="web",
                guest_count=4,
                deposit_paid=200_000,
            )
            # 4. Không đến (No-show, đã qua giờ, đặt NGOÀI GIỜ 08:20, chat, SV) -> cọc 200k (0% hoàn)
            _add_res(
                db,
                user_id=ids["customer"],
                table_id=ids["t_sv3"],
                code="VP-RPT-04",
                status="no_show",
                start_at=datetime.combine(day_past_2, time(19, 0), tzinfo=VN_TZ),
                created_at=datetime.combine(day_past_2, time(8, 20), tzinfo=VN_TZ),
                source="chat",
                guest_count=4,
                deposit_paid=200_000,
            )
            # 5. Đã hủy (cọc 300k, đã hoàn 100% = 300k, đặt trong giờ 15:00, web, VIP)
            _add_res(
                db,
                user_id=ids["customer"],
                table_id=ids["t_vip2"],
                code="VP-RPT-05",
                status="cancelled",
                start_at=datetime.combine(day_past_2, time(19, 30), tzinfo=VN_TZ),
                created_at=datetime.combine(day_past_1, time(15, 0), tzinfo=VN_TZ),
                source="web",
                guest_count=4,
                deposit_paid=300_000,
                refund_amount=300_000,
                refund_txn_status="refunded",
            )
            # 6. Đã hủy (cọc 200k, chờ hoàn 50% = 100k, đặt NGOÀI GIỜ 22:00, phone, SV)
            _add_res(
                db,
                user_id=ids["customer"],
                table_id=ids["t_sv4"],
                code="VP-RPT-06",
                status="cancelled",
                start_at=datetime.combine(day_past_2, time(20, 0), tzinfo=VN_TZ),
                created_at=datetime.combine(day_past_1, time(22, 0), tzinfo=VN_TZ),
                source="phone",
                guest_count=2,
                deposit_paid=200_000,
                refund_amount=100_000,
                refund_txn_status="need_refund",
            )
            # 7. Đã xác nhận TRONG TƯƠNG LAI (KHÔNG tính vào mẫu số no-show vì chưa qua giờ hẹn!)
            _add_res(
                db,
                user_id=ids["customer"],
                table_id=ids["t_vip3"],
                code="VP-RPT-07",
                status="confirmed",
                start_at=datetime.combine(day_future, time(19, 0), tzinfo=VN_TZ),
                created_at=datetime.combine(day_past_2, time(16, 0), tzinfo=VN_TZ),
                source="web",
                guest_count=4,
                deposit_paid=250_000,
            )
            # 8. Hết hạn (chưa cọc, đặt trong giờ 13:00, web, SV)
            _add_res(
                db,
                user_id=ids["customer"],
                table_id=ids["t_sv5"],
                code="VP-RPT-08",
                status="expired",
                start_at=datetime.combine(day_past_1, time(20, 0), tzinfo=VN_TZ),
                created_at=datetime.combine(day_past_1, time(13, 0), tzinfo=VN_TZ),
                source="web",
                guest_count=2,
                deposit_paid=0,
            )
            db.commit()

        mgr_headers = _auth_header(ids["manager"], "manager")
        resp = client.get(
            "/api/v1/reports/overview",
            params={
                "date_from": day_past_1.isoformat(),
                "date_to": day_future.isoformat(),
            },
            headers=mgr_headers,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()

        assert data["has_data"] is True
        assert data["group_by"] == "day"
        assert data["opening_hour"] == "10:00"
        assert data["closing_hour"] == "22:00"

        summary = data["summary"]
        assert summary["total_reservations"] == 8
        assert summary["total_guests"] == 30
        assert summary["completed_count"] == 2
        # Tỷ lệ hủy = 2 / 8 = 25.0%
        assert summary["cancelled_count"] == 2
        assert summary["cancellation_rate_percent"] == 25.0
        # Tỷ lệ no-show = 1 (VP-RPT-04) / 4 (VP-RPT-01, 02, 03, 04 — loại bỏ VP-RPT-07 tương lai) = 25.0%
        assert summary["no_show_count"] == 1
        assert summary["no_show_denominator"] == 4
        assert summary["no_show_rate_percent"] == 25.0

        # Doanh thu cọc: 300k + 400k + 200k + 200k + 300k + 200k + 250k = 1.850.000
        assert summary["deposit_collected_vnd"] == 1_850_000
        # Hoàn cọc: 300k (refunded) + 100k (need_refund) = 400.000
        assert summary["refund_total_vnd"] == 400_000
        assert summary["refund_completed_vnd"] == 300_000
        assert summary["refund_pending_vnd"] == 100_000
        assert summary["net_deposit_vnd"] == 1_450_000
        assert summary["total_food_preorder_vnd"] == 2_200_000

        # Đặt ngoài giờ (< 10:00 hoặc >= 22:00): VP-RPT-02 (23:15), VP-RPT-04 (08:20), VP-RPT-06 (22:00) = 3/8 (37.5%)
        assert summary["off_hours_count"] == 3
        assert summary["in_hours_count"] == 5
        assert summary["off_hours_rate_percent"] == 37.5

        # Kiểm tra đủ 7 trạng thái trong status_breakdown
        by_status = {item["status"]: item for item in data["status_breakdown"]}
        assert len(by_status) == 7
        assert by_status["completed"]["count"] == 2
        assert by_status["confirmed"]["count"] == 1
        assert by_status["checked_in"]["count"] == 1
        assert by_status["cancelled"]["count"] == 2
        assert by_status["no_show"]["count"] == 1
        assert by_status["expired"]["count"] == 1
        assert by_status["pending_deposit"]["count"] == 0

        # Kiểm tra source_breakdown
        by_source = {item["source"]: item for item in data["source_breakdown"]}
        assert by_source["chat"]["total_count"] == 2
        assert by_source["chat"]["off_hours_count"] == 2
        assert by_source["chat"]["off_hours_rate_percent"] == 100.0
        assert by_source["phone"]["off_hours_count"] == 1

        # Tổng các kỳ trong time_series khớp summary
        assert sum(row["total_reservations"] for row in data["time_series"]) == 8
        assert sum(row["deposit_collected_vnd"] for row in data["time_series"]) == 1_850_000
        assert sum(row["refund_total_vnd"] for row in data["time_series"]) == 400_000

        # Lọc theo khu vực VIP -> chỉ 3 đơn (VP-RPT-02, 05, 07)
        vip_resp = client.get(
            "/api/v1/reports/overview",
            params={
                "date_from": day_past_1.isoformat(),
                "date_to": day_future.isoformat(),
                "area_id": ids["area_vip"],
            },
            headers=mgr_headers,
        )
        assert vip_resp.status_code == 200
        assert vip_resp.json()["summary"]["total_reservations"] == 3
        assert vip_resp.json()["area_name"] == "Phòng VIP"

        # Lọc theo nguồn chat -> 2 đơn
        chat_resp = client.get(
            "/api/v1/reports/overview",
            params={
                "date_from": day_past_1.isoformat(),
                "date_to": day_future.isoformat(),
                "source": "chat",
            },
            headers=mgr_headers,
        )
        assert chat_resp.status_code == 200
        assert chat_resp.json()["summary"]["total_reservations"] == 2
    finally:
        app.dependency_overrides.clear()


def test_operational_report_date_validation_grouping_and_empty_range(
    tmp_path: Path,
) -> None:
    """FR-12 Ngoại lệ: chặn khoảng thời gian > 1 năm, ngày đảo ngược, khu vực không tồn tại & thông báo khi rỗng."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_users_and_tables(db)

        mgr_headers = _auth_header(ids["manager"], "manager")

        # 1. Ngày bắt đầu > ngày kết thúc -> 400
        inv_resp = client.get(
            "/api/v1/reports/overview",
            params={"date_from": "2026-12-30", "date_to": "2026-12-01"},
            headers=mgr_headers,
        )
        assert inv_resp.status_code == 400
        assert inv_resp.json()["code"] == "INVALID_DATE_RANGE"

        # 2. Khoảng thời gian > 1 năm (> 365 ngày) -> 400 DATE_RANGE_TOO_WIDE
        wide_resp = client.get(
            "/api/v1/reports/overview",
            params={"date_from": "2025-01-01", "date_to": "2026-12-30"},
            headers=mgr_headers,
        )
        assert wide_resp.status_code == 400
        assert wide_resp.json()["code"] == "DATE_RANGE_TOO_WIDE"

        # 3. Khu vực không tồn tại -> 404
        bad_area = client.get(
            "/api/v1/reports/overview",
            params={
                "date_from": "2026-12-01",
                "date_to": "2026-12-30",
                "area_id": 99999,
            },
            headers=mgr_headers,
        )
        assert bad_area.status_code == 404

        # 4. Khoảng trống dữ liệu -> 200, has_data=False & empty_message rõ ràng
        empty_resp = client.get(
            "/api/v1/reports/overview",
            params={"date_from": "2026-01-01", "date_to": "2026-01-07"},
            headers=mgr_headers,
        )
        assert empty_resp.status_code == 200
        empty_data = empty_resp.json()
        assert empty_data["has_data"] is False
        assert empty_data["empty_message"] is not None
        assert empty_data["summary"]["total_reservations"] == 0
        assert empty_data["summary"]["cancellation_rate_percent"] == 0.0
        assert empty_data["summary"]["no_show_rate_percent"] == 0.0

        # 5. Tự động nhóm theo tuần (60 ngày) và theo tháng (200 ngày)
        week_resp = client.get(
            "/api/v1/reports/overview",
            params={"date_from": "2026-10-01", "date_to": "2026-11-30"},
            headers=mgr_headers,
        )
        assert week_resp.status_code == 200
        assert week_resp.json()["group_by"] == "week"

        month_resp = client.get(
            "/api/v1/reports/overview",
            params={"date_from": "2026-05-01", "date_to": "2026-12-30"},
            headers=mgr_headers,
        )
        assert month_resp.status_code == 200
        assert month_resp.json()["group_by"] == "month"
        assert len(month_resp.json()["time_series"]) == 8
    finally:
        app.dependency_overrides.clear()


def test_operational_report_manager_only_rbac_and_openapi(tmp_path: Path) -> None:
    """US-36 AC #3: Chỉ Quản lý được phép truy cập (Khách/NV trả 403 + ghi audit log rbac_access_denied)."""
    client, session_factory = _setup_env(tmp_path)
    try:
        with session_factory() as db:
            ids = _seed_users_and_tables(db)

        # Chưa đăng nhập -> 401
        r_unauth = client.get("/api/v1/reports/overview")
        assert r_unauth.status_code == 401

        # Khách hàng -> 403 + audit log
        r_cust = client.get(
            "/api/v1/reports/overview",
            headers=_auth_header(ids["customer"], "customer"),
        )
        assert r_cust.status_code == 403

        # Nhân viên -> 403 + audit log
        r_staff = client.get(
            "/api/v1/reports/overview",
            headers=_auth_header(ids["staff"], "staff"),
        )
        assert r_staff.status_code == 403

        with session_factory() as db:
            denied_logs = list(
                db.scalars(
                    select(ReservationAuditLog).where(
                        ReservationAuditLog.action == "rbac_access_denied"
                    )
                ).all()
            )
            assert len(denied_logs) == 2
            assert {log.actor_id for log in denied_logs} == {
                ids["customer"],
                ids["staff"],
            }

        # Quản lý -> 200
        r_mgr = client.get(
            "/api/v1/reports/overview",
            headers=_auth_header(ids["manager"], "manager"),
        )
        assert r_mgr.status_code == 200

        # OpenAPI có đường dẫn /api/v1/reports/overview
        openapi = client.get("/openapi.json").json()
        assert "/api/v1/reports/overview" in openapi["paths"]
    finally:
        app.dependency_overrides.clear()
