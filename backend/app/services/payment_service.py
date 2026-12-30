"""Dịch vụ nghiệp vụ đặt cọc trực tuyến qua cổng Sandbox (FR-07 — US-24).

Trách nhiệm:
- Kiểm tra quyền chủ đơn (`403` + audit log `rbac_access_denied` nếu truy cập đơn người khác).
- Bắt buộc khách đồng ý chính sách đặt cọc & hủy đặt chỗ (`accepted_cancellation_policy=true`).
- Tự động chốt món / khóa giá `unit_price_locked` nếu đơn chưa gọi `/confirm-preorder`,
  kiểm tra món còn bán và tính số tiền cọc phía server (không tin `amount` từ client).
- Tạo bản ghi `deposit_transactions` (`txn_ref`, `amount`, `created_at` GMT+7, `status='pending'`,
  `provider`, `hmac_verified=False`) — tuyệt đối KHÔNG lưu số thẻ hay dữ liệu thẻ.
- Sinh URL chuyển hướng sang cổng VNPay Sandbox đã ký `HMAC-SHA512`.
- Giữ nguyên `reservations.status = 'pending_deposit'`; việc xác nhận `confirmed` chỉ do
  callback/IPN đã xác thực HMAC ở `US-25` thực hiện.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
import logging
import secrets
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.timezone import format_vnd, now_gmt7
from app.models.core_models import (
    Area,
    DepositTransaction,
    DiningTable,
    Dish,
    Notification,
    Reservation,
    ReservationAuditLog,
    ReservationItem,
    User,
)
from app.schemas.payment_schemas import (
    DEPOSIT_TXN_STATUS_LABELS,
    PAYMENT_PROVIDER_LABELS,
    DepositCreateRequest,
    DepositCreateResponse,
    DepositTransactionDetail,
    DepositTransactionListResponse,
    PaymentCallbackOutcome,
    PaymentModeResponse,
    PaymentReturnResponse,
    VNPayIpnRspCode,
)
from app.schemas.reservation_schemas import (
    RESERVATION_STATUS_LABELS,
    PreorderConfirmRequest,
)
from app.services.availability_service import _as_gmt7
from app.services.notification_service import dispatch_pending_email_notifications
from app.services.payment import (
    PaymentGatewayError,
    PaymentUrlRequest,
    get_payment_gateway,
)
from app.services.reservation_service import (
    ReservationServiceError,
    _find_latest_preorder_confirm_log,
    _generate_reservation_code,
    _has_overlapping_active_reservation,
    _is_overlap_integrity_error,
    _sqlite_transaction_guard,
    confirm_reservation_preorder,
    expire_overdue_holds,
)

logger = logging.getLogger(__name__)


class PaymentServiceError(Exception):
    """Ngoại lệ nghiệp vụ khi khởi tạo hoặc tra cứu giao dịch đặt cọc."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _dialect_name(db: Session) -> str:
    bind = db.get_bind()
    return bind.dialect.name if bind is not None else ""


def _generate_txn_ref(reservation_id: int, now_vn: datetime) -> str:
    """Sinh mã giao dịch chỉ gồm chữ in hoa & số (<= 64 ký tự) tương thích tuyệt đối VNPay."""
    timestamp = now_vn.strftime("%Y%m%d%H%M%S")
    suffix = secrets.token_hex(3).upper()
    return f"DEP{reservation_id}{timestamp}{suffix}"


def _is_duplicate_txn_ref_error(exc: IntegrityError) -> bool:
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    text_err = f"{orig or ''} {exc}"
    return (
        sqlstate == "23505" and "txn_ref" in text_err
    ) or "UNIQUE constraint failed: deposit_transactions.txn_ref" in text_err


def _record_rbac_denied(
    db: Session,
    *,
    actor: User,
    reservation: Reservation,
    action_desc: str,
    now_vn: datetime,
) -> None:
    db.add(
        ReservationAuditLog(
            reservation_id=reservation.id,
            actor_id=actor.id,
            action="rbac_access_denied",
            old_value={"user_role": actor.role},
            new_value={
                "target_reservation_id": reservation.id,
                "owner_user_id": reservation.user_id,
            },
            reason=(
                f"Truy cập ngoài quyền: người dùng #{actor.id} ({actor.role}) "
                f"cố {action_desc} của đơn đặt chỗ #{reservation.id}."
            ),
            created_at=now_vn,
        )
    )
    db.commit()


def _to_transaction_detail(
    txn: DepositTransaction, *, reservation_code: str
) -> DepositTransactionDetail:
    created_at_vn = _as_gmt7(txn.created_at)
    processed_at_vn = (
        _as_gmt7(txn.processed_at) if txn.processed_at is not None else None
    )
    return DepositTransactionDetail(
        id=txn.id,
        reservation_id=txn.reservation_id,
        reservation_code=reservation_code,
        provider=txn.provider,
        provider_label=PAYMENT_PROVIDER_LABELS.get(txn.provider, txn.provider),
        txn_ref=txn.txn_ref,
        provider_txn_id=txn.provider_txn_id,
        amount=txn.amount,
        amount_formatted=format_vnd(txn.amount),
        txn_type=txn.txn_type,  # type: ignore[arg-type]
        status=txn.status,  # type: ignore[arg-type]
        status_label=DEPOSIT_TXN_STATUS_LABELS.get(txn.status, txn.status),
        hmac_verified=txn.hmac_verified,
        response_code=txn.response_code,
        created_at=created_at_vn,
        processed_at=processed_at_vn,
    )


def _ensure_reservation_items_still_available(
    db: Session, reservation_id: int
) -> None:
    items = list(
        db.scalars(
            select(ReservationItem)
            .where(ReservationItem.reservation_id == reservation_id)
            .order_by(ReservationItem.id.asc())
        ).all()
    )
    if not items:
        return

    unavailable: list[str] = []
    for item in items:
        dish = db.get(Dish, item.dish_id)
        if dish is None or dish.is_deleted or dish.status != "available":
            unavailable.append(dish.name if dish is not None else f"Món #{item.dish_id}")

    if unavailable:
        raise PaymentServiceError(
            code="DISH_UNAVAILABLE_FOR_ORDER",
            message=(
                f"Các món {', '.join(unavailable)} vừa chuyển sang Tạm hết hoặc Ngừng bán. "
                "Vui lòng cập nhật lại giỏ món trước khi thanh toán cọc."
            ),
            status_code=409,
        )


