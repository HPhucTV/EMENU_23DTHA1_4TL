"""Kiểm thử tự động cho US-25 (MC-35): Xử lý kết quả thanh toán (callback/IPN VNPay HMAC-SHA512 — FR-07)."""

from __future__ import annotations

from datetime import timedelta
import hashlib
import hmac
from pathlib import Path
import secrets
import threading
from urllib.parse import quote_plus, urlencode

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
    DepositTransaction,
    DiningTable,
    Notification,
    Reservation,
    ReservationAuditLog,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]
TEST_TMN_CODE = "VP0TEST25"
TEST_HASH_SECRET = "TEST25_" + secrets.token_hex(16)


def _sign_vnpay_params(
    params: dict[str, str], secret: str = TEST_HASH_SECRET
) -> dict[str, str]:
    filtered = {
        k: str(v)
        for k, v in params.items()
        if k.startswith("vnp_")
        and k not in ("vnp_SecureHash", "vnp_SecureHashType")
        and v != ""
    }
    hash_data = "&".join(
        f"{k}={quote_plus(v)}" for k, v in sorted(filtered.items(), key=lambda x: x[0])
    )
    signature = hmac.new(
        secret.encode("utf-8"), hash_data.encode("utf-8"), hashlib.sha512
    ).hexdigest()
    return {**filtered, "vnp_SecureHash": signature}


def _setup_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    tmn_code: str = TEST_TMN_CODE,
    hash_secret: str = TEST_HASH_SECRET,
) -> tuple[TestClient, sessionmaker[Session]]:
    monkeypatch.setenv("PAYMENT_PROVIDER", "vnpay")
    monkeypatch.setenv("PAYMENT_AUTO_CONFIRM_BYPASS", "false")
    monkeypatch.setenv("VNPAY_TMN_CODE", tmn_code)
    monkeypatch.setenv("VNPAY_HASH_SECRET", hash_secret)
    monkeypatch.setenv(
        "VNPAY_PAYMENT_URL", "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
    )
    monkeypatch.setenv("VNPAY_RETURN_URL", "http://localhost:5173/payment/vnpay-return")
    get_settings.cache_clear()

    db_file = tmp_path / "us25_callback.db"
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


def _seed_base(db: Session) -> dict[str, int]:
    pw = hash_password(secrets.token_urlsafe(12))
    c1 = User(
        full_name="Nguyễn Minh Khang",
        email="khang.us25@vuonpho.vn",
        phone="0905550001",
        password_hash=pw,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    c2 = User(
        full_name="Trần Thị Lan",
        email="lan.us25@vuonpho.vn",
        phone="0905550002",
        password_hash=pw,
        role="customer",
        email_verified=True,
        is_active=True,
    )
    db.add_all([c1, c2])
    db.flush()

    area = Area(code="KV-SV", name="Sân vườn", sort_order=1, is_active=True)
    db.add(area)
    db.flush()

    tables = [
        DiningTable(area_id=area.id, code=f"SV-25-{i}", capacity=4, status="active")
        for i in range(1, 7)
    ]
    db.add_all(tables)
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
        "area": area.id,
        **{f"t{i}": tables[i - 1].id for i in range(1, 7)},
    }


def _create_reservation_and_txn(
    db: Session,
    *,
    user_id: int,
    table_id: int,
    code: str,
    status: str = "pending_deposit",
    hold_expires_at=None,
    amount: int = 200000,
    deposit_paid: int = 0,
    start_offset_days: int = 3,
    txn_ref: str | None = None,
) -> tuple[int, str]:
    now_vn = now_gmt7()
    start_at = now_vn + timedelta(days=start_offset_days)
    user = db.get(User, user_id)
    res = Reservation(
        code=code,
        user_id=user_id,
        customer_name=user.full_name if user else None,
        customer_phone=user.phone if user else None,
        customer_email=user.email if user else None,
        table_id=table_id,
        start_at=start_at,
        end_at=start_at + timedelta(minutes=90),
        guest_count=4,
        status=status,
        hold_expires_at=hold_expires_at,
        deposit_required=amount,
        deposit_paid=deposit_paid,
        created_at=now_vn - timedelta(minutes=1),
        updated_at=now_vn - timedelta(minutes=1),
    )
    db.add(res)
    db.flush()

    ref = txn_ref or f"DEP{res.id}{secrets.token_hex(4).upper()}"
    db.add(
        DepositTransaction(
            reservation_id=res.id,
            provider="vnpay",
            txn_ref=ref,
            amount=amount,
            txn_type="deposit",
            status="pending",
            hmac_verified=False,
            created_at=now_vn - timedelta(seconds=30),
        )
    )
    db.commit()
    return res.id, ref


