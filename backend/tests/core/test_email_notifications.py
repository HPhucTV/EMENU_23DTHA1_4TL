"""Kiểm thử tự động cho US-27 (MC-37): Email xác nhận & hủy đặt chỗ, retry tối đa 3 lần & log trạng thái (FR-10)."""

from datetime import datetime, time, timedelta
import hashlib
import hmac
from pathlib import Path
import secrets
from urllib.parse import urlencode

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import build_engine, get_db
from app.core.scheduler import run_notification_dispatch_job
from app.core.security import create_access_token, hash_password
from app.core.timezone import VN_TZ, now_gmt7
from app.main import app
from app.models.core_models import (
    Area,
    BusinessConfig,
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
from app.services import email_service
from app.services.notification_service import dispatch_single_notification

BACKEND_DIR = Path(__file__).resolve().parents[2]
TEST_TMN_CODE = "VUONPHOTST"
TEST_HASH_SECRET = "TESTVNPAYSECRETKEYUS27EMAILVERIFY2026"


def _sign_vnpay_params(params: dict[str, str]) -> dict[str, str]:
    filtered = {
        k: str(v)
        for k, v in params.items()
        if k not in ("vnp_SecureHash", "vnp_SecureHashType") and str(v) != ""
    }
    hash_data = urlencode(sorted(filtered.items()))
    secure_hash = hmac.new(
        TEST_HASH_SECRET.encode("utf-8"),
        hash_data.encode("utf-8"),
        hashlib.sha512,
    ).hexdigest()
    return {**filtered, "vnp_SecureHash": secure_hash}


def _setup_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    email_provider: str = "console",
) -> tuple[TestClient, sessionmaker[Session]]:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("EMAIL_PROVIDER", email_provider)
    monkeypatch.setenv("VNPAY_TMN_CODE", TEST_TMN_CODE)
    monkeypatch.setenv("VNPAY_HASH_SECRET", TEST_HASH_SECRET)
    get_settings.cache_clear()
    email_service.clear_dev_outbox()

    db_file = tmp_path / "us27_email.db"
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


def _teardown_env() -> None:
    app.dependency_overrides.clear()
    email_service.clear_dev_outbox()
    get_settings.cache_clear()


def _auth_header(user_id: int, role: str) -> dict[str, str]:
    bundle = create_access_token(user_id=user_id, role=role)
    return {"Authorization": f"Bearer {bundle.access_token}"}


