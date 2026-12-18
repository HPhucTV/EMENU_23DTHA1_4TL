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

from datetime import datetime
import logging
import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.timezone import format_vnd, now_gmt7
from app.models.core_models import (
    DepositTransaction,
    DiningTable,
    Dish,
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
)
from app.schemas.reservation_schemas import (
    RESERVATION_STATUS_LABELS,
    PreorderConfirmRequest,
)
from app.services.availability_service import _as_gmt7
from app.services.payment import (
    PaymentGatewayError,
    PaymentUrlRequest,
    get_payment_gateway,
)
from app.services.reservation_service import (
    ReservationServiceError,
    _find_latest_preorder_confirm_log,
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


def create_deposit_payment(
    db: Session,
    *,
    current_user: User,
    payload: DepositCreateRequest,
    client_ip: str | None,
    now_override: datetime | None = None,
    settings: Settings | None = None,
) -> DepositCreateResponse:
    """Tạo giao dịch đặt cọc `pending` và sinh URL chuyển hướng sang cổng Sandbox (US-24)."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    cfg = settings or get_settings()

    if not payload.accepted_cancellation_policy:
        raise PaymentServiceError(
            code="POLICY_NOT_ACCEPTED",
            message=(
                "Vui lòng đọc và đồng ý chính sách đặt cọc, hủy đặt chỗ "
                "trước khi chuyển sang cổng thanh toán."
            ),
            status_code=400,
        )

    # Kiểm tra cấu hình cổng Sandbox trước khi ghi bất kỳ bản ghi nào vào CSDL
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

        created_txn: DepositTransaction | None = None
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
            expires_at=hold_expires_vn,
            remaining_seconds=remaining_seconds,
            reservation_status=res_status,  # type: ignore[arg-type]
            reservation_status_label=RESERVATION_STATUS_LABELS.get(
                res_status, res_status
            ),
        )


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