def test_ipn_success_confirms_reservation_sanitizes_meta_and_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US-25 AC #1 & #2: Xác thực HMAC -> Đã xác nhận + mã đặt chỗ; gọi trùng trả 02, không ghi cọc 2 lần."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        with session_factory() as db:
            ids = _seed_base(db)
            res_id, txn_ref = _create_reservation_and_txn(
                db,
                user_id=ids["c1"],
                table_id=ids["t1"],
                code="VP-261222-OK0001",
                hold_expires_at=now_gmt7() + timedelta(minutes=8),
                amount=165000,
            )

        fake_card = "9704198526191432193"
        signed = _sign_vnpay_params(
            {
                "vnp_TmnCode": TEST_TMN_CODE,
                "vnp_Amount": "16500000",
                "vnp_CurrCode": "VND",
                "vnp_TxnRef": txn_ref,
                "vnp_OrderInfo": "Dat coc don VP-261222-OK0001 ban SV-25-1",
                "vnp_TransactionNo": "14567890",
                "vnp_BankCode": "NCB",
                "vnp_CardType": "ATM",
                "vnp_ResponseCode": "00",
                "vnp_TransactionStatus": "00",
                "vnp_PayDate": "20261219123000",
                "vnp_CardNumber": fake_card,
            }
        )

        # 1. IPN lần đầu -> 00 Confirm Success
        r1 = client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(signed)}")
        assert r1.status_code == 200
        assert r1.json() == {"RspCode": "00", "Message": "Confirm Success"}

        with session_factory() as db:
            res = db.get(Reservation, res_id)
            assert res is not None
            assert res.status == "confirmed"
            assert res.code == "VP-261222-OK0001"
            assert res.hold_expires_at is None
            assert res.deposit_paid == 165000

            txn = db.scalar(
                select(DepositTransaction).where(DepositTransaction.txn_ref == txn_ref)
            )
            assert txn is not None
            assert txn.status == "success"
            assert txn.hmac_verified is True
            assert txn.provider_txn_id == "14567890"
            assert txn.processed_at is not None
            assert isinstance(txn.raw_callback_meta, dict)
            # Chỉ lưu allow-list, loại bỏ hoàn toàn số thẻ và vnp_SecureHash
            assert fake_card not in str(txn.raw_callback_meta)
            assert "vnp_CardNumber" not in txn.raw_callback_meta
            assert "vnp_SecureHash" not in txn.raw_callback_meta
            assert txn.raw_callback_meta["vnp_BankCode"] == "NCB"

            audits = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res_id,
                    ReservationAuditLog.action == "deposit_confirmed",
                )
            ).all()
            assert len(audits) == 1

            notifs = db.scalars(
                select(Notification).where(
                    Notification.reservation_id == res_id,
                    Notification.event_type == "deposit_confirmed",
                )
            ).all()
            assert len(notifs) == 1
            assert notifs[0].status == "sent"
            assert notifs[0].sent_at is not None

        # 2. IPN gửi trùng lần 2 -> 02 Order already confirmed, không nhân đôi deposit_paid hay notification
        r2 = client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(signed)}")
        assert r2.status_code == 200
        assert r2.json() == {"RspCode": "02", "Message": "Order already confirmed"}

        # 3. ReturnURL đến sau IPN -> trả 02 (is_duplicate=True) nhưng vẫn hiện kết quả đã xác nhận, không lộ PII
        ret = client.get(f"/api/v1/payments/vnpay/return?{urlencode(signed)}")
        assert ret.status_code == 200
        ret_data = ret.json()
        assert ret_data["rsp_code"] == "02"
        assert ret_data["is_valid"] is True
        assert ret_data["is_duplicate"] is True
        assert ret_data["outcome"] == "confirmed"
        assert ret_data["reservation_code"] == "VP-261222-OK0001"
        assert "khang.us25@vuonpho.vn" not in ret.text
        assert "0905550001" not in ret.text

        with session_factory() as db:
            res = db.get(Reservation, res_id)
            assert res is not None and res.deposit_paid == 165000
            notifs = db.scalars(
                select(Notification).where(Notification.reservation_id == res_id)
            ).all()
            assert len(notifs) == 1
    finally:
        _teardown_env()