def _seed_world(db: Session) -> dict[str, int]:
    ephemeral_hash = hash_password(secrets.token_urlsafe(12))

    c1 = User(
        full_name="Nguyễn Minh Khang",
        email="khang.us27@vuonpho.vn",
        phone="0907770001",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    c2 = User(
        full_name="Trần Thảo Vy",
        email="vy.us27@vuonpho.vn",
        phone="0907770002",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    staff = User(
        full_name="Lễ tân Vườn Phố",
        email="staff.us27@vuonpho.vn",
        phone="0907770008",
        password_hash=ephemeral_hash,
        role="staff",
        email_verified=True,
        is_active=True,
    )
    manager = User(
        full_name="Quản lý Vườn Phố",
        email="mgr.us27@vuonpho.vn",
        phone="0907770009",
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

    table = DiningTable(
        area_id=area.id, code="SV-04", capacity=4, can_combine=True, status="active"
    )
    db.add(table)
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
        "table": table.id,
        "dish": dish.id,
    }


def test_confirmation_email_sent_on_vnpay_callback_with_required_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cọc thành công (callback VNPay) tự gửi email chứa mã đặt chỗ, giờ, bàn, món, cọc & chính sách hủy."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        now_vn = now_gmt7()
        target_date = (now_vn + timedelta(days=3)).date()
        start_at = datetime.combine(target_date, time(19, 0), tzinfo=VN_TZ)

        with session_factory() as db:
            ids = _seed_world(db)
            res = Reservation(
                code="VP-261222-EM01",
                user_id=ids["c1"],
                customer_name="Nguyễn Minh Khang",
                customer_phone="0907770001",
                customer_email="khang.us27@vuonpho.vn",
                table_id=ids["table"],
                start_at=start_at,
                end_at=start_at + timedelta(minutes=90),
                guest_count=4,
                status="pending_deposit",
                hold_expires_at=now_vn + timedelta(minutes=8),
                note="Bàn gần cây xanh",
                source="web",
                total_food_amount=370000,
                deposit_required=111000,
                deposit_paid=0,
                refund_amount=0,
                created_at=now_vn - timedelta(minutes=2),
                updated_at=now_vn - timedelta(minutes=2),
            )
            db.add(res)
            db.flush()
            db.add(
                ReservationItem(
                    reservation_id=res.id,
                    dish_id=ids["dish"],
                    quantity=2,
                    unit_price_locked=185000,
                    note="Ít cay",
                )
            )
            txn_ref = f"DEP{res.id}20261219130000AAA111"
            db.add(
                DepositTransaction(
                    reservation_id=res.id,
                    provider="vnpay",
                    txn_ref=txn_ref,
                    amount=111000,
                    txn_type="deposit",
                    status="pending",
                )
            )
            db.commit()
            res_id = res.id

        signed = _sign_vnpay_params(
            {
                "vnp_TmnCode": TEST_TMN_CODE,
                "vnp_Amount": "11100000",
                "vnp_TxnRef": txn_ref,
                "vnp_ResponseCode": "00",
                "vnp_TransactionStatus": "00",
                "vnp_TransactionNo": "99887766",
            }
        )
        resp = client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(signed)}")
        assert resp.status_code == 200
        assert resp.json()["RspCode"] == "00"

        # Kiểm tra hộp thư outbox có đúng 1 email xác nhận đầy đủ thông tin bắt buộc
        outbox = email_service.get_dev_outbox()
        assert len(outbox) == 1
        sent_mail = outbox[0]
        assert sent_mail.to_email == "khang.us27@vuonpho.vn"
        assert sent_mail.event_type == "deposit_confirmed"
        assert "VP-261222-EM01" in sent_mail.subject
        for expected in (
            "VP-261222-EM01",
            "19:00–20:30",
            "GMT+7",
            "Sân vườn",
            "SV-04",
            "Bò cuốn lá lốt nướng than",
            "111.000",
            "Hoàn 100%",
            "Hoàn 50%",
            "Không hoàn cọc",
        ):
            assert expected in sent_mail.text_body
            assert expected in sent_mail.html_body

        # Callback trùng (02) không gửi email lần 2
        dup_resp = client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(signed)}")
        assert dup_resp.json()["RspCode"] == "02"
        assert len(email_service.get_dev_outbox()) == 1

        # API chi tiết nhật ký thông báo trả đúng trạng thái sent
        logs_resp = client.get(
            f"/api/v1/reservations/{res_id}/notifications",
            headers=_auth_header(ids["c1"], "customer"),
        )
        assert logs_resp.status_code == 200
        logs_data = logs_resp.json()
        assert logs_data["total"] == 1
        assert logs_data["items"][0]["event_type"] == "deposit_confirmed"
        assert logs_data["items"][0]["status"] == "sent"
        assert logs_data["items"][0]["retry_count"] == 0
        assert logs_data["items"][0]["sent_at"] is not None
        assert logs_data["items"][0]["provider_message_id"].startswith("console-")
    finally:
        _teardown_env()


