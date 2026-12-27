"""Dịch vụ xử lý hàng đợi gửi Email xác nhận & hủy đặt chỗ kèm retry tối đa 3 lần (FR-10 — US-27)."""

from __future__ import annotations

from datetime import datetime
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import now_gmt7
from app.models.core_models import (
    Area,
    BusinessConfig,
    DepositTransaction,
    DiningTable,
    Dish,
    Notification,
    Reservation,
    ReservationAuditLog,
    ReservationItem,
    User,
)
from app.schemas.notification_schemas import (
    NOTIFICATION_EVENT_LABELS,
    NOTIFICATION_STATUS_LABELS,
    NotificationDispatchResponse,
    NotificationLogItem,
    ReservationNotificationListResponse,
)
from app.services.availability_service import _as_gmt7
from app.services.email_service import (
    DEFAULT_REFUND_FULL_HOURS,
    DEFAULT_REFUND_HALF_HOURS,
    MAX_EMAIL_RETRY_ATTEMPTS,
    OutboxEmail,
    ReservationEmailItem,
    build_refund_notice_email,
    build_reservation_cancelled_email,
    build_reservation_confirmed_email,
    build_reservation_updated_email,
    send_email_with_result,
)

logger = logging.getLogger(__name__)

MAX_NOTIFICATION_RETRIES = MAX_EMAIL_RETRY_ATTEMPTS
DISPATCHABLE_EMAIL_EVENTS: tuple[str, ...] = (
    "deposit_confirmed",
    "reservation_cancelled",
    "reservation_updated",
    "refund_notice",
)


class NotificationServiceError(Exception):
    """Ngoại lệ nghiệp vụ khi truy vấn hoặc gửi lại thông báo đơn đặt chỗ."""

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


def _to_notification_log_item(
    notif: Notification,
    *,
    reservation_code: str,
) -> NotificationLogItem:
    return NotificationLogItem(
        id=notif.id,
        reservation_id=notif.reservation_id,
        reservation_code=reservation_code,
        channel=notif.channel,  # type: ignore[arg-type]
        recipient=notif.recipient,
        event_type=notif.event_type,  # type: ignore[arg-type]
        event_label=NOTIFICATION_EVENT_LABELS.get(notif.event_type, notif.event_type),
        status=notif.status,  # type: ignore[arg-type]
        status_label=NOTIFICATION_STATUS_LABELS.get(notif.status, notif.status),
        retry_count=notif.retry_count,
        max_retries=MAX_NOTIFICATION_RETRIES,
        provider_message_id=notif.provider_message_id,
        scheduled_at=(
            _as_gmt7(notif.scheduled_at) if notif.scheduled_at is not None else None
        ),
        sent_at=_as_gmt7(notif.sent_at) if notif.sent_at is not None else None,
        error_message=notif.error_message,
        created_at=_as_gmt7(notif.created_at),
    )


def _load_email_items(db: Session, reservation_id: int) -> list[ReservationEmailItem]:
    rows = list(
        db.scalars(
            select(ReservationItem)
            .where(ReservationItem.reservation_id == reservation_id)
            .order_by(ReservationItem.id.asc())
        ).all()
    )
    if not rows:
        return []
    dish_ids = sorted({r.dish_id for r in rows})
    dishes_map = {
        d.id: d
        for d in db.scalars(select(Dish).where(Dish.id.in_(dish_ids))).all()
    }
    result: list[ReservationEmailItem] = []
    for row in rows:
        dish = dishes_map.get(row.dish_id)
        result.append(
            ReservationEmailItem(
                dish_name=dish.name if dish is not None else f"Món #{row.dish_id}",
                quantity=row.quantity,
                unit_price_locked=row.unit_price_locked,
                line_total=row.unit_price_locked * row.quantity,
                note=row.note,
            )
        )
    return result


def _find_latest_refund_txn_ref(db: Session, reservation_id: int) -> str | None:
    refund_txn = db.scalar(
        select(DepositTransaction)
        .where(
            DepositTransaction.reservation_id == reservation_id,
            DepositTransaction.txn_type == "refund",
        )
        .order_by(DepositTransaction.id.desc())
        .limit(1)
    )
    if refund_txn is not None:
        return refund_txn.txn_ref

    fallback_txn = db.scalar(
        select(DepositTransaction)
        .where(
            DepositTransaction.reservation_id == reservation_id,
            DepositTransaction.status.in_(("need_refund", "manual_refund", "refunded")),
        )
        .order_by(DepositTransaction.id.desc())
        .limit(1)
    )
    return fallback_txn.txn_ref if fallback_txn is not None else None