def test_ipn_rejects_invalid_signature_tmn_unknown_order_and_amount_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Kiểm tra đủ mã lỗi VNPay: 97 (sai chữ ký / TmnCode), 01 (không thấy đơn), 04 (sai tiền), 99 (thiếu cấu hình)."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        with session_factory() as db:
            ids = _seed_base(db)
            res_id, txn_ref = _create_reservation_and_txn(
                db,
                user_id=ids["c1"],
                table_id=ids["t1"],
                code="VP-261222-SEC001",
                hold_expires_at=now_gmt7() + timedelta(minutes=8),
                amount=200000,
            )

        base = {
            "vnp_TmnCode": TEST_TMN_CODE,
            "vnp_Amount": "20000000",
            "vnp_CurrCode": "VND",
            "vnp_TxnRef": txn_ref,
            "vnp_ResponseCode": "00",
            "vnp_TransactionStatus": "00",
            "vnp_TransactionNo": "55511122",
        }

        # Thiếu chữ ký -> 97
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(base)}").json()["RspCode"] == "97"

        # Sai chữ ký -> 97
        bad_sig = {**_sign_vnpay_params(base), "vnp_SecureHash": "0" * 128}
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(bad_sig)}").json()["RspCode"] == "97"

        # Giả mạo số tiền giữ nguyên hash cũ -> 97
        tampered_amt = {**_sign_vnpay_params(base), "vnp_Amount": "100000"}
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(tampered_amt)}").json()["RspCode"] == "97"

        # ReturnURL sai chữ ký -> không lộ mã đơn hay số tiền
        ret_bad = client.get(f"/api/v1/payments/vnpay/return?{urlencode(bad_sig)}").json()
        assert ret_bad["is_valid"] is False
        assert ret_bad["outcome"] == "invalid_signature"
        assert ret_bad["reservation_code"] is None
        assert ret_bad["amount"] is None

        # Sai vnp_TmnCode -> 97
        wrong_tmn = _sign_vnpay_params({**base, "vnp_TmnCode": "OTHER001"})
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(wrong_tmn)}").json()["RspCode"] == "97"

        # Không tìm thấy giao dịch -> 01
        unknown = _sign_vnpay_params({**base, "vnp_TxnRef": "DEPUNKNOWN999"})
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(unknown)}").json()["RspCode"] == "01"

        # Sai số tiền (ký hợp lệ nhưng chỉ gửi 100k thay vì 200k) -> 04
        wrong_amt = _sign_vnpay_params({**base, "vnp_Amount": "10000000"})
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(wrong_amt)}").json()["RspCode"] == "04"

        # Số tiền không chia hết cho 100 -> 04
        frac_amt = _sign_vnpay_params({**base, "vnp_Amount": "20000050"})
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(frac_amt)}").json()["RspCode"] == "04"

        # Sai đơn vị tiền tệ USD -> 04
        wrong_curr = _sign_vnpay_params({**base, "vnp_CurrCode": "USD"})
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(wrong_curr)}").json()["RspCode"] == "04"

        # Đơn và giao dịch hoàn toàn nguyên vẹn + có audit log cảnh báo
        with session_factory() as db:
            res = db.get(Reservation, res_id)
            assert res is not None and res.status == "pending_deposit" and res.deposit_paid == 0
            txn = db.scalar(select(DepositTransaction).where(DepositTransaction.txn_ref == txn_ref))
            assert txn is not None and txn.status == "pending"
            bad_audits = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res_id,
                    ReservationAuditLog.action == "payment_callback_invalid_signature",
                )
            ).all()
            amt_audits = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res_id,
                    ReservationAuditLog.action == "payment_callback_amount_mismatch",
                )
            ).all()
            assert len(bad_audits) >= 3
            assert len(amt_audits) == 3

        # Thiếu VNPAY_HASH_SECRET -> 99
        monkeypatch.setenv("VNPAY_HASH_SECRET", "")
        get_settings.cache_clear()
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(bad_sig)}").json()["RspCode"] == "99"
    finally:
        _teardown_env()