def _validate_payable_reservation_state(
    reservation: Reservation, *, now_vn: datetime
) -> datetime:
    """Kiểm tra đơn đang `pending_deposit` và còn hạn giữ; trả về `hold_expires_at` (GMT+7)."""
    if reservation.status == "expired":
        raise PaymentServiceError(
            code="RESERVATION_HOLD_EXPIRED",
            message=(
                f"Đơn {reservation.code} đã hết thời gian giữ chỗ tạm thời. "
                "Vui lòng đặt lại khung giờ mới để tiếp tục."
            ),
            status_code=409,
        )
    if reservation.status in ("confirmed", "checked_in", "completed"):
        raise PaymentServiceError(
            code="RESERVATION_ALREADY_CONFIRMED",
            message=f"Đơn {reservation.code} đã được đặt cọc và xác nhận trước đó.",
            status_code=409,
        )
    if reservation.status != "pending_deposit":
        label = RESERVATION_STATUS_LABELS.get(reservation.status, reservation.status)
        raise PaymentServiceError(
            code="RESERVATION_NOT_PAYABLE",
            message=f"Đơn {reservation.code} đang ở trạng thái '{label}', không thể tạo giao dịch đặt cọc.",
            status_code=409,
        )

    if reservation.hold_expires_at is None:
        raise PaymentServiceError(
            code="RESERVATION_HOLD_EXPIRED",
            message="Đơn đặt chỗ không có mốc giữ bàn hợp lệ. Vui lòng tạo đơn mới.",
            status_code=409,
        )

    hold_expires_vn = _as_gmt7(reservation.hold_expires_at)
    if hold_expires_vn <= now_vn:
        raise PaymentServiceError(
            code="RESERVATION_HOLD_EXPIRED",
            message=(
                f"Đơn {reservation.code} đã hết thời gian giữ chỗ tạm thời. "
                "Vui lòng đặt lại khung giờ mới để tiếp tục."
            ),
            status_code=409,
        )
    return hold_expires_vn


def get_payment_mode(
    settings: Settings | None = None,
) -> PaymentModeResponse:
    """Trả trạng thái chế độ thanh toán (đang bật cổng VNPay Sandbox hay tạm khóa chuyển khoản)."""
    cfg = settings or get_settings()
    bypass = bool(cfg.payment_auto_confirm_bypass)
    if bypass:
        return PaymentModeResponse(
            payment_transfer_locked=True,
            auto_confirm_enabled=True,
            provider=cfg.payment_provider,
            provider_label="Xác nhận trực tiếp (tạm khóa chuyển khoản)",
            notice=(
                "Chức năng chuyển khoản / cổng thanh toán VNPay đang tạm khóa. "
                "Đơn đặt bàn của bạn sẽ được xác nhận thành công ngay sau khi đồng ý chính sách."
            ),
        )
    return PaymentModeResponse(
        payment_transfer_locked=False,
        auto_confirm_enabled=False,
        provider=cfg.payment_provider,
        provider_label=PAYMENT_PROVIDER_LABELS.get(
            cfg.payment_provider, "VNPay Sandbox"
        ),
        notice=None,
    )


