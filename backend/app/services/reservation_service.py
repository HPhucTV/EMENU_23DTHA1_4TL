"""Dịch vụ giữ chỗ tạm thời 10 phút, chống trùng bàn trong cùng transaction & tự động hết hạn (FR-05 — US-18).

Cơ chế chống trùng bàn 2 lớp:
1. Tầng giao dịch (Transaction): Khóa hàng bàn (`SELECT ... FOR UPDATE` trên PostgreSQL;
   lock theo tiến trình riêng cho dialect SQLite khi chạy test local), tự động chuyển trạng thái
   các đơn giữ chỗ đã quá hạn sang `expired` rồi kiểm tra chồng lấn `[start_at, end_at)` trước khi chèn.
2. Tầng CSDL (PostgreSQL 16): Ràng buộc `ex_reservations_no_overlapping_table_slot` (`EXCLUDE USING gist`)
   chặn tuyệt đối trùng bàn ở mức engine; mọi `IntegrityError` trùng lặp được bắt và chuyển thành `409 Conflict`
   kèm gợi ý bàn/khung giờ thay thế.
"""

from contextlib import nullcontext
from datetime import date, datetime, timedelta
import logging
import secrets
import threading
from typing import ContextManager

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timezone import VN_TZ, format_vnd, now_gmt7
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
from app.schemas.availability_schemas import (
    AvailabilitySuggestions,
    AvailableTableItem,
    BookingRulesSummary,
)
from app.schemas.payment_schemas import (
    DEPOSIT_TXN_STATUS_LABELS,
    PAYMENT_PROVIDER_LABELS,
)
from app.schemas.reservation_schemas import (
    CancellationPolicySummary,
    CancellationPolicyTier,
    DepositRuleType,
    ExpireHoldsResponse,
    MAX_PREORDER_ITEM_QUANTITY,
    PreorderConfirmRequest,
    RESERVATION_STATUS_LABELS,
    RefundRequestBrief,
    RefundRequestListResponse,
    ReservationActionResponse,
    ReservationCancelPreviewResponse,
    ReservationCancelRequest,
    ReservationCancelResponse,
    ReservationCartResponse,
    ReservationDetail,
    ReservationHoldCreateRequest,
    ReservationItemAddRequest,
    ReservationItemDetail,
    ReservationItemUpdateRequest,
    ReservationListResponse,
    ReservationPreDepositSummaryResponse,
)
from app.services.availability_service import (
    AvailabilityError,
    BLOCKING_RESERVATION_STATUSES,
    _as_gmt7,
    _generate_day_slot_starts,
    _parse_hhmm,
    check_table_availability,
    load_booking_rules,
)
from app.services.notification_service import dispatch_pending_email_notifications

logger = logging.getLogger(__name__)

DEFAULT_DEPOSIT_MIN_PER_GUEST_VND = 50_000
DEFAULT_DEPOSIT_PERCENT_WITH_FOOD = 30
DEFAULT_PREORDER_EDIT_CUTOFF_HOURS = 2
DEFAULT_REFUND_FULL_HOURS = 24
DEFAULT_REFUND_HALF_HOURS = 2
DEFAULT_NOSHOW_GRACE_MINUTES = 15

DISH_STATUS_LABELS: dict[str, str] = {
    "available": "Đang bán",
    "out_of_stock": "Tạm hết",
    "discontinued": "Ngừng bán",
}

# Chỉ áp dụng cho dialect SQLite (không hỗ trợ FOR UPDATE & EXCLUDE USING gist);
# PostgreSQL chạy hoàn toàn bằng row lock + exclusion constraint thật ở tầng CSDL.
_SQLITE_HOLD_LOCK = threading.RLock()


