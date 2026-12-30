"""Kiểm thử tự động cho US-24 (MC-34): Đặt cọc — tạo giao dịch & chuyển cổng VNPay Sandbox (FR-07)."""

from __future__ import annotations

from datetime import timedelta
import hashlib
import hmac
from pathlib import Path
import secrets
from urllib.parse import parse_qsl, quote_plus, urlparse

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import build_engine, get_db
from app.core.security import create_access_token, hash_password
from app.core.timezone import now_gmt7
from app.main import app
from app.models.core_models import (
    Area,
    BusinessConfig,
    Category,
    DepositTransaction,
    DiningTable,
    Dish,
    Reservation,
    ReservationAuditLog,
    User,
)
from app.services.payment import (
    VNPayGateway,
    normalize_client_ip,
    sanitize_ascii_order_info,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]
TEST_TMN_CODE = "VP0TEST01"
TEST_HASH_SECRET = "TEST_" + secrets.token_hex(16)


def _setup_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    tmn_code: str = TEST_TMN_CODE,
    hash_secret: str = TEST_HASH_SECRET,
    payment_url: str = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
    return_url: str = "http://localhost:5173/payment/vnpay-return",
    auto_confirm_bypass: bool = False,
) -> tuple[TestClient, sessionmaker[Session]]:
    monkeypatch.setenv("PAYMENT_PROVIDER", "vnpay")
    monkeypatch.setenv(
        "PAYMENT_AUTO_CONFIRM_BYPASS", "true" if auto_confirm_bypass else "false"
    )
    monkeypatch.setenv("VNPAY_TMN_CODE", tmn_code)
    monkeypatch.setenv("VNPAY_HASH_SECRET", hash_secret)
    monkeypatch.setenv("VNPAY_PAYMENT_URL", payment_url)
    monkeypatch.setenv("VNPAY_RETURN_URL", return_url)
    get_settings.cache_clear()

    db_file = tmp_path / "us24_payments.db"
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
    get_settings.cache_clear()


def _auth_header(user_id: int, role: str) -> dict[str, str]:
    bundle = create_access_token(user_id=user_id, role=role)
    return {"Authorization": f"Bearer {bundle.access_token}"}