def _load_cancellation_policy_hours(db: Session) -> tuple[int, int]:
    """Đọc mốc hoàn cọc 100% và 50% từ bảng `business_configs` (đồng bộ US-20)."""
    rows = db.scalars(
        select(BusinessConfig).where(
            BusinessConfig.key.in_(("refund_full_hours", "refund_half_hours"))
        )
    ).all()
    cfg = {row.key: row.value for row in rows}

    def _parse_int(raw: object, default: int, min_val: int, max_val: int) -> int:
        if isinstance(raw, bool):
            return default
        try:
            parsed = int(raw)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return default
        if parsed < min_val:
            return default
        return min(parsed, max_val)

    full_h = _parse_int(
        cfg.get("refund_full_hours"), DEFAULT_REFUND_FULL_HOURS, 2, 720
    )
    half_h = _parse_int(
        cfg.get("refund_half_hours"),
        DEFAULT_REFUND_HALF_HOURS,
        0,
        max(0, full_h - 1),
    )
    return full_h, half_h


def _compose_email_for_notification(
    db: Session,
    *,
    notif: Notification,
    reservation: Reservation,
    now_vn: datetime,
) -> OutboxEmail | None:
    recipient = (notif.recipient or reservation.customer_email or "").strip()
    if not recipient or "@" not in recipient:
        return None

    table = db.get(DiningTable, reservation.table_id)
    area = db.get(Area, table.area_id) if table is not None else None
    table_code = table.code if table is not None else f"Bàn #{reservation.table_id}"
    area_name = area.name if area is not None else "Nhà hàng Vườn Phố"
    customer_name = (reservation.customer_name or "Quý khách").strip() or "Quý khách"
    refund_full_hours, refund_half_hours = _load_cancellation_policy_hours(db)

    start_at = _as_gmt7(reservation.start_at)
    end_at = _as_gmt7(reservation.end_at)
    booking_date_str = start_at.strftime("%d/%m/%Y")
    start_time = start_at.strftime("%H:%M")
    end_time = end_at.strftime("%H:%M")

    if notif.event_type == "deposit_confirmed":
        email_items = _load_email_items(db, reservation.id)
        return build_reservation_confirmed_email(
            to_email=recipient,
            customer_name=customer_name,
            reservation_code=reservation.code,
            booking_date_str=booking_date_str,
            start_time=start_time,
            end_time=end_time,
            area_name=area_name,
            table_code=table_code,
            guest_count=reservation.guest_count,
            deposit_paid=reservation.deposit_paid,
            total_food_amount=reservation.total_food_amount,
            items=email_items,
            note=reservation.note,
            refund_full_hours=refund_full_hours,
            refund_half_hours=refund_half_hours,
        )

    if notif.event_type == "reservation_cancelled":
        cancelled_at_vn = (
            _as_gmt7(reservation.cancelled_at)
            if reservation.cancelled_at is not None
            else now_vn
        )
        refund_ref = (
            _find_latest_refund_txn_ref(db, reservation.id)
            if reservation.refund_amount > 0
            else None
        )
        return build_reservation_cancelled_email(
            to_email=recipient,
            customer_name=customer_name,
            reservation_code=reservation.code,
            booking_date_str=booking_date_str,
            start_time=start_time,
            end_time=end_time,
            area_name=area_name,
            table_code=table_code,
            guest_count=reservation.guest_count,
            cancelled_at_str=cancelled_at_vn.strftime("%H:%M ngày %d/%m/%Y"),
            deposit_paid=reservation.deposit_paid,
            refund_amount=reservation.refund_amount,
            refund_txn_ref=refund_ref,
            cancel_reason=reservation.cancel_reason,
            refund_full_hours=refund_full_hours,
            refund_half_hours=refund_half_hours,
        )

    if notif.event_type == "refund_notice":
        refund_ref = _find_latest_refund_txn_ref(db, reservation.id)
        return build_refund_notice_email(
            to_email=recipient,
            customer_name=customer_name,
            reservation_code=reservation.code,
            booking_date_str=booking_date_str,
            start_time=start_time,
            end_time=end_time,
            area_name=area_name,
            table_code=table_code,
            refund_amount=reservation.refund_amount,
            refund_txn_ref=refund_ref,
            refund_full_hours=refund_full_hours,
            refund_half_hours=refund_half_hours,
        )

    if notif.event_type == "reservation_updated":
        latest_reassign = db.scalar(
            select(ReservationAuditLog)
            .where(
                ReservationAuditLog.reservation_id == reservation.id,
                ReservationAuditLog.action == "reservation_reassigned",
            )
            .order_by(ReservationAuditLog.id.desc())
            .limit(1)
        )
        old_val = (
            latest_reassign.old_value
            if latest_reassign is not None
            and isinstance(latest_reassign.old_value, dict)
            else {}
        )
        new_val = (
            latest_reassign.new_value
            if latest_reassign is not None
            and isinstance(latest_reassign.new_value, dict)
            else {}
        )

        def _fmt_iso_date(raw: object, fallback: str) -> str:
            if isinstance(raw, str) and len(raw) >= 10:
                parts = raw[:10].split("-")
                if len(parts) == 3:
                    return f"{parts[2]}/{parts[1]}/{parts[0]}"
            return fallback

        old_date_str = _fmt_iso_date(old_val.get("booking_date"), booking_date_str)
        old_start_str = str(old_val.get("start_time") or start_time)
        old_end_str = str(old_val.get("end_time") or end_time)
        old_area_str = str(old_val.get("area_name") or area_name)
        old_table_str = str(old_val.get("table_code") or table_code)

        new_date_str = _fmt_iso_date(new_val.get("booking_date"), booking_date_str)
        new_start_str = str(new_val.get("start_time") or start_time)
        new_end_str = str(new_val.get("end_time") or end_time)
        new_area_str = str(new_val.get("area_name") or area_name)
        new_table_str = str(new_val.get("table_code") or table_code)

        updated_at_vn = (
            _as_gmt7(latest_reassign.created_at)
            if latest_reassign is not None and latest_reassign.created_at is not None
            else now_vn
        )
        change_reason = (
            latest_reassign.reason
            if latest_reassign is not None and latest_reassign.reason
            else None
        )
        return build_reservation_updated_email(
            to_email=recipient,
            customer_name=customer_name,
            reservation_code=reservation.code,
            old_booking_date_str=old_date_str,
            old_start_time=old_start_str,
            old_end_time=old_end_str,
            old_area_name=old_area_str,
            old_table_code=old_table_str,
            new_booking_date_str=new_date_str,
            new_start_time=new_start_str,
            new_end_time=new_end_str,
            new_area_name=new_area_str,
            new_table_code=new_table_str,
            guest_count=reservation.guest_count,
            updated_at_str=updated_at_vn.strftime("%H:%M ngày %d/%m/%Y"),
            change_reason=change_reason,
        )

    return None