class ReservationServiceError(Exception):
    """Ngoại lệ nghiệp vụ khi tạo/truy vấn đơn đặt chỗ."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        suggestions: AvailabilitySuggestions | None = None,
        alternative_tables: list[AvailableTableItem] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.suggestions = suggestions
        self.alternative_tables = alternative_tables or []


def _dialect_name(db: Session) -> str:
    bind = db.get_bind()
    return bind.dialect.name if bind is not None else ""


def _sqlite_transaction_guard(db: Session) -> ContextManager[object]:
    if _dialect_name(db) == "sqlite":
        return _SQLITE_HOLD_LOCK
    return nullcontext()


def _load_deposit_min_per_guest_vnd(db: Session) -> int:
    row = db.scalar(
        select(BusinessConfig).where(
            BusinessConfig.key == "deposit_min_per_guest_vnd"
        )
    )
    if row is None:
        return DEFAULT_DEPOSIT_MIN_PER_GUEST_VND
    try:
        val = int(row.value)  # type: ignore[arg-type]
        return val if val >= 0 else DEFAULT_DEPOSIT_MIN_PER_GUEST_VND
    except (TypeError, ValueError):
        return DEFAULT_DEPOSIT_MIN_PER_GUEST_VND


def _generate_reservation_code(booking_date: date) -> str:
    token = secrets.token_hex(3).upper()
    return f"VP-{booking_date.strftime('%y%m%d')}-{token}"


def _is_overlap_integrity_error(exc: IntegrityError) -> bool:
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if sqlstate == "23P01":
        return True
    orig_text = f"{orig.__class__.__name__ if orig else ''} {orig or ''} {exc}"
    return (
        "ex_reservations_no_overlapping_table_slot" in orig_text
        or "ExclusionViolation" in orig_text
    )


def _is_duplicate_code_error(exc: IntegrityError) -> bool:
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    orig_text = f"{orig or ''} {exc}"
    return (
        sqlstate == "23505" and "reservations_code" in orig_text
    ) or "UNIQUE constraint failed: reservations.code" in orig_text


def _validate_slot_for_hold(
    db: Session,
    *,
    booking_date: date,
    time_slot: str,
    guests: int,
    area_id: int | None,
    rules: BookingRulesSummary,
    now_vn: datetime,
) -> tuple[datetime, datetime, Area | None]:
    """Kiểm tra ngày, giờ, bước 30p, giờ mở cửa và cửa sổ đặt trước 2h–30 ngày (GMT+7)."""
    if guests < 1 or guests > 50:
        raise ReservationServiceError(
            code="INVALID_GUEST_COUNT",
            message="Số lượng khách phải từ 1 đến 50 người.",
            status_code=400,
        )

    selected_area: Area | None = None
    if area_id is not None:
        selected_area = db.scalar(
            select(Area).where(Area.id == area_id, Area.is_active.is_(True))
        )
        if selected_area is None:
            raise ReservationServiceError(
                code="AREA_NOT_FOUND",
                message="Khu vực đã chọn không tồn tại hoặc đang ngưng hoạt động.",
                status_code=404,
            )

    try:
        day_starts = _generate_day_slot_starts(booking_date, rules)
        parsed_t = _parse_hhmm(time_slot)
        open_t = _parse_hhmm(rules.opening_hour, field_label="Giờ mở cửa")
    except AvailabilityError as exc:
        raise ReservationServiceError(
            code=exc.code,
            message=exc.message,
            status_code=exc.status_code,
        ) from exc

    if not day_starts:
        raise ReservationServiceError(
            code="NO_OPERATING_SLOTS",
            message="Cấu hình giờ mở cửa hiện tại không có khung giờ phục vụ hợp lệ.",
            status_code=400,
        )

    earliest_allowed = now_vn + timedelta(hours=rules.min_advance_hours)
    latest_allowed = now_vn + timedelta(days=rules.max_advance_days)

    if booking_date < now_vn.date():
        raise ReservationServiceError(
            code="BOOKING_WINDOW_OUT_OF_RANGE",
            message=(
                f"Ngày đặt bàn không hợp lệ. Chỉ cho phép đặt trước từ "
                f"{rules.min_advance_hours} giờ đến {rules.max_advance_days} ngày (GMT+7)."
            ),
            status_code=400,
        )

    minutes_from_open = (parsed_t.hour * 60 + parsed_t.minute) - (
        open_t.hour * 60 + open_t.minute
    )
    if minutes_from_open % rules.slot_step_minutes != 0:
        raise ReservationServiceError(
            code="INVALID_TIME_SLOT_STEP",
            message=(
                f"Khung giờ đặt bàn phải chia theo bước {rules.slot_step_minutes} phút "
                "(VD: 18:00, 18:30, 19:00)."
            ),
            status_code=400,
        )

    slot_start = datetime.combine(booking_date, parsed_t, tzinfo=VN_TZ)
    if slot_start not in day_starts:
        last_slot_str = day_starts[-1].strftime("%H:%M")
        raise ReservationServiceError(
            code="OUTSIDE_OPERATING_HOURS",
            message=(
                f"Nhà hàng phục vụ từ {rules.opening_hour} đến {rules.closing_hour} "
                f"(nhận khách đặt bàn đến {last_slot_str} cho lượt {rules.serving_duration_minutes} phút)."
            ),
            status_code=400,
        )

    if slot_start < earliest_allowed:
        raise ReservationServiceError(
            code="BOOKING_WINDOW_OUT_OF_RANGE",
            message=(
                f"Vui lòng đặt bàn trước giờ hẹn tối thiểu {rules.min_advance_hours} giờ "
                f"(sớm nhất từ {earliest_allowed.strftime('%H:%M ngày %d/%m/%Y')}, GMT+7)."
            ),
            status_code=400,
        )
    if slot_start > latest_allowed:
        raise ReservationServiceError(
            code="BOOKING_WINDOW_OUT_OF_RANGE",
            message=(
                f"Chỉ cho phép đặt bàn trước tối đa {rules.max_advance_days} ngày (GMT+7)."
            ),
            status_code=400,
        )

    slot_end = slot_start + timedelta(minutes=rules.serving_duration_minutes)
    return slot_start, slot_end, selected_area


def _build_conflict_suggestions(
    db: Session,
    *,
    booking_date: date,
    time_slot: str,
    guests: int,
    area_id: int | None,
    now_vn: datetime,
) -> tuple[AvailabilitySuggestions, list[AvailableTableItem]]:
    """Truy xuất gợi ý bàn trống khác cùng giờ / khu vực khác / khung giờ gần nhất khi bị trùng."""
    try:
        avail = check_table_availability(
            db,
            booking_date=booking_date,
            guests=guests,
            time_slot=time_slot,
            area_id=area_id,
            now_override=now_vn,
        )
        alt_tables = list(avail.available_tables)
        suggestions = avail.suggestions
        if alt_tables and not suggestions.message:
            rec = alt_tables[0]
            suggestions = AvailabilitySuggestions(
                message=(
                    f"Vẫn còn {len(alt_tables)} bàn trống khác phù hợp vào lúc {time_slot} "
                    f"(gợi ý: bàn {rec.code} · {rec.capacity} chỗ tại {rec.area_name})."
                ),
                alternative_areas=suggestions.alternative_areas,
                nearby_time_slots=suggestions.nearby_time_slots,
                combinable_table_hint=suggestions.combinable_table_hint,
            )
        return suggestions, alt_tables
    except AvailabilityError:
        return AvailabilitySuggestions(), []


def _load_reservation_enrichment_maps(
    db: Session,
    reservation_ids: list[int],
) -> tuple[
    dict[int, tuple[int, int]],
    dict[int, tuple[str, str]],
    dict[int, tuple[str, str, str]],
]:
    """Tải hàng loạt số lượng món, giao dịch cọc gần nhất và trạng thái hoàn cọc để tránh N+1."""
    if not reservation_ids:
        return {}, {}, {}

    item_counts: dict[int, tuple[int, int]] = {}
    for res_id, qty in db.execute(
        select(ReservationItem.reservation_id, ReservationItem.quantity).where(
            ReservationItem.reservation_id.in_(reservation_ids)
        )
    ).all():
        lines, total_qty = item_counts.get(res_id, (0, 0))
        item_counts[res_id] = (lines + 1, total_qty + int(qty))

    txns = list(
        db.scalars(
            select(DepositTransaction)
            .where(DepositTransaction.reservation_id.in_(reservation_ids))
            .order_by(DepositTransaction.id.desc())
        ).all()
    )

    payment_info: dict[int, tuple[str, str]] = {}
    payment_has_success: set[int] = set()
    refund_info: dict[int, tuple[str, str, str]] = {}
    refund_has_explicit: set[int] = set()

    for txn in txns:
        res_id = txn.reservation_id
        provider_label = PAYMENT_PROVIDER_LABELS.get(txn.provider, txn.provider)
        status_label = DEPOSIT_TXN_STATUS_LABELS.get(txn.status, txn.status)
        if txn.txn_type == "deposit":
            if txn.status == "success" and res_id not in payment_has_success:
                payment_info[res_id] = (provider_label, status_label)
                payment_has_success.add(res_id)
            elif res_id not in payment_info:
                payment_info[res_id] = (provider_label, status_label)

        if txn.txn_type == "refund":
            if res_id not in refund_has_explicit:
                refund_info[res_id] = (txn.status, status_label, txn.txn_ref)
                refund_has_explicit.add(res_id)
        elif (
            txn.status in ("need_refund", "manual_refund", "refunded")
            and res_id not in refund_info
        ):
            refund_info[res_id] = (txn.status, status_label, txn.txn_ref)

    return item_counts, payment_info, refund_info


def _to_reservation_detail(
    reservation: Reservation,
    *,
    table: DiningTable,
    area: Area | None,
    now_vn: datetime,
    default_temp_hold_minutes: int,
    item_lines_count: int = 0,
    total_item_quantity: int = 0,
    latest_payment_provider_label: str | None = None,
    latest_payment_status_label: str | None = None,
    refund_request_status: str | None = None,
    refund_request_status_label: str | None = None,
    refund_request_ref: str | None = None,
    preorder_edit_cutoff_hours: int = DEFAULT_PREORDER_EDIT_CUTOFF_HOURS,
    noshow_grace_minutes: int = DEFAULT_NOSHOW_GRACE_MINUTES,
) -> ReservationDetail:
    start_at = _as_gmt7(reservation.start_at)
    end_at = _as_gmt7(reservation.end_at)
    created_at = _as_gmt7(reservation.created_at)
    updated_at = _as_gmt7(reservation.updated_at)
    cancelled_at = (
        _as_gmt7(reservation.cancelled_at)
        if reservation.cancelled_at is not None
        else None
    )
    hold_expires_at = (
        _as_gmt7(reservation.hold_expires_at)
        if reservation.hold_expires_at is not None
        else None
    )

    serving_minutes = max(1, int((end_at - start_at).total_seconds() // 60))
    if reservation.status == "pending_deposit" and hold_expires_at is not None:
        remaining_seconds = max(0, int((hold_expires_at - now_vn).total_seconds()))
    else:
        remaining_seconds = 0

    if hold_expires_at is not None:
        hold_minutes = max(
            1, round((hold_expires_at - created_at).total_seconds() / 60)
        )
    else:
        hold_minutes = default_temp_hold_minutes

    edit_cutoff_at = start_at - timedelta(hours=preorder_edit_cutoff_hours)
    can_edit_items = (
        reservation.status in ("pending_deposit", "confirmed")
        and not (reservation.status == "pending_deposit" and remaining_seconds == 0 and hold_expires_at is not None)
        and now_vn <= edit_cutoff_at
    )
    can_cancel = (
        reservation.status in ("pending_deposit", "confirmed")
        and not (reservation.status == "pending_deposit" and remaining_seconds == 0 and hold_expires_at is not None)
        and now_vn < start_at
    )

    return ReservationDetail(
        id=reservation.id,
        code=reservation.code,
        status=reservation.status,  # type: ignore[arg-type]
        status_label=RESERVATION_STATUS_LABELS.get(
            reservation.status, reservation.status
        ),
        user_id=reservation.user_id,
        customer_name=reservation.customer_name,
        customer_phone=reservation.customer_phone,
        customer_email=reservation.customer_email,
        table_id=table.id,
        table_code=table.code,
        table_capacity=table.capacity,
        area_id=table.area_id,
        area_name=area.name if area is not None else f"Khu vực #{table.area_id}",
        guest_count=reservation.guest_count,
        booking_date=start_at.date(),
        start_time=start_at.strftime("%H:%M"),
        end_time=end_at.strftime("%H:%M"),
        start_at=start_at,
        end_at=end_at,
        serving_duration_minutes=serving_minutes,
        hold_expires_at=hold_expires_at,
        remaining_hold_seconds=remaining_seconds,
        temp_hold_minutes=hold_minutes,
        note=reservation.note,
        cancel_reason=reservation.cancel_reason,
        cancelled_at=cancelled_at,
        source=reservation.source,  # type: ignore[arg-type]
        total_food_amount=reservation.total_food_amount,
        total_food_amount_formatted=format_vnd(reservation.total_food_amount),
        deposit_required=reservation.deposit_required,
        deposit_required_formatted=format_vnd(reservation.deposit_required),
        deposit_paid=reservation.deposit_paid,
        deposit_paid_formatted=format_vnd(reservation.deposit_paid),
        refund_amount=reservation.refund_amount,
        refund_amount_formatted=format_vnd(reservation.refund_amount),
        item_lines_count=item_lines_count,
        total_item_quantity=total_item_quantity,
        latest_payment_provider_label=latest_payment_provider_label,
        latest_payment_status_label=latest_payment_status_label,
        refund_request_status=refund_request_status,
        refund_request_status_label=refund_request_status_label,
        refund_request_ref=refund_request_ref,
        can_cancel=can_cancel,
        can_edit_items=can_edit_items,
        edit_cutoff_at=edit_cutoff_at,
        noshow_grace_minutes=noshow_grace_minutes,
        created_at=created_at,
        updated_at=updated_at,
    )


def expire_overdue_holds(
    db: Session,
    *,
    now_override: datetime | None = None,
    table_ids: list[int] | None = None,
    reservation_id: int | None = None,
    user_id: int | None = None,
    commit: bool = True,
) -> ExpireHoldsResponse:
    """Chuyển toàn bộ đơn `pending_deposit` quá hạn giữ chỗ sang `expired` & ghi audit log."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()

    stmt = select(Reservation).where(
        Reservation.status == "pending_deposit",
        Reservation.hold_expires_at.is_not(None),
    )
    if table_ids is not None:
        if not table_ids:
            return ExpireHoldsResponse(
                expired_count=0, expired_codes=[], checked_at=now_vn
            )
        stmt = stmt.where(Reservation.table_id.in_(table_ids))
    if reservation_id is not None:
        stmt = stmt.where(Reservation.id == reservation_id)
    if user_id is not None:
        stmt = stmt.where(Reservation.user_id == user_id)

    # Khi chạy nền toàn hệ thống trên PostgreSQL: dùng SKIP LOCKED để không chặn giao dịch đặt bàn đang chạy
    if (
        commit
        and table_ids is None
        and reservation_id is None
        and _dialect_name(db) == "postgresql"
    ):
        stmt = stmt.with_for_update(skip_locked=True)

    candidates = list(db.scalars(stmt).all())
    expired_codes: list[str] = []

    for res in candidates:
        if res.hold_expires_at is None:
            continue
        hold_exp = _as_gmt7(res.hold_expires_at)
        if hold_exp <= now_vn:
            res.status = "expired"
            res.updated_at = now_vn
            expired_codes.append(res.code)
            db.add(
                ReservationAuditLog(
                    reservation_id=res.id,
                    actor_id=None,
                    action="reservation_hold_expired",
                    old_value={
                        "status": "pending_deposit",
                        "hold_expires_at": hold_exp.isoformat(),
                    },
                    new_value={
                        "status": "expired",
                        "expired_at": now_vn.isoformat(),
                    },
                    reason=(
                        "Quá thời hạn giữ chỗ tạm thời chưa thanh toán cọc; "
                        "hệ thống tự động chuyển Hết hạn và giải phóng bàn."
                    ),
                )
            )

    if expired_codes:
        if commit:
            db.commit()
        else:
            db.flush()

    return ExpireHoldsResponse(
        expired_count=len(expired_codes),
        expired_codes=expired_codes,
        checked_at=now_vn,
    )


def _has_overlapping_active_reservation(
    db: Session,
    *,
    table_id: int,
    slot_start: datetime,
    slot_end: datetime,
    now_vn: datetime,
) -> bool:
    """Kiểm tra có đơn đang giữ bàn (`pending_deposit`/`confirmed`/`checked_in`) giao `[slot_start, slot_end)`."""
    rows = db.execute(
        select(
            Reservation.start_at,
            Reservation.end_at,
            Reservation.status,
            Reservation.hold_expires_at,
        ).where(
            Reservation.table_id == table_id,
            Reservation.status.in_(BLOCKING_RESERVATION_STATUSES),
        )
    ).all()

    for existing_start, existing_end, existing_status, hold_expires_at in rows:
        if existing_status == "pending_deposit" and hold_expires_at is not None:
            if _as_gmt7(hold_expires_at) <= now_vn:
                continue
        if existing_start is None or existing_end is None:
            continue
        start_vn = _as_gmt7(existing_start)
        end_vn = _as_gmt7(existing_end)
        # Half-open interval [start_at, end_at) khớp tstzrange(start_at, end_at, '[)')
        if start_vn < slot_end and slot_start < end_vn:
            return True
    return False