def _seed_us24_world(db: Session) -> dict[str, int]:
    ephemeral_hash = hash_password(secrets.token_urlsafe(12))

    c1 = User(
        full_name="Nguyễn Minh Khang",
        email="c1.us24@vuonpho.vn",
        phone="0904440001",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    c2 = User(
        full_name="Trần Thị Lan",
        email="c2.us24@vuonpho.vn",
        phone="0904440002",
        password_hash=ephemeral_hash,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    staff = User(
        full_name="Lê Văn Nhân Viên",
        email="staff.us24@vuonpho.vn",
        phone="0904440003",
        password_hash=ephemeral_hash,
        role="staff",
        email_verified=True,
        is_active=True,
    )
    manager = User(
        full_name="Quản lý Vườn Phố",
        email="mgr.us24@vuonpho.vn",
        phone="0904440009",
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

    tables = [
        DiningTable(area_id=area.id, code=f"SV-0{i}", capacity=4, status="active")
        for i in range(1, 6)
    ]
    db.add_all(tables)
    db.flush()

    cat = Category(name="Món Vườn Phố", sort_order=1)
    db.add(cat)
    db.flush()

    dishes = [
        Dish(category_id=cat.id, code="VP-MC01", name="Bò cuốn lá lốt", price=185000, status="available"),
        Dish(category_id=cat.id, code="VP-KV01", name="Gỏi ngó sen tôm thịt", price=145000, status="available"),
        Dish(category_id=cat.id, code="VP-MC02", name="Cơm chiên trái thơm", price=125000, status="available"),
        Dish(category_id=cat.id, code="VP-CH01", name="Nấm kho tiêu xanh", price=95000, status="available"),
    ]
    db.add_all(dishes)
    db.flush()

    now_vn = now_gmt7()
    start_at = now_vn + timedelta(days=3)

    res_food = Reservation(
        code="VP-US24-FOOD",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=tables[0].id,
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
        code="VP-US24-NOFOOD",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=tables[1].id,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        guest_count=4,
        status="pending_deposit",
        hold_expires_at=now_vn + timedelta(minutes=10),
        deposit_required=200000,
        created_at=now_vn,
        updated_at=now_vn,
    )
    res_expired = Reservation(
        code="VP-US24-EXP",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=tables[2].id,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        guest_count=2,
        status="pending_deposit",
        hold_expires_at=now_vn - timedelta(minutes=2),
        deposit_required=100000,
        created_at=now_vn - timedelta(minutes=12),
        updated_at=now_vn - timedelta(minutes=12),
    )
    res_confirmed = Reservation(
        code="VP-US24-CONF",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=tables[3].id,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        guest_count=2,
        status="confirmed",
        hold_expires_at=None,
        deposit_required=100000,
        deposit_paid=100000,
        created_at=now_vn,
        updated_at=now_vn,
    )
    res_cancelled = Reservation(
        code="VP-US24-CANC",
        user_id=c1.id,
        customer_name=c1.full_name,
        customer_phone=c1.phone,
        customer_email=c1.email,
        table_id=tables[4].id,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        guest_count=2,
        status="cancelled",
        hold_expires_at=None,
        deposit_required=100000,
        created_at=now_vn,
        updated_at=now_vn,
    )
    db.add_all([res_food, res_no_food, res_expired, res_confirmed, res_cancelled])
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
        "c2": c2.id,
        "staff": staff.id,
        "manager": manager.id,
        "d1": dishes[0].id,
        "d2": dishes[1].id,
        "d3": dishes[2].id,
        "d4": dishes[3].id,
        "res_food": res_food.id,
        "res_no_food": res_no_food.id,
        "res_expired": res_expired.id,
        "res_confirmed": res_confirmed.id,
        "res_cancelled": res_cancelled.id,
    }


def test_create_deposit_saves_pending_transaction_and_signs_vnpay_sandbox_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US-24 AC #1–#3: Lưu mã/số tiền/thời điểm/trạng thái pending & sinh URL VNPay Sandbox ký HMAC-SHA512."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        with session_factory() as db:
            ids = _seed_us24_world(db)

        c1_headers = {
            **_auth_header(ids["c1"], "customer"),
            "X-Forwarded-For": "203.162.4.191, 10.0.0.1",
        }
        rid = ids["res_food"]

        # 1. Thêm 4 món (tổng 550.000đ -> cọc 30% = 165.000đ) và chốt giá
        for key in ("d1", "d2", "d3", "d4"):
            r = client.post(
                f"/api/v1/reservations/{rid}/items",
                headers=c1_headers,
                json={"dish_id": ids[key], "quantity": 1},
            )
            assert r.status_code == 201

        confirm = client.post(
            f"/api/v1/reservations/{rid}/confirm-preorder",
            headers=c1_headers,
            json={"accepted_cancellation_policy": True},
        )
        assert confirm.status_code == 200

        # Quản lý đổi giá món & đổi % cọc sau khi khách đã chốt -> không ảnh hưởng giao dịch cọc của đơn cũ
        with session_factory() as db:
            dish = db.get(Dish, ids["d1"])
            assert dish is not None
            dish.price = 250000
            cfg_row = db.get(BusinessConfig, "deposit_percent_with_food")
            assert cfg_row is not None
            cfg_row.value = 50
            db.commit()

        # 2. Tạo giao dịch đặt cọc
        resp = client.post(
            "/api/v1/payments/create",
            headers=c1_headers,
            json={
                "reservation_id": rid,
                "accepted_cancellation_policy": True,
                "provider": "vnpay",
                "bank_code": "ncb",
                "locale": "vn",
            },
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["is_sandbox"] is True
        assert data["provider"] == "vnpay"
        assert data["reservation_status"] == "pending_deposit"
        assert data["remaining_seconds"] > 0

        txn = data["transaction"]
        assert txn["txn_ref"].startswith(f"DEP{rid}")
        assert txn["txn_ref"].isalnum()
        assert txn["amount"] == 165000
        assert txn["status"] == "pending"
        assert txn["status_label"] == "Chờ thanh toán"
        assert txn["txn_type"] == "deposit"
        assert txn["hmac_verified"] is False
        assert "+07:00" in txn["created_at"]

        # 3. Kiểm tra URL VNPay Sandbox & xác thực chữ ký HMAC-SHA512 độc lập
        parsed = urlparse(data["payment_url"])
        assert parsed.scheme == "https"
        assert parsed.hostname == "sandbox.vnpayment.vn"
        assert parsed.path == "/paymentv2/vpcpay.html"

        params = dict(parse_qsl(parsed.query, keep_blank_values=True))
        assert params["vnp_Version"] == "2.1.0"
        assert params["vnp_Command"] == "pay"
        assert params["vnp_TmnCode"] == TEST_TMN_CODE
        assert params["vnp_Amount"] == "16500000"  # 165.000 * 100
        assert params["vnp_CurrCode"] == "VND"
        assert params["vnp_TxnRef"] == txn["txn_ref"]
        assert params["vnp_BankCode"] == "NCB"
        assert params["vnp_IpAddr"] == "203.162.4.191"
        assert params["vnp_ReturnUrl"] == "http://localhost:5173/payment/vnpay-return"
        assert len(params["vnp_CreateDate"]) == 14
        assert len(params["vnp_ExpireDate"]) == 14
        assert params["vnp_ExpireDate"] > params["vnp_CreateDate"]
        assert params["vnp_OrderInfo"].isascii()

        received_hash = params["vnp_SecureHash"]
        hash_items = sorted(
            (k, v)
            for k, v in params.items()
            if k not in ("vnp_SecureHash", "vnp_SecureHashType")
        )
        hash_data = "&".join(f"{k}={quote_plus(v)}" for k, v in hash_items)
        expected_hash = hmac.new(
            TEST_HASH_SECRET.encode("utf-8"),
            hash_data.encode("utf-8"),
            hashlib.sha512,
        ).hexdigest()
        assert received_hash == expected_hash

        # Kiểm tra helper verify_callback (phát hiện giả mạo số tiền)
        gw = VNPayGateway(tmn_code=TEST_TMN_CODE, hash_secret=TEST_HASH_SECRET)
        assert gw.verify_callback(params).is_valid is True
        tampered = {**params, "vnp_Amount": "100000"}
        assert gw.verify_callback(tampered).is_valid is False

        # 4. Kiểm tra DB: bản ghi deposit_transactions & audit log không lộ secret/signature
        with session_factory() as db:
            db_res = db.get(Reservation, rid)
            assert db_res is not None
            assert db_res.status == "pending_deposit"
            assert db_res.deposit_paid == 0

            db_txn = db.scalar(
                select(DepositTransaction).where(
                    DepositTransaction.txn_ref == txn["txn_ref"]
                )
            )
            assert db_txn is not None
            assert db_txn.amount == 165000
            assert db_txn.status == "pending"
            assert db_txn.provider_txn_id is None
            assert db_txn.raw_callback_meta is None

            audit = db.scalar(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == rid,
                    ReservationAuditLog.action == "deposit_transaction_created",
                )
            )
            assert audit is not None
            audit_blob = f"{audit.old_value} {audit.new_value} {audit.reason}"
            assert TEST_HASH_SECRET not in audit_blob
            assert received_hash not in audit_blob
            assert audit.new_value["txn_ref"] == txn["txn_ref"]  # type: ignore[index]

        # 5. Gọi lại để thử thanh toán lần 2 -> sinh txn_ref mới duy nhất; tra cứu danh sách & chi tiết
        retry_resp = client.post(
            "/api/v1/payments/create",
            headers=_auth_header(ids["c1"], "customer"),
            json={"reservation_id": rid, "accepted_cancellation_policy": True},
        )
        assert retry_resp.status_code == 201
        retry_txn_ref = retry_resp.json()["transaction"]["txn_ref"]
        assert retry_txn_ref != txn["txn_ref"]

        list_resp = client.get(
            f"/api/v1/payments/reservations/{rid}/transactions",
            headers=_auth_header(ids["c1"], "customer"),
        )
        assert list_resp.status_code == 200
        assert list_resp.json()["total"] == 2
        assert list_resp.json()["items"][0]["txn_ref"] == retry_txn_ref

        detail_resp = client.get(
            f"/api/v1/payments/transactions/{txn['txn_ref']}",
            headers=_auth_header(ids["c1"], "customer"),
        )
        assert detail_resp.status_code == 200
        assert detail_resp.json()["amount"] == 165000

        # 6. Đơn không đặt món gọi thẳng /payments/create (chưa gọi /confirm-preorder) -> tự chốt & cọc 200.000đ
        no_food_resp = client.post(
            "/api/v1/payments/create",
            headers=_auth_header(ids["c1"], "customer"),
            json={
                "reservation_id": ids["res_no_food"],
                "accepted_cancellation_policy": True,
            },
        )
        assert no_food_resp.status_code == 201
        assert no_food_resp.json()["transaction"]["amount"] == 200000
    finally:
        _teardown_env()


def test_never_stores_card_data_and_rejects_card_or_amount_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US-24 AC #3 & NFR-02: Bảng DB không có cột thẻ; API từ chối trường thẻ & số tiền từ client."""
    # Kiểm tra schema ORM deposit_transactions không chứa bất kỳ cột thẻ/bảo mật nào
    column_names = {col.name.lower() for col in DepositTransaction.__table__.columns}
    forbidden_tokens = ("card", "pan", "cvv", "cvc", "expiry", "pin", "otp", "secret")
    for col in column_names:
        assert not any(tok in col for tok in forbidden_tokens), f"Cột cấm xuất hiện: {col}"

    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        with session_factory() as db:
            ids = _seed_us24_world(db)

        headers = _auth_header(ids["c1"], "customer")
        fake_card = "9704198526191432193"

        card_resp = client.post(
            "/api/v1/payments/create",
            headers=headers,
            json={
                "reservation_id": ids["res_no_food"],
                "accepted_cancellation_policy": True,
                "card_number": fake_card,
                "cvv": "123",
                "expiry_date": "07/29",
            },
        )
        assert card_resp.status_code == 422
        assert fake_card not in card_resp.text
        assert "không tiếp nhận" in card_resp.json()["detail"]["message"].lower()

        amount_resp = client.post(
            "/api/v1/payments/create",
            headers=headers,
            json={
                "reservation_id": ids["res_no_food"],
                "accepted_cancellation_policy": True,
                "amount": 1000,
            },
        )
        assert amount_resp.status_code == 422
        assert "không cho phép" in amount_resp.json()["detail"]["message"].lower()

        with session_factory() as db:
            txns = db.scalars(select(DepositTransaction)).all()
            assert txns == []
            logs = db.scalars(select(ReservationAuditLog)).all()
            assert all(fake_card not in str(log.new_value) for log in logs)
    finally:
        _teardown_env()


def test_policy_consent_rbac_and_reservation_state_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Kiểm tra đồng ý chính sách, RBAC chủ đơn/NV (403 + audit log), đơn hết hạn/đã xác nhận/món hết."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        with session_factory() as db:
            ids = _seed_us24_world(db)

        c1_h = _auth_header(ids["c1"], "customer")
        c2_h = _auth_header(ids["c2"], "customer")
        staff_h = _auth_header(ids["staff"], "staff")

        # Chưa đăng nhập -> 401
        unauth = client.post(
            "/api/v1/payments/create",
            json={"reservation_id": ids["res_no_food"], "accepted_cancellation_policy": True},
        )
        assert unauth.status_code == 401

        # Chưa đồng ý chính sách hủy -> 400 POLICY_NOT_ACCEPTED
        no_policy = client.post(
            "/api/v1/payments/create",
            headers=c1_h,
            json={"reservation_id": ids["res_no_food"], "accepted_cancellation_policy": False},
        )
        assert no_policy.status_code == 400
        assert no_policy.json()["code"] == "POLICY_NOT_ACCEPTED"

        # Khách khác & Nhân viên không được tạo giao dịch cọc thay chủ đơn -> 403 + audit log
        for actor_headers in (c2_h, staff_h):
            forbidden = client.post(
                "/api/v1/payments/create",
                headers=actor_headers,
                json={"reservation_id": ids["res_no_food"], "accepted_cancellation_policy": True},
            )
            assert forbidden.status_code == 403
            assert forbidden.json()["code"] == "FORBIDDEN"

        # Tạo 1 giao dịch hợp lệ để test quyền đọc
        ok = client.post(
            "/api/v1/payments/create",
            headers=c1_h,
            json={"reservation_id": ids["res_no_food"], "accepted_cancellation_policy": True},
        )
        assert ok.status_code == 201
        txn_ref = ok.json()["transaction"]["txn_ref"]

        # Khách khác bị chặn 403 khi xem DS & chi tiết; Nhân viên xem được 200
        assert (
            client.get(
                f"/api/v1/payments/reservations/{ids['res_no_food']}/transactions",
                headers=c2_h,
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/payments/transactions/{txn_ref}", headers=c2_h
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/payments/reservations/{ids['res_no_food']}/transactions",
                headers=staff_h,
            ).status_code
            == 200
        )
        assert (
            client.get(
                f"/api/v1/payments/transactions/{txn_ref}", headers=staff_h
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/api/v1/payments/transactions/NONEXISTENTREF", headers=c1_h
            ).status_code
            == 404
        )

        # Kiểm tra đã ghi audit log rbac_access_denied
        with session_factory() as db:
            denied_logs = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == ids["res_no_food"],
                    ReservationAuditLog.action == "rbac_access_denied",
                )
            ).all()
            assert len(denied_logs) >= 4

        # Đơn hết hạn giữ chỗ -> 409 RESERVATION_HOLD_EXPIRED và tự chuyển sang expired
        exp_resp = client.post(
            "/api/v1/payments/create",
            headers=c1_h,
            json={"reservation_id": ids["res_expired"], "accepted_cancellation_policy": True},
        )
        assert exp_resp.status_code == 409
        assert exp_resp.json()["code"] == "RESERVATION_HOLD_EXPIRED"
        with session_factory() as db:
            refreshed = db.get(Reservation, ids["res_expired"])
            assert refreshed is not None and refreshed.status == "expired"

        # Đơn đã xác nhận / đã hủy -> 409
        conf_resp = client.post(
            "/api/v1/payments/create",
            headers=c1_h,
            json={"reservation_id": ids["res_confirmed"], "accepted_cancellation_policy": True},
        )
        assert conf_resp.status_code == 409
        assert conf_resp.json()["code"] == "RESERVATION_ALREADY_CONFIRMED"

        canc_resp = client.post(
            "/api/v1/payments/create",
            headers=c1_h,
            json={"reservation_id": ids["res_cancelled"], "accepted_cancellation_policy": True},
        )
        assert canc_resp.status_code == 409
        assert canc_resp.json()["code"] == "RESERVATION_NOT_PAYABLE"

        # Món chuyển sang tạm hết sau khi thêm -> 409 DISH_UNAVAILABLE_FOR_ORDER
        add_r = client.post(
            f"/api/v1/reservations/{ids['res_food']}/items",
            headers=c1_h,
            json={"dish_id": ids["d2"], "quantity": 1},
        )
        assert add_r.status_code == 201
        with session_factory() as db:
            d2 = db.get(Dish, ids["d2"])
            assert d2 is not None
            d2.status = "out_of_stock"
            db.commit()

        oos_resp = client.post(
            "/api/v1/payments/create",
            headers=c1_h,
            json={"reservation_id": ids["res_food"], "accepted_cancellation_policy": True},
        )
        assert oos_resp.status_code == 409
        assert oos_resp.json()["code"] == "DISH_UNAVAILABLE_FOR_ORDER"

        # Đơn đang pending_deposit nhưng đã có giao dịch cọc success -> chặn 409 DEPOSIT_ALREADY_PAID
        with session_factory() as db:
            db.add(
                DepositTransaction(
                    reservation_id=ids["res_no_food"],
                    provider="vnpay",
                    txn_ref="DEPEXISTINGSUCCESS01",
                    provider_txn_id="VNP12345678",
                    amount=200000,
                    txn_type="deposit",
                    status="success",
                    hmac_verified=True,
                    created_at=now_gmt7(),
                )
            )
            db.commit()

        dup_paid = client.post(
            "/api/v1/payments/create",
            headers=c1_h,
            json={"reservation_id": ids["res_no_food"], "accepted_cancellation_policy": True},
        )
        assert dup_paid.status_code == 409
        assert dup_paid.json()["code"] == "DEPOSIT_ALREADY_PAID"

        # OpenAPI/Swagger sinh hợp lệ và có đủ 3 endpoint đặt cọc US-24
        openapi = client.get("/openapi.json")
        assert openapi.status_code == 200
        paths = openapi.json()["paths"]
        assert "/api/v1/payments/create" in paths
        assert "/api/v1/payments/reservations/{reservation_id}/transactions" in paths
        assert "/api/v1/payments/transactions/{txn_ref}" in paths
    finally:
        _teardown_env()


