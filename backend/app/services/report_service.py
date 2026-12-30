"""Dịch vụ tổng hợp Báo cáo thống kê vận hành dành riêng Quản lý (FR-12 — US-36)."""

from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import format_vnd, now_gmt7
from app.models.core_models import Area, DepositTransaction, DiningTable, Reservation
from app.schemas.ops_reservation_schemas import RESERVATION_SOURCE_LABELS
from app.schemas.report_schemas import (
    OperationalReportResponse,
    ReportGroupBy,
    ReportPeriodSeriesItem,
    ReportSourceBreakdownItem,
    ReportStatusBreakdownItem,
    ReportSummaryMetrics,
)
from app.schemas.reservation_schemas import (
    RESERVATION_STATUS_LABELS,
    ReservationSource,
    ReservationStatus,
)
from app.services.availability_service import (
    _as_gmt7,
    _parse_hhmm,
    load_booking_rules,
)
from app.services.reservation_service import expire_overdue_holds

MAX_REPORT_RANGE_DAYS = 365
DEFAULT_REPORT_WINDOW_DAYS = 29

ORDERED_REPORT_STATUSES: tuple[ReservationStatus, ...] = (
    "pending_deposit",
    "confirmed",
    "checked_in",
    "completed",
    "cancelled",
    "no_show",
    "expired",
)

ORDERED_REPORT_SOURCES: tuple[ReservationSource, ...] = (
    "web",
    "chat",
    "phone",
)

# Nhóm đơn từng đi qua xác nhận để tính mẫu số tỷ lệ No-show theo FR-12:
# no_show_rate = số đơn Không đến / số đơn Đã xác nhận đã qua giờ hẹn
_CONFIRMED_LIFECYCLE_STATUSES: frozenset[str] = frozenset(
    {"confirmed", "checked_in", "completed", "no_show"}
)
_REFUND_TRACKING_STATUSES: frozenset[str] = frozenset(
    {"need_refund", "manual_refund", "refunded"}
)


class ReportServiceError(Exception):
    """Ngoại lệ kiểm tra tham số đầu vào khi truy vấn báo cáo thống kê (FR-12)."""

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


def _round_percent(numerator: int, denominator: int) -> float:
    if denominator <= 0 or numerator <= 0:
        return 0.0
    return round((numerator / denominator) * 100.0, 1)


def _auto_choose_group_by(days_span: int, requested: ReportGroupBy | None) -> ReportGroupBy:
    if requested is not None:
        return requested
    if days_span <= 31:
        return "day"
    if days_span <= 120:
        return "week"
    return "month"


def _build_period_buckets(
    date_from: date,
    date_to: date,
    group_by: ReportGroupBy,
) -> list[tuple[str, str, date, date]]:
    """Sinh danh sách kỳ liên tục (key, nhãn tiếng Việt, ngày bắt đầu, ngày kết thúc) cho biểu đồ."""
    buckets: list[tuple[str, str, date, date]] = []

    if group_by == "day":
        cursor = date_from
        while cursor <= date_to:
            buckets.append(
                (
                    cursor.isoformat(),
                    cursor.strftime("%d/%m"),
                    cursor,
                    cursor,
                )
            )
            cursor += timedelta(days=1)
        return buckets

    if group_by == "week":
        cursor = date_from
        while cursor <= date_to:
            # Căn tuần theo thứ Hai..Chủ Nhật nhưng kẹp trong [date_from, date_to]
            week_end = min(
                date_to,
                cursor + timedelta(days=(6 - cursor.weekday())),
            )
            iso_year, iso_week, _ = cursor.isocalendar()
            key = f"{iso_year}-W{iso_week:02d}"
            label = f"{cursor.strftime('%d/%m')}–{week_end.strftime('%d/%m')}"
            buckets.append((key, label, cursor, week_end))
            cursor = week_end + timedelta(days=1)
        return buckets

    # group_by == "month"
    cursor = date_from
    while cursor <= date_to:
        last_day = monthrange(cursor.year, cursor.month)[1]
        month_end = min(date_to, date(cursor.year, cursor.month, last_day))
        key = f"{cursor.year}-{cursor.month:02d}"
        label = f"Thg {cursor.month:02d}/{cursor.year}"
        buckets.append((key, label, cursor, month_end))
        cursor = month_end + timedelta(days=1)
    return buckets