def create_reservation_hold(
    db: Session,
    *,
    current_user: User,
    payload: ReservationHoldCreateRequest,
    now_override: datetime | None = None,
) -> ReservationActionResponse:
    """Tạo đơn `Chờ cọc` (`pending_deposit`) và khóa giữ bàn tạm thời 10 phút trong cùng transaction."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    rules = load_booking_rules(db)
    slot_start, slot_end, _ = _validate_slot_for_hold(
        db,
        booking_date=payload.booking_date,
        time_slot=payload.time,
        guests=payload.guests,
        area_id=payload.area_id,
        rules=rules,
        now_vn=now_vn,
    )
    deposit_min_per_guest = _load_deposit_min_per_guest_vnd(db)
    is_pg = _dialect_name(db) == "postgresql"

    with _sqlite_transaction_guard(db):
        target_table: DiningTable | None = None
        target_area: Area | None = None

        if payload.table_id is not None:
            # Khóa hàng bàn được yêu cầu (không dùng LEFT JOIN để tương thích tuyệt đối PostgreSQL FOR UPDATE)
            table_stmt = select(DiningTable).where(DiningTable.id == payload.table_id)
            if is_pg:
                table_stmt = table_stmt.with_for_update()
            table = db.scalar(table_stmt)

            if table is None or table.is_deleted:
                raise ReservationServiceError(
                    code="TABLE_NOT_FOUND",
                    message="Bàn bạn chọn không tồn tại hoặc đã bị xóa.",
                    status_code=404,
                )

            area = db.get(Area, table.area_id)
            if table.status != "active" or area is None or not area.is_active:
                raise ReservationServiceError(
                    code="TABLE_UNAVAILABLE",
                    message=(
                        f"Bàn {table.code} hiện đang ngưng sử dụng hoặc khu vực đang tạm đóng, "
                        "không thể nhận đơn mới."
                    ),
                    status_code=409,
                )

            if payload.area_id is not None and table.area_id != payload.area_id:
                raise ReservationServiceError(
                    code="TABLE_AREA_MISMATCH",
                    message=f"Bàn {table.code} không thuộc khu vực bạn đang chọn.",
                    status_code=400,
                )

            if table.capacity < payload.guests:
                raise ReservationServiceError(
                    code="TABLE_CAPACITY_INSUFFICIENT",
                    message=(
                        f"Bàn {table.code} chỉ có sức chứa {table.capacity} chỗ, "
                        f"không đủ cho {payload.guests} khách."
                    ),
                    status_code=400,
                )

            # Giải phóng ngay đơn giữ chỗ đã quá hạn của chính bàn này trong cùng transaction
            stale_result = expire_overdue_holds(
                db, now_override=now_vn, table_ids=[table.id], commit=False
            )

            if _has_overlapping_active_reservation(
                db,
                table_id=table.id,
                slot_start=slot_start,
                slot_end=slot_end,
                now_vn=now_vn,
            ):
                if stale_result.expired_count > 0:
                    db.commit()
                suggestions, alt_tables = _build_conflict_suggestions(
                    db,
                    booking_date=payload.booking_date,
                    time_slot=slot_start.strftime("%H:%M"),
                    guests=payload.guests,
                    area_id=payload.area_id or table.area_id,
                    now_vn=now_vn,
                )
                raise ReservationServiceError(
                    code="TABLE_SLOT_CONFLICT",
                    message=(
                        f"Bàn {table.code} trong khung giờ "
                        f"{slot_start.strftime('%H:%M')}–{slot_end.strftime('%H:%M')} "
                        f"ngày {payload.booking_date.strftime('%d/%m/%Y')} vừa có khách khác giữ chỗ. "
                        "Vui lòng chọn bàn trống khác hoặc khung giờ gợi ý."
                    ),
                    status_code=409,
                    suggestions=suggestions,
                    alternative_tables=alt_tables,
                )

            target_table = table
            target_area = area
        else:
            # Tự động chọn bàn best-fit: khóa theo thứ tự id ASC để chống deadlock tuyệt đối
            candidate_stmt = (
                select(DiningTable)
                .join(Area, DiningTable.area_id == Area.id)
                .where(
                    DiningTable.is_deleted.is_(False),
                    DiningTable.status == "active",
                    DiningTable.capacity >= payload.guests,
                    Area.is_active.is_(True),
                )
            )
            if payload.area_id is not None:
                candidate_stmt = candidate_stmt.where(
                    DiningTable.area_id == payload.area_id
                )
            candidate_stmt = candidate_stmt.order_by(DiningTable.id.asc())
            if is_pg:
                candidate_stmt = candidate_stmt.with_for_update(of=DiningTable)

            candidates = list(db.scalars(candidate_stmt).all())
            candidate_ids = [t.id for t in candidates]

            stale_result = expire_overdue_holds(
                db, now_override=now_vn, table_ids=candidate_ids, commit=False
            )

            area_ids = sorted({t.area_id for t in candidates})
            area_map = (
                {
                    a.id: a
                    for a in db.scalars(
                        select(Area).where(Area.id.in_(area_ids))
                    ).all()
                }
                if area_ids
                else {}
            )

            # Sắp xếp best-fit: sức chứa nhỏ nhất đủ khách -> thứ tự khu vực -> mã bàn
            candidates.sort(
                key=lambda t: (
                    t.capacity,
                    area_map[t.area_id].sort_order if t.area_id in area_map else 999,
                    t.code,
                )
            )

            for cand in candidates:
                if not _has_overlapping_active_reservation(
                    db,
                    table_id=cand.id,
                    slot_start=slot_start,
                    slot_end=slot_end,
                    now_vn=now_vn,
                ):
                    target_table = cand
                    target_area = area_map.get(cand.area_id)
                    break

            if target_table is None:
                if stale_result.expired_count > 0:
                    db.commit()
                suggestions, alt_tables = _build_conflict_suggestions(
                    db,
                    booking_date=payload.booking_date,
                    time_slot=slot_start.strftime("%H:%M"),
                    guests=payload.guests,
                    area_id=payload.area_id,
                    now_vn=now_vn,
                )
                raise ReservationServiceError(
                    code="TABLE_SLOT_CONFLICT",
                    message=(
                        f"Khung giờ {slot_start.strftime('%H:%M')}–{slot_end.strftime('%H:%M')} "
                        f"ngày {payload.booking_date.strftime('%d/%m/%Y')} đã hết bàn phù hợp cho "
                        f"{payload.guests} khách. Vui lòng chọn khu vực hoặc khung giờ gợi ý."
                    ),
                    status_code=409,
                    suggestions=suggestions,
                    alternative_tables=alt_tables,
                )

        hold_expires_at = now_vn + timedelta(minutes=rules.temp_hold_minutes)
        deposit_required = payload.guests * deposit_min_per_guest

        reservation: Reservation | None = None
        for attempt in range(3):
            code = _generate_reservation_code(payload.booking_date)
            candidate_res = Reservation(
                code=code,
                user_id=current_user.id,
                customer_name=current_user.full_name,
                customer_phone=current_user.phone,
                customer_email=current_user.email,
                table_id=target_table.id,
                start_at=slot_start,
                end_at=slot_end,
                guest_count=payload.guests,
                status="pending_deposit",
                hold_expires_at=hold_expires_at,
                note=payload.note,
                source=payload.source,
                total_food_amount=0,
                deposit_required=deposit_required,
                deposit_paid=0,
                refund_amount=0,
                created_at=now_vn,
                updated_at=now_vn,
            )
            try:
                db.add(candidate_res)
                db.flush()
                db.add(
                    ReservationAuditLog(
                        reservation_id=candidate_res.id,
                        actor_id=current_user.id,
                        action="reservation_hold_created",
                        old_value=None,
                        new_value={
                            "code": candidate_res.code,
                            "status": "pending_deposit",
                            "table_id": target_table.id,
                            "table_code": target_table.code,
                            "guest_count": payload.guests,
                            "start_at": slot_start.isoformat(),
                            "end_at": slot_end.isoformat(),
                            "hold_expires_at": hold_expires_at.isoformat(),
                            "deposit_required": deposit_required,
                            "source": payload.source,
                        },
                        reason=(
                            f"Tạo đơn giữ bàn tạm thời {rules.temp_hold_minutes} phút "
                            f"tại bàn {target_table.code}."
                        ),
                    )
                )
                db.commit()
                db.refresh(candidate_res)
                reservation = candidate_res
                break
            except IntegrityError as exc:
                db.rollback()
                if _is_duplicate_code_error(exc) and attempt < 2:
                    continue
                if _is_overlap_integrity_error(exc):
                    suggestions, alt_tables = _build_conflict_suggestions(
                        db,
                        booking_date=payload.booking_date,
                        time_slot=slot_start.strftime("%H:%M"),
                        guests=payload.guests,
                        area_id=payload.area_id or target_table.area_id,
                        now_vn=now_vn,
                    )
                    raise ReservationServiceError(
                        code="TABLE_SLOT_CONFLICT",
                        message=(
                            f"Bàn {target_table.code} trong khung giờ "
                            f"{slot_start.strftime('%H:%M')}–{slot_end.strftime('%H:%M')} "
                            "vừa có khách khác giữ chỗ. Vui lòng chọn bàn hoặc khung giờ khác."
                        ),
                        status_code=409,
                        suggestions=suggestions,
                        alternative_tables=alt_tables,
                    ) from exc
                raise

        assert reservation is not None
        detail = _to_reservation_detail(
            reservation,
            table=target_table,
            area=target_area,
            now_vn=now_vn,
            default_temp_hold_minutes=rules.temp_hold_minutes,
        )
        return ReservationActionResponse(
            message=(
                f"Đã giữ bàn {target_table.code} ({detail.area_name}) trong "
                f"{rules.temp_hold_minutes} phút (mã đơn {detail.code}). "
                "Vui lòng hoàn tất chọn món và đặt cọc trước khi hết giờ."
            ),
            reservation=detail,
        )


def get_reservation_detail(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    now_override: datetime | None = None,
) -> ReservationDetail:
    """Xem chi tiết đơn đặt chỗ (tự cập nhật Hết hạn nếu quá 10p; ép kiểm tra quyền chủ đơn/NV/QL)."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    rules = load_booking_rules(db)

    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise ReservationServiceError(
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
                },
                reason=(
                    f"Truy cập ngoài quyền: người dùng #{current_user.id} cố xem "
                    f"đơn đặt chỗ #{reservation.id} của khách hàng khác."
                ),
            )
        )
        db.commit()
        raise ReservationServiceError(
            code="FORBIDDEN",
            message="Bạn không có quyền xem đơn đặt chỗ này.",
            status_code=403,
        )

    if reservation.status == "pending_deposit":
        expire_overdue_holds(
            db, now_override=now_vn, reservation_id=reservation.id, commit=True
        )
        db.refresh(reservation)

    table = db.get(DiningTable, reservation.table_id)
    if table is None:
        raise ReservationServiceError(
            code="TABLE_NOT_FOUND",
            message="Không tìm thấy thông tin bàn của đơn đặt chỗ này.",
            status_code=404,
        )
    area = db.get(Area, table.area_id)
    configs = _load_preorder_configs(db)
    item_counts, payment_info, refund_info = _load_reservation_enrichment_maps(
        db, [reservation.id]
    )
    lines_cnt, total_qty = item_counts.get(reservation.id, (0, 0))
    pay_provider, pay_status = payment_info.get(reservation.id, (None, None))
    ref_status, ref_label, ref_code = refund_info.get(
        reservation.id, (None, None, None)
    )

    return _to_reservation_detail(
        reservation,
        table=table,
        area=area,
        now_vn=now_vn,
        default_temp_hold_minutes=rules.temp_hold_minutes,
        item_lines_count=lines_cnt,
        total_item_quantity=total_qty,
        latest_payment_provider_label=pay_provider,
        latest_payment_status_label=pay_status,
        refund_request_status=ref_status,
        refund_request_status_label=ref_label,
        refund_request_ref=ref_code,
        preorder_edit_cutoff_hours=configs["preorder_edit_cutoff_hours"],
        noshow_grace_minutes=configs["noshow_grace_minutes"],
    )