def dispatch_single_notification(
    db: Session,
    notification_id: int,
    *,
    now_override: datetime | None = None,
    retry_backoff_seconds: float | None = None,
) -> NotificationLogItem:
    """Thực thi gửi một bản ghi `Notification` kênh email kèm retry tối đa 3 lần & lưu trạng thái."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    notif = db.get(Notification, notification_id)
    if notif is None:
        raise NotificationServiceError(
            code="NOTIFICATION_NOT_FOUND",
            message="Không tìm thấy bản ghi thông báo yêu cầu.",
            status_code=404,
        )

    reservation = db.get(Reservation, notif.reservation_id)
    if reservation is None:
        raise NotificationServiceError(
            code="RESERVATION_NOT_FOUND",
            message="Không tìm thấy đơn đặt chỗ gắn với thông báo này.",
            status_code=404,
        )

    if notif.status in ("sent", "skipped"):
        return _to_notification_log_item(notif, reservation_code=reservation.code)

    if notif.channel != "email" or notif.event_type not in DISPATCHABLE_EMAIL_EVENTS:
        return _to_notification_log_item(notif, reservation_code=reservation.code)

    if notif.retry_count >= MAX_NOTIFICATION_RETRIES:
        if notif.status != "failed":
            notif.status = "failed"
            db.commit()
            db.refresh(notif)
        return _to_notification_log_item(notif, reservation_code=reservation.code)

    email_msg = _compose_email_for_notification(
        db, notif=notif, reservation=reservation, now_vn=now_vn
    )
    if email_msg is None:
        notif.status = "failed"
        notif.retry_count = min(MAX_NOTIFICATION_RETRIES, notif.retry_count + 1)
        notif.error_message = "Thiếu địa chỉ email người nhận hợp lệ."
        db.add(
            ReservationAuditLog(
                reservation_id=reservation.id,
                actor_id=None,
                action="notification_email_failed",
                old_value={"status": "pending"},
                new_value={
                    "notification_id": notif.id,
                    "event_type": notif.event_type,
                    "status": "failed",
                    "retry_count": notif.retry_count,
                    "error_message": notif.error_message,
                },
                reason=f"Không thể gửi {notif.event_type} cho đơn {reservation.code} do thiếu email hợp lệ.",
                created_at=now_vn,
            )
        )
        db.commit()
        db.refresh(notif)
        return _to_notification_log_item(notif, reservation_code=reservation.code)

    remaining_attempts = max(1, MAX_NOTIFICATION_RETRIES - notif.retry_count)
    send_result = send_email_with_result(
        email_msg,
        max_retries=remaining_attempts,
        retry_backoff_seconds=retry_backoff_seconds,
    )

    old_status = notif.status
    old_retry = notif.retry_count
    if send_result.success:
        notif.status = "sent"
        notif.retry_count = min(
            MAX_NOTIFICATION_RETRIES, old_retry + send_result.retries_used
        )
        notif.sent_at = now_vn
        notif.provider_message_id = send_result.provider_message_id
        notif.error_message = None
        db.add(
            ReservationAuditLog(
                reservation_id=reservation.id,
                actor_id=None,
                action="notification_email_sent",
                old_value={"status": old_status, "retry_count": old_retry},
                new_value={
                    "notification_id": notif.id,
                    "event_type": notif.event_type,
                    "status": "sent",
                    "retry_count": notif.retry_count,
                    "provider": send_result.provider,
                    "provider_message_id": notif.provider_message_id,
                },
                reason=(
                    f"Đã gửi {NOTIFICATION_EVENT_LABELS.get(notif.event_type, notif.event_type)} "
                    f"cho đơn {reservation.code} (lần thử: {send_result.attempts})."
                ),
                created_at=now_vn,
            )
        )
    else:
        notif.status = "failed"
        notif.retry_count = min(
            MAX_NOTIFICATION_RETRIES, old_retry + send_result.retries_used
        )
        notif.error_message = send_result.error_message
        db.add(
            ReservationAuditLog(
                reservation_id=reservation.id,
                actor_id=None,
                action="notification_email_failed",
                old_value={"status": old_status, "retry_count": old_retry},
                new_value={
                    "notification_id": notif.id,
                    "event_type": notif.event_type,
                    "status": "failed",
                    "retry_count": notif.retry_count,
                    "provider": send_result.provider,
                    "error_message": notif.error_message,
                },
                reason=(
                    f"Gửi {NOTIFICATION_EVENT_LABELS.get(notif.event_type, notif.event_type)} "
                    f"cho đơn {reservation.code} thất bại sau {notif.retry_count}/{MAX_NOTIFICATION_RETRIES} lần thử."
                ),
                created_at=now_vn,
            )
        )

    db.commit()
    db.refresh(notif)
    return _to_notification_log_item(notif, reservation_code=reservation.code)


def dispatch_pending_email_notifications(
    db: Session,
    *,
    reservation_id: int | None = None,
    limit: int = 50,
    now_override: datetime | None = None,
    retry_backoff_seconds: float | None = None,
) -> NotificationDispatchResponse:
    """Quét và gửi toàn bộ Email xác nhận/hủy/hoàn cọc đang ở trạng thái `pending`."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    stmt = (
        select(Notification)
        .where(
            Notification.channel == "email",
            Notification.event_type.in_(DISPATCHABLE_EMAIL_EVENTS),
            Notification.status == "pending",
            Notification.retry_count < MAX_NOTIFICATION_RETRIES,
        )
        .order_by(Notification.id.asc())
        .limit(max(1, min(limit, 200)))
    )
    if reservation_id is not None:
        stmt = stmt.where(Notification.reservation_id == reservation_id)

    candidates = list(db.scalars(stmt).all())
    items: list[NotificationLogItem] = []
    sent_count = 0
    failed_count = 0
    skipped_count = 0

    for notif in candidates:
        if notif.scheduled_at is not None and _as_gmt7(notif.scheduled_at) > now_vn:
            continue
        try:
            item = dispatch_single_notification(
                db,
                notif.id,
                now_override=now_vn,
                retry_backoff_seconds=retry_backoff_seconds,
            )
            items.append(item)
            if item.status == "sent":
                sent_count += 1
            elif item.status == "failed":
                failed_count += 1
            elif item.status == "skipped":
                skipped_count += 1
        except Exception:  # noqa: BLE001
            db.rollback()
            logger.exception("Lỗi không mong đợi khi gửi notification #%s", notif.id)

    return NotificationDispatchResponse(
        processed_count=len(items),
        sent_count=sent_count,
        failed_count=failed_count,
        skipped_count=skipped_count,
        checked_at=now_vn,
        items=items,
    )