def create_deposit_payment(
    db: Session,
    *,
    current_user: User,
    payload: DepositCreateRequest,
    client_ip: str | None,
    now_override: datetime | None = None,
    settings: Settings | None = None,
) -> DepositCreateResponse:
    """Tạo giao dịch đặt cọc `pending` và sinh URL chuyển hướng sang cổng Sandbox (US-24).

    Khi `PAYMENT_AUTO_CONFIRM_BYPASS=true` (tạm khóa chuyển khoản), hệ thống vẫn thực hiện đầy đủ
    kiểm tra quyền chủ đơn, đồng ý chính sách, khóa giá món và xác nhận đơn sang `confirmed` ngay.
    """
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    cfg = settings or get_settings()
    bypass_enabled = bool(cfg.payment_auto_confirm_bypass)

    if not payload.accepted_cancellation_policy:
        raise PaymentServiceError(
            code="POLICY_NOT_ACCEPTED",
            message=(
                "Vui lòng đọc và đồng ý chính sách đặt cọc, hủy đặt chỗ "
                "trước khi chuyển sang cổng thanh toán."
            ),
            status_code=400,
        )

    # Kiểm tra cấu hình cổng Sandbox trước khi ghi bất kỳ bản ghi nào vào CSDL (trừ khi bật chế độ tạm khóa)
    gateway = None
    if not bypass_enabled:
        try:
            gateway = get_payment_gateway(payload.provider, cfg)
            gateway.ensure_configured()
        except PaymentGatewayError as exc:
            raise PaymentServiceError(
                code=exc.code,
                message=exc.message,
                status_code=exc.status_code,
            ) from exc

    # Kiểm tra tồn tại, quyền chủ đơn và hết hạn giữ chỗ sơ bộ
    reservation = db.get(Reservation, payload.reservation_id)
    if reservation is None:
        raise PaymentServiceError(
            code="RESERVATION_NOT_FOUND",
            message="Không tìm thấy đơn đặt chỗ yêu cầu.",
            status_code=404,
        )

    if reservation.user_id != current_user.id:
        _record_rbac_denied(
            db,
            actor=current_user,
            reservation=reservation,
            action_desc="tạo giao dịch đặt cọc",
            now_vn=now_vn,
        )
        raise PaymentServiceError(
            code="FORBIDDEN",
            message="Bạn chỉ có thể thanh toán tiền cọc cho đơn đặt chỗ của chính mình.",
            status_code=403,
        )

    if reservation.status == "pending_deposit":
        expire_overdue_holds(
            db, now_override=now_vn, reservation_id=reservation.id, commit=True
        )
        db.refresh(reservation)

    _validate_payable_reservation_state(reservation, now_vn=now_vn)

    # Nếu khách gọi thẳng API thanh toán mà chưa bấm /confirm-preorder, tự chốt khóa giá & tính cọc
    existing_confirm_log = _find_latest_preorder_confirm_log(db, reservation.id)
    if existing_confirm_log is None:
        try:
            confirm_reservation_preorder(
                db,
                current_user=current_user,
                reservation_id=reservation.id,
                payload=PreorderConfirmRequest(accepted_cancellation_policy=True),
                now_override=now_vn,
            )
        except ReservationServiceError as exc:
            raise PaymentServiceError(
                code=exc.code,
                message=exc.message,
                status_code=exc.status_code,
            ) from exc

    is_pg = _dialect_name(db) == "postgresql"
    with _sqlite_transaction_guard(db):
        res_stmt = select(Reservation).where(Reservation.id == payload.reservation_id)
        if is_pg:
            res_stmt = res_stmt.with_for_update()
        locked_res = db.scalar(res_stmt)
        if locked_res is None:
            raise PaymentServiceError(
                code="RESERVATION_NOT_FOUND",
                message="Không tìm thấy đơn đặt chỗ yêu cầu.",
                status_code=404,
            )

        if locked_res.status == "pending_deposit":
            expired_check = expire_overdue_holds(
                db, now_override=now_vn, reservation_id=locked_res.id, commit=False
            )
            if expired_check.expired_count > 0:
                db.commit()

        hold_expires_vn = _validate_payable_reservation_state(
            locked_res, now_vn=now_vn
        )

        # Đảm bảo món đặt trước vẫn còn mở bán tại thời điểm khởi tạo cọc
        _ensure_reservation_items_still_available(db, locked_res.id)

        existing_success = db.scalar(
            select(DepositTransaction.id).where(
                DepositTransaction.reservation_id == locked_res.id,
                DepositTransaction.txn_type == "deposit",
                DepositTransaction.status == "success",
            )
        )
        if existing_success is not None:
            raise PaymentServiceError(
                code="DEPOSIT_ALREADY_PAID",
                message=f"Đơn {locked_res.code} đã có giao dịch đặt cọc thành công.",
                status_code=409,
            )

        amount_to_pay = locked_res.deposit_required - locked_res.deposit_paid
        if amount_to_pay <= 0:
            raise PaymentServiceError(
                code="INVALID_DEPOSIT_AMOUNT",
                message="Đơn đặt chỗ không có khoản tiền cọc hợp lệ cần thanh toán.",
                status_code=400,
            )

        table = db.get(DiningTable, locked_res.table_id)
        table_code = table.code if table is not None else f"B{locked_res.table_id}"
        res_id = locked_res.id
        res_code = locked_res.code
        res_status = locked_res.status
        res_deposit_paid = locked_res.deposit_paid
        order_info = f"Dat coc don {res_code} ban {table_code}"

        # Chế độ tạm khóa chuyển khoản: ghi nhận giao dịch thành công & xác nhận đơn ngay lập tức
        if bypass_enabled:
            res_code = _ensure_reservation_code(locked_res)
            created_txn: DepositTransaction | None = None
            for attempt in range(3):
                txn_ref = _generate_txn_ref(res_id, now_vn)
                candidate = DepositTransaction(
                    reservation_id=res_id,
                    provider="vnpay",
                    txn_ref=txn_ref,
                    provider_txn_id=None,
                    amount=amount_to_pay,
                    txn_type="deposit",
                    status="success",
                    hmac_verified=False,
                    response_code="00",
                    raw_callback_meta={
                        "mode": "temporary_payment_bypass",
                        "note": "Tạm khóa cổng chuyển khoản, xác nhận đơn thành công trực tiếp.",
                    },
                    processed_at=now_vn,
                    created_at=now_vn,
                )
                try:
                    with db.begin_nested():
                        db.add(candidate)
                        db.flush()
                    created_txn = candidate
                    break
                except IntegrityError as exc:
                    if _is_duplicate_txn_ref_error(exc) and attempt < 2:
                        continue
                    raise

            assert created_txn is not None
            locked_res.status = "confirmed"
            locked_res.deposit_paid = res_deposit_paid + amount_to_pay
            locked_res.hold_expires_at = None
            locked_res.updated_at = now_vn

            db.add(
                ReservationAuditLog(
                    reservation_id=res_id,
                    actor_id=current_user.id,
                    action="deposit_payment_confirmed",
                    old_value={
                        "status": res_status,
                        "deposit_paid": res_deposit_paid,
                    },
                    new_value={
                        "status": "confirmed",
                        "deposit_paid": locked_res.deposit_paid,
                        "transaction_id": created_txn.id,
                        "txn_ref": created_txn.txn_ref,
                        "mode": "temporary_payment_bypass",
                        "accepted_cancellation_policy": True,
                    },
                    reason=(
                        f"Tạm khóa cổng chuyển khoản: hệ thống xác nhận trực tiếp đơn {res_code} "
                        f"({format_vnd(created_txn.amount)}, mã GD {created_txn.txn_ref})."
                    ),
                    created_at=now_vn,
                )
            )
            _queue_email_notification(
                db,
                reservation=locked_res,
                event_type="deposit_confirmed",
                now_vn=now_vn,
            )
            db.commit()
            db.refresh(created_txn)

            txn_detail = _to_transaction_detail(
                created_txn, reservation_code=res_code
            )
            bypass_response = DepositCreateResponse(
                message=(
                    f"Đặt bàn thành công! Mã đặt chỗ của bạn là {res_code} "
                    "(chức năng chuyển khoản đang tạm khóa nên đơn được xác nhận trực tiếp)."
                ),
                transaction=txn_detail,
                payment_url="",
                provider="vnpay",
                provider_label="Xác nhận trực tiếp (tạm khóa chuyển khoản)",
                is_sandbox=True,
                auto_confirmed=True,
                expires_at=now_vn,
                remaining_seconds=0,
                reservation_status="confirmed",
                reservation_status_label=RESERVATION_STATUS_LABELS["confirmed"],
            )
            dispatch_res_id = res_id
        else:
            assert gateway is not None
            created_txn = None
            url_result = None

            for attempt in range(3):
                txn_ref = _generate_txn_ref(res_id, now_vn)
                try:
                    url_result = gateway.create_payment_url(
                        PaymentUrlRequest(
                            txn_ref=txn_ref,
                            amount_vnd=amount_to_pay,
                            order_info=order_info,
                            client_ip=client_ip or "127.0.0.1",
                            created_at=now_vn,
                            expires_at=hold_expires_vn,
                            return_url=cfg.effective_vnpay_return_url,
                            locale=payload.locale,
                            bank_code=payload.bank_code,
                        )
                    )
                except PaymentGatewayError as exc:
                    raise PaymentServiceError(
                        code=exc.code,
                        message=exc.message,
                        status_code=exc.status_code,
                    ) from exc

                candidate = DepositTransaction(
                    reservation_id=res_id,
                    provider=gateway.provider_code,
                    txn_ref=txn_ref,
                    provider_txn_id=None,
                    amount=amount_to_pay,
                    txn_type="deposit",
                    status="pending",
                    hmac_verified=False,
                    response_code=None,
                    raw_callback_meta=None,
                    processed_at=None,
                    created_at=now_vn,
                )
                try:
                    db.add(candidate)
                    db.flush()
                    db.add(
                        ReservationAuditLog(
                            reservation_id=res_id,
                            actor_id=current_user.id,
                            action="deposit_transaction_created",
                            old_value={
                                "status": res_status,
                                "deposit_paid": res_deposit_paid,
                            },
                            new_value={
                                "transaction_id": candidate.id,
                                "txn_ref": candidate.txn_ref,
                                "provider": candidate.provider,
                                "amount": candidate.amount,
                                "txn_type": candidate.txn_type,
                                "status": candidate.status,
                                "is_sandbox": True,
                                "accepted_cancellation_policy": True,
                                "expires_at": hold_expires_vn.isoformat(),
                            },
                            reason=(
                                f"Tạo giao dịch đặt cọc {candidate.txn_ref} "
                                f"({format_vnd(candidate.amount)}) qua {gateway.provider_label}."
                            ),
                            created_at=now_vn,
                        )
                    )
                    db.commit()
                    db.refresh(candidate)
                    created_txn = candidate
                    break
                except IntegrityError as exc:
                    db.rollback()
                    if _is_duplicate_txn_ref_error(exc) and attempt < 2:
                        continue
                    raise

            assert created_txn is not None and url_result is not None
            remaining_seconds = max(0, int((hold_expires_vn - now_vn).total_seconds()))
            logger.info(
                "Đã tạo giao dịch đặt cọc %s cho đơn %s (provider=%s, amount=%d, status=pending)",
                created_txn.txn_ref,
                res_code,
                created_txn.provider,
                created_txn.amount,
            )

            return DepositCreateResponse(
                message=(
                    f"Đã tạo giao dịch đặt cọc {created_txn.txn_ref} "
                    f"({format_vnd(created_txn.amount)}). "
                    f"Đang chuyển sang cổng {url_result.provider_label}."
                ),
                transaction=_to_transaction_detail(
                    created_txn, reservation_code=res_code
                ),
                payment_url=url_result.payment_url,
                provider=url_result.provider,
                provider_label=url_result.provider_label,
                is_sandbox=url_result.is_sandbox,
                auto_confirmed=False,
                expires_at=hold_expires_vn,
                remaining_seconds=remaining_seconds,
                reservation_status=res_status,  # type: ignore[arg-type]
                reservation_status_label=RESERVATION_STATUS_LABELS.get(
                    res_status, res_status
                ),
            )

    # Gửi email xác nhận đặt bàn ngoài khóa giao dịch (chế độ tạm khóa chuyển khoản)
    try:
        dispatch_pending_email_notifications(
            db,
            reservation_id=dispatch_res_id,
            now_override=now_vn,
        )
    except Exception:  # noqa: BLE001
        logger.exception(
            "Lỗi khi gửi email xác nhận đặt bàn (bypass) cho đơn #%s",
            dispatch_res_id,
        )

    return bypass_response