def list_my_reservations(
    db: Session,
    *,
    current_user: User,
    status_filter: str | None = None,
    now_override: datetime | None = None,
) -> ReservationListResponse:
    """Lấy danh sách đơn đặt chỗ của tài khoản đang đăng nhập (tự quét đơn quá hạn trước khi trả)."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    rules = load_booking_rules(db)

    expire_overdue_holds(
        db, now_override=now_vn, user_id=current_user.id, commit=True
    )

    stmt = select(Reservation).where(Reservation.user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(Reservation.status == status_filter)
    stmt = stmt.order_by(Reservation.created_at.desc(), Reservation.id.desc())

    rows = list(db.scalars(stmt).all())
    table_ids = sorted({r.table_id for r in rows})
    tables_map = (
        {
            t.id: t
            for t in db.scalars(
                select(DiningTable).where(DiningTable.id.in_(table_ids))
            ).all()
        }
        if table_ids
        else {}
    )
    area_ids = sorted({t.area_id for t in tables_map.values()})
    areas_map = (
        {
            a.id: a
            for a in db.scalars(select(Area).where(Area.id.in_(area_ids))).all()
        }
        if area_ids
        else {}
    )

    configs = _load_preorder_configs(db)
    item_counts, payment_info, refund_info = _load_reservation_enrichment_maps(
        db, [r.id for r in rows]
    )

    items: list[ReservationDetail] = []
    for res in rows:
        tbl = tables_map.get(res.table_id)
        if tbl is None:
            continue
        lines_cnt, total_qty = item_counts.get(res.id, (0, 0))
        pay_provider, pay_status = payment_info.get(res.id, (None, None))
        ref_status, ref_label, ref_code = refund_info.get(res.id, (None, None, None))
        items.append(
            _to_reservation_detail(
                res,
                table=tbl,
                area=areas_map.get(tbl.area_id),
                now_vn=now_vn,
                default_temp_hold_minutes=rules.temp_hold_minutes,
                item_lines_count=lines_cnt,
                total_item_quantity=total_qty,
                latest_payment_provider_label=pay_provider,
                latest_payment_status_label=pay_status,
                refund_request_status=ref_status,
                refund_request_status_label=ref_label,
                refund_request_ref=ref_code,
                preorder_edit_cutoff_hours=configs["preorder_edit_cutoff_hours"],
                noshow_grace_minutes=configs["noshow_grace_minutes"],
            )
        )

    return ReservationListResponse(total=len(items), items=items)


# ============================================================
# Giỏ món đặt trước gắn với đơn đặt bàn (FR-06 — US-21)
# ============================================================


def _coerce_config_int(
    raw: object,
    default: int,
    *,
    min_value: int,
    max_value: int | None = None,
) -> int:
    try:
        val = int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    if val < min_value:
        return default
    if max_value is not None and val > max_value:
        return max_value
    return val


def _load_preorder_configs(db: Session) -> dict[str, int]:
    """Đọc tham số giỏ món, đặt cọc & hoàn cọc từ business_configs (fallback chuẩn SRS)."""
    rows = db.scalars(
        select(BusinessConfig).where(
            BusinessConfig.key.in_(
                (
                    "preorder_edit_cutoff_hours",
                    "max_quantity_per_dish",
                    "deposit_percent_with_food",
                    "deposit_min_per_guest_vnd",
                    "refund_full_hours",
                    "refund_half_hours",
                    "noshow_grace_minutes",
                )
            )
        )
    ).all()
    cfg = {row.key: row.value for row in rows}
    refund_full_hours = _coerce_config_int(
        cfg.get("refund_full_hours"),
        DEFAULT_REFUND_FULL_HOURS,
        min_value=2,
        max_value=720,
    )
    refund_half_hours = _coerce_config_int(
        cfg.get("refund_half_hours"),
        DEFAULT_REFUND_HALF_HOURS,
        min_value=0,
        max_value=max(0, refund_full_hours - 1),
    )
    return {
        "preorder_edit_cutoff_hours": _coerce_config_int(
            cfg.get("preorder_edit_cutoff_hours"),
            DEFAULT_PREORDER_EDIT_CUTOFF_HOURS,
            min_value=1,
            max_value=72,
        ),
        "max_quantity_per_dish": _coerce_config_int(
            cfg.get("max_quantity_per_dish"),
            MAX_PREORDER_ITEM_QUANTITY,
            min_value=1,
            max_value=MAX_PREORDER_ITEM_QUANTITY,
        ),
        "deposit_percent_with_food": _coerce_config_int(
            cfg.get("deposit_percent_with_food"),
            DEFAULT_DEPOSIT_PERCENT_WITH_FOOD,
            min_value=1,
            max_value=100,
        ),
        "deposit_min_per_guest_vnd": _coerce_config_int(
            cfg.get("deposit_min_per_guest_vnd"),
            DEFAULT_DEPOSIT_MIN_PER_GUEST_VND,
            min_value=0,
        ),
        "refund_full_hours": refund_full_hours,
        "refund_half_hours": refund_half_hours,
        "noshow_grace_minutes": _coerce_config_int(
            cfg.get("noshow_grace_minutes"),
            DEFAULT_NOSHOW_GRACE_MINUTES,
            min_value=5,
            max_value=60,
        ),
    }


def _load_authorized_reservation(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    now_vn: datetime,
) -> Reservation:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise ReservationServiceError(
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
                },
                reason=(
                    f"Truy cập ngoài quyền: người dùng #{current_user.id} cố thao tác "
                    f"giỏ món của đơn đặt chỗ #{reservation.id} thuộc khách hàng khác."
                ),
            )
        )
        db.commit()
        raise ReservationServiceError(
            code="FORBIDDEN",
            message="Bạn không có quyền truy cập hoặc chỉnh sửa món của đơn đặt chỗ này.",
            status_code=403,
        )

    if reservation.status == "pending_deposit":
        expire_overdue_holds(
            db, now_override=now_vn, reservation_id=reservation.id, commit=True
        )
        db.refresh(reservation)

    return reservation


def _evaluate_preorder_editability(
    reservation: Reservation,
    *,
    now_vn: datetime,
    cutoff_hours: int,
) -> tuple[bool, str | None, str | None, datetime]:
    """Kiểm tra đơn có được phép thêm/sửa/xóa món hay không (trạng thái + hạn chót 2 giờ)."""
    start_at = _as_gmt7(reservation.start_at)
    edit_cutoff_at = start_at - timedelta(hours=cutoff_hours)

    if reservation.status == "expired":
        return (
            False,
            "RESERVATION_HOLD_EXPIRED",
            "Đơn giữ bàn đã hết thời gian giữ chỗ tạm thời, không thể thêm hoặc sửa món.",
            edit_cutoff_at,
        )
    if reservation.status not in ("pending_deposit", "confirmed"):
        label = RESERVATION_STATUS_LABELS.get(
            reservation.status, reservation.status
        )
        return (
            False,
            "RESERVATION_NOT_EDITABLE",
            f"Đơn đang ở trạng thái '{label}', không cho phép chỉnh sửa món đặt trước.",
            edit_cutoff_at,
        )
    if now_vn > edit_cutoff_at:
        return (
            False,
            "PREORDER_EDIT_CUTOFF_PASSED",
            (
                f"Đã quá hạn chót chỉnh sửa món đặt trước. Bạn chỉ có thể thêm, sửa hoặc "
                f"xóa món trước giờ hẹn tối thiểu {cutoff_hours} giờ "
                f"(trước {edit_cutoff_at.strftime('%H:%M ngày %d/%m/%Y')}, GMT+7)."
            ),
            edit_cutoff_at,
        )
    return True, None, None, edit_cutoff_at


def _recompute_reservation_cart_totals(
    db: Session,
    reservation: Reservation,
    *,
    configs: dict[str, int],
    now_vn: datetime,
) -> list[ReservationItem]:
    """Tính lại tổng tiền món tạm tính & tiền cọc yêu cầu ngay lập tức sau mỗi thay đổi giỏ."""
    items = list(
        db.scalars(
            select(ReservationItem)
            .where(ReservationItem.reservation_id == reservation.id)
            .order_by(ReservationItem.id.asc())
        ).all()
    )
    subtotal = sum(it.unit_price_locked * it.quantity for it in items)
    if subtotal > 0:
        deposit_required = round(
            subtotal * configs["deposit_percent_with_food"] / 100
        )
    else:
        deposit_required = (
            reservation.guest_count * configs["deposit_min_per_guest_vnd"]
        )

    reservation.total_food_amount = subtotal
    reservation.deposit_required = deposit_required
    reservation.updated_at = now_vn
    return items


def _build_cart_response(
    db: Session,
    reservation: Reservation,
    *,
    configs: dict[str, int],
    now_vn: datetime,
    message: str | None = None,
) -> ReservationCartResponse:
    table = db.get(DiningTable, reservation.table_id)
    area = db.get(Area, table.area_id) if table is not None else None

    items = list(
        db.scalars(
            select(ReservationItem)
            .where(ReservationItem.reservation_id == reservation.id)
            .order_by(ReservationItem.id.asc())
        ).all()
    )
    dish_ids = sorted({it.dish_id for it in items})
    dishes_map = (
        {
            d.id: d
            for d in db.scalars(
                select(Dish).where(Dish.id.in_(dish_ids))
            ).all()
        }
        if dish_ids
        else {}
    )

    can_edit, _, locked_reason, edit_cutoff_at = _evaluate_preorder_editability(
        reservation,
        now_vn=now_vn,
        cutoff_hours=configs["preorder_edit_cutoff_hours"],
    )

    start_at = _as_gmt7(reservation.start_at)
    end_at = _as_gmt7(reservation.end_at)
    hold_expires_at = (
        _as_gmt7(reservation.hold_expires_at)
        if reservation.hold_expires_at is not None
        else None
    )
    if reservation.status == "pending_deposit" and hold_expires_at is not None:
        remaining_seconds = max(0, int((hold_expires_at - now_vn).total_seconds()))
    else:
        remaining_seconds = 0

    item_details: list[ReservationItemDetail] = []
    subtotal = 0
    total_qty = 0
    for it in items:
        dish = dishes_map.get(it.dish_id)
        dish_status = dish.status if dish is not None else "discontinued"
        line_total = it.unit_price_locked * it.quantity
        subtotal += line_total
        total_qty += it.quantity
        item_details.append(
            ReservationItemDetail(
                id=it.id,
                dish_id=it.dish_id,
                dish_code=dish.code if dish is not None else None,
                dish_name=dish.name if dish is not None else f"Món #{it.dish_id}",
                dish_image_url=dish.image_url if dish is not None else None,
                dish_status=dish_status,
                dish_status_label=DISH_STATUS_LABELS.get(dish_status, dish_status),
                quantity=it.quantity,
                unit_price_locked=it.unit_price_locked,
                unit_price_formatted=format_vnd(it.unit_price_locked),
                line_total=line_total,
                line_total_formatted=format_vnd(line_total),
                note=it.note,
                created_at=_as_gmt7(it.created_at),
                updated_at=_as_gmt7(it.updated_at),
            )
        )

    deposit_required = reservation.deposit_required
    if subtotal > 0 and deposit_required <= 0:
        deposit_required = round(
            subtotal * configs["deposit_percent_with_food"] / 100
        )

    return ReservationCartResponse(
        message=message,
        reservation_id=reservation.id,
        reservation_code=reservation.code,
        reservation_status=reservation.status,  # type: ignore[arg-type]
        status_label=RESERVATION_STATUS_LABELS.get(
            reservation.status, reservation.status
        ),
        table_code=table.code if table is not None else f"Bàn #{reservation.table_id}",
        area_name=area.name if area is not None else "Nhà hàng Vườn Phố",
        guest_count=reservation.guest_count,
        booking_date=start_at.date(),
        start_time=start_at.strftime("%H:%M"),
        end_time=end_at.strftime("%H:%M"),
        start_at=start_at,
        hold_expires_at=hold_expires_at,
        remaining_hold_seconds=remaining_seconds,
        can_edit_items=can_edit,
        edit_locked_reason=locked_reason,
        edit_cutoff_at=edit_cutoff_at,
        preorder_edit_cutoff_hours=configs["preorder_edit_cutoff_hours"],
        max_quantity_per_dish=configs["max_quantity_per_dish"],
        items=item_details,
        total_item_lines=len(item_details),
        total_quantity=total_qty,
        subtotal_vnd=subtotal,
        subtotal_formatted=format_vnd(subtotal),
        deposit_percent_with_food=configs["deposit_percent_with_food"],
        deposit_min_per_guest_vnd=configs["deposit_min_per_guest_vnd"],
        deposit_required=deposit_required,
        deposit_required_formatted=format_vnd(deposit_required),
        deposit_paid=reservation.deposit_paid,
        deposit_difference=deposit_required - reservation.deposit_paid,
    )


def get_reservation_cart(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    now_override: datetime | None = None,
) -> ReservationCartResponse:
    """Xem giỏ món đặt trước của một đơn đặt chỗ kèm trạng thái còn hạn chỉnh sửa 2 giờ."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    configs = _load_preorder_configs(db)
    reservation = _load_authorized_reservation(
        db, current_user=current_user, reservation_id=reservation_id, now_vn=now_vn
    )
    return _build_cart_response(db, reservation, configs=configs, now_vn=now_vn)