def test_gateway_config_and_sandbox_only_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Thiếu credential hoặc trỏ sang URL cổng tiền thật đều bị chặn 503 và không ghi giao dịch rác."""
    client, session_factory = _setup_env(
        tmp_path, monkeypatch, tmn_code="", hash_secret=""
    )
    try:
        with session_factory() as db:
            ids = _seed_us24_world(db)

        headers = _auth_header(ids["c1"], "customer")
        missing = client.post(
            "/api/v1/payments/create",
            headers=headers,
            json={"reservation_id": ids["res_no_food"], "accepted_cancellation_policy": True},
        )
        assert missing.status_code == 503
        assert missing.json()["code"] == "PAYMENT_GATEWAY_NOT_CONFIGURED"

        # Chặn URL cổng VNPay tiền thật (pay.vnpay.vn)
        monkeypatch.setenv("VNPAY_TMN_CODE", TEST_TMN_CODE)
        monkeypatch.setenv("VNPAY_HASH_SECRET", TEST_HASH_SECRET)
        monkeypatch.setenv("VNPAY_PAYMENT_URL", "https://pay.vnpay.vn/vpcpay.html")
        get_settings.cache_clear()

        live_blocked = client.post(
            "/api/v1/payments/create",
            headers=headers,
            json={"reservation_id": ids["res_no_food"], "accepted_cancellation_policy": True},
        )
        assert live_blocked.status_code == 503
        assert live_blocked.json()["code"] == "LIVE_PAYMENT_GATEWAY_BLOCKED"

        # Chặn URL không dùng HTTPS
        monkeypatch.setenv(
            "VNPAY_PAYMENT_URL", "http://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
        )
        get_settings.cache_clear()

        http_blocked = client.post(
            "/api/v1/payments/create",
            headers=headers,
            json={"reservation_id": ids["res_no_food"], "accepted_cancellation_policy": True},
        )
        assert http_blocked.status_code == 503
        assert http_blocked.json()["code"] == "INVALID_PAYMENT_GATEWAY_URL"

        with session_factory() as db:
            assert db.scalars(select(DepositTransaction)).all() == []
    finally:
        _teardown_env()


def test_vnpay_helper_sanitizers() -> None:
    """Chuẩn hóa IP IPv4 và chuỗi mô tả ASCII không dấu (gồm đ/Đ)."""
    assert normalize_client_ip("203.0.113.5, 10.0.0.2") == "203.0.113.5"
    assert normalize_client_ip("::ffff:198.51.100.7") == "198.51.100.7"
    assert normalize_client_ip("::1") == "127.0.0.1"
    assert normalize_client_ip("testclient") == "127.0.0.1"
    assert normalize_client_ip(None) == "127.0.0.1"

    cleaned = sanitize_ascii_order_info("Đặt cọc đơn VP-01 & bàn Sân vườn #4!")
    assert cleaned == "Dat coc don VP-01 ban San vuon 4"


def test_temporary_payment_bypass_confirms_reservation_directly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Khi PAYMENT_AUTO_CONFIRM_BYPASS=true (tạm khóa chuyển khoản): xác nhận đơn thành công ngay không cần VNPay."""
    client, session_factory = _setup_env(
        tmp_path,
        monkeypatch,
        tmn_code="",
        hash_secret="",
        auto_confirm_bypass=True,
    )
    try:
        with session_factory() as db:
            ids = _seed_us24_world(db)

        mode_resp = client.get("/api/v1/payments/mode")
        assert mode_resp.status_code == 200
        mode_data = mode_resp.json()
        assert mode_data["payment_transfer_locked"] is True
        assert mode_data["auto_confirm_enabled"] is True

        headers = _auth_header(ids["c1"], "customer")

        # Vẫn bắt buộc đồng ý chính sách hủy
        reject_resp = client.post(
            "/api/v1/payments/create",
            headers=headers,
            json={
                "reservation_id": ids["res_no_food"],
                "accepted_cancellation_policy": False,
            },
        )
        assert reject_resp.status_code == 400

        # Đồng ý chính sách -> xác nhận đơn thành công ngay
        ok_resp = client.post(
            "/api/v1/payments/create",
            headers=headers,
            json={
                "reservation_id": ids["res_no_food"],
                "accepted_cancellation_policy": True,
            },
        )
        assert ok_resp.status_code == 201, ok_resp.text
        data = ok_resp.json()
        assert data["auto_confirmed"] is True
        assert data["payment_url"] == ""
        assert data["reservation_status"] == "confirmed"
        assert data["transaction"]["status"] == "success"
        assert data["transaction"]["amount"] == 200000

        with session_factory() as db:
            res = db.get(Reservation, ids["res_no_food"])
            assert res is not None
            assert res.status == "confirmed"
            assert res.deposit_paid == 200000
            assert res.hold_expires_at is None
            audit = db.scalar(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res.id,
                    ReservationAuditLog.action == "deposit_payment_confirmed",
                )
            )
            assert audit is not None
            assert audit.new_value["mode"] == "temporary_payment_bypass"

        # Gọi lại lần 2 bị chặn 409 vì đơn đã xác nhận
        dup_resp = client.post(
            "/api/v1/payments/create",
            headers=headers,
            json={
                "reservation_id": ids["res_no_food"],
                "accepted_cancellation_policy": True,
            },
        )
        assert dup_resp.status_code == 409
        assert dup_resp.json()["code"] == "RESERVATION_ALREADY_CONFIRMED"
    finally:
        _teardown_env()