def list_reservation_deposit_transactions(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    now_override: datetime | None = None,
) -> DepositTransactionListResponse:
    """Liệt kê giao dịch đặt cọc/hoàn cọc của một đơn (chủ đơn, Nhân viên hoặc Quản lý)."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise PaymentServiceError(
            code="RESERVATION_NOT_FOUND",
            message="Không tìm thấy đơn đặt chỗ yêu cầu.",
            status_code=404,
        )

    is_privileged = current_user.role in ("staff", "manager")
    if not is_privileged and reservation.user_id != current_user.id:
        _record_rbac_denied(
            db,
            actor=current_user,
            reservation=reservation,
            action_desc="xem danh sách giao dịch cọc",
            now_vn=now_vn,
        )
        raise PaymentServiceError(
            code="FORBIDDEN",
            message="Bạn không có quyền xem giao dịch đặt cọc của đơn đặt chỗ này.",
            status_code=403,
        )

    rows = list(
        db.scalars(
            select(DepositTransaction)
            .where(DepositTransaction.reservation_id == reservation.id)
            .order_by(DepositTransaction.created_at.desc(), DepositTransaction.id.desc())
        ).all()
    )
    items = [
        _to_transaction_detail(row, reservation_code=reservation.code) for row in rows
    ]
    return DepositTransactionListResponse(
        reservation_id=reservation.id,
        reservation_code=reservation.code,
        total=len(items),
        items=items,
    )


def get_deposit_transaction_by_ref(
    db: Session,
    *,
    current_user: User,
    txn_ref: str,
    now_override: datetime | None = None,
) -> DepositTransactionDetail:
    """Tra cứu chi tiết một giao dịch đặt cọc theo mã `txn_ref` (chủ đơn, NV hoặc QL)."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    cleaned_ref = txn_ref.strip()
    if not cleaned_ref or len(cleaned_ref) > 64:
        raise PaymentServiceError(
            code="TRANSACTION_NOT_FOUND",
            message="Không tìm thấy giao dịch đặt cọc yêu cầu.",
            status_code=404,
        )

    txn = db.scalar(
        select(DepositTransaction).where(DepositTransaction.txn_ref == cleaned_ref)
    )
    if txn is None:
        raise PaymentServiceError(
            code="TRANSACTION_NOT_FOUND",
            message="Không tìm thấy giao dịch đặt cọc yêu cầu.",
            status_code=404,
        )

    reservation = db.get(Reservation, txn.reservation_id)
    if reservation is None:
        raise PaymentServiceError(
            code="RESERVATION_NOT_FOUND",
            message="Không tìm thấy đơn đặt chỗ gắn với giao dịch này.",
            status_code=404,
        )

    is_privileged = current_user.role in ("staff", "manager")
    if not is_privileged and reservation.user_id != current_user.id:
        _record_rbac_denied(
            db,
            actor=current_user,
            reservation=reservation,
            action_desc=f"tra cứu giao dịch cọc {cleaned_ref}",
            now_vn=now_vn,
        )
        raise PaymentServiceError(
            code="FORBIDDEN",
            message="Bạn không có quyền xem thông tin giao dịch đặt cọc này.",
            status_code=403,
        )

    return _to_transaction_detail(txn, reservation_code=reservation.code)


# ============================================================
# Xử lý kết quả thanh toán Callback / IPN VNPay (FR-07 — US-25)
# ============================================================

CallbackSource = Literal["ipn", "return"]

# Allow-list metadata an toàn được phép lưu vào `raw_callback_meta` (tuyệt đối không lưu thẻ/chữ ký)
_SAFE_VNPAY_META_KEYS: tuple[str, ...] = (
    "vnp_TxnRef",
    "vnp_TransactionNo",
    "vnp_Amount",
    "vnp_BankCode",
    "vnp_BankTranNo",
    "vnp_CardType",
    "vnp_PayDate",
    "vnp_ResponseCode",
    "vnp_TransactionStatus",
    "vnp_TmnCode",
    "vnp_CurrCode",
    "vnp_OrderInfo",
)

_VNPAY_FAILURE_MESSAGES: dict[str, str] = {
    "11": "Đã hết thời gian chờ thanh toán trên cổng VNPay Sandbox.",
    "12": "Thẻ hoặc tài khoản thanh toán thử nghiệm đang bị khóa.",
    "13": "Mã xác thực OTP không chính xác.",
    "24": "Bạn đã hủy thao tác thanh toán trên cổng VNPay Sandbox.",
    "51": "Tài khoản thử nghiệm không đủ số dư để thực hiện giao dịch.",
    "65": "Tài khoản thử nghiệm đã vượt quá hạn mức giao dịch trong ngày.",
    "75": "Ngân hàng thanh toán đang bảo trì.",
    "79": "Nhập sai mật khẩu thanh toán quá số lần quy định.",
}


def _is_duplicate_provider_txn_error(exc: IntegrityError) -> bool:
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    text_err = f"{orig or ''} {exc}"
    return (
        sqlstate == "23505" and "provider_txn_id" in text_err
    ) or "UNIQUE constraint failed: deposit_transactions.provider_txn_id" in text_err


def _sanitize_vnpay_callback_meta(
    params: Mapping[str, str], *, source: CallbackSource
) -> dict[str, Any]:
    meta: dict[str, Any] = {"callback_source": source}
    for key in _SAFE_VNPAY_META_KEYS:
        val = params.get(key)
        if val is not None and str(val).strip() != "":
            meta[key] = str(val).strip()[:255]
    return meta


def _compute_remaining_hold_seconds(
    reservation: Reservation, now_vn: datetime
) -> int:
    if (
        reservation.status != "pending_deposit"
        or reservation.hold_expires_at is None
    ):
        return 0
    return max(0, int((_as_gmt7(reservation.hold_expires_at) - now_vn).total_seconds()))


def _format_failure_message(response_code: str | None) -> str:
    if response_code and response_code in _VNPAY_FAILURE_MESSAGES:
        return _VNPAY_FAILURE_MESSAGES[response_code]
    suffix = f" (mã phản hồi: {response_code})" if response_code else ""
    return f"Thanh toán cọc chưa thành công trên cổng VNPay Sandbox{suffix}."


def _queue_email_notification(
    db: Session,
    *,
    reservation: Reservation,
    event_type: Literal["deposit_confirmed", "refund_notice"],
    now_vn: datetime,
) -> None:
    """Xếp hàng bản ghi thông báo `pending` (FR-10 — US-27 sẽ đảm nhiệm gửi & retry <= 3 lần)."""
    recipient = (reservation.customer_email or "").strip()
    if not recipient:
        return
    db.add(
        Notification(
            reservation_id=reservation.id,
            channel="email",
            recipient=recipient,
            event_type=event_type,
            status="pending",
            retry_count=0,
            scheduled_at=now_vn,
            created_at=now_vn,
        )
    )


def _ensure_reservation_code(reservation: Reservation) -> str:
    """Đảm bảo đơn đã có mã đặt chỗ duy nhất (`VP-YYMMDD-XXXXXX`) trước khi xác nhận."""
    existing = (reservation.code or "").strip()
    if existing:
        return existing
    generated = _generate_reservation_code(_as_gmt7(reservation.start_at).date())
    reservation.code = generated
    return generated