def test_late_callback_reconfirms_when_table_free_or_marks_need_refund_when_taken(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US-25 AC #3: Callback đến muộn sau khi hết hạn -> còn bàn thì xác nhận, hết bàn thì need_refund."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        now_vn = now_gmt7()
        with session_factory() as db:
            ids = _seed_base(db)

            # A1: Đã chuyển sang `expired` bởi job nền, bàn vẫn trống
            r_free, ref_free = _create_reservation_and_txn(
                db,
                user_id=ids["c1"],
                table_id=ids["t1"],
                code="VP-261222-LATEOK1",
                status="expired",
                hold_expires_at=now_vn - timedelta(minutes=5),
                amount=200000,
            )

            # A2: Vẫn còn `pending_deposit` quá hạn (cron chưa chạy), bàn trống
            r_overdue, ref_overdue = _create_reservation_and_txn(
                db,
                user_id=ids["c1"],
                table_id=ids["t2"],
                code="VP-261222-LATEOK2",
                status="pending_deposit",
                hold_expires_at=now_vn - timedelta(minutes=4),
                amount=200000,
            )

            # B: Đã hết hạn và khách c2 đã chiếm cùng bàn t3 cùng khung giờ
            r_taken, ref_taken = _create_reservation_and_txn(
                db,
                user_id=ids["c1"],
                table_id=ids["t3"],
                code="VP-261222-LATEREF",
                status="expired",
                hold_expires_at=now_vn - timedelta(minutes=10),
                amount=200000,
            )
            r_winner, _ = _create_reservation_and_txn(
                db,
                user_id=ids["c2"],
                table_id=ids["t3"],
                code="VP-261222-WINNER",
                status="confirmed",
                hold_expires_at=None,
                amount=200000,
                deposit_paid=200000,
            )

            # C: Hết hạn và bàn t4 đã bị chuyển sang Ngưng sử dụng
            t4 = db.get(DiningTable, ids["t4"])
            assert t4 is not None
            t4.status = "inactive"
            db.commit()
            r_inactive, ref_inactive = _create_reservation_and_txn(
                db,
                user_id=ids["c1"],
                table_id=ids["t4"],
                code="VP-261222-LATEINA",
                status="expired",
                hold_expires_at=now_vn - timedelta(minutes=5),
                amount=200000,
            )

        def _send_return(ref: str, vnp_no: str) -> dict:
            q = _sign_vnpay_params(
                {
                    "vnp_TmnCode": TEST_TMN_CODE,
                    "vnp_Amount": "20000000",
                    "vnp_TxnRef": ref,
                    "vnp_ResponseCode": "00",
                    "vnp_TransactionStatus": "00",
                    "vnp_TransactionNo": vnp_no,
                }
            )
            resp = client.get(f"/api/v1/payments/vnpay/return?{urlencode(q)}")
            assert resp.status_code == 200
            return resp.json()

        # A1: xác nhận trễ thành công
        d1 = _send_return(ref_free, "70000001")
        assert d1["rsp_code"] == "00"
        assert d1["outcome"] == "confirmed_late"
        assert d1["is_late_callback"] is True
        assert d1["reservation_status"] == "confirmed"
        assert d1["reservation_code"] == "VP-261222-LATEOK1"

        # A2: quá hạn chưa quét -> vẫn xác nhận trễ thành công
        d2 = _send_return(ref_overdue, "70000002")
        assert d2["rsp_code"] == "00"
        assert d2["outcome"] == "confirmed_late"
        assert d2["reservation_status"] == "confirmed"

        # B: bàn đã có khách c2 -> đánh dấu need_refund, không đụng đơn c2
        d3 = _send_return(ref_taken, "70000003")
        assert d3["rsp_code"] == "00"
        assert d3["outcome"] == "need_refund"
        assert d3["needs_refund"] is True
        assert d3["is_late_callback"] is True
        assert d3["transaction_status"] == "need_refund"
        assert d3["reservation_status"] == "expired"

        # Gửi trùng B -> 02, không nhân đôi refund_amount hay refund_notice
        d3_dup = _send_return(ref_taken, "70000003")
        assert d3_dup["rsp_code"] == "02"
        assert d3_dup["is_duplicate"] is True
        assert d3_dup["outcome"] == "need_refund"

        # C: bàn ngưng sử dụng -> need_refund
        d4 = _send_return(ref_inactive, "70000004")
        assert d4["rsp_code"] == "00"
        assert d4["outcome"] == "need_refund"

        with session_factory() as db:
            assert db.get(Reservation, r_free).status == "confirmed"  # type: ignore[union-attr]
            assert db.get(Reservation, r_overdue).status == "confirmed"  # type: ignore[union-attr]
            taken = db.get(Reservation, r_taken)
            assert taken is not None
            assert taken.status == "expired"
            assert taken.deposit_paid == 0
            assert taken.refund_amount == 200000
            assert db.get(Reservation, r_winner).status == "confirmed"  # type: ignore[union-attr]
            assert db.get(Reservation, r_inactive).refund_amount == 200000  # type: ignore[union-attr]

            refund_notifs = db.scalars(
                select(Notification).where(
                    Notification.reservation_id == r_taken,
                    Notification.event_type == "refund_notice",
                )
            ).all()
            assert len(refund_notifs) == 1
    finally:
        _teardown_env()


def test_duplicate_second_txn_cancelled_reservation_and_replayed_provider_txn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Thanh toán 2 giao dịch khác nhau trên cùng 1 đơn / đơn đã hủy -> need_refund; trùng vnp_TransactionNo -> 02."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        now_vn = now_gmt7()
        with session_factory() as db:
            ids = _seed_base(db)
            r1, ref1 = _create_reservation_and_txn(
                db,
                user_id=ids["c1"],
                table_id=ids["t1"],
                code="VP-261222-DUP001",
                hold_expires_at=now_vn + timedelta(minutes=8),
                amount=200000,
            )
            ref2 = f"DEP{r1}SECOND01"
            db.add(
                DepositTransaction(
                    reservation_id=r1,
                    provider="vnpay",
                    txn_ref=ref2,
                    amount=200000,
                    txn_type="deposit",
                    status="pending",
                    hmac_verified=False,
                    created_at=now_vn - timedelta(seconds=10),
                )
            )
            r_canc, ref_canc = _create_reservation_and_txn(
                db,
                user_id=ids["c1"],
                table_id=ids["t2"],
                code="VP-261222-CANC01",
                status="cancelled",
                hold_expires_at=None,
                amount=200000,
            )
            r_other, ref_other = _create_reservation_and_txn(
                db,
                user_id=ids["c2"],
                table_id=ids["t3"],
                code="VP-261222-OTH001",
                hold_expires_at=now_vn + timedelta(minutes=8),
                amount=200000,
            )
            db.commit()

        q1 = _sign_vnpay_params(
            {
                "vnp_TmnCode": TEST_TMN_CODE,
                "vnp_Amount": "20000000",
                "vnp_TxnRef": ref1,
                "vnp_ResponseCode": "00",
                "vnp_TransactionNo": "88000001",
            }
        )
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(q1)}").json()["RspCode"] == "00"

        # Giao dịch thứ 2 trên cùng đơn r1 thành công -> need_refund, không cộng deposit_paid
        q2 = _sign_vnpay_params(
            {
                "vnp_TmnCode": TEST_TMN_CODE,
                "vnp_Amount": "20000000",
                "vnp_TxnRef": ref2,
                "vnp_ResponseCode": "00",
                "vnp_TransactionNo": "88000002",
            }
        )
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(q2)}").json()["RspCode"] == "00"

        # Đơn đã hủy nhưng callback 00 đến -> giữ cancelled & đánh dấu need_refund
        qc = _sign_vnpay_params(
            {
                "vnp_TmnCode": TEST_TMN_CODE,
                "vnp_Amount": "20000000",
                "vnp_TxnRef": ref_canc,
                "vnp_ResponseCode": "00",
                "vnp_TransactionNo": "88000003",
            }
        )
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(qc)}").json()["RspCode"] == "00"

        # Replay lại vnp_TransactionNo=88000001 cho đơn khác r_other -> 02, r_other vẫn pending_deposit
        qo = _sign_vnpay_params(
            {
                "vnp_TmnCode": TEST_TMN_CODE,
                "vnp_Amount": "20000000",
                "vnp_TxnRef": ref_other,
                "vnp_ResponseCode": "00",
                "vnp_TransactionNo": "88000001",
            }
        )
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(qo)}").json()["RspCode"] == "02"

        with session_factory() as db:
            res1 = db.get(Reservation, r1)
            assert res1 is not None and res1.deposit_paid == 200000 and res1.refund_amount == 200000
            t2 = db.scalar(select(DepositTransaction).where(DepositTransaction.txn_ref == ref2))
            assert t2 is not None and t2.status == "need_refund"
            rc = db.get(Reservation, r_canc)
            assert rc is not None and rc.status == "cancelled" and rc.refund_amount == 200000
            ro = db.get(Reservation, r_other)
            assert ro is not None and ro.status == "pending_deposit" and ro.deposit_paid == 0
    finally:
        _teardown_env()