def test_cancellation_email_sent_on_cancel_with_refund_and_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hủy đơn Đã xác nhận tự gửi email hủy (có mã đơn, giờ, bàn, hoàn cọc & chính sách hủy) và bỏ qua nhắc lịch."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        now_vn = now_gmt7()
        target_date = (now_vn + timedelta(days=3)).date()
        start_at = datetime.combine(target_date, time(18, 30), tzinfo=VN_TZ)

        with session_factory() as db:
            ids = _seed_world(db)
            res = Reservation(
                code="VP-261222-CN01",
                user_id=ids["c1"],
                customer_name="Nguyễn Minh Khang",
                customer_phone="0907770001",
                customer_email="khang.us27@vuonpho.vn",
                table_id=ids["table"],
                start_at=start_at,
                end_at=start_at + timedelta(minutes=90),
                guest_count=4,
                status="confirmed",
                total_food_amount=550000,
                deposit_required=165000,
                deposit_paid=165000,
                refund_amount=0,
                created_at=now_vn - timedelta(hours=2),
                updated_at=now_vn - timedelta(hours=2),
            )
            db.add(res)
            db.flush()
            db.add(
                Notification(
                    reservation_id=res.id,
                    channel="email",
                    recipient="khang.us27@vuonpho.vn",
                    event_type="reminder_24h",
                    status="pending",
                    scheduled_at=start_at - timedelta(hours=24),
                )
            )
            db.commit()
            res_id = res.id

        cancel_resp = client.post(
            f"/api/v1/reservations/{res_id}/cancel",
            headers=_auth_header(ids["c1"], "customer"),
            json={"reason": "Gia đình đổi lịch sang tuần sau"},
        )
        assert cancel_resp.status_code == 200
        refund_ref = cancel_resp.json()["refund_request"]["txn_ref"]

        outbox = email_service.get_dev_outbox()
        by_type = {m.event_type: m for m in outbox}
        assert "reservation_cancelled" in by_type
        assert "refund_notice" in by_type
        assert "reminder_24h" not in by_type

        cancel_mail = by_type["reservation_cancelled"]
        for expected in (
            "VP-261222-CN01",
            "18:30–20:00",
            "Sân vườn",
            "SV-04",
            "Gia đình đổi lịch sang tuần sau",
            "165.000",
            refund_ref,
            "Hoàn 100%",
            "Hoàn 50%",
            "Không hoàn cọc",
        ):
            assert expected in cancel_mail.text_body
            assert expected in cancel_mail.html_body

        with session_factory() as db:
            rows = list(
                db.scalars(
                    select(Notification).where(Notification.reservation_id == res_id)
                ).all()
            )
            status_map = {r.event_type: r.status for r in rows}
            assert status_map["reservation_cancelled"] == "sent"
            assert status_map["refund_notice"] == "sent"
            assert status_map["reminder_24h"] == "skipped"
    finally:
        _teardown_env()


