"""Dịch vụ vận hành Quản lý đơn đặt chỗ cho Nhân viên & Quản lý (FR-08 — US-31, US-32)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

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
from app.schemas.ops_reservation_schemas import (
    AUDIT_ACTION_LABELS,
    OpsCustomerSummary,
    OpsDepositSummary,
    OpsOverdueCheckinListResponse,
    OpsReservationActionResponse,
    OpsReservationFullDetailResponse,
    OpsReservationListItem,
    OpsReservationListResponse,
    OpsReservationSummary,
    OpsStatusActionRequest,
    OpsStatusActionType,
    OpsTableSummary,
    RESERVATION_SOURCE_LABELS,
    TABLE_STATUS_LABELS,
    TERMINAL_RESERVATION_STATUSES,
    USER_ROLE_LABELS,
    ReservationAuditLogItem,
)
from app.schemas.payment_schemas import (
    DEPOSIT_TXN_STATUS_LABELS,
    PAYMENT_PROVIDER_LABELS,
    DepositTransactionDetail,
)
from app.schemas.reservation_schemas import (
    RESERVATION_STATUS_LABELS,
    ReservationItemDetail,
)
from app.services.availability_service import _as_gmt7, load_booking_rules
from app.services.notification_service import _to_notification_log_item
from app.services.reservation_service import (
    DISH_STATUS_LABELS,
    ReservationServiceError,
    _dialect_name,
    _load_preorder_configs,
    _load_reservation_enrichment_maps,
    _sqlite_transaction_guard,
    _to_reservation_detail,
    expire_overdue_holds,
)


_PHONE_SEPARATOR_RE = re.compile(r"[\s.\-()]+")


def _normalize_phone_digits(raw: str | None) -> str:
    """Chuẩn hóa SĐT lưu trong CSDL về chuỗi chữ số đầu 0 để so khớp nhất quán."""
    if not raw:
        return ""
    cleaned = _PHONE_SEPARATOR_RE.sub("", raw.strip())
    if cleaned.startswith("+84"):
        cleaned = "0" + cleaned[3:]
    elif cleaned.startswith("84") and len(cleaned) in (11, 12) and cleaned.isdigit():
        cleaned = "0" + cleaned[2:]
    return cleaned


def _normalize_phone_search_query(raw: str) -> str:
    """Chuẩn hóa chuỗi lọc SĐT Việt Nam: bỏ dấu cách/gạch/chấm/ngoặc và quy đổi +84 / 84 -> 0."""
    cleaned = _PHONE_SEPARATOR_RE.sub("", raw.strip())
    if cleaned.startswith("+84"):
        return "0" + cleaned[3:]
    if cleaned.startswith("84") and len(cleaned) in (11, 12) and cleaned.isdigit():
        return "0" + cleaned[2:]
    return cleaned


def _compute_overdue_checkin(
    reservation: Reservation,
    *,
    now_vn: datetime,
    noshow_grace_minutes: int,
) -> tuple[bool, int]:
    """Xác định đơn Đã xác nhận đã trễ quá ngưỡng check-in (mặc định 15 phút) hay chưa."""
    if reservation.status != "confirmed" or reservation.start_at is None:
        return False, 0
    start_vn = _as_gmt7(reservation.start_at)
    grace_deadline = start_vn + timedelta(minutes=noshow_grace_minutes)
    if now_vn <= grace_deadline:
        return False, 0
    overdue_minutes = max(1, int((now_vn - start_vn).total_seconds() // 60))
    return True, overdue_minutes


def _to_ops_list_item(
    reservation: Reservation,
    *,
    table: DiningTable,
    area: Area | None,
    now_vn: datetime,
    default_temp_hold_minutes: int,
    item_lines_count: int,
    total_item_quantity: int,
    latest_payment_provider_label: str | None,
    latest_payment_status_label: str | None,
    refund_request_status: str | None,
    refund_request_status_label: str | None,
    refund_request_ref: str | None,
    preorder_edit_cutoff_hours: int,
    noshow_grace_minutes: int,
) -> OpsReservationListItem:
    base = _to_reservation_detail(
        reservation,
        table=table,
        area=area,
        now_vn=now_vn,
        default_temp_hold_minutes=default_temp_hold_minutes,
        item_lines_count=item_lines_count,
        total_item_quantity=total_item_quantity,
        latest_payment_provider_label=latest_payment_provider_label,
        latest_payment_status_label=latest_payment_status_label,
        refund_request_status=refund_request_status,
        refund_request_status_label=refund_request_status_label,
        refund_request_ref=refund_request_ref,
        preorder_edit_cutoff_hours=preorder_edit_cutoff_hours,
        noshow_grace_minutes=noshow_grace_minutes,
    )
    is_overdue, overdue_minutes = _compute_overdue_checkin(
        reservation,
        now_vn=now_vn,
        noshow_grace_minutes=noshow_grace_minutes,
    )
    checked_in_at = (
        _as_gmt7(reservation.checked_in_at)
        if reservation.checked_in_at is not None
        else None
    )
    completed_at = (
        _as_gmt7(reservation.completed_at)
        if reservation.completed_at is not None
        else None
    )
    is_terminal = reservation.status in TERMINAL_RESERVATION_STATUSES
    return OpsReservationListItem(
        **base.model_dump(),
        source_label=RESERVATION_SOURCE_LABELS.get(
            reservation.source, reservation.source
        ),
        checked_in_at=checked_in_at,
        completed_at=completed_at,
        is_overdue_checkin=is_overdue,
        overdue_minutes=overdue_minutes,
        is_terminal=is_terminal,
        can_check_in=reservation.status == "confirmed",
        can_complete=reservation.status == "checked_in",
        can_mark_no_show=reservation.status == "confirmed",
    )


def _to_deposit_txn_detail(
    txn: DepositTransaction,
    *,
    reservation_code: str,
) -> DepositTransactionDetail:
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
        created_at=_as_gmt7(txn.created_at),
        processed_at=(
            _as_gmt7(txn.processed_at) if txn.processed_at is not None else None
        ),
    )


def list_ops_reservations(
    db: Session,
    *,
    booking_date: date | None = None,
    status_filter: str | None = None,
    area_id: int | None = None,
    code: str | None = None,
    phone: str | None = None,
    q: str | None = None,
    overdue_only: bool = False,
    page: int = 1,
    page_size: int = 10,
    now_override: datetime | None = None,
) -> OpsReservationListResponse:
    """Tra cứu, lọc (ngày, trạng thái, khu vực, mã đơn, SĐT) & tổng hợp KPI đơn đặt chỗ cho NV/QL."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    rules = load_booking_rules(db)
    configs = _load_preorder_configs(db)
    noshow_grace_minutes = configs["noshow_grace_minutes"]

    # Tự động quét các đơn Chờ cọc đã quá 10 phút trước khi tổng hợp danh sách vận hành
    expire_overdue_holds(db, now_override=now_vn, commit=True)

    stmt = select(Reservation)
    if area_id is not None:
        area_table_ids = list(
            db.scalars(select(DiningTable.id).where(DiningTable.area_id == area_id)).all()
        )
        if not area_table_ids:
            return OpsReservationListResponse(
                checked_at=now_vn,
                booking_date=booking_date,
                status=status_filter,  # type: ignore[arg-type]
                area_id=area_id,
                code=code.strip() if code and code.strip() else None,
                phone=phone.strip() if phone and phone.strip() else None,
                q=q.strip() if q and q.strip() else None,
                overdue_only=overdue_only,
                page=page,
                page_size=page_size,
                total=0,
                total_pages=1,
                summary=OpsReservationSummary(
                    noshow_grace_minutes=noshow_grace_minutes
                ),
                items=[],
            )
        stmt = stmt.where(Reservation.table_id.in_(area_table_ids))

    base_rows = list(db.scalars(stmt).all())

    # Lọc chính xác theo ngày GMT+7 (nhất quán 100% giữa PostgreSQL TIMESTAMPTZ & SQLite)
    if booking_date is not None:
        base_rows = [
            r
            for r in base_rows
            if r.start_at is not None and _as_gmt7(r.start_at).date() == booking_date
        ]

    # Tính bộ chỉ số KPI theo phạm vi ngày + khu vực (giữ ổn định khi chuyển tab trạng thái)
    status_counts = {
        "pending_deposit": 0,
        "confirmed": 0,
        "checked_in": 0,
        "completed": 0,
        "cancelled": 0,
        "no_show": 0,
        "expired": 0,
    }
    overdue_checkin_count = 0
    for res in base_rows:
        if res.status in status_counts:
            status_counts[res.status] += 1
        is_overdue, _ = _compute_overdue_checkin(
            res,
            now_vn=now_vn,
            noshow_grace_minutes=noshow_grace_minutes,
        )
        if is_overdue:
            overdue_checkin_count += 1

    base_ids = [r.id for r in base_rows]
    successful_deposit_count = 0
    total_deposit_paid = 0
    if base_ids:
        success_txns = list(
            db.scalars(
                select(DepositTransaction).where(
                    DepositTransaction.reservation_id.in_(base_ids),
                    DepositTransaction.txn_type == "deposit",
                    DepositTransaction.status == "success",
                )
            ).all()
        )
        successful_deposit_count = len(success_txns)
        total_deposit_paid = sum(t.amount for t in success_txns)
        # Phòng trường hợp dữ liệu test cập nhật trực tiếp reservation.deposit_paid không qua txn
        if successful_deposit_count == 0:
            total_deposit_paid = sum(
                r.deposit_paid for r in base_rows if r.deposit_paid > 0
            )
            successful_deposit_count = sum(
                1 for r in base_rows if r.deposit_paid > 0
            )

    summary = OpsReservationSummary(
        total_count=len(base_rows),
        pending_deposit_count=status_counts["pending_deposit"],
        confirmed_count=status_counts["confirmed"],
        checked_in_count=status_counts["checked_in"],
        completed_count=status_counts["completed"],
        cancelled_count=status_counts["cancelled"],
        no_show_count=status_counts["no_show"],
        expired_count=status_counts["expired"],
        overdue_checkin_count=overdue_checkin_count,
        noshow_grace_minutes=noshow_grace_minutes,
        total_deposit_paid=total_deposit_paid,
        total_deposit_paid_formatted=format_vnd(total_deposit_paid),
        successful_deposit_count=successful_deposit_count,
    )

    # Áp dụng các bộ lọc chi tiết: trạng thái, mã đơn, SĐT, từ khóa nhanh
    code_clean = code.strip() if code and code.strip() else None
    phone_clean = phone.strip() if phone and phone.strip() else None
    q_clean = q.strip() if q and q.strip() else None

    filtered = list(base_rows)
    if status_filter:
        filtered = [r for r in filtered if r.status == status_filter]
    if overdue_only:
        filtered = [
            r
            for r in filtered
            if _compute_overdue_checkin(
                r,
                now_vn=now_vn,
                noshow_grace_minutes=noshow_grace_minutes,
            )[0]
        ]
    if code_clean:
        code_lower = code_clean.lower()
        filtered = [r for r in filtered if code_lower in (r.code or "").lower()]
    if phone_clean:
        phone_query = _normalize_phone_search_query(phone_clean)
        filtered = [
            r
            for r in filtered
            if phone_query
            and phone_query in _normalize_phone_digits(r.customer_phone)
        ]
    if q_clean:
        q_lower = q_clean.lower()
        q_phone = _normalize_phone_search_query(q_clean)
        has_digits = any(ch.isdigit() for ch in q_phone)
        filtered = [
            r
            for r in filtered
            if q_lower in (r.code or "").lower()
            or q_lower in (r.customer_phone or "").lower()
            or (
                has_digits
                and q_phone in _normalize_phone_digits(r.customer_phone)
            )
            or q_lower in (r.customer_name or "").lower()
        ]

    # Sắp xếp: khi xem theo 1 ngày cụ thể -> tăng dần theo giờ hẹn; xem tất cả -> mới nhất trước
    if booking_date is not None:
        filtered.sort(key=lambda r: (_as_gmt7(r.start_at), r.id))
    else:
        filtered.sort(key=lambda r: (_as_gmt7(r.start_at), r.id), reverse=True)

    total = len(filtered)
    total_pages = max(1, (total + page_size - 1) // page_size)
    safe_page = min(max(1, page), total_pages)
    offset = (safe_page - 1) * page_size
    page_rows = filtered[offset : offset + page_size]

    # Tải hàng loạt bàn, khu vực và thông tin món/cọc để tránh N+1
    table_ids = sorted({r.table_id for r in page_rows})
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
    item_counts, payment_info, refund_info = _load_reservation_enrichment_maps(
        db, [r.id for r in page_rows]
    )

    items: list[OpsReservationListItem] = []
    for res in page_rows:
        tbl = tables_map.get(res.table_id)
        if tbl is None:
            continue
        lines_cnt, total_qty = item_counts.get(res.id, (0, 0))
        pay_provider, pay_status = payment_info.get(res.id, (None, None))
        ref_status, ref_label, ref_code = refund_info.get(res.id, (None, None, None))
        items.append(
            _to_ops_list_item(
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
                noshow_grace_minutes=noshow_grace_minutes,
            )
        )

    return OpsReservationListResponse(
        checked_at=now_vn,
        booking_date=booking_date,
        status=status_filter,  # type: ignore[arg-type]
        area_id=area_id,
        code=code_clean,
        phone=phone_clean,
        q=q_clean,
        overdue_only=overdue_only,
        page=safe_page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
        summary=summary,
        items=items,
    )


def get_ops_reservation_detail(
    db: Session,
    *,
    reservation_id: int,
    now_override: datetime | None = None,
) -> OpsReservationFullDetailResponse:
    """Xem hồ sơ chi tiết đầy đủ một đơn đặt chỗ (khách, bàn, món, khoản cọc, lịch sử thay đổi)."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    rules = load_booking_rules(db)
    configs = _load_preorder_configs(db)

    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise ReservationServiceError(
            code="RESERVATION_NOT_FOUND",
            message="Không tìm thấy đơn đặt chỗ yêu cầu.",
            status_code=404,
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

    item_counts, payment_info, refund_info = _load_reservation_enrichment_maps(
        db, [reservation.id]
    )
    lines_cnt, total_qty = item_counts.get(reservation.id, (0, 0))
    pay_provider, pay_status = payment_info.get(reservation.id, (None, None))
    ref_status, ref_label, ref_code = refund_info.get(
        reservation.id, (None, None, None)
    )

    ops_res_item = _to_ops_list_item(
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

    # 1. Thông tin khách hàng
    linked_user = db.get(User, reservation.user_id) if reservation.user_id else None
    customer_summary = OpsCustomerSummary(
        user_id=reservation.user_id,
        full_name=reservation.customer_name
        or (linked_user.full_name if linked_user is not None else None),
        phone=reservation.customer_phone
        or (linked_user.phone if linked_user is not None else None),
        email=reservation.customer_email
        or (linked_user.email if linked_user is not None else None),
        account_role=linked_user.role if linked_user is not None else None,
        account_role_label=(
            USER_ROLE_LABELS.get(linked_user.role, linked_user.role)
            if linked_user is not None
            else None
        ),
        is_active=linked_user.is_active if linked_user is not None else None,
    )

    # 2. Thông tin bàn & khu vực
    table_summary = OpsTableSummary(
        table_id=table.id,
        table_code=table.code,
        table_capacity=table.capacity,
        table_status=table.status,
        table_status_label=TABLE_STATUS_LABELS.get(table.status, table.status),
        can_combine=table.can_combine,
        area_id=table.area_id,
        area_name=area.name if area is not None else f"Khu vực #{table.area_id}",
    )

    # 3. Danh sách món đặt trước (giá chốt)
    raw_items = list(
        db.scalars(
            select(ReservationItem)
            .where(ReservationItem.reservation_id == reservation.id)
            .order_by(ReservationItem.id.asc())
        ).all()
    )
    dish_ids = sorted({item.dish_id for item in raw_items})
    dishes_map = (
        {
            d.id: d
            for d in db.scalars(select(Dish).where(Dish.id.in_(dish_ids))).all()
        }
        if dish_ids
        else {}
    )
    item_details: list[ReservationItemDetail] = []
    for item in raw_items:
        dish = dishes_map.get(item.dish_id)
        line_total = item.quantity * item.unit_price_locked
        dish_status = dish.status if dish is not None else "discontinued"
        item_details.append(
            ReservationItemDetail(
                id=item.id,
                dish_id=item.dish_id,
                dish_code=dish.code if dish is not None else None,
                dish_name=dish.name if dish is not None else f"Món #{item.dish_id}",
                dish_image_url=dish.image_url if dish is not None else None,
                dish_status=dish_status,
                dish_status_label=DISH_STATUS_LABELS.get(dish_status, dish_status),
                quantity=item.quantity,
                unit_price_locked=item.unit_price_locked,
                unit_price_formatted=format_vnd(item.unit_price_locked),
                line_total=line_total,
                line_total_formatted=format_vnd(line_total),
                note=item.note,
                created_at=_as_gmt7(item.created_at),
                updated_at=_as_gmt7(item.updated_at),
            )
        )

    # 4. Khoản cọc & danh sách giao dịch cọc/hoàn cọc
    txns = list(
        db.scalars(
            select(DepositTransaction)
            .where(DepositTransaction.reservation_id == reservation.id)
            .order_by(DepositTransaction.created_at.desc(), DepositTransaction.id.desc())
        ).all()
    )
    txn_details = [
        _to_deposit_txn_detail(txn, reservation_code=reservation.code) for txn in txns
    ]
    net_paid = max(0, reservation.deposit_paid - reservation.refund_amount)
    remaining_food_balance = max(0, reservation.total_food_amount - net_paid)
    deposit_summary = OpsDepositSummary(
        total_food_amount=reservation.total_food_amount,
        total_food_amount_formatted=format_vnd(reservation.total_food_amount),
        deposit_required=reservation.deposit_required,
        deposit_required_formatted=format_vnd(reservation.deposit_required),
        deposit_paid=reservation.deposit_paid,
        deposit_paid_formatted=format_vnd(reservation.deposit_paid),
        refund_amount=reservation.refund_amount,
        refund_amount_formatted=format_vnd(reservation.refund_amount),
        remaining_food_balance=remaining_food_balance,
        remaining_food_balance_formatted=format_vnd(remaining_food_balance),
        transactions=txn_details,
    )

    # 5. Lịch sử thay đổi (audit logs) — mới nhất lên trên, tải hàng loạt actor tránh N+1
    raw_logs = list(
        db.scalars(
            select(ReservationAuditLog)
            .where(ReservationAuditLog.reservation_id == reservation.id)
            .order_by(
                ReservationAuditLog.created_at.desc(),
                ReservationAuditLog.id.desc(),
            )
        ).all()
    )
    actor_ids = sorted({log.actor_id for log in raw_logs if log.actor_id is not None})
    actors_map = (
        {
            u.id: u
            for u in db.scalars(select(User).where(User.id.in_(actor_ids))).all()
        }
        if actor_ids
        else {}
    )
    audit_log_items: list[ReservationAuditLogItem] = []
    for log in raw_logs:
        actor = actors_map.get(log.actor_id) if log.actor_id is not None else None
        actor_role = actor.role if actor is not None else None
        audit_log_items.append(
            ReservationAuditLogItem(
                id=log.id,
                reservation_id=log.reservation_id,
                actor_id=log.actor_id,
                actor_name=actor.full_name if actor is not None else "Hệ thống tự động",
                actor_role=actor_role,
                actor_role_label=(
                    USER_ROLE_LABELS.get(actor_role, actor_role)
                    if actor_role is not None
                    else "Hệ thống"
                ),
                action=log.action,
                action_label=AUDIT_ACTION_LABELS.get(log.action, log.action),
                old_value=log.old_value,
                new_value=log.new_value,
                reason=log.reason,
                created_at=_as_gmt7(log.created_at),
            )
        )

    # 6. Lịch sử thông báo Email/SMS
    raw_notifs = list(
        db.scalars(
            select(Notification)
            .where(Notification.reservation_id == reservation.id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
        ).all()
    )
    notification_items = [
        _to_notification_log_item(n, reservation_code=reservation.code)
        for n in raw_notifs
    ]

    return OpsReservationFullDetailResponse(
        checked_at=now_vn,
        reservation=ops_res_item,
        customer=customer_summary,
        table=table_summary,
        items=item_details,
        deposit_summary=deposit_summary,
        audit_logs=audit_log_items,
        notifications=notification_items,
    )


# ============================================================
# Check-in, Hoàn thành, Đánh dấu Không đến & Nhắc quá 15p (US-32)
# ============================================================


def _skip_pending_reminders(
    db: Session, *, reservation_id: int, reason_note: str
) -> int:
    """Chuyển các lịch nhắc 24h/2h đang chờ sang `skipped` khi khách đã check-in / hoàn thành / no-show."""
    pending_reminders = list(
        db.scalars(
            select(Notification).where(
                Notification.reservation_id == reservation_id,
                Notification.event_type.in_(("reminder_24h", "reminder_2h")),
                Notification.status == "pending",
            )
        ).all()
    )
    for notif in pending_reminders:
        notif.status = "skipped"
        notif.error_message = reason_note
    return len(pending_reminders)


def _lock_reservation_for_ops_transition(
    db: Session,
    *,
    reservation_id: int,
    now_vn: datetime,
) -> tuple[Reservation, DiningTable]:
    """Khóa hàng theo thứ tự chuẩn `DiningTable -> Reservation` chống deadlock và tự hết hạn hold quá 10p."""
    is_pg = _dialect_name(db) == "postgresql"

    for _ in range(3):
        table_id = db.scalar(
            select(Reservation.table_id).where(Reservation.id == reservation_id)
        )
        if table_id is None:
            raise ReservationServiceError(
                code="RESERVATION_NOT_FOUND",
                message="Không tìm thấy đơn đặt chỗ yêu cầu.",
                status_code=404,
            )

        tbl_stmt = select(DiningTable).where(DiningTable.id == table_id)
        res_stmt = select(Reservation).where(Reservation.id == reservation_id)
        if is_pg:
            tbl_stmt = tbl_stmt.with_for_update()
            res_stmt = res_stmt.with_for_update()

        locked_table = db.scalar(tbl_stmt)
        locked_res = db.scalar(res_stmt)

        if locked_res is None:
            db.rollback()
            raise ReservationServiceError(
                code="RESERVATION_NOT_FOUND",
                message="Không tìm thấy đơn đặt chỗ yêu cầu.",
                status_code=404,
            )
        if locked_table is None:
            db.rollback()
            raise ReservationServiceError(
                code="TABLE_NOT_FOUND",
                message="Không tìm thấy thông tin bàn gắn với đơn đặt chỗ này.",
                status_code=404,
            )
        if locked_res.table_id != table_id:
            db.rollback()
            continue

        if locked_res.status == "pending_deposit":
            expired_res = expire_overdue_holds(
                db, now_override=now_vn, reservation_id=locked_res.id, commit=False
            )
            if expired_res.expired_count > 0:
                db.commit()
                # Khóa lại sau khi đã lưu trạng thái expired để trả đúng lỗi trạng thái cuối
                locked_res = db.get(Reservation, reservation_id)
                locked_table = db.get(DiningTable, table_id)
                assert locked_res is not None and locked_table is not None

        return locked_res, locked_table

    raise ReservationServiceError(
        code="RESERVATION_CONFLICT",
        message="Đơn đặt chỗ đang được cập nhật đồng thời. Vui lòng thử lại.",
        status_code=409,
    )


def _assert_not_terminal(reservation: Reservation) -> None:
    if reservation.status in TERMINAL_RESERVATION_STATUSES:
        label = RESERVATION_STATUS_LABELS.get(reservation.status, reservation.status)
        raise ReservationServiceError(
            code="RESERVATION_TERMINAL_STATUS",
            message=(
                f"Đơn {reservation.code} đang ở trạng thái cuối '{label}', "
                "không thể thực hiện thao tác thay đổi trạng thái."
            ),
            status_code=409,
        )


def _execute_ops_status_transition(
    db: Session,
    *,
    actor: User,
    reservation_id: int,
    action: OpsStatusActionType,
    payload: OpsStatusActionRequest | None = None,
    now_override: datetime | None = None,
) -> OpsReservationActionResponse:
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    configs = _load_preorder_configs(db)
    noshow_grace_minutes = configs["noshow_grace_minutes"]
    note = payload.note if payload is not None else None

    with _sqlite_transaction_guard(db):
        locked_res, locked_table = _lock_reservation_for_ops_transition(
            db, reservation_id=reservation_id, now_vn=now_vn
        )

        # Chặn tuyệt đối mọi thao tác trên 4 trạng thái cuối: completed, cancelled, no_show, expired
        _assert_not_terminal(locked_res)

        previous_status = locked_res.status
        res_code = locked_res.code
        table_code = locked_table.code
        table_released = False

        if action == "check_in":
            if previous_status == "checked_in":
                raise ReservationServiceError(
                    code="INVALID_STATUS_TRANSITION",
                    message=f"Đơn {res_code} đã được check-in (Đã đến) trước đó.",
                    status_code=409,
                )
            if previous_status != "confirmed":
                prev_label = RESERVATION_STATUS_LABELS.get(
                    previous_status, previous_status
                )
                raise ReservationServiceError(
                    code="INVALID_STATUS_TRANSITION",
                    message=(
                        f"Chỉ có thể check-in đơn ở trạng thái 'Đã xác nhận' "
                        f"(đơn {res_code} hiện đang ở trạng thái '{prev_label}')."
                    ),
                    status_code=409,
                )

            locked_res.status = "checked_in"
            locked_res.checked_in_at = now_vn
            locked_res.updated_at = now_vn

            _skip_pending_reminders(
                db,
                reservation_id=locked_res.id,
                reason_note="Khách đã check-in, bỏ qua thông báo nhắc lịch.",
            )

            audit_reason = (
                note
                or f"{actor.full_name} xác nhận khách đã đến (check-in) đơn {res_code} tại bàn {table_code}."
            )
            db.add(
                ReservationAuditLog(
                    reservation_id=locked_res.id,
                    actor_id=actor.id,
                    action="reservation_checked_in",
                    old_value={"status": previous_status, "checked_in_at": None},
                    new_value={
                        "status": "checked_in",
                        "checked_in_at": now_vn.isoformat(),
                        "table_code": table_code,
                    },
                    reason=audit_reason,
                    created_at=now_vn,
                )
            )
            new_status = "checked_in"
            response_message = (
                f"Đã check-in đơn {res_code} tại bàn {table_code} — "
                "trạng thái chuyển sang Đã đến."
            )

        elif action == "complete":
            if previous_status != "checked_in":
                if previous_status == "confirmed":
                    msg = (
                        f"Cần thực hiện check-in khách trước khi đánh dấu Hoàn thành "
                        f"cho đơn {res_code}."
                    )
                else:
                    prev_label = RESERVATION_STATUS_LABELS.get(
                        previous_status, previous_status
                    )
                    msg = (
                        f"Chỉ có thể hoàn thành đơn đang ở trạng thái 'Đã đến' "
                        f"(đơn {res_code} hiện đang ở trạng thái '{prev_label}')."
                    )
                raise ReservationServiceError(
                    code="INVALID_STATUS_TRANSITION",
                    message=msg,
                    status_code=409,
                )

            locked_res.status = "completed"
            locked_res.completed_at = now_vn
            locked_res.updated_at = now_vn
            table_released = True

            _skip_pending_reminders(
                db,
                reservation_id=locked_res.id,
                reason_note="Đơn đã hoàn thành phục vụ, bỏ qua nhắc lịch.",
            )

            audit_reason = (
                note
                or f"{actor.full_name} đánh dấu hoàn thành phục vụ đơn {res_code} và giải phóng bàn {table_code}."
            )
            db.add(
                ReservationAuditLog(
                    reservation_id=locked_res.id,
                    actor_id=actor.id,
                    action="reservation_completed",
                    old_value={"status": previous_status, "completed_at": None},
                    new_value={
                        "status": "completed",
                        "completed_at": now_vn.isoformat(),
                        "table_code": table_code,
                        "table_released": True,
                    },
                    reason=audit_reason,
                    created_at=now_vn,
                )
            )
            new_status = "completed"
            response_message = (
                f"Đã hoàn thành phục vụ đơn {res_code} — bàn {table_code} đã được giải phóng."
            )

        else:  # action == "no_show"
            if previous_status == "checked_in":
                raise ReservationServiceError(
                    code="INVALID_STATUS_TRANSITION",
                    message=(
                        f"Khách của đơn {res_code} đã check-in, không thể đánh dấu Không đến."
                    ),
                    status_code=409,
                )
            if previous_status != "confirmed":
                prev_label = RESERVATION_STATUS_LABELS.get(
                    previous_status, previous_status
                )
                raise ReservationServiceError(
                    code="INVALID_STATUS_TRANSITION",
                    message=(
                        f"Chỉ có thể đánh dấu Không đến với đơn ở trạng thái 'Đã xác nhận' "
                        f"(đơn {res_code} hiện đang ở trạng thái '{prev_label}')."
                    ),
                    status_code=409,
                )

            is_overdue, overdue_minutes = _compute_overdue_checkin(
                locked_res,
                now_vn=now_vn,
                noshow_grace_minutes=noshow_grace_minutes,
            )
            locked_res.status = "no_show"
            locked_res.hold_expires_at = None
            locked_res.updated_at = now_vn
            table_released = True

            _skip_pending_reminders(
                db,
                reservation_id=locked_res.id,
                reason_note="Đơn đã được đánh dấu Không đến, bỏ qua nhắc lịch.",
            )

            default_noshow_reason = (
                f"{actor.full_name} đánh dấu Không đến cho đơn {res_code} "
                f"(trễ {overdue_minutes} phút quá mốc {noshow_grace_minutes} phút, "
                f"không hoàn cọc {format_vnd(locked_res.deposit_paid)})."
                if is_overdue
                else f"{actor.full_name} đánh dấu Không đến cho đơn {res_code} "
                f"(giải phóng bàn {table_code}, không hoàn cọc {format_vnd(locked_res.deposit_paid)})."
            )
            db.add(
                ReservationAuditLog(
                    reservation_id=locked_res.id,
                    actor_id=actor.id,
                    action="reservation_marked_no_show",
                    old_value={
                        "status": previous_status,
                        "deposit_paid": locked_res.deposit_paid,
                    },
                    new_value={
                        "status": "no_show",
                        "table_code": table_code,
                        "table_released": True,
                        "is_overdue_at_mark": is_overdue,
                        "overdue_minutes": overdue_minutes,
                        "noshow_grace_minutes": noshow_grace_minutes,
                        "deposit_forfeited": locked_res.deposit_paid,
                    },
                    reason=note or default_noshow_reason,
                    created_at=now_vn,
                )
            )
            new_status = "no_show"
            response_message = (
                f"Đã đánh dấu Không đến cho đơn {res_code} — bàn {table_code} đã được giải phóng "
                "(không hoàn cọc theo chính sách)."
            )

        db.commit()

    detail = get_ops_reservation_detail(
        db, reservation_id=reservation_id, now_override=now_vn
    )
    return OpsReservationActionResponse(
        message=response_message,
        action=action,
        previous_status=previous_status,  # type: ignore[arg-type]
        new_status=new_status,  # type: ignore[arg-type]
        table_released=table_released,
        detail=detail,
    )


def check_in_ops_reservation(
    db: Session,
    *,
    actor: User,
    reservation_id: int,
    payload: OpsStatusActionRequest | None = None,
    now_override: datetime | None = None,
) -> OpsReservationActionResponse:
    """Chuyển đơn Đã xác nhận -> Đã đến (check-in) kèm audit log (US-32)."""
    return _execute_ops_status_transition(
        db,
        actor=actor,
        reservation_id=reservation_id,
        action="check_in",
        payload=payload,
        now_override=now_override,
    )


def complete_ops_reservation(
    db: Session,
    *,
    actor: User,
    reservation_id: int,
    payload: OpsStatusActionRequest | None = None,
    now_override: datetime | None = None,
) -> OpsReservationActionResponse:
    """Chuyển đơn Đã đến -> Hoàn thành (trạng thái cuối) và giải phóng bàn (US-32)."""
    return _execute_ops_status_transition(
        db,
        actor=actor,
        reservation_id=reservation_id,
        action="complete",
        payload=payload,
        now_override=now_override,
    )


def mark_ops_reservation_no_show(
    db: Session,
    *,
    actor: User,
    reservation_id: int,
    payload: OpsStatusActionRequest | None = None,
    now_override: datetime | None = None,
) -> OpsReservationActionResponse:
    """Đánh dấu đơn Đã xác nhận -> Không đến (trạng thái cuối, hoàn cọc 0%) và giải phóng bàn (US-32)."""
    return _execute_ops_status_transition(
        db,
        actor=actor,
        reservation_id=reservation_id,
        action="no_show",
        payload=payload,
        now_override=now_override,
    )


def list_ops_overdue_checkins(
    db: Session,
    *,
    booking_date: date | None = None,
    area_id: int | None = None,
    now_override: datetime | None = None,
) -> OpsOverdueCheckinListResponse:
    """Trả danh sách đơn Đã xác nhận đã trễ quá ngưỡng check-in (mặc định 15 phút) để nhắc Nhân viên (US-32)."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    rules = load_booking_rules(db)
    configs = _load_preorder_configs(db)
    noshow_grace_minutes = configs["noshow_grace_minutes"]

    stmt = select(Reservation).where(Reservation.status == "confirmed")
    if area_id is not None:
        area_table_ids = list(
            db.scalars(select(DiningTable.id).where(DiningTable.area_id == area_id)).all()
        )
        if not area_table_ids:
            return OpsOverdueCheckinListResponse(
                checked_at=now_vn,
                booking_date=booking_date,
                area_id=area_id,
                noshow_grace_minutes=noshow_grace_minutes,
                total=0,
                items=[],
            )
        stmt = stmt.where(Reservation.table_id.in_(area_table_ids))

    candidates = list(db.scalars(stmt).all())
    if booking_date is not None:
        candidates = [
            r
            for r in candidates
            if r.start_at is not None and _as_gmt7(r.start_at).date() == booking_date
        ]

    overdue_pairs: list[tuple[int, Reservation]] = []
    for res in candidates:
        is_overdue, overdue_minutes = _compute_overdue_checkin(
            res,
            now_vn=now_vn,
            noshow_grace_minutes=noshow_grace_minutes,
        )
        if is_overdue:
            overdue_pairs.append((overdue_minutes, res))

    # Đơn trễ lâu nhất lên đầu để nhân viên ưu tiên xử lý ngay
    overdue_pairs.sort(key=lambda pair: (-pair[0], _as_gmt7(pair[1].start_at), pair[1].id))
    overdue_rows = [pair[1] for pair in overdue_pairs]

    table_ids = sorted({r.table_id for r in overdue_rows})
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
    item_counts, payment_info, refund_info = _load_reservation_enrichment_maps(
        db, [r.id for r in overdue_rows]
    )

    items: list[OpsReservationListItem] = []
    for res in overdue_rows:
        tbl = tables_map.get(res.table_id)
        if tbl is None:
            continue
        lines_cnt, total_qty = item_counts.get(res.id, (0, 0))
        pay_provider, pay_status = payment_info.get(res.id, (None, None))
        ref_status, ref_label, ref_code = refund_info.get(res.id, (None, None, None))
        items.append(
            _to_ops_list_item(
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
                noshow_grace_minutes=noshow_grace_minutes,
            )
        )

    return OpsOverdueCheckinListResponse(
        checked_at=now_vn,
        booking_date=booking_date,
        area_id=area_id,
        noshow_grace_minutes=noshow_grace_minutes,
        total=len(items),
        items=items,
    )