def add_reservation_item(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    payload: ReservationItemAddRequest,
    now_override: datetime | None = None,
) -> ReservationCartResponse:
    """Thêm món đang bán (SL 1..20 + ghi chú) vào giỏ món của đơn đặt bàn và cập nhật tạm tính."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    configs = _load_preorder_configs(db)
    reservation = _load_authorized_reservation(
        db, current_user=current_user, reservation_id=reservation_id, now_vn=now_vn
    )

    can_edit, err_code, locked_reason, _ = _evaluate_preorder_editability(
        reservation,
        now_vn=now_vn,
        cutoff_hours=configs["preorder_edit_cutoff_hours"],
    )
    if not can_edit:
        raise ReservationServiceError(
            code=err_code or "RESERVATION_NOT_EDITABLE",
            message=locked_reason or "Không thể chỉnh sửa món của đơn này.",
            status_code=409,
        )

    dish = db.get(Dish, payload.dish_id)
    if dish is None:
        raise ReservationServiceError(
            code="DISH_NOT_FOUND",
            message="Món ăn bạn chọn không tồn tại.",
            status_code=404,
        )

    if dish.is_deleted or dish.status != "available":
        status_vn = DISH_STATUS_LABELS.get(dish.status, "không khả dụng")
        raise ReservationServiceError(
            code="DISH_UNAVAILABLE_FOR_ORDER",
            message=(
                f"Món '{dish.name}' hiện đang {status_vn} nên không thể thêm vào đơn đặt trước."
            ),
            status_code=409,
        )

    max_qty = configs["max_quantity_per_dish"]
    if payload.quantity > max_qty:
        raise ReservationServiceError(
            code="ITEM_QUANTITY_LIMIT_EXCEEDED",
            message=f"Số lượng mỗi món chỉ từ 1 đến {max_qty} phần.",
            status_code=400,
        )

    old_subtotal = reservation.total_food_amount
    old_deposit = reservation.deposit_required

    existing = db.scalar(
        select(ReservationItem).where(
            ReservationItem.reservation_id == reservation.id,
            ReservationItem.dish_id == dish.id,
        )
    )
    if existing is not None:
        merged_qty = existing.quantity + payload.quantity
        if merged_qty > max_qty:
            raise ReservationServiceError(
                code="ITEM_QUANTITY_LIMIT_EXCEEDED",
                message=(
                    f"Món '{dish.name}' đã có {existing.quantity} phần trong giỏ; "
                    f"tối đa chỉ được đặt {max_qty} phần cho mỗi món."
                ),
                status_code=400,
            )
        existing.quantity = merged_qty
        if payload.note is not None:
            existing.note = payload.note
        existing.updated_at = now_vn
    else:
        db.add(
            ReservationItem(
                reservation_id=reservation.id,
                dish_id=dish.id,
                quantity=payload.quantity,
                unit_price_locked=dish.price,
                note=payload.note,
                created_at=now_vn,
                updated_at=now_vn,
            )
        )

    db.flush()
    updated_items = _recompute_reservation_cart_totals(
        db, reservation, configs=configs, now_vn=now_vn
    )
    db.add(
        ReservationAuditLog(
            reservation_id=reservation.id,
            actor_id=current_user.id,
            action="reservation_items_updated",
            old_value={
                "total_food_amount": old_subtotal,
                "deposit_required": old_deposit,
            },
            new_value={
                "operation": "add",
                "dish_id": dish.id,
                "dish_name": dish.name,
                "quantity_added": payload.quantity,
                "total_food_amount": reservation.total_food_amount,
                "deposit_required": reservation.deposit_required,
                "item_lines": len(updated_items),
            },
            reason=f"Thêm món '{dish.name}' (×{payload.quantity}) vào giỏ đặt trước.",
        )
    )
    db.commit()
    db.refresh(reservation)

    return _build_cart_response(
        db,
        reservation,
        configs=configs,
        now_vn=now_vn,
        message=f"Đã thêm {payload.quantity} × {dish.name} vào đơn {reservation.code}.",
    )


def update_reservation_item(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    item_id: int,
    payload: ReservationItemUpdateRequest,
    now_override: datetime | None = None,
) -> ReservationCartResponse:
    """Cập nhật số lượng (1..20) và/hoặc ghi chú của một món đã chọn trong giỏ đặt trước."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    configs = _load_preorder_configs(db)
    reservation = _load_authorized_reservation(
        db, current_user=current_user, reservation_id=reservation_id, now_vn=now_vn
    )

    can_edit, err_code, locked_reason, _ = _evaluate_preorder_editability(
        reservation,
        now_vn=now_vn,
        cutoff_hours=configs["preorder_edit_cutoff_hours"],
    )
    if not can_edit:
        raise ReservationServiceError(
            code=err_code or "RESERVATION_NOT_EDITABLE",
            message=locked_reason or "Không thể chỉnh sửa món của đơn này.",
            status_code=409,
        )

    item = db.scalar(
        select(ReservationItem).where(
            ReservationItem.id == item_id,
            ReservationItem.reservation_id == reservation.id,
        )
    )
    if item is None:
        raise ReservationServiceError(
            code="RESERVATION_ITEM_NOT_FOUND",
            message="Không tìm thấy món cần chỉnh sửa trong giỏ đặt trước.",
            status_code=404,
        )

    dish = db.get(Dish, item.dish_id)
    max_qty = configs["max_quantity_per_dish"]
    old_qty = item.quantity
    old_note = item.note
    old_subtotal = reservation.total_food_amount
    old_deposit = reservation.deposit_required

    if payload.quantity is not None:
        if payload.quantity > max_qty:
            raise ReservationServiceError(
                code="ITEM_QUANTITY_LIMIT_EXCEEDED",
                message=f"Số lượng mỗi món chỉ từ 1 đến {max_qty} phần.",
                status_code=400,
            )
        # Chỉ cho phép tăng thêm số lượng nếu món vẫn đang bán
        if payload.quantity > item.quantity:
            if dish is None or dish.is_deleted or dish.status != "available":
                status_vn = (
                    DISH_STATUS_LABELS.get(dish.status, "không khả dụng")
                    if dish is not None
                    else "không còn phục vụ"
                )
                raise ReservationServiceError(
                    code="DISH_UNAVAILABLE_FOR_ORDER",
                    message=(
                        f"Món '{dish.name if dish else item.dish_id}' hiện đang {status_vn} "
                        "nên không thể tăng thêm số lượng."
                    ),
                    status_code=409,
                )
        item.quantity = payload.quantity

    if "note" in payload.model_fields_set:
        item.note = payload.note

    item.updated_at = now_vn
    db.flush()

    updated_items = _recompute_reservation_cart_totals(
        db, reservation, configs=configs, now_vn=now_vn
    )
    dish_name = dish.name if dish is not None else f"Món #{item.dish_id}"
    db.add(
        ReservationAuditLog(
            reservation_id=reservation.id,
            actor_id=current_user.id,
            action="reservation_items_updated",
            old_value={
                "item_id": item.id,
                "quantity": old_qty,
                "note": old_note,
                "total_food_amount": old_subtotal,
                "deposit_required": old_deposit,
            },
            new_value={
                "operation": "update",
                "item_id": item.id,
                "quantity": item.quantity,
                "note": item.note,
                "total_food_amount": reservation.total_food_amount,
                "deposit_required": reservation.deposit_required,
                "item_lines": len(updated_items),
            },
            reason=f"Cập nhật món '{dish_name}' (SL {old_qty} → {item.quantity}).",
        )
    )
    db.commit()
    db.refresh(reservation)

    return _build_cart_response(
        db,
        reservation,
        configs=configs,
        now_vn=now_vn,
        message=f"Đã cập nhật món {dish_name} (×{item.quantity}).",
    )