def test_email_retries_up_to_3_times_and_records_status_on_failure_and_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lỗi gửi thử lại tối đa 3 lần: thành công ở lần 3 ghi sent + retry_count=2; lỗi cả 3 ghi failed + retry_count=3; resend được."""
    client, session_factory = _setup_env(tmp_path, monkeypatch, email_provider="smtp")
    try:
        now_vn = now_gmt7()
        start_at = now_vn + timedelta(hours=48)

        with session_factory() as db:
            ids = _seed_world(db)
            res = Reservation(
                code="VP-261224-RT01",
                user_id=ids["c1"],
                customer_name="Nguyễn Minh Khang",
                customer_phone="0907770001",
                customer_email="khang.us27@vuonpho.vn",
                table_id=ids["table"],
                start_at=start_at,
                end_at=start_at + timedelta(minutes=90),
                guest_count=4,
                status="confirmed",
                deposit_required=150000,
                deposit_paid=150000,
                refund_amount=0,
            )
            db.add(res)
            db.flush()
            notif_transient = Notification(
                reservation_id=res.id,
                channel="email",
                recipient="khang.us27@vuonpho.vn",
                event_type="deposit_confirmed",
                status="pending",
                retry_count=0,
                scheduled_at=now_vn,
            )
            notif_permanent = Notification(
                reservation_id=res.id,
                channel="email",
                recipient="khang.us27@vuonpho.vn",
                event_type="reservation_cancelled",
                status="pending",
                retry_count=0,
                scheduled_at=now_vn,
            )
            db.add_all([notif_transient, notif_permanent])
            db.commit()
            transient_id = notif_transient.id
            permanent_id = notif_permanent.id
            res_id = res.id

        # 1. Lỗi tạm thời 2 lần đầu, thành công ở lần thứ 3
        transient_calls = {"count": 0}

        def _flaky_smtp(_msg: email_service.OutboxEmail) -> str:
            transient_calls["count"] += 1
            if transient_calls["count"] < 3:
                raise ConnectionError("SMTP tạm thời không phản hồi")
            return "<smtp-ok-attempt3@vuonpho.vn>"

        monkeypatch.setattr(email_service, "_send_via_smtp", _flaky_smtp)
        with session_factory() as db:
            item_ok = dispatch_single_notification(
                db, transient_id, retry_backoff_seconds=0.0
            )
            assert transient_calls["count"] == 3
            assert item_ok.status == "sent"
            assert item_ok.retry_count == 2
            assert item_ok.provider_message_id == "<smtp-ok-attempt3@vuonpho.vn>"
            assert item_ok.error_message is None
            assert item_ok.sent_at is not None

        # 2. Lỗi liên tục cả 3 lần -> dừng đúng 3 lần, status=failed, retry_count=3, lưu error_message & audit log
        permanent_calls = {"count": 0}

        def _always_fail_smtp(_msg: email_service.OutboxEmail) -> str:
            permanent_calls["count"] += 1
            raise TimeoutError("SMTP timeout 504")

        monkeypatch.setattr(email_service, "_send_via_smtp", _always_fail_smtp)
        with session_factory() as db:
            item_fail = dispatch_single_notification(
                db, permanent_id, retry_backoff_seconds=0.0
            )
            assert permanent_calls["count"] == 3
            assert item_fail.status == "failed"
            assert item_fail.retry_count == 3
            assert item_fail.sent_at is None
            assert item_fail.error_message is not None
            assert "SMTP timeout 504" in item_fail.error_message

            # Chạy dispatch lần nữa KHÔNG thử lần thứ 4 khi đã đạt giới hạn 3 lần
            dispatch_single_notification(db, permanent_id, retry_backoff_seconds=0.0)
            assert permanent_calls["count"] == 3

            audit_actions = set(
                db.scalars(
                    select(ReservationAuditLog.action).where(
                        ReservationAuditLog.reservation_id == res_id
                    )
                ).all()
            )
            assert {"notification_email_sent", "notification_email_failed"}.issubset(
                audit_actions
            )

        # 3. Sau khi khắc phục SMTP, Nhân viên/Quản lý gọi API /resend -> gửi thành công
        monkeypatch.setattr(
            email_service,
            "_send_via_smtp",
            lambda _msg: "<smtp-resent-ok@vuonpho.vn>",
        )
        resend_resp = client.post(
            f"/api/v1/notifications/{permanent_id}/resend",
            headers=_auth_header(ids["manager"], "manager"),
        )
        assert resend_resp.status_code == 200
        resent = resend_resp.json()
        assert resent["status"] == "sent"
        assert resent["retry_count"] == 0
        assert resent["provider_message_id"] == "<smtp-resent-ok@vuonpho.vn>"
    finally:
        _teardown_env()


def test_notification_endpoints_rbac_scheduler_and_openapi(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Kiểm tra RBAC (401/403 + audit log), tác vụ nền APScheduler và OpenAPI không trùng operationId."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        now_vn = now_gmt7()
        with session_factory() as db:
            ids = _seed_world(db)
            res = Reservation(
                code="VP-261226-RB01",
                user_id=ids["c1"],
                customer_name="Nguyễn Minh Khang",
                customer_phone="0907770001",
                customer_email="khang.us27@vuonpho.vn",
                table_id=ids["table"],
                start_at=now_vn + timedelta(hours=36),
                end_at=now_vn + timedelta(hours=37, minutes=30),
                guest_count=2,
                status="confirmed",
                deposit_required=100000,
                deposit_paid=100000,
                refund_amount=0,
            )
            db.add(res)
            db.flush()
            notif = Notification(
                reservation_id=res.id,
                channel="email",
                recipient="khang.us27@vuonpho.vn",
                event_type="deposit_confirmed",
                status="pending",
                retry_count=0,
                scheduled_at=now_vn - timedelta(seconds=5),
            )
            db.add(notif)
            db.commit()
            res_id = res.id
            notif_id = notif.id

        # Chưa đăng nhập -> 401
        assert (
            client.get(f"/api/v1/reservations/{res_id}/notifications").status_code
            == 401
        )
        assert client.post("/api/v1/notifications/dispatch").status_code == 401

        headers_c1 = _auth_header(ids["c1"], "customer")
        headers_c2 = _auth_header(ids["c2"], "customer")
        headers_staff = _auth_header(ids["staff"], "staff")

        # Khách khác không xem được log thông báo của c1 (403 + audit log)
        assert (
            client.get(
                f"/api/v1/reservations/{res_id}/notifications", headers=headers_c2
            ).status_code
            == 403
        )
        # Khách hàng không gọi được /dispatch hay /resend
        assert (
            client.post("/api/v1/notifications/dispatch", headers=headers_c1).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/notifications/{notif_id}/resend", headers=headers_c1
            ).status_code
            == 403
        )

        # Chủ đơn & nhân viên xem được
        assert (
            client.get(
                f"/api/v1/reservations/{res_id}/notifications", headers=headers_c1
            ).status_code
            == 200
        )
        assert (
            client.get(
                f"/api/v1/reservations/{res_id}/notifications", headers=headers_staff
            ).status_code
            == 200
        )

        # Tác vụ nền APScheduler quét và gửi thành công thông báo đang pending
        sent_by_job = run_notification_dispatch_job(session_factory=session_factory)
        assert sent_by_job == 1

        # Gọi lại /dispatch khi hàng đợi rỗng -> processed=0
        empty_dispatch = client.post(
            "/api/v1/notifications/dispatch", headers=headers_staff
        )
        assert empty_dispatch.status_code == 200
        assert empty_dispatch.json()["processed_count"] == 0

        # Kiểm tra audit log rbac_access_denied
        with session_factory() as db:
            denied = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res_id,
                    ReservationAuditLog.action == "rbac_access_denied",
                )
            ).all()
            assert len(denied) >= 1

        # OpenAPI không trùng operationId
        schema = client.get("/openapi.json").json()
        op_ids: list[str] = []
        for path_item in schema["paths"].values():
            for method_obj in path_item.values():
                if isinstance(method_obj, dict) and "operationId" in method_obj:
                    op_ids.append(method_obj["operationId"])
        assert len(op_ids) == len(set(op_ids))
    finally:
        _teardown_env()


def test_emails_reflect_dynamic_cancellation_policy_from_business_configs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Email xác nhận, hủy và hoàn cọc đọc động refund_full_hours & refund_half_hours từ business_configs (US-20)."""
    _, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        now_vn = now_gmt7()
        start_at = now_vn + timedelta(hours=60)

        with session_factory() as db:
            ids = _seed_world(db)
            db.add_all(
                [
                    BusinessConfig(key="refund_full_hours", value=48),
                    BusinessConfig(key="refund_half_hours", value=6),
                ]
            )
            res = Reservation(
                code="VP-261227-CFG1",
                user_id=ids["c1"],
                customer_name="Nguyễn Minh Khang",
                customer_phone="0907770001",
                customer_email="khang.us27@vuonpho.vn",
                table_id=ids["table"],
                start_at=start_at,
                end_at=start_at + timedelta(minutes=90),
                guest_count=4,
                status="cancelled",
                cancelled_at=now_vn,
                cancel_reason="Thay đổi lịch",
                deposit_required=200000,
                deposit_paid=200000,
                refund_amount=200000,
            )
            db.add(res)
            db.flush()

            notifs = [
                Notification(
                    reservation_id=res.id,
                    channel="email",
                    recipient="khang.us27@vuonpho.vn",
                    event_type=ev,
                    status="pending",
                    retry_count=0,
                    scheduled_at=now_vn,
                )
                for ev in (
                    "deposit_confirmed",
                    "reservation_cancelled",
                    "refund_notice",
                )
            ]
            db.add_all(notifs)
            db.commit()
            notif_ids = [n.id for n in notifs]

        with session_factory() as db:
            for nid in notif_ids:
                item = dispatch_single_notification(db, nid)
                assert item.status == "sent"

        outbox = email_service.get_dev_outbox()
        assert len(outbox) == 3
        for mail in outbox:
            for expected in (
                "Trước giờ hẹn từ 48 giờ",
                "Từ 6 đến dưới 48 giờ trước giờ hẹn",
                "Dưới 6 giờ hoặc không đến",
            ):
                assert expected in mail.text_body
                assert expected in mail.html_body
            assert "Trước giờ hẹn từ 24 giờ" not in mail.text_body
            assert "Dưới 2 giờ" not in mail.text_body
    finally:
        _teardown_env()