def _build_return_response(
    *,
    rsp_code: VNPayIpnRspCode,
    rsp_message: str,
    is_valid: bool,
    outcome: PaymentCallbackOutcome,
    message: str,
    is_duplicate: bool = False,
    is_late_callback: bool = False,
    needs_refund: bool = False,
    can_retry: bool = False,
    txn: DepositTransaction | None = None,
    reservation: Reservation | None = None,
    now_vn: datetime | None = None,
    fallback_txn_ref: str | None = None,
    fallback_response_code: str | None = None,
) -> PaymentReturnResponse:
    remaining = (
        _compute_remaining_hold_seconds(reservation, now_vn)
        if reservation is not None and now_vn is not None
        else 0
    )
    return PaymentReturnResponse(
        rsp_code=rsp_code,
        rsp_message=rsp_message,
        is_valid=is_valid,
        is_duplicate=is_duplicate,
        outcome=outcome,
        message=message,
        is_late_callback=is_late_callback,
        needs_refund=needs_refund,
        can_retry=can_retry,
        txn_ref=txn.txn_ref if txn is not None else fallback_txn_ref,
        provider_txn_id=txn.provider_txn_id if txn is not None else None,
        response_code=(
            txn.response_code
            if txn is not None and txn.response_code is not None
            else fallback_response_code
        ),
        amount=txn.amount if txn is not None else None,
        amount_formatted=format_vnd(txn.amount) if txn is not None else None,
        transaction_status=txn.status if txn is not None else None,  # type: ignore[arg-type]
        transaction_status_label=(
            DEPOSIT_TXN_STATUS_LABELS.get(txn.status, txn.status)
            if txn is not None
            else None
        ),
        reservation_id=reservation.id if reservation is not None else None,
        reservation_code=reservation.code if reservation is not None else None,
        reservation_status=reservation.status if reservation is not None else None,  # type: ignore[arg-type]
        reservation_status_label=(
            RESERVATION_STATUS_LABELS.get(reservation.status, reservation.status)
            if reservation is not None
            else None
        ),
        remaining_hold_seconds=remaining,
        created_at=_as_gmt7(txn.created_at) if txn is not None else None,
        processed_at=(
            _as_gmt7(txn.processed_at)
            if txn is not None and txn.processed_at is not None
            else None
        ),
    )


def _describe_need_refund_message(refund_reason: str | None, reservation_code: str) -> str:
    if refund_reason == "duplicate_payment":
        return (
            f"Đơn {reservation_code} đã được ghi nhận đặt cọc trước đó. "
            "Giao dịch thanh toán thêm này đã được đánh dấu Cần hoàn cọc để xử lý hoàn tiền."
        )
    if refund_reason == "reservation_cancelled":
        return (
            f"Đơn {reservation_code} đã bị hủy trước khi cổng thanh toán gửi kết quả. "
            "Khoản tiền đã nhận được đánh dấu Cần hoàn cọc để xử lý hoàn tiền."
        )
    return (
        f"Kết quả thanh toán cho đơn {reservation_code} đến sau khi hết thời gian giữ bàn "
        "và bàn không còn trống. Hệ thống đã đánh dấu Cần hoàn cọc và ghi nhận thông báo."
    )


def _mark_txn_need_refund(
    db: Session,
    *,
    locked_txn: DepositTransaction,
    locked_res: Reservation,
    provider_txn_id: str | None,
    response_code: str | None,
    sanitized_meta: dict[str, Any],
    refund_reason: Literal[
        "late_table_taken", "duplicate_payment", "reservation_cancelled"
    ],
    audit_action: str,
    audit_reason: str,
    was_late: bool,
    now_vn: datetime,
) -> None:
    old_res_status = locked_res.status
    old_refund_amount = locked_res.refund_amount
    locked_res.refund_amount += locked_txn.amount
    locked_res.updated_at = now_vn

    locked_txn.status = "need_refund"
    locked_txn.hmac_verified = True
    locked_txn.provider_txn_id = provider_txn_id
    locked_txn.response_code = response_code
    locked_txn.processed_at = now_vn
    locked_txn.raw_callback_meta = {
        **sanitized_meta,
        "outcome": "need_refund",
        "was_late": was_late,
        "refund_reason": refund_reason,
    }

    db.add(
        ReservationAuditLog(
            reservation_id=locked_res.id,
            actor_id=None,
            action=audit_action,
            old_value={
                "reservation_status": old_res_status,
                "deposit_paid": locked_res.deposit_paid,
                "refund_amount": old_refund_amount,
                "txn_status": "pending",
            },
            new_value={
                "reservation_status": locked_res.status,
                "deposit_paid": locked_res.deposit_paid,
                "refund_amount": locked_res.refund_amount,
                "txn_ref": locked_txn.txn_ref,
                "provider_txn_id": provider_txn_id,
                "txn_status": "need_refund",
                "amount": locked_txn.amount,
                "was_late": was_late,
                "refund_reason": refund_reason,
                "callback_source": sanitized_meta.get("callback_source"),
            },
            reason=audit_reason,
            created_at=now_vn,
        )
    )
    _queue_email_notification(
        db,
        reservation=locked_res,
        event_type="refund_notice",
        now_vn=now_vn,
    )


def _record_invalid_signature_audit(
    db: Session,
    *,
    raw_txn_ref: str,
    source: CallbackSource,
    reason: str | None,
    now_vn: datetime,
) -> None:
    if not raw_txn_ref or len(raw_txn_ref) > 64:
        return
    res_id = db.scalar(
        select(DepositTransaction.reservation_id).where(
            DepositTransaction.txn_ref == raw_txn_ref
        )
    )
    if res_id is None:
        return
    db.add(
        ReservationAuditLog(
            reservation_id=res_id,
            actor_id=None,
            action="payment_callback_invalid_signature",
            old_value=None,
            new_value={
                "txn_ref": raw_txn_ref,
                "callback_source": source,
                "reason": reason or "Invalid signature",
            },
            reason=(
                f"Từ chối callback VNPay ({source}) cho giao dịch {raw_txn_ref} "
                f"do sai chữ ký HMAC-SHA512."
            ),
            created_at=now_vn,
        )
    )
    db.commit()