def delete_reservation_item(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    item_id: int,
    now_override: datetime | None = None,
) -> ReservationCartResponse:
    """Xóa một món khỏi giỏ đặt trước và cập nhật tạm tính ngay lập tức."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    configs = _load_preorder_configs(db)
    reservation = _load_authorized_reservation(
        db, current_user=current_user, reservation_id=reservation_id, now_vn=now_vn
    )

    can_edit, err_code, locked_reason, _ = _evaluate_preorder_editability(
        reservation,
        now_vn=now_vn,
        cutoff_hours=configs["preorder_edit_cutoff_hours"],
    )
    if not can_edit:
        raise ReservationServiceError(
            code=err_code or "RESERVATION_NOT_EDITABLE",
            message=locked_reason or "Không thể xóa món của đơn này.",
            status_code=409,
        )

    item = db.scalar(
        select(ReservationItem).where(
            ReservationItem.id == item_id,
            ReservationItem.reservation_id == reservation.id,
        )
    )
    if item is None:
        raise ReservationServiceError(
            code="RESERVATION_ITEM_NOT_FOUND",
            message="Không tìm thấy món cần xóa trong giỏ đặt trước.",
            status_code=404,
        )

    dish = db.get(Dish, item.dish_id)
    dish_name = dish.name if dish is not None else f"Món #{item.dish_id}"
    old_subtotal = reservation.total_food_amount
    old_deposit = reservation.deposit_required
    removed_qty = item.quantity

    db.delete(item)
    db.flush()

    updated_items = _recompute_reservation_cart_totals(
        db, reservation, configs=configs, now_vn=now_vn
    )
    db.add(
        ReservationAuditLog(
            reservation_id=reservation.id,
            actor_id=current_user.id,
            action="reservation_items_updated",
            old_value={
                "removed_dish_id": item.dish_id,
                "removed_quantity": removed_qty,
                "total_food_amount": old_subtotal,
                "deposit_required": old_deposit,
            },
            new_value={
                "operation": "delete",
                "total_food_amount": reservation.total_food_amount,
                "deposit_required": reservation.deposit_required,
                "item_lines": len(updated_items),
            },
            reason=f"Xóa món '{dish_name}' khỏi giỏ đặt trước.",
        )
    )
    db.commit()
    db.refresh(reservation)

    return _build_cart_response(
        db,
        reservation,
        configs=configs,
        now_vn=now_vn,
        message=f"Đã xóa món {dish_name} khỏi giỏ đặt trước.",
    )


# ============================================================
# Chốt món, khóa giá, tính tiền cọc & chính sách hủy (US-22)
# ============================================================


def _build_cancellation_policy(configs: dict[str, int]) -> CancellationPolicySummary:
    full_h = configs["refund_full_hours"]
    half_h = configs["refund_half_hours"]
    return CancellationPolicySummary(
        refund_full_hours=full_h,
        refund_half_hours=half_h,
        tiers=[
            CancellationPolicyTier(
                condition=f"Trước giờ hẹn từ {full_h} giờ",
                refund_percent=100,
                refund_label="Hoàn 100%",
            ),
            CancellationPolicyTier(
                condition=f"Từ {half_h} đến dưới {full_h} giờ",
                refund_percent=50,
                refund_label="Hoàn 50%",
            ),
            CancellationPolicyTier(
                condition=f"Dưới {half_h} giờ hoặc không đến",
                refund_percent=0,
                refund_label="Không hoàn cọc",
            ),
        ],
        notes=[
            "Khoản cọc được trừ trực tiếp vào hóa đơn khi dùng bữa tại nhà hàng.",
            "Đây là môi trường thử nghiệm (Sandbox), không sử dụng tiền thật và không lưu thông tin thẻ trên website.",
        ],
    )


def _find_latest_preorder_confirm_log(
    db: Session, reservation_id: int
) -> ReservationAuditLog | None:
    return db.scalar(
        select(ReservationAuditLog)
        .where(
            ReservationAuditLog.reservation_id == reservation_id,
            ReservationAuditLog.action == "reservation_preorder_confirmed",
        )
        .order_by(ReservationAuditLog.id.desc())
        .limit(1)
    )


def _build_pre_deposit_summary_response(
    db: Session,
    reservation: Reservation,
    *,
    configs: dict[str, int],
    now_vn: datetime,
    message: str | None = None,
) -> ReservationPreDepositSummaryResponse:
    rules = load_booking_rules(db)
    table = db.get(DiningTable, reservation.table_id)
    area = db.get(Area, table.area_id) if table is not None else None
    confirm_log = _find_latest_preorder_confirm_log(db, reservation.id)

    items = list(
        db.scalars(
            select(ReservationItem)
            .where(ReservationItem.reservation_id == reservation.id)
            .order_by(ReservationItem.id.asc())
        ).all()
    )
    dish_ids = sorted({it.dish_id for it in items})
    dishes_map = (
        {
            d.id: d
            for d in db.scalars(
                select(Dish).where(Dish.id.in_(dish_ids))
            ).all()
        }
        if dish_ids
        else {}
    )

    can_edit, _, locked_reason, edit_cutoff_at = _evaluate_preorder_editability(
        reservation,
        now_vn=now_vn,
        cutoff_hours=configs["preorder_edit_cutoff_hours"],
    )

    start_at = _as_gmt7(reservation.start_at)
    end_at = _as_gmt7(reservation.end_at)
    created_at = _as_gmt7(reservation.created_at)
    hold_expires_at = (
        _as_gmt7(reservation.hold_expires_at)
        if reservation.hold_expires_at is not None
        else None
    )
    serving_minutes = max(1, int((end_at - start_at).total_seconds() // 60))
    if reservation.status == "pending_deposit" and hold_expires_at is not None:
        remaining_seconds = max(0, int((hold_expires_at - now_vn).total_seconds()))
        temp_hold_minutes = max(
            1, round((hold_expires_at - created_at).total_seconds() / 60)
        )
    else:
        remaining_seconds = 0
        temp_hold_minutes = rules.temp_hold_minutes

    item_details: list[ReservationItemDetail] = []
    total_food = 0
    total_qty = 0
    for it in items:
        dish = dishes_map.get(it.dish_id)
        dish_status = dish.status if dish is not None else "discontinued"
        line_total = it.unit_price_locked * it.quantity
        total_food += line_total
        total_qty += it.quantity
        item_details.append(
            ReservationItemDetail(
                id=it.id,
                dish_id=it.dish_id,
                dish_code=dish.code if dish is not None else None,
                dish_name=dish.name if dish is not None else f"Món #{it.dish_id}",
                dish_image_url=dish.image_url if dish is not None else None,
                dish_status=dish_status,
                dish_status_label=DISH_STATUS_LABELS.get(dish_status, dish_status),
                quantity=it.quantity,
                unit_price_locked=it.unit_price_locked,
                unit_price_formatted=format_vnd(it.unit_price_locked),
                line_total=line_total,
                line_total_formatted=format_vnd(line_total),
                note=it.note,
                created_at=_as_gmt7(it.created_at),
                updated_at=_as_gmt7(it.updated_at),
            )
        )

    has_food = len(item_details) > 0 and total_food > 0
    if has_food:
        deposit_rule_type: DepositRuleType = "percentage_of_food"
        deposit_required = (
            reservation.deposit_required
            if confirm_log is not None and reservation.total_food_amount == total_food
            else round(total_food * configs["deposit_percent_with_food"] / 100)
        )
        deposit_rule_label = (
            f"{configs['deposit_percent_with_food']}% tổng tiền món đặt trước"
        )
    else:
        deposit_rule_type = "min_per_guest"
        deposit_required = (
            reservation.deposit_required
            if confirm_log is not None and reservation.total_food_amount == 0
            else reservation.guest_count * configs["deposit_min_per_guest_vnd"]
        )
        deposit_rule_label = (
            f"Cọc tối thiểu {format_vnd(configs['deposit_min_per_guest_vnd'])} × "
            f"{reservation.guest_count} khách (không đặt món trước)"
        )

    return ReservationPreDepositSummaryResponse(
        message=message,
        reservation_id=reservation.id,
        reservation_code=reservation.code,
        reservation_status=reservation.status,  # type: ignore[arg-type]
        status_label=RESERVATION_STATUS_LABELS.get(
            reservation.status, reservation.status
        ),
        preorder_confirmed=confirm_log is not None,
        preorder_confirmed_at=(
            _as_gmt7(confirm_log.created_at) if confirm_log is not None else None
        ),
        customer_name=reservation.customer_name,
        customer_phone=reservation.customer_phone,
        customer_email=reservation.customer_email,
        table_code=table.code if table is not None else f"Bàn #{reservation.table_id}",
        table_capacity=table.capacity if table is not None else reservation.guest_count,
        area_name=area.name if area is not None else "Nhà hàng Vườn Phố",
        guest_count=reservation.guest_count,
        booking_date=start_at.date(),
        start_time=start_at.strftime("%H:%M"),
        end_time=end_at.strftime("%H:%M"),
        start_at=start_at,
        end_at=end_at,
        serving_duration_minutes=serving_minutes,
        note=reservation.note,
        hold_expires_at=hold_expires_at,
        remaining_hold_seconds=remaining_seconds,
        temp_hold_minutes=temp_hold_minutes,
        can_edit_items=can_edit,
        edit_locked_reason=locked_reason,
        edit_cutoff_at=edit_cutoff_at,
        preorder_edit_cutoff_hours=configs["preorder_edit_cutoff_hours"],
        items=item_details,
        has_preorder_food=has_food,
        total_item_lines=len(item_details),
        total_quantity=total_qty,
        total_food_amount=total_food,
        total_food_amount_formatted=format_vnd(total_food),
        deposit_rule_type=deposit_rule_type,
        deposit_rule_label=deposit_rule_label,
        deposit_percent_with_food=configs["deposit_percent_with_food"],
        deposit_min_per_guest_vnd=configs["deposit_min_per_guest_vnd"],
        deposit_required=deposit_required,
        deposit_required_formatted=format_vnd(deposit_required),
        deposit_paid=reservation.deposit_paid,
        deposit_difference=deposit_required - reservation.deposit_paid,
        cancellation_policy=_build_cancellation_policy(configs),
    )


def get_reservation_pre_deposit_summary(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    now_override: datetime | None = None,
) -> ReservationPreDepositSummaryResponse:
    """Xem tóm tắt trước khi thanh toán cọc: bàn, danh sách món giá chốt, tiền cọc & chính sách hủy."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    configs = _load_preorder_configs(db)
    reservation = _load_authorized_reservation(
        db, current_user=current_user, reservation_id=reservation_id, now_vn=now_vn
    )
    return _build_pre_deposit_summary_response(
        db, reservation, configs=configs, now_vn=now_vn
    )