def _bucket_key_for_date(target: date, group_by: ReportGroupBy) -> str:
    if group_by == "day":
        return target.isoformat()
    if group_by == "week":
        iso_year, iso_week, _ = target.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    return f"{target.year}-{target.month:02d}"


def _is_created_off_hours(
    created_at_vn: datetime,
    *,
    opening_hour: str,
    closing_hour: str,
) -> bool:
    """Xác định đơn được đặt ngoài khung giờ mở cửa nhà hàng (theo `created_at` GMT+7)."""
    open_t = _parse_hhmm(opening_hour, field_label="Giờ mở cửa")
    close_t = _parse_hhmm(closing_hour, field_label="Giờ đóng cửa")
    created_t = created_at_vn.time()
    if open_t < close_t:
        return created_t < open_t or created_t >= close_t
    # Phòng trường hợp cấu hình mở qua đêm
    return close_t <= created_t < open_t


def _compute_reservation_financials(
    reservations: list[Reservation],
    txns: list[DepositTransaction],
) -> tuple[
    dict[int, int],
    dict[int, int],
    dict[int, int],
    dict[int, int],
    int,
    int,
]:
    """Tổng hợp thu cọc & hoàn cọc chính xác theo từng đơn từ `deposit_transactions` + fallback `reservations`."""
    deposit_by_res: dict[int, int] = defaultdict(int)
    refund_completed_by_res: dict[int, int] = defaultdict(int)
    refund_pending_by_res: dict[int, int] = defaultdict(int)
    successful_deposit_txns = 0
    refund_txns_res_ids: set[int] = set()

    for txn in txns:
        res_id = txn.reservation_id
        if txn.txn_type == "deposit":
            if txn.status == "success":
                deposit_by_res[res_id] += max(0, int(txn.amount))
                successful_deposit_txns += 1
            elif txn.status in _REFUND_TRACKING_STATUSES:
                # Giao dịch cọc muộn hết bàn -> thu được nhưng đánh dấu cần/đã hoàn
                deposit_by_res[res_id] += max(0, int(txn.amount))
                successful_deposit_txns += 1
                refund_txns_res_ids.add(res_id)
                if txn.status == "refunded":
                    refund_completed_by_res[res_id] += max(0, int(txn.amount))
                else:
                    refund_pending_by_res[res_id] += max(0, int(txn.amount))
        elif txn.txn_type == "refund" and txn.status in _REFUND_TRACKING_STATUSES:
            refund_txns_res_ids.add(res_id)
            if txn.status == "refunded":
                refund_completed_by_res[res_id] += max(0, int(txn.amount))
            else:
                refund_pending_by_res[res_id] += max(0, int(txn.amount))

    effective_deposit: dict[int, int] = {}
    effective_refund_total: dict[int, int] = {}
    effective_refund_completed: dict[int, int] = {}
    effective_refund_pending: dict[int, int] = {}

    for res in reservations:
        dep_txn_sum = deposit_by_res.get(res.id, 0)
        res_dep_paid = max(0, int(res.deposit_paid or 0))
        eff_dep = max(dep_txn_sum, res_dep_paid)
        effective_deposit[res.id] = eff_dep
        if dep_txn_sum == 0 and res_dep_paid > 0:
            successful_deposit_txns += 1

        ref_done = refund_completed_by_res.get(res.id, 0)
        ref_pend = refund_pending_by_res.get(res.id, 0)
        txn_ref_total = ref_done + ref_pend
        res_ref_amt = max(0, int(res.refund_amount or 0))
        eff_ref_total = max(txn_ref_total, res_ref_amt)
        if eff_ref_total > txn_ref_total:
            ref_pend += eff_ref_total - txn_ref_total
        effective_refund_total[res.id] = eff_ref_total
        effective_refund_completed[res.id] = ref_done
        effective_refund_pending[res.id] = ref_pend
        if eff_ref_total > 0:
            refund_txns_res_ids.add(res.id)

    return (
        effective_deposit,
        effective_refund_total,
        effective_refund_completed,
        effective_refund_pending,
        successful_deposit_txns,
        len(refund_txns_res_ids),
    )