def resend_notification(
    db: Session,
    *,
    actor: User,
    notification_id: int,
    now_override: datetime | None = None,
    retry_backoff_seconds: float | None = None,
) -> NotificationLogItem:
    """Cho phép Nhân viên/Quản lý kích hoạt gửi lại một Email thông báo bị lỗi sau khi khắc phục cấu hình."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    notif = db.get(Notification, notification_id)
    if notif is None:
        raise NotificationServiceError(
            code="NOTIFICATION_NOT_FOUND",
            message="Không tìm thấy bản ghi thông báo yêu cầu.",
            status_code=404,
        )
    if notif.channel != "email" or notif.event_type not in DISPATCHABLE_EMAIL_EVENTS:
        raise NotificationServiceError(
            code="NOTIFICATION_EVENT_UNSUPPORTED",
            message=(
                "Chỉ hỗ trợ gửi lại cho email xác nhận đặt cọc, cập nhật bàn/giờ, "
                "hủy đặt chỗ hoặc thông báo hoàn cọc."
            ),
            status_code=400,
        )
    if notif.status == "sent":
        raise NotificationServiceError(
            code="NOTIFICATION_ALREADY_SENT",
            message="Thông báo này đã được gửi thành công trước đó.",
            status_code=409,
        )
    if notif.status == "skipped":
        raise NotificationServiceError(
            code="NOTIFICATION_SKIPPED",
            message="Thông báo này đã bị bỏ qua và không thể gửi lại.",
            status_code=409,
        )

    old_status = notif.status
    old_retry = notif.retry_count
    notif.status = "pending"
    notif.retry_count = 0
    notif.error_message = None
    db.add(
        ReservationAuditLog(
            reservation_id=notif.reservation_id,
            actor_id=actor.id,
            action="notification_manual_resend",
            old_value={"status": old_status, "retry_count": old_retry},
            new_value={"notification_id": notif.id, "status": "pending", "retry_count": 0},
            reason=f"Nhân sự #{actor.id} ({actor.role}) kích hoạt gửi lại thông báo #{notif.id}.",
            created_at=now_vn,
        )
    )
    db.commit()
    return dispatch_single_notification(
        db,
        notif.id,
        now_override=now_vn,
        retry_backoff_seconds=retry_backoff_seconds,
    )


def list_reservation_notifications(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
) -> ReservationNotificationListResponse:
    """Xem nhật ký trạng thái gửi thông báo Email/SMS gắn với một đơn đặt chỗ (chủ đơn / NV / QL)."""
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise NotificationServiceError(
            code="RESERVATION_NOT_FOUND",
            message="Không tìm thấy đơn đặt chỗ yêu cầu.",
            status_code=404,
        )

    is_privileged = current_user.role in ("staff", "manager")
    if not is_privileged and reservation.user_id != current_user.id:
        db.add(
            ReservationAuditLog(
                reservation_id=reservation.id,
                actor_id=current_user.id,
                action="rbac_access_denied",
                old_value={"user_role": current_user.role},
                new_value={
                    "target_reservation_id": reservation.id,
                    "owner_user_id": reservation.user_id,
                    "attempted_action": "list_reservation_notifications",
                },
                reason=(
                    f"Truy cập ngoài quyền: người dùng #{current_user.id} ({current_user.role}) "
                    f"cố xem nhật ký thông báo của đơn #{reservation.id}."
                ),
            )
        )
        db.commit()
        raise NotificationServiceError(
            code="FORBIDDEN",
            message="Bạn không có quyền xem lịch sử thông báo của đơn đặt chỗ này.",
            status_code=403,
        )

    rows = list(
        db.scalars(
            select(Notification)
            .where(Notification.reservation_id == reservation.id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
        ).all()
    )
    items = [
        _to_notification_log_item(row, reservation_code=reservation.code)
        for row in rows
    ]
    return ReservationNotificationListResponse(
        reservation_id=reservation.id,
        reservation_code=reservation.code,
        total=len(items),
        items=items,
    )