def confirm_reservation_preorder(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    payload: PreorderConfirmRequest,
    now_override: datetime | None = None,
) -> ReservationPreDepositSummaryResponse:
    """Chốt danh sách món (hoặc xác nhận không đặt món), lưu giá chốt unit_price_locked & tính tiền cọc."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    configs = _load_preorder_configs(db)
    reservation = _load_authorized_reservation(
        db, current_user=current_user, reservation_id=reservation_id, now_vn=now_vn
    )

    can_edit, err_code, locked_reason, _ = _evaluate_preorder_editability(
        reservation,
        now_vn=now_vn,
        cutoff_hours=configs["preorder_edit_cutoff_hours"],
    )
    if not can_edit:
        raise ReservationServiceError(
            code=err_code or "RESERVATION_NOT_EDITABLE",
            message=locked_reason or "Đơn đặt chỗ hiện không thể chốt danh sách món.",
            status_code=409,
        )

    existing_confirm_log = _find_latest_preorder_confirm_log(db, reservation.id)
    items = list(
        db.scalars(
            select(ReservationItem)
            .where(ReservationItem.reservation_id == reservation.id)
            .order_by(ReservationItem.id.asc())
        ).all()
    )

    # Kiểm tra lại tình trạng món thực tế trong CSDL trước khi chốt
    unavailable_names: list[str] = []
    locked_snapshot: list[dict[str, object]] = []
    for it in items:
        dish = db.get(Dish, it.dish_id)
        if dish is None or dish.is_deleted or dish.status != "available":
            unavailable_names.append(dish.name if dish is not None else f"Món #{it.dish_id}")
            continue
        # Chỉ đồng bộ giá hiện hành khi lần đầu chốt đơn pending_deposit;
        # sau khi đã chốt thì giữ nguyên bất biến unit_price_locked (TC-S3-29)
        if existing_confirm_log is None and reservation.status == "pending_deposit":
            it.unit_price_locked = dish.price
            it.updated_at = now_vn
        locked_snapshot.append(
            {
                "item_id": it.id,
                "dish_id": it.dish_id,
                "dish_code": dish.code,
                "dish_name": dish.name,
                "quantity": it.quantity,
                "unit_price_locked": it.unit_price_locked,
                "line_total": it.unit_price_locked * it.quantity,
            }
        )

    if unavailable_names:
        raise ReservationServiceError(
            code="DISH_UNAVAILABLE_FOR_ORDER",
            message=(
                f"Các món {', '.join(unavailable_names)} vừa chuyển sang Tạm hết hoặc Ngừng bán. "
                "Vui lòng xóa hoặc đổi món trước khi xác nhận đặt cọc."
            ),
            status_code=409,
        )

    old_total = reservation.total_food_amount
    old_deposit = reservation.deposit_required

    total_food = sum(it.unit_price_locked * it.quantity for it in items)
    if total_food > 0:
        deposit_required = round(
            total_food * configs["deposit_percent_with_food"] / 100
        )
        deposit_rule_type = "percentage_of_food"
    else:
        # Không đặt món trước -> đơn vẫn hợp lệ, tính cọc theo quy tắc đầu khách (TC-S3-31)
        deposit_required = (
            reservation.guest_count * configs["deposit_min_per_guest_vnd"]
        )
        deposit_rule_type = "min_per_guest"

    reservation.total_food_amount = total_food
    reservation.deposit_required = deposit_required
    reservation.updated_at = now_vn

    db.add(
        ReservationAuditLog(
            reservation_id=reservation.id,
            actor_id=current_user.id,
            action="reservation_preorder_confirmed",
            old_value={
                "total_food_amount": old_total,
                "deposit_required": old_deposit,
            },
            new_value={
                "locked_items": locked_snapshot,
                "total_food_amount": total_food,
                "deposit_required": deposit_required,
                "deposit_rule_type": deposit_rule_type,
                "accepted_cancellation_policy": payload.accepted_cancellation_policy,
            },
            reason=(
                f"Chốt danh sách {len(items)} món đặt trước và khóa giá; "
                f"tổng món {format_vnd(total_food)}, cọc yêu cầu {format_vnd(deposit_required)}."
                if items
                else f"Xác nhận đặt bàn không kèm món đặt trước ({reservation.guest_count} khách); "
                f"cọc tối thiểu {format_vnd(deposit_required)}."
            ),
            created_at=now_vn,
        )
    )
    db.commit()
    db.refresh(reservation)

    summary_msg = (
        f"Đã chốt {len(items)} món đặt trước với giá khóa {format_vnd(total_food)}. "
        f"Tiền cọc cần thanh toán: {format_vnd(deposit_required)}."
        if items
        else f"Đã xác nhận đặt bàn không kèm món đặt trước cho {reservation.guest_count} khách. "
        f"Tiền cọc tối thiểu: {format_vnd(deposit_required)}."
    )
    return _build_pre_deposit_summary_response(
        db,
        reservation,
        configs=configs,
        now_vn=now_vn,
        message=summary_msg,
    )


# ============================================================
# Đặt chỗ của tôi, hủy đơn & yêu cầu hoàn cọc (FR-09 — US-26)
# ============================================================


def _generate_refund_txn_ref(reservation_id: int, now_vn: datetime) -> str:
    timestamp = now_vn.strftime("%Y%m%d%H%M%S")
    suffix = secrets.token_hex(3).upper()
    return f"REF{reservation_id}{timestamp}{suffix}"


def _is_duplicate_txn_ref_error(exc: IntegrityError) -> bool:
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    orig_text = f"{orig or ''} {exc}"
    return (
        sqlstate == "23505" and "txn_ref" in orig_text
    ) or "UNIQUE constraint failed: deposit_transactions.txn_ref" in orig_text


def _format_remaining_before_start(remaining_minutes: int) -> str:
    if remaining_minutes <= 0:
        return "Đã qua giờ hẹn"
    hours, minutes = divmod(remaining_minutes, 60)
    if hours > 0 and minutes > 0:
        return f"{hours} giờ {minutes} phút"
    if hours > 0:
        return f"{hours} giờ"
    return f"{minutes} phút"


def _evaluate_cancellation_eligibility(
    reservation: Reservation,
    *,
    now_vn: datetime,
) -> tuple[bool, str | None, str | None]:
    """Kiểm tra trạng thái & thời điểm đơn đặt chỗ có cho phép khách tự hủy hay không."""
    start_at_vn = _as_gmt7(reservation.start_at)
    if reservation.status == "cancelled":
        return (
            False,
            "RESERVATION_ALREADY_CANCELLED",
            f"Đơn {reservation.code} đã được hủy trước đó.",
        )
    if reservation.status == "expired":
        return (
            False,
            "RESERVATION_HOLD_EXPIRED",
            f"Đơn {reservation.code} đã hết thời gian giữ chỗ và bàn đã được giải phóng.",
        )
    if reservation.status not in ("pending_deposit", "confirmed"):
        label = RESERVATION_STATUS_LABELS.get(reservation.status, reservation.status)
        return (
            False,
            "RESERVATION_NOT_CANCELLABLE",
            f"Đơn {reservation.code} đang ở trạng thái '{label}', không thể tự hủy.",
        )
    if now_vn >= start_at_vn:
        return (
            False,
            "RESERVATION_ALREADY_STARTED",
            (
                f"Đơn {reservation.code} đã đến hoặc qua giờ hẹn "
                f"({start_at_vn.strftime('%H:%M ngày %d/%m/%Y')}, GMT+7). "
                "Vui lòng liên hệ trực tiếp nhân viên nhà hàng để được hỗ trợ."
            ),
        )
    return True, None, None


def _evaluate_refund_policy(
    start_at_vn: datetime,
    *,
    now_vn: datetime,
    deposit_paid: int,
    configs: dict[str, int],
) -> tuple[int, str, int, str, str, int, int, bool, bool, str]:
    """Tính mức hoàn cọc theo 3 mốc chính sách FR-09 từ `deposit_paid` đã thanh toán."""
    full_h = configs["refund_full_hours"]
    half_h = configs["refund_half_hours"]

    remaining = start_at_vn - now_vn
    remaining_seconds = max(0, int(remaining.total_seconds()))
    remaining_minutes = remaining_seconds // 60
    remaining_label = _format_remaining_before_start(remaining_minutes)

    if remaining >= timedelta(hours=full_h):
        refund_percent = 100
        tier_label = "Hoàn 100%"
        tier_desc = (
            f"Hủy trước giờ hẹn từ {full_h} giờ trở lên: "
            "hoàn 100% số tiền cọc đã thanh toán."
        )
    elif remaining >= timedelta(hours=half_h):
        refund_percent = 50
        tier_label = "Hoàn 50%"
        tier_desc = (
            f"Hủy trong khoảng từ {half_h} đến dưới {full_h} giờ trước giờ hẹn: "
            "hoàn 50% số tiền cọc đã thanh toán."
        )
    else:
        refund_percent = 0
        tier_label = "Không hoàn cọc (0%)"
        tier_desc = (
            f"Hủy dưới {half_h} giờ trước giờ hẹn: "
            "không hoàn lại tiền cọc theo chính sách nhà hàng."
        )

    paid = max(0, int(deposit_paid))
    refund_amount = round(paid * refund_percent / 100) if paid > 0 else 0
    retained_amount = max(0, paid - refund_amount)
    will_create_refund_request = refund_amount > 0
    is_forfeiting_deposit = paid > 0 and refund_amount == 0

    if paid == 0:
        notice = (
            "Đơn chưa thanh toán cọc nên khi hủy sẽ không phát sinh yêu cầu hoàn tiền. "
            "Bàn sẽ được giải phóng ngay sau khi bạn xác nhận."
        )
    elif will_create_refund_request:
        notice = (
            f"Sau khi xác nhận hủy, bàn sẽ được giải phóng ngay và hệ thống sẽ tạo "
            f"yêu cầu hoàn cọc {format_vnd(refund_amount)} ({refund_percent}%) "
            "để Quản lý nhà hàng kiểm tra và xử lý."
        )
    else:
        notice = (
            f"Cảnh báo: Bạn đang hủy sát giờ hẹn (dưới {half_h} giờ). "
            f"Toàn bộ khoản cọc {format_vnd(paid)} đã thanh toán sẽ không được hoàn lại "
            "theo chính sách hiện hành."
        )

    return (
        remaining_minutes,
        remaining_label,
        refund_percent,
        tier_label,
        tier_desc,
        refund_amount,
        retained_amount,
        will_create_refund_request,
        is_forfeiting_deposit,
        notice,
    )


def _to_refund_request_brief(
    txn: DepositTransaction,
    *,
    reservation: Reservation,
) -> RefundRequestBrief:
    meta = txn.raw_callback_meta if isinstance(txn.raw_callback_meta, dict) else {}
    raw_percent = meta.get("refund_percent")
    refund_percent = int(raw_percent) if isinstance(raw_percent, (int, float)) else None
    raw_reason = meta.get("cancel_reason")
    reason = str(raw_reason) if raw_reason else reservation.cancel_reason
    orig_ref = meta.get("original_deposit_txn_ref")
    return RefundRequestBrief(
        id=txn.id,
        txn_ref=txn.txn_ref,
        reservation_id=txn.reservation_id,
        reservation_code=reservation.code,
        customer_name=reservation.customer_name,
        customer_phone=reservation.customer_phone,
        provider=txn.provider,
        provider_label=PAYMENT_PROVIDER_LABELS.get(txn.provider, txn.provider),
        amount=txn.amount,
        amount_formatted=format_vnd(txn.amount),
        refund_percent=refund_percent,
        status=txn.status,
        status_label=DEPOSIT_TXN_STATUS_LABELS.get(txn.status, txn.status),
        reason=reason,
        original_deposit_txn_ref=str(orig_ref) if orig_ref else None,
        created_at=_as_gmt7(txn.created_at),
        processed_at=(
            _as_gmt7(txn.processed_at) if txn.processed_at is not None else None
        ),
    )


def get_reservation_cancel_preview(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    now_override: datetime | None = None,
) -> ReservationCancelPreviewResponse:
    """Xem trước mức hoàn cọc theo chính sách FR-09 trước khi khách xác nhận hủy đơn."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    configs = _load_preorder_configs(db)
    reservation = _load_authorized_reservation(
        db, current_user=current_user, reservation_id=reservation_id, now_vn=now_vn
    )

    table = db.get(DiningTable, reservation.table_id)
    area = db.get(Area, table.area_id) if table is not None else None
    start_at_vn = _as_gmt7(reservation.start_at)
    end_at_vn = _as_gmt7(reservation.end_at)

    can_cancel, _, cannot_reason = _evaluate_cancellation_eligibility(
        reservation, now_vn=now_vn
    )
    (
        remaining_minutes,
        remaining_label,
        refund_percent,
        tier_label,
        tier_desc,
        refund_amount,
        retained_amount,
        will_create_refund_request,
        is_forfeiting_deposit,
        notice,
    ) = _evaluate_refund_policy(
        start_at_vn,
        now_vn=now_vn,
        deposit_paid=reservation.deposit_paid,
        configs=configs,
    )

    return ReservationCancelPreviewResponse(
        reservation_id=reservation.id,
        reservation_code=reservation.code,
        reservation_status=reservation.status,  # type: ignore[arg-type]
        status_label=RESERVATION_STATUS_LABELS.get(
            reservation.status, reservation.status
        ),
        can_cancel=can_cancel,
        cannot_cancel_reason=cannot_reason,
        table_code=table.code if table is not None else f"Bàn #{reservation.table_id}",
        area_name=area.name if area is not None else "Nhà hàng Vườn Phố",
        booking_date=start_at_vn.date(),
        start_time=start_at_vn.strftime("%H:%M"),
        end_time=end_at_vn.strftime("%H:%M"),
        start_at=start_at_vn,
        checked_at=now_vn,
        remaining_minutes=remaining_minutes,
        remaining_label=remaining_label,
        deposit_required=reservation.deposit_required,
        deposit_required_formatted=format_vnd(reservation.deposit_required),
        deposit_paid=reservation.deposit_paid,
        deposit_paid_formatted=format_vnd(reservation.deposit_paid),
        refund_percent=refund_percent,
        refund_tier_label=tier_label,
        refund_tier_description=tier_desc,
        refund_amount=refund_amount,
        refund_amount_formatted=format_vnd(refund_amount),
        retained_amount=retained_amount,
        retained_amount_formatted=format_vnd(retained_amount),
        will_create_refund_request=will_create_refund_request and can_cancel,
        is_forfeiting_deposit=is_forfeiting_deposit,
        policy=_build_cancellation_policy(configs),
        notice=cannot_reason if not can_cancel and cannot_reason else notice,
    )