def get_operational_report(
    db: Session,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    group_by: ReportGroupBy | None = None,
    area_id: int | None = None,
    source: ReservationSource | None = None,
    now_override: datetime | None = None,
) -> OperationalReportResponse:
    """Tổng hợp báo cáo đơn, tỷ lệ hủy/không đến, doanh thu cọc & đặt ngoài giờ theo khoảng thời gian (GMT+7)."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    today_vn = now_vn.date()

    resolved_to = date_to or today_vn
    resolved_from = date_from or (resolved_to - timedelta(days=DEFAULT_REPORT_WINDOW_DAYS))

    if resolved_from > resolved_to:
        raise ReportServiceError(
            code="INVALID_DATE_RANGE",
            message="Ngày bắt đầu không được lớn hơn ngày kết thúc.",
            status_code=400,
        )

    span_days = (resolved_to - resolved_from).days
    if span_days > MAX_REPORT_RANGE_DAYS:
        raise ReportServiceError(
            code="DATE_RANGE_TOO_WIDE",
            message=(
                "Khoảng thời gian báo cáo tối đa là 1 năm (365 ngày). "
                "Vui lòng thu hẹp khoảng thời gian để xem báo cáo chính xác."
            ),
            status_code=400,
        )

    resolved_group_by = _auto_choose_group_by(span_days + 1, group_by)
    rules = load_booking_rules(db)

    # Tự động quét đơn Chờ cọc đã quá 10 phút sang Hết hạn trước khi tổng hợp báo cáo
    expire_overdue_holds(db, now_override=now_vn, commit=True)

    area_name: str | None = None
    area_table_ids: list[int] | None = None
    if area_id is not None:
        area_obj = db.get(Area, area_id)
        if area_obj is None:
            raise ReportServiceError(
                code="AREA_NOT_FOUND",
                message="Không tìm thấy khu vực cần lọc báo cáo.",
                status_code=404,
            )
        area_name = area_obj.name
        area_table_ids = list(
            db.scalars(select(DiningTable.id).where(DiningTable.area_id == area_id)).all()
        )

    # Nạp danh sách đơn đặt chỗ và lọc chuẩn theo ngày hẹn GMT+7 (nhất quán PostgreSQL & SQLite)
    stmt = select(Reservation)
    if area_table_ids is not None:
        if not area_table_ids:
            all_rows: list[Reservation] = []
        else:
            stmt = stmt.where(Reservation.table_id.in_(area_table_ids))
            if source is not None:
                stmt = stmt.where(Reservation.source == source)
            all_rows = list(db.scalars(stmt).all())
    else:
        if source is not None:
            stmt = stmt.where(Reservation.source == source)
        all_rows = list(db.scalars(stmt).all())

    reservations: list[Reservation] = [
        r
        for r in all_rows
        if r.start_at is not None
        and resolved_from <= _as_gmt7(r.start_at).date() <= resolved_to
    ]

    res_ids = [r.id for r in reservations]
    txns: list[DepositTransaction] = (
        list(
            db.scalars(
                select(DepositTransaction).where(
                    DepositTransaction.reservation_id.in_(res_ids)
                )
            ).all()
        )
        if res_ids
        else []
    )

    (
        eff_deposit,
        eff_refund_total,
        eff_refund_completed,
        eff_refund_pending,
        successful_deposit_count,
        refund_count,
    ) = _compute_reservation_financials(reservations, txns)

    total_reservations = len(reservations)
    total_guests = sum(max(0, int(r.guest_count or 0)) for r in reservations)

    # Khởi tạo bộ đếm trạng thái & nguồn đặt
    status_counts: dict[str, int] = {st: 0 for st in ORDERED_REPORT_STATUSES}
    status_deposit: dict[str, int] = {st: 0 for st in ORDERED_REPORT_STATUSES}
    status_refund: dict[str, int] = {st: 0 for st in ORDERED_REPORT_STATUSES}

    source_total: dict[str, int] = {src: 0 for src in ORDERED_REPORT_SOURCES}
    source_off_hours: dict[str, int] = {src: 0 for src in ORDERED_REPORT_SOURCES}

    # Chuẩn bị các kỳ liên tục cho biểu đồ & bảng chi tiết
    period_defs = _build_period_buckets(resolved_from, resolved_to, resolved_group_by)
    bucket_acc: dict[str, dict[str, int]] = {
        key: {
            "total": 0,
            "confirmed": 0,
            "checked_in": 0,
            "completed": 0,
            "cancelled": 0,
            "no_show": 0,
            "no_show_denom": 0,
            "expired": 0,
            "pending_deposit": 0,
            "off_hours": 0,
            "deposit": 0,
            "refund": 0,
        }
        for key, _, _, _ in period_defs
    }

    no_show_denominator = 0
    off_hours_count = 0
    total_food_preorder_vnd = 0

    for res in reservations:
        start_vn = _as_gmt7(res.start_at)
        created_vn = _as_gmt7(res.created_at) if res.created_at is not None else start_vn
        st = res.status
        dep_amt = eff_deposit.get(res.id, 0)
        ref_amt = eff_refund_total.get(res.id, 0)

        if st in status_counts:
            status_counts[st] += 1
            status_deposit[st] += dep_amt
            status_refund[st] += ref_amt

        if st in ("confirmed", "checked_in", "completed"):
            total_food_preorder_vnd += max(0, int(res.total_food_amount or 0))

        # Mẫu số tỷ lệ No-show theo FR-12: đơn Đã xác nhận đã qua giờ hẹn (gồm cả no_show/checked_in/completed)
        counts_for_noshow_denom = st == "no_show" or (
            st in _CONFIRMED_LIFECYCLE_STATUSES and start_vn <= now_vn
        )
        if counts_for_noshow_denom:
            no_show_denominator += 1

        is_off_hours = _is_created_off_hours(
            created_vn,
            opening_hour=rules.opening_hour,
            closing_hour=rules.closing_hour,
        )
        if is_off_hours:
            off_hours_count += 1

        src = res.source if res.source in source_total else "web"
        source_total[src] += 1
        if is_off_hours:
            source_off_hours[src] += 1

        b_key = _bucket_key_for_date(start_vn.date(), resolved_group_by)
        acc = bucket_acc.get(b_key)
        if acc is not None:
            acc["total"] += 1
            if st in acc:
                acc[st] += 1
            if counts_for_noshow_denom:
                acc["no_show_denom"] += 1
            if is_off_hours:
                acc["off_hours"] += 1
            acc["deposit"] += dep_amt
            acc["refund"] += ref_amt

    deposit_collected_vnd = sum(eff_deposit.values())
    refund_total_vnd = sum(eff_refund_total.values())
    refund_completed_vnd = sum(eff_refund_completed.values())
    refund_pending_vnd = sum(eff_refund_pending.values())
    net_deposit_vnd = max(0, deposit_collected_vnd - refund_total_vnd)

    cancelled_count = status_counts["cancelled"]
    no_show_count = status_counts["no_show"]
    completed_count = status_counts["completed"]
    in_hours_count = max(0, total_reservations - off_hours_count)

    summary = ReportSummaryMetrics(
        total_reservations=total_reservations,
        total_guests=total_guests,
        completed_count=completed_count,
        cancelled_count=cancelled_count,
        cancellation_rate_percent=_round_percent(cancelled_count, total_reservations),
        no_show_count=no_show_count,
        no_show_denominator=no_show_denominator,
        no_show_rate_percent=_round_percent(no_show_count, no_show_denominator),
        deposit_collected_vnd=deposit_collected_vnd,
        deposit_collected_formatted=format_vnd(deposit_collected_vnd),
        successful_deposit_count=successful_deposit_count,
        refund_total_vnd=refund_total_vnd,
        refund_total_formatted=format_vnd(refund_total_vnd),
        refund_completed_vnd=refund_completed_vnd,
        refund_completed_formatted=format_vnd(refund_completed_vnd),
        refund_pending_vnd=refund_pending_vnd,
        refund_pending_formatted=format_vnd(refund_pending_vnd),
        refund_count=refund_count,
        net_deposit_vnd=net_deposit_vnd,
        net_deposit_formatted=format_vnd(net_deposit_vnd),
        total_food_preorder_vnd=total_food_preorder_vnd,
        total_food_preorder_formatted=format_vnd(total_food_preorder_vnd),
        off_hours_count=off_hours_count,
        in_hours_count=in_hours_count,
        off_hours_rate_percent=_round_percent(off_hours_count, total_reservations),
    )

    status_breakdown = [
        ReportStatusBreakdownItem(
            status=st,
            status_label=RESERVATION_STATUS_LABELS.get(st, st),
            count=status_counts[st],
            percentage=_round_percent(status_counts[st], total_reservations),
            deposit_collected_vnd=status_deposit[st],
            deposit_collected_formatted=format_vnd(status_deposit[st]),
            refund_total_vnd=status_refund[st],
            refund_total_formatted=format_vnd(status_refund[st]),
        )
        for st in ORDERED_REPORT_STATUSES
    ]

    source_breakdown = [
        ReportSourceBreakdownItem(
            source=src,
            source_label=RESERVATION_SOURCE_LABELS.get(src, src),
            total_count=source_total[src],
            in_hours_count=max(0, source_total[src] - source_off_hours[src]),
            off_hours_count=source_off_hours[src],
            off_hours_rate_percent=_round_percent(
                source_off_hours[src], source_total[src]
            ),
        )
        for src in ORDERED_REPORT_SOURCES
    ]

    time_series: list[ReportPeriodSeriesItem] = []
    for key, label, p_start, p_end in period_defs:
        acc = bucket_acc[key]
        net_p = max(0, acc["deposit"] - acc["refund"])
        time_series.append(
            ReportPeriodSeriesItem(
                period_key=key,
                period_label=label,
                start_date=p_start,
                end_date=p_end,
                total_reservations=acc["total"],
                confirmed_count=acc["confirmed"],
                checked_in_count=acc["checked_in"],
                completed_count=acc["completed"],
                cancelled_count=acc["cancelled"],
                no_show_count=acc["no_show"],
                expired_count=acc["expired"],
                pending_deposit_count=acc["pending_deposit"],
                off_hours_count=acc["off_hours"],
                cancellation_rate_percent=_round_percent(acc["cancelled"], acc["total"]),
                no_show_rate_percent=_round_percent(
                    acc["no_show"], acc["no_show_denom"]
                ),
                deposit_collected_vnd=acc["deposit"],
                deposit_collected_formatted=format_vnd(acc["deposit"]),
                refund_total_vnd=acc["refund"],
                refund_total_formatted=format_vnd(acc["refund"]),
                net_deposit_vnd=net_p,
                net_deposit_formatted=format_vnd(net_p),
            )
        )

    has_data = total_reservations > 0
    empty_message = (
        None
        if has_data
        else (
            f"Không có dữ liệu đơn đặt chỗ từ {resolved_from.strftime('%d/%m/%Y')} "
            f"đến {resolved_to.strftime('%d/%m/%Y')} (GMT+7)."
        )
    )

    return OperationalReportResponse(
        generated_at=now_vn,
        timezone=rules.timezone,
        date_from=resolved_from,
        date_to=resolved_to,
        days_count=span_days + 1,
        group_by=resolved_group_by,
        area_id=area_id,
        area_name=area_name,
        source=source,
        opening_hour=rules.opening_hour,
        closing_hour=rules.closing_hour,
        has_data=has_data,
        empty_message=empty_message,
        summary=summary,
        status_breakdown=status_breakdown,
        source_breakdown=source_breakdown,
        time_series=time_series,
    )