def test_failed_payment_keeps_pending_deposit_and_allows_retry_with_zero_txn_no(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US-25 AC #4: Thanh toán thất bại/hủy (gồm vnp_TransactionNo='0') giữ Chờ cọc, khách thử lại & thành công."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        with session_factory() as db:
            ids = _seed_base(db)
            res_id, ref1 = _create_reservation_and_txn(
                db,
                user_id=ids["c1"],
                table_id=ids["t1"],
                code="VP-261222-RETRY1",
                hold_expires_at=now_gmt7() + timedelta(minutes=8),
                amount=200000,
            )

        # Lần 1: khách hủy (24) với vnp_TransactionNo="0"
        f1 = _sign_vnpay_params(
            {
                "vnp_TmnCode": TEST_TMN_CODE,
                "vnp_Amount": "20000000",
                "vnp_TxnRef": ref1,
                "vnp_ResponseCode": "24",
                "vnp_TransactionStatus": "02",
                "vnp_TransactionNo": "0",
            }
        )
        r_f1 = client.get(f"/api/v1/payments/vnpay/return?{urlencode(f1)}").json()
        assert r_f1["rsp_code"] == "00"
        assert r_f1["outcome"] == "failed"
        assert r_f1["can_retry"] is True
        assert r_f1["reservation_status"] == "pending_deposit"
        assert r_f1["provider_txn_id"] is None

        # Lần 2: tạo giao dịch mới & thất bại do không đủ số dư (51) cũng với vnp_TransactionNo="0"
        c1_h = _auth_header(ids["c1"], "customer")
        create2 = client.post(
            "/api/v1/payments/create",
            headers=c1_h,
            json={"reservation_id": res_id, "accepted_cancellation_policy": True},
        )
        assert create2.status_code == 201
        ref2 = create2.json()["transaction"]["txn_ref"]

        f2 = _sign_vnpay_params(
            {
                "vnp_TmnCode": TEST_TMN_CODE,
                "vnp_Amount": "20000000",
                "vnp_TxnRef": ref2,
                "vnp_ResponseCode": "51",
                "vnp_TransactionNo": "0",
            }
        )
        assert client.get(f"/api/v1/payments/vnpay/ipn?{urlencode(f2)}").json()["RspCode"] == "00"

        # Lần 3: thử lại và thanh toán thành công
        create3 = client.post(
            "/api/v1/payments/create",
            headers=c1_h,
            json={"reservation_id": res_id, "accepted_cancellation_policy": True},
        )
        assert create3.status_code == 201
        ref3 = create3.json()["transaction"]["txn_ref"]

        s3 = _sign_vnpay_params(
            {
                "vnp_TmnCode": TEST_TMN_CODE,
                "vnp_Amount": "20000000",
                "vnp_TxnRef": ref3,
                "vnp_ResponseCode": "00",
                "vnp_TransactionStatus": "00",
                "vnp_TransactionNo": "99887766",
            }
        )
        r_s3 = client.get(f"/api/v1/payments/vnpay/return?{urlencode(s3)}").json()
        assert r_s3["outcome"] == "confirmed"
        assert r_s3["reservation_status"] == "confirmed"
        assert r_s3["provider_txn_id"] == "99887766"

        with session_factory() as db:
            res = db.get(Reservation, res_id)
            assert res is not None and res.status == "confirmed" and res.deposit_paid == 200000
    finally:
        _teardown_env()


def test_concurrent_duplicate_ipn_confirms_exactly_once_and_openapi_registered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """6 luồng IPN đồng thời cho cùng 1 txn_ref -> đúng 1 lần RspCode 00, 5 lần RspCode 02."""
    client, session_factory = _setup_env(tmp_path, monkeypatch)
    try:
        with session_factory() as db:
            ids = _seed_base(db)
            res_id, txn_ref = _create_reservation_and_txn(
                db,
                user_id=ids["c1"],
                table_id=ids["t1"],
                code="VP-261222-RACE01",
                hold_expires_at=now_gmt7() + timedelta(minutes=8),
                amount=200000,
            )

        signed = _sign_vnpay_params(
            {
                "vnp_TmnCode": TEST_TMN_CODE,
                "vnp_Amount": "20000000",
                "vnp_TxnRef": txn_ref,
                "vnp_ResponseCode": "00",
                "vnp_TransactionStatus": "00",
                "vnp_TransactionNo": "66778899",
            }
        )
        url = f"/api/v1/payments/vnpay/ipn?{urlencode(signed)}"

        worker_count = 6
        barrier = threading.Barrier(worker_count)
        results: list[str] = []
        lock = threading.Lock()

        def _worker() -> None:
            barrier.wait()
            with TestClient(app) as local_client:
                resp = local_client.get(url)
                with lock:
                    results.append(resp.json()["RspCode"])

        threads = [threading.Thread(target=_worker) for _ in range(worker_count)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert results.count("00") == 1
        assert results.count("02") == worker_count - 1

        with session_factory() as db:
            res = db.get(Reservation, res_id)
            assert res is not None and res.deposit_paid == 200000
            audits = db.scalars(
                select(ReservationAuditLog).where(
                    ReservationAuditLog.reservation_id == res_id,
                    ReservationAuditLog.action == "deposit_confirmed",
                )
            ).all()
            assert len(audits) == 1
            notifs = db.scalars(
                select(Notification).where(
                    Notification.reservation_id == res_id,
                    Notification.event_type == "deposit_confirmed",
                )
            ).all()
            assert len(notifs) == 1

        openapi = client.get("/openapi.json")
        assert openapi.status_code == 200
        paths = openapi.json()["paths"]
        assert "/api/v1/payments/vnpay/ipn" in paths
        assert "/api/v1/payments/vnpay/return" in paths
    finally:
        _teardown_env()