def process_vnpay_callback(
    db: Session,
    *,
    raw_params: Mapping[str, str],
    source: CallbackSource = "ipn",
    now_override: datetime | None = None,
    settings: Settings | None = None,
) -> PaymentReturnResponse:
    """Xử lý callback/IPN VNPay Sandbox có xác thực HMAC-SHA512 và idempotent (US-25).

    Thứ tự khóa chống deadlock (khớp `create_reservation_hold` & `create_deposit_payment`):
        `DiningTable` -> `Reservation` -> `DepositTransaction`
    """
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    cfg = settings or get_settings()
    params = {str(k): str(v) for k, v in raw_params.items()}
    raw_txn_ref = params.get("vnp_TxnRef", "").strip()
    raw_response_code = params.get("vnp_ResponseCode", "").strip() or None

    # 1. Xác thực cấu hình cổng & chữ ký HMAC-SHA512 trước mọi truy vấn/thay đổi dữ liệu
    try:
        gateway = get_payment_gateway("vnpay", cfg)
        verification = gateway.verify_callback(params)
    except PaymentGatewayError as exc:
        logger.error("Cổng VNPay chưa sẵn sàng khi nhận callback (%s): %s", source, exc.code)
        return _build_return_response(
            rsp_code="99",
            rsp_message="Payment gateway not configured",
            is_valid=False,
            outcome="error",
            message=exc.message,
            fallback_txn_ref=raw_txn_ref or None,
            fallback_response_code=raw_response_code,
        )

    if not verification.is_valid:
        logger.warning(
            "Từ chối callback VNPay (%s) sai chữ ký (txn_ref=%s, reason=%s)",
            source,
            raw_txn_ref or "N/A",
            verification.reason,
        )
        _record_invalid_signature_audit(
            db,
            raw_txn_ref=raw_txn_ref,
            source=source,
            reason=verification.reason,
            now_vn=now_vn,
        )
        return _build_return_response(
            rsp_code="97",
            rsp_message="Invalid signature",
            is_valid=False,
            outcome="invalid_signature",
            message="Chữ ký xác thực HMAC-SHA512 không hợp lệ. Hệ thống không cập nhật trạng thái đơn.",
            fallback_txn_ref=raw_txn_ref or None,
            fallback_response_code=raw_response_code,
        )

    txn_ref = verification.txn_ref or raw_txn_ref
    if not txn_ref or len(txn_ref) > 64:
        return _build_return_response(
            rsp_code="01",
            rsp_message="Order not found",
            is_valid=False,
            outcome="not_found",
            message="Không tìm thấy mã giao dịch đặt cọc tương ứng trên hệ thống.",
            fallback_response_code=raw_response_code,
        )

    provider_txn_id = (
        verification.provider_txn_id[:100]
        if verification.provider_txn_id is not None
        else None
    )
    response_code = (
        verification.response_code[:32]
        if verification.response_code is not None
        else None
    )
    curr_code = params.get("vnp_CurrCode", "").strip().upper()
    is_pg = _dialect_name(db) == "postgresql"

    with _sqlite_transaction_guard(db):
        locked_table: DiningTable | None = None
        locked_res: Reservation | None = None
        locked_txn: DepositTransaction | None = None

        # 2. Khóa chặt theo thứ tự DiningTable -> Reservation -> DepositTransaction
        for _ in range(3):
            txn_meta = db.execute(
                select(
                    DepositTransaction.id,
                    DepositTransaction.reservation_id,
                    DepositTransaction.provider,
                    DepositTransaction.txn_type,
                ).where(DepositTransaction.txn_ref == txn_ref)
            ).first()
            if (
                txn_meta is None
                or txn_meta.provider != "vnpay"
                or txn_meta.txn_type != "deposit"
            ):
                return _build_return_response(
                    rsp_code="01",
                    rsp_message="Order not found",
                    is_valid=False,
                    outcome="not_found",
                    message="Không tìm thấy giao dịch đặt cọc tương ứng trên hệ thống.",
                    fallback_txn_ref=txn_ref,
                    fallback_response_code=response_code,
                )

            res_table_id = db.scalar(
                select(Reservation.table_id).where(
                    Reservation.id == txn_meta.reservation_id
                )
            )
            if res_table_id is None:
                return _build_return_response(
                    rsp_code="01",
                    rsp_message="Order not found",
                    is_valid=False,
                    outcome="not_found",
                    message="Không tìm thấy đơn đặt chỗ gắn với giao dịch này.",
                    fallback_txn_ref=txn_ref,
                    fallback_response_code=response_code,
                )

            tbl_stmt = select(DiningTable).where(DiningTable.id == res_table_id)
            res_stmt = select(Reservation).where(
                Reservation.id == txn_meta.reservation_id
            )
            txn_stmt = select(DepositTransaction).where(
                DepositTransaction.id == txn_meta.id
            )
            if is_pg:
                tbl_stmt = tbl_stmt.with_for_update()
                res_stmt = res_stmt.with_for_update()
                txn_stmt = txn_stmt.with_for_update()

            locked_table = db.scalar(tbl_stmt)
            locked_res = db.scalar(res_stmt)
            locked_txn = db.scalar(txn_stmt)

            if locked_res is None or locked_txn is None:
                db.rollback()
                return _build_return_response(
                    rsp_code="01",
                    rsp_message="Order not found",
                    is_valid=False,
                    outcome="not_found",
                    message="Không tìm thấy giao dịch đặt cọc tương ứng trên hệ thống.",
                    fallback_txn_ref=txn_ref,
                    fallback_response_code=response_code,
                )
            if locked_res.table_id != res_table_id:
                db.rollback()
                continue
            break

        assert locked_res is not None and locked_txn is not None

        # 3. Đối chiếu đơn vị tiền tệ & số tiền cọc (RspCode 04)
        if (
            (curr_code and curr_code != "VND")
            or verification.amount_vnd is None
            or verification.amount_vnd != locked_txn.amount
        ):
            db.add(
                ReservationAuditLog(
                    reservation_id=locked_res.id,
                    actor_id=None,
                    action="payment_callback_amount_mismatch",
                    old_value={"expected_amount": locked_txn.amount},
                    new_value={
                        "txn_ref": locked_txn.txn_ref,
                        "received_amount": verification.amount_vnd,
                        "curr_code": curr_code or None,
                        "callback_source": source,
                    },
                    reason=(
                        f"Số tiền callback VNPay không khớp cho giao dịch {locked_txn.txn_ref} "
                        f"(kỳ vọng {locked_txn.amount}, nhận {verification.amount_vnd})."
                    ),
                    created_at=now_vn,
                )
            )
            db.commit()
            return _build_return_response(
                rsp_code="04",
                rsp_message="Invalid amount",
                is_valid=False,
                outcome="amount_mismatch",
                message="Số tiền thanh toán từ cổng không khớp với khoản cọc yêu cầu của đơn.",
                fallback_txn_ref=txn_ref,
                fallback_response_code=response_code,
            )

        # 4. Idempotent: nếu giao dịch đã xử lý trước đó -> trả RspCode 02, không ghi cọc lần 2
        if locked_txn.status != "pending":
            if locked_res.status == "pending_deposit":
                expired_dup = expire_overdue_holds(
                    db, now_override=now_vn, reservation_id=locked_res.id, commit=True
                )
                if expired_dup.expired_count > 0:
                    db.refresh(locked_res)

            meta = (
                locked_txn.raw_callback_meta
                if isinstance(locked_txn.raw_callback_meta, dict)
                else {}
            )
            was_late = bool(meta.get("was_late"))
            if locked_txn.status == "success":
                return _build_return_response(
                    rsp_code="02",
                    rsp_message="Order already confirmed",
                    is_valid=True,
                    is_duplicate=True,
                    outcome="confirmed_late" if was_late else "confirmed",
                    is_late_callback=was_late,
                    message=(
                        f"Đơn đặt chỗ {locked_res.code} đã được xác nhận đặt cọc thành công "
                        f"({format_vnd(locked_txn.amount)})."
                    ),
                    txn=locked_txn,
                    reservation=locked_res,
                    now_vn=now_vn,
                )
            if locked_txn.status in ("need_refund", "refunded", "manual_refund"):
                refund_reason = (
                    str(meta.get("refund_reason"))
                    if meta.get("refund_reason") is not None
                    else None
                )
                return _build_return_response(
                    rsp_code="02",
                    rsp_message="Order already confirmed",
                    is_valid=True,
                    is_duplicate=True,
                    outcome="need_refund",
                    is_late_callback=was_late,
                    needs_refund=True,
                    message=_describe_need_refund_message(
                        refund_reason, locked_res.code
                    ),
                    txn=locked_txn,
                    reservation=locked_res,
                    now_vn=now_vn,
                )
            can_retry = _compute_remaining_hold_seconds(locked_res, now_vn) > 0
            return _build_return_response(
                rsp_code="02",
                rsp_message="Order already confirmed",
                is_valid=True,
                is_duplicate=True,
                outcome="failed",
                can_retry=can_retry,
                message=_format_failure_message(locked_txn.response_code),
                txn=locked_txn,
                reservation=locked_res,
                now_vn=now_vn,
            )

        # 5. Chặn replay trùng `vnp_TransactionNo` trên một `txn_ref` khác
        if provider_txn_id is not None:
            other_txn_id = db.scalar(
                select(DepositTransaction.id).where(
                    DepositTransaction.provider_txn_id == provider_txn_id,
                    DepositTransaction.id != locked_txn.id,
                )
            )
            if other_txn_id is not None:
                db.add(
                    ReservationAuditLog(
                        reservation_id=locked_res.id,
                        actor_id=None,
                        action="payment_callback_duplicate_provider_txn",
                        old_value=None,
                        new_value={
                            "txn_ref": locked_txn.txn_ref,
                            "provider_txn_id": provider_txn_id,
                            "existing_transaction_id": other_txn_id,
                            "callback_source": source,
                        },
                        reason=(
                            f"Mã giao dịch VNPay {provider_txn_id} đã được gắn với "
                            f"giao dịch #{other_txn_id}; bỏ qua bản ghi trùng."
                        ),
                        created_at=now_vn,
                    )
                )
                db.commit()
                return _build_return_response(
                    rsp_code="02",
                    rsp_message="Order already confirmed",
                    is_valid=False,
                    is_duplicate=True,
                    outcome="error",
                    message="Mã giao dịch từ cổng thanh toán đã được ghi nhận trước đó.",
                    fallback_txn_ref=txn_ref,
                    fallback_response_code=response_code,
                )

        # 6. Quét hết hạn các đơn giữ chỗ quá 10p trên cùng bàn trong cùng lock
        expire_overdue_holds(
            db, now_override=now_vn, table_ids=[locked_res.table_id], commit=False
        )
        sanitized_meta = _sanitize_vnpay_callback_meta(params, source=source)

        # 7. Thanh toán thất bại / khách hủy -> giao dịch `failed`, đơn giữ `pending_deposit` để thử lại
        if not verification.is_success:
            locked_txn.status = "failed"
            locked_txn.hmac_verified = True
            locked_txn.provider_txn_id = provider_txn_id
            locked_txn.response_code = response_code
            locked_txn.processed_at = now_vn
            locked_txn.raw_callback_meta = {**sanitized_meta, "outcome": "failed"}

            db.add(
                ReservationAuditLog(
                    reservation_id=locked_res.id,
                    actor_id=None,
                    action="deposit_payment_failed",
                    old_value={
                        "reservation_status": locked_res.status,
                        "txn_status": "pending",
                    },
                    new_value={
                        "reservation_status": locked_res.status,
                        "txn_ref": locked_txn.txn_ref,
                        "provider_txn_id": provider_txn_id,
                        "response_code": response_code,
                        "txn_status": "failed",
                        "callback_source": source,
                    },
                    reason=(
                        f"Giao dịch đặt cọc {locked_txn.txn_ref} thất bại/bị hủy "
                        f"(mã {response_code or 'N/A'}); đơn giữ trạng thái '{locked_res.status}'."
                    ),
                    created_at=now_vn,
                )
            )
            try:
                db.commit()
            except IntegrityError as exc:
                db.rollback()
                if _is_duplicate_provider_txn_error(exc):
                    return _build_return_response(
                        rsp_code="02",
                        rsp_message="Order already confirmed",
                        is_valid=False,
                        is_duplicate=True,
                        outcome="error",
                        message="Mã giao dịch từ cổng thanh toán đã được ghi nhận trước đó.",
                        fallback_txn_ref=txn_ref,
                        fallback_response_code=response_code,
                    )
                raise

            can_retry = _compute_remaining_hold_seconds(locked_res, now_vn) > 0
            return _build_return_response(
                rsp_code="00",
                rsp_message="Confirm Success",
                is_valid=True,
                outcome="failed",
                can_retry=can_retry,
                message=_format_failure_message(response_code),
                txn=locked_txn,
                reservation=locked_res,
                now_vn=now_vn,
            )

        # 8. Thanh toán thành công (vnp_ResponseCode == "00")
        already_has_success = (
            db.scalar(
                select(DepositTransaction.id).where(
                    DepositTransaction.reservation_id == locked_res.id,
                    DepositTransaction.txn_type == "deposit",
                    DepositTransaction.status == "success",
                    DepositTransaction.id != locked_txn.id,
                )
            )
            is not None
        )

        outcome: PaymentCallbackOutcome
        is_late_callback = False
        needs_refund = False
        user_message: str

        if already_has_success or locked_res.status in (
            "confirmed",
            "checked_in",
            "completed",
        ):
            # Khách thanh toán trùng qua 2 giao dịch khác nhau -> KHÔNG ghi cọc 2 lần, đánh dấu hoàn cọc
            _mark_txn_need_refund(
                db,
                locked_txn=locked_txn,
                locked_res=locked_res,
                provider_txn_id=provider_txn_id,
                response_code=response_code,
                sanitized_meta=sanitized_meta,
                refund_reason="duplicate_payment",
                audit_action="deposit_duplicate_need_refund",
                audit_reason=(
                    f"Giao dịch {locked_txn.txn_ref} thành công nhưng đơn {locked_res.code} "
                    "đã được đặt cọc trước đó; đánh dấu Cần hoàn cọc."
                ),
                was_late=False,
                now_vn=now_vn,
            )
            outcome = "need_refund"
            needs_refund = True
            user_message = _describe_need_refund_message(
                "duplicate_payment", locked_res.code
            )

        elif locked_res.status in ("cancelled", "no_show"):
            _mark_txn_need_refund(
                db,
                locked_txn=locked_txn,
                locked_res=locked_res,
                provider_txn_id=provider_txn_id,
                response_code=response_code,
                sanitized_meta=sanitized_meta,
                refund_reason="reservation_cancelled",
                audit_action="deposit_cancelled_need_refund",
                audit_reason=(
                    f"Giao dịch {locked_txn.txn_ref} thành công nhưng đơn {locked_res.code} "
                    f"đã ở trạng thái '{locked_res.status}'; đánh dấu Cần hoàn cọc."
                ),
                was_late=True,
                now_vn=now_vn,
            )
            outcome = "need_refund"
            is_late_callback = True
            needs_refund = True
            user_message = _describe_need_refund_message(
                "reservation_cancelled", locked_res.code
            )

        elif locked_res.status == "pending_deposit":
            # Trong hạn giữ chỗ -> xác nhận đơn & đảm bảo mã đặt chỗ
            booking_code = _ensure_reservation_code(locked_res)
            old_paid = locked_res.deposit_paid
            locked_res.status = "confirmed"
            locked_res.hold_expires_at = None
            locked_res.deposit_paid = old_paid + locked_txn.amount
            locked_res.updated_at = now_vn

            locked_txn.status = "success"
            locked_txn.hmac_verified = True
            locked_txn.provider_txn_id = provider_txn_id
            locked_txn.response_code = response_code
            locked_txn.processed_at = now_vn
            locked_txn.raw_callback_meta = {
                **sanitized_meta,
                "outcome": "confirmed",
                "was_late": False,
            }

            db.add(
                ReservationAuditLog(
                    reservation_id=locked_res.id,
                    actor_id=None,
                    action="deposit_confirmed",
                    old_value={
                        "reservation_status": "pending_deposit",
                        "deposit_paid": old_paid,
                        "txn_status": "pending",
                    },
                    new_value={
                        "reservation_status": "confirmed",
                        "code": booking_code,
                        "deposit_paid": locked_res.deposit_paid,
                        "txn_ref": locked_txn.txn_ref,
                        "provider_txn_id": provider_txn_id,
                        "amount": locked_txn.amount,
                        "txn_status": "success",
                        "callback_source": source,
                    },
                    reason=(
                        f"Xác thực HMAC-SHA512 thành công giao dịch {locked_txn.txn_ref} "
                        f"({format_vnd(locked_txn.amount)}); đơn {booking_code} chuyển Đã xác nhận."
                    ),
                    created_at=now_vn,
                )
            )
            _queue_email_notification(
                db,
                reservation=locked_res,
                event_type="deposit_confirmed",
                now_vn=now_vn,
            )
            outcome = "confirmed"
            user_message = (
                f"Đặt cọc thành công {format_vnd(locked_txn.amount)}. "
                f"Đơn đặt chỗ của bạn đã được xác nhận với mã {booking_code}."
            )

        else:
            # locked_res.status == "expired": callback thành công đến muộn sau khi hết hạn giữ chỗ
            is_late_callback = True
            area = (
                db.get(Area, locked_table.area_id)
                if locked_table is not None
                else None
            )
            start_vn = _as_gmt7(locked_res.start_at)
            end_vn = _as_gmt7(locked_res.end_at)
            table_usable = (
                locked_table is not None
                and not locked_table.is_deleted
                and locked_table.status == "active"
                and area is not None
                and area.is_active
                and end_vn > now_vn
            )
            has_overlap = True
            if table_usable and locked_table is not None:
                has_overlap = _has_overlapping_active_reservation(
                    db,
                    table_id=locked_table.id,
                    slot_start=start_vn,
                    slot_end=end_vn,
                    now_vn=now_vn,
                )

            reconfirmed = False
            if table_usable and not has_overlap:
                booking_code = _ensure_reservation_code(locked_res)
                old_paid = locked_res.deposit_paid
                try:
                    with db.begin_nested():
                        locked_res.status = "confirmed"
                        locked_res.hold_expires_at = None
                        locked_res.deposit_paid = old_paid + locked_txn.amount
                        locked_res.updated_at = now_vn
                        db.flush()
                    reconfirmed = True
                except IntegrityError as exc:
                    if _is_overlap_integrity_error(exc):
                        db.refresh(locked_res)
                        reconfirmed = False
                    else:
                        raise

            if reconfirmed:
                booking_code = locked_res.code
                locked_txn.status = "success"
                locked_txn.hmac_verified = True
                locked_txn.provider_txn_id = provider_txn_id
                locked_txn.response_code = response_code
                locked_txn.processed_at = now_vn
                locked_txn.raw_callback_meta = {
                    **sanitized_meta,
                    "outcome": "confirmed_late",
                    "was_late": True,
                }
                db.add(
                    ReservationAuditLog(
                        reservation_id=locked_res.id,
                        actor_id=None,
                        action="deposit_confirmed_late",
                        old_value={
                            "reservation_status": "expired",
                            "deposit_paid": locked_res.deposit_paid - locked_txn.amount,
                            "txn_status": "pending",
                        },
                        new_value={
                            "reservation_status": "confirmed",
                            "code": booking_code,
                            "deposit_paid": locked_res.deposit_paid,
                            "txn_ref": locked_txn.txn_ref,
                            "provider_txn_id": provider_txn_id,
                            "amount": locked_txn.amount,
                            "txn_status": "success",
                            "was_late": True,
                            "callback_source": source,
                        },
                        reason=(
                            f"Callback giao dịch {locked_txn.txn_ref} đến muộn sau khi hết hạn giữ chỗ, "
                            f"bàn vẫn còn trống -> xác nhận lại đơn {booking_code}."
                        ),
                        created_at=now_vn,
                    )
                )
                _queue_email_notification(
                    db,
                    reservation=locked_res,
                    event_type="deposit_confirmed",
                    now_vn=now_vn,
                )
                outcome = "confirmed_late"
                user_message = (
                    f"Giao dịch đến sau khi hết hạn giữ bàn tạm thời, nhưng bàn vẫn còn trống. "
                    f"Đơn đặt chỗ của bạn đã được xác nhận với mã {booking_code}."
                )
            else:
                _mark_txn_need_refund(
                    db,
                    locked_txn=locked_txn,
                    locked_res=locked_res,
                    provider_txn_id=provider_txn_id,
                    response_code=response_code,
                    sanitized_meta=sanitized_meta,
                    refund_reason="late_table_taken",
                    audit_action="deposit_late_need_refund",
                    audit_reason=(
                        f"Callback giao dịch {locked_txn.txn_ref} đến muộn sau khi đơn "
                        f"{locked_res.code} hết hạn và bàn không còn khả dụng; "
                        "đánh dấu Cần hoàn cọc và xếp hàng thông báo khách."
                    ),
                    was_late=True,
                    now_vn=now_vn,
                )
                outcome = "need_refund"
                needs_refund = True
                user_message = _describe_need_refund_message(
                    "late_table_taken", locked_res.code
                )

        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            if _is_duplicate_provider_txn_error(exc):
                return _build_return_response(
                    rsp_code="02",
                    rsp_message="Order already confirmed",
                    is_valid=False,
                    is_duplicate=True,
                    outcome="error",
                    message="Mã giao dịch từ cổng thanh toán đã được ghi nhận trước đó.",
                    fallback_txn_ref=txn_ref,
                    fallback_response_code=response_code,
                )
            raise

        logger.info(
            "Xử lý callback VNPay (%s) xong cho %s (đơn %s): outcome=%s, txn_status=%s, res_status=%s",
            source,
            locked_txn.txn_ref,
            locked_res.code,
            outcome,
            locked_txn.status,
            locked_res.status,
        )
        dispatch_res_id = (
            locked_res.id
            if outcome in ("confirmed", "confirmed_late", "need_refund")
            else None
        )
        result_response = _build_return_response(
            rsp_code="00",
            rsp_message="Confirm Success",
            is_valid=True,
            outcome=outcome,
            is_late_callback=is_late_callback,
            needs_refund=needs_refund,
            message=user_message,
            txn=locked_txn,
            reservation=locked_res,
            now_vn=now_vn,
        )

    # Gửi email thông báo ngoài khóa giao dịch để lỗi SMTP/Brevo không bao giờ chặn IPN
    if dispatch_res_id is not None:
        try:
            dispatch_pending_email_notifications(
                db,
                reservation_id=dispatch_res_id,
                now_override=now_vn,
            )
        except Exception:  # noqa: BLE001
            logger.exception(
                "Lỗi khi gửi email thông báo sau callback VNPay cho đơn #%s",
                dispatch_res_id,
            )

    return result_response