def cancel_reservation(
    db: Session,
    *,
    current_user: User,
    reservation_id: int,
    payload: ReservationCancelRequest,
    now_override: datetime | None = None,
) -> ReservationCancelResponse:
    """Hủy đơn đặt chỗ của chính khách hàng, giải phóng bàn & tạo yêu cầu hoàn cọc (nếu có)."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    rules = load_booking_rules(db)
    configs = _load_preorder_configs(db)
    is_pg = _dialect_name(db) == "postgresql"

    res_table_id = db.scalar(
        select(Reservation.table_id).where(Reservation.id == reservation_id)
    )
    if res_table_id is None:
        raise ReservationServiceError(
            code="RESERVATION_NOT_FOUND",
            message="Không tìm thấy đơn đặt chỗ yêu cầu.",
            status_code=404,
        )

    with _sqlite_transaction_guard(db):
        # Khóa theo đúng thứ tự chuẩn toàn hệ thống: DiningTable -> Reservation (chống deadlock)
        table_stmt = select(DiningTable).where(DiningTable.id == res_table_id)
        if is_pg:
            table_stmt = table_stmt.with_for_update()
        table = db.scalar(table_stmt)

        res_stmt = select(Reservation).where(Reservation.id == reservation_id)
        if is_pg:
            res_stmt = res_stmt.with_for_update()
        locked_res = db.scalar(res_stmt)

        if locked_res is None:
            raise ReservationServiceError(
                code="RESERVATION_NOT_FOUND",
                message="Không tìm thấy đơn đặt chỗ yêu cầu.",
                status_code=404,
            )

        if locked_res.user_id != current_user.id:
            db.add(
                ReservationAuditLog(
                    reservation_id=locked_res.id,
                    actor_id=current_user.id,
                    action="rbac_access_denied",
                    old_value={"user_role": current_user.role},
                    new_value={
                        "target_reservation_id": locked_res.id,
                        "owner_user_id": locked_res.user_id,
                        "attempted_action": "cancel_reservation",
                    },
                    reason=(
                        f"Truy cập ngoài quyền: người dùng #{current_user.id} ({current_user.role}) "
                        f"cố hủy đơn đặt chỗ #{locked_res.id} của khách hàng khác."
                    ),
                    created_at=now_vn,
                )
            )
            db.commit()
            raise ReservationServiceError(
                code="FORBIDDEN",
                message="Bạn chỉ có thể hủy đơn đặt chỗ của chính mình.",
                status_code=403,
            )

        if locked_res.status == "pending_deposit":
            stale = expire_overdue_holds(
                db,
                now_override=now_vn,
                reservation_id=locked_res.id,
                commit=False,
            )
            if stale.expired_count > 0:
                db.commit()
                raise ReservationServiceError(
                    code="RESERVATION_HOLD_EXPIRED",
                    message=(
                        f"Đơn {locked_res.code} đã hết thời gian giữ chỗ và bàn đã được giải phóng."
                    ),
                    status_code=409,
                )

        can_cancel, err_code, cannot_reason = _evaluate_cancellation_eligibility(
            locked_res, now_vn=now_vn
        )
        if not can_cancel:
            raise ReservationServiceError(
                code=err_code or "RESERVATION_NOT_CANCELLABLE",
                message=cannot_reason or "Đơn đặt chỗ hiện không thể hủy.",
                status_code=409,
            )

        start_at_vn = _as_gmt7(locked_res.start_at)
        (
            remaining_minutes,
            _,
            refund_percent,
            _,
            _,
            refund_amount,
            retained_amount,
            _,
            _,
            _,
        ) = _evaluate_refund_policy(
            start_at_vn,
            now_vn=now_vn,
            deposit_paid=locked_res.deposit_paid,
            configs=configs,
        )

        old_status = locked_res.status
        old_refund_amount = locked_res.refund_amount

        locked_res.status = "cancelled"
        locked_res.hold_expires_at = None
        locked_res.cancel_reason = payload.reason
        locked_res.cancelled_at = now_vn
        locked_res.refund_amount = old_refund_amount + refund_amount
        locked_res.updated_at = now_vn

        refund_txn: DepositTransaction | None = None
        if refund_amount > 0:
            existing_refund = db.scalar(
                select(DepositTransaction)
                .where(
                    DepositTransaction.reservation_id == locked_res.id,
                    DepositTransaction.txn_type == "refund",
                )
                .order_by(DepositTransaction.id.desc())
                .limit(1)
            )
            if existing_refund is not None:
                refund_txn = existing_refund
            else:
                orig_deposit = db.scalar(
                    select(DepositTransaction)
                    .where(
                        DepositTransaction.reservation_id == locked_res.id,
                        DepositTransaction.txn_type == "deposit",
                        DepositTransaction.status == "success",
                    )
                    .order_by(DepositTransaction.id.desc())
                    .limit(1)
                )
                provider = orig_deposit.provider if orig_deposit is not None else "vnpay"
                orig_txn_ref = orig_deposit.txn_ref if orig_deposit is not None else None
                refund_meta: dict[str, object] = {
                    "source": "customer_cancel",
                    "refund_percent": refund_percent,
                    "remaining_minutes_before_start": remaining_minutes,
                    "deposit_paid_basis": locked_res.deposit_paid,
                    "refund_full_hours": configs["refund_full_hours"],
                    "refund_half_hours": configs["refund_half_hours"],
                    "original_deposit_txn_ref": orig_txn_ref,
                    "cancel_reason": payload.reason,
                    "requested_by_user_id": current_user.id,
                    "requested_at": now_vn.isoformat(),
                }
                for attempt in range(3):
                    candidate_txn = DepositTransaction(
                        reservation_id=locked_res.id,
                        provider=provider,
                        txn_ref=_generate_refund_txn_ref(locked_res.id, now_vn),
                        provider_txn_id=None,
                        amount=refund_amount,
                        txn_type="refund",
                        status="need_refund",
                        hmac_verified=False,
                        response_code=None,
                        raw_callback_meta=refund_meta,
                        processed_at=None,
                        created_at=now_vn,
                    )
                    try:
                        with db.begin_nested():
                            db.add(candidate_txn)
                            db.flush()
                        refund_txn = candidate_txn
                        break
                    except IntegrityError as exc:
                        if _is_duplicate_txn_ref_error(exc) and attempt < 2:
                            continue
                        raise

                if refund_txn is not None:
                    db.add(
                        ReservationAuditLog(
                            reservation_id=locked_res.id,
                            actor_id=current_user.id,
                            action="refund_request_created",
                            old_value=None,
                            new_value={
                                "refund_txn_id": refund_txn.id,
                                "txn_ref": refund_txn.txn_ref,
                                "amount": refund_txn.amount,
                                "refund_percent": refund_percent,
                                "status": refund_txn.status,
                                "original_deposit_txn_ref": orig_txn_ref,
                            },
                            reason=(
                                f"Tạo yêu cầu hoàn cọc {refund_txn.txn_ref} "
                                f"({format_vnd(refund_txn.amount)} — {refund_percent}%) "
                                "chờ Quản lý xử lý."
                            ),
                            created_at=now_vn,
                        )
                    )

        db.add(
            ReservationAuditLog(
                reservation_id=locked_res.id,
                actor_id=current_user.id,
                action="reservation_cancelled",
                old_value={
                    "status": old_status,
                    "deposit_paid": locked_res.deposit_paid,
                    "refund_amount": old_refund_amount,
                },
                new_value={
                    "status": "cancelled",
                    "cancelled_at": now_vn.isoformat(),
                    "cancel_reason": payload.reason,
                    "table_released": True,
                    "refund_percent": refund_percent,
                    "refund_amount": refund_amount,
                    "retained_amount": retained_amount,
                    "total_refund_amount": locked_res.refund_amount,
                    "refund_txn_ref": refund_txn.txn_ref if refund_txn else None,
                },
                reason=(
                    f"Khách hàng hủy đơn {locked_res.code} và giải phóng bàn. "
                    f"Mức hoàn cọc áp dụng: {refund_percent}% ({format_vnd(refund_amount)})."
                    + (f" Lý do: {payload.reason}" if payload.reason else "")
                ),
                created_at=now_vn,
            )
        )

        # FR-10: Không gửi nhắc lịch cho đơn đã hủy
        pending_reminders = list(
            db.scalars(
                select(Notification).where(
                    Notification.reservation_id == locked_res.id,
                    Notification.event_type.in_(("reminder_24h", "reminder_2h")),
                    Notification.status == "pending",
                )
            ).all()
        )
        for reminder in pending_reminders:
            reminder.status = "skipped"
            reminder.error_message = "Bỏ qua do đơn đặt chỗ đã bị hủy."

        recipient = (locked_res.customer_email or "").strip()
        if recipient:
            db.add(
                Notification(
                    reservation_id=locked_res.id,
                    channel="email",
                    recipient=recipient,
                    event_type="reservation_cancelled",
                    status="pending",
                    retry_count=0,
                    scheduled_at=now_vn,
                    created_at=now_vn,
                )
            )
            if refund_amount > 0:
                db.add(
                    Notification(
                        reservation_id=locked_res.id,
                        channel="email",
                        recipient=recipient,
                        event_type="refund_notice",
                        status="pending",
                        retry_count=0,
                        scheduled_at=now_vn,
                        created_at=now_vn,
                    )
                )

        db.commit()
        db.refresh(locked_res)
        if refund_txn is not None:
            db.refresh(refund_txn)

        if table is None:
            table = db.get(DiningTable, locked_res.table_id)
        area = db.get(Area, table.area_id) if table is not None else None
        assert table is not None

        item_counts, payment_info, refund_info = _load_reservation_enrichment_maps(
            db, [locked_res.id]
        )
        lines_cnt, total_qty = item_counts.get(locked_res.id, (0, 0))
        pay_provider, pay_status = payment_info.get(locked_res.id, (None, None))
        ref_status, ref_label, ref_code = refund_info.get(
            locked_res.id, (None, None, None)
        )
        detail = _to_reservation_detail(
            locked_res,
            table=table,
            area=area,
            now_vn=now_vn,
            default_temp_hold_minutes=rules.temp_hold_minutes,
            item_lines_count=lines_cnt,
            total_item_quantity=total_qty,
            latest_payment_provider_label=pay_provider,
            latest_payment_status_label=pay_status,
            refund_request_status=ref_status,
            refund_request_status_label=ref_label,
            refund_request_ref=ref_code,
            preorder_edit_cutoff_hours=configs["preorder_edit_cutoff_hours"],
            noshow_grace_minutes=configs["noshow_grace_minutes"],
        )
        refund_brief = (
            _to_refund_request_brief(refund_txn, reservation=locked_res)
            if refund_txn is not None
            else None
        )

        if refund_brief is not None:
            msg = (
                f"Đã hủy đơn {locked_res.code} và giải phóng bàn {table.code}. "
                f"Yêu cầu hoàn cọc {refund_brief.txn_ref} ({format_vnd(refund_amount)}) "
                "đã được gửi tới Quản lý xử lý."
            )
        elif locked_res.deposit_paid > 0:
            msg = (
                f"Đã hủy đơn {locked_res.code} và giải phóng bàn {table.code}. "
                "Theo chính sách hủy sát giờ, đơn này không phát sinh khoản hoàn cọc."
            )
        else:
            msg = (
                f"Đã hủy đơn {locked_res.code} và giải phóng bàn {table.code}. "
                "Đơn chưa thanh toán cọc nên không phát sinh yêu cầu hoàn tiền."
            )

        dispatch_res_id = locked_res.id
        cancel_response = ReservationCancelResponse(
            message=msg,
            reservation=detail,
            table_released=True,
            refund_percent=refund_percent,
            refund_amount=refund_amount,
            refund_amount_formatted=format_vnd(refund_amount),
            retained_amount=retained_amount,
            retained_amount_formatted=format_vnd(retained_amount),
            refund_request=refund_brief,
        )

    # Gửi email hủy & thông báo hoàn cọc ngoài khóa giao dịch để không chặn giải phóng bàn
    try:
        dispatch_pending_email_notifications(
            db,
            reservation_id=dispatch_res_id,
            now_override=now_vn,
        )
    except Exception:  # noqa: BLE001
        logger.exception(
            "Lỗi khi gửi email hủy đặt chỗ cho đơn #%s",
            dispatch_res_id,
        )

    return cancel_response


def list_refund_requests(
    db: Session,
    *,
    status_filter: str | None = None,
) -> RefundRequestListResponse:
    """Liệt kê danh sách yêu cầu hoàn cọc (`txn_type='refund'`) để Quản lý theo dõi & xử lý."""
    stmt = (
        select(DepositTransaction, Reservation)
        .join(Reservation, DepositTransaction.reservation_id == Reservation.id)
        .where(DepositTransaction.txn_type == "refund")
    )
    if status_filter:
        stmt = stmt.where(DepositTransaction.status == status_filter)
    stmt = stmt.order_by(
        DepositTransaction.created_at.desc(), DepositTransaction.id.desc()
    )

    rows = db.execute(stmt).all()
    items = [
        _to_refund_request_brief(txn, reservation=res) for txn, res in rows
    ]
    return RefundRequestListResponse(total=len(items), items=items)
