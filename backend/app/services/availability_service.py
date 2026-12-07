"""Dịch vụ READ-ONLY kiểm tra bàn trống theo khung giờ, sức chứa & gợi ý thay thế (FR-05 — US-17).

Ranh giới tích hợp (AGENTS.md):
- Module này CHỈ ĐỌC (read-only), không thay đổi dữ liệu CSDL.
- AI Dev (`booking_assistant.py`) và Core Reservation (`US-18`) đều dùng chung các hàm tại đây.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.timezone import VN_TZ, now_gmt7
from app.models.core_models import Area, BusinessConfig, DiningTable, Reservation
from app.schemas.availability_schemas import (
    AlternativeAreaSuggestion,
    AvailabilityCheckResponse,
    AvailabilitySuggestions,
    AvailableTableItem,
    BookingRulesSummary,
    CombinableTableHint,
    NearbyTimeSlotSuggestion,
    SlotStatus,
    TimeSlotAvailability,
)

# Các trạng thái giữ bàn (đơn pending_deposit chỉ chặn khi hold_expires_at > now)
BLOCKING_RESERVATION_STATUSES: tuple[str, ...] = (
    "pending_deposit",
    "confirmed",
    "checked_in",
)

DEFAULT_OPENING_HOUR = "10:00"
DEFAULT_CLOSING_HOUR = "22:00"
DEFAULT_SLOT_STEP_MINUTES = 30
DEFAULT_SERVING_DURATION_MINUTES = 90
DEFAULT_MIN_ADVANCE_HOURS = 2
DEFAULT_MAX_ADVANCE_DAYS = 30
DEFAULT_TEMP_HOLD_MINUTES = 10


class AvailabilityError(Exception):
    """Ngoại lệ kiểm tra tham số đầu vào khi tra cứu bàn trống."""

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


@dataclass(frozen=True)
class _BusyInterval:
    table_id: int
    start_at: datetime
    end_at: datetime


def _as_gmt7(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=VN_TZ)
    return dt.astimezone(VN_TZ)


def _parse_hhmm(raw: str, *, field_label: str = "Giờ đặt bàn") -> time:
    cleaned = raw.strip()
    parts = cleaned.split(":")
    if len(parts) != 2:
        raise AvailabilityError(
            code="INVALID_TIME_FORMAT",
            message=f"{field_label} phải đúng định dạng HH:MM (VD: 19:00).",
        )
    try:
        hour = int(parts[0])
        minute = int(parts[1])
        return time(hour=hour, minute=minute)
    except ValueError as exc:
        raise AvailabilityError(
            code="INVALID_TIME_FORMAT",
            message=f"{field_label} không hợp lệ. Vui lòng nhập theo định dạng HH:MM.",
        ) from exc


def _coerce_int(raw: object, default: int, *, min_value: int = 1) -> int:
    try:
        val = int(raw)  # type: ignore[arg-type]
        return val if val >= min_value else default
    except (TypeError, ValueError):
        return default


def _coerce_hhmm_str(raw: object, default: str) -> str:
    if not isinstance(raw, str):
        return default
    try:
        parsed = _parse_hhmm(raw)
        return f"{parsed.hour:02d}:{parsed.minute:02d}"
    except AvailabilityError:
        return default


def load_booking_rules(db: Session) -> BookingRulesSummary:
    """Đọc tham số nghiệp vụ đặt bàn từ bảng business_configs (fallback chuẩn SRS)."""
    rows = db.scalars(select(BusinessConfig)).all()
    cfg = {row.key: row.value for row in rows}

    return BookingRulesSummary(
        timezone=str(cfg.get("timezone") or "Asia/Ho_Chi_Minh"),
        opening_hour=_coerce_hhmm_str(
            cfg.get("opening_hour"), DEFAULT_OPENING_HOUR
        ),
        closing_hour=_coerce_hhmm_str(
            cfg.get("closing_hour"), DEFAULT_CLOSING_HOUR
        ),
        slot_step_minutes=_coerce_int(
            cfg.get("slot_step_minutes"), DEFAULT_SLOT_STEP_MINUTES
        ),
        serving_duration_minutes=_coerce_int(
            cfg.get("serving_duration_minutes"),
            DEFAULT_SERVING_DURATION_MINUTES,
        ),
        min_advance_hours=_coerce_int(
            cfg.get("min_advance_hours"), DEFAULT_MIN_ADVANCE_HOURS
        ),
        max_advance_days=_coerce_int(
            cfg.get("max_advance_days"), DEFAULT_MAX_ADVANCE_DAYS
        ),
        temp_hold_minutes=_coerce_int(
            cfg.get("temp_hold_minutes"), DEFAULT_TEMP_HOLD_MINUTES
        ),
    )


def _generate_day_slot_starts(
    target_date: date, rules: BookingRulesSummary
) -> list[datetime]:
    """Sinh toàn bộ mốc bắt đầu hợp lệ theo bước 30p sao cho lượt 90p kết thúc <= giờ đóng cửa."""
    open_t = _parse_hhmm(rules.opening_hour, field_label="Giờ mở cửa")
    close_t = _parse_hhmm(rules.closing_hour, field_label="Giờ đóng cửa")

    start_cursor = datetime.combine(target_date, open_t, tzinfo=VN_TZ)
    close_dt = datetime.combine(target_date, close_t, tzinfo=VN_TZ)
    duration = timedelta(minutes=rules.serving_duration_minutes)
    step = timedelta(minutes=rules.slot_step_minutes)

    starts: list[datetime] = []
    while start_cursor + duration <= close_dt:
        starts.append(start_cursor)
        start_cursor += step
    return starts


def _to_available_table_item(table: DiningTable) -> AvailableTableItem:
    return AvailableTableItem(
        id=table.id,
        code=table.code,
        area_id=table.area_id,
        area_name=table.area.name if table.area else "",
        area_code=table.area.code if table.area else None,
        capacity=table.capacity,
        can_combine=table.can_combine,
        pos_x=table.pos_x,
        pos_y=table.pos_y,
    )


def _load_active_tables(db: Session) -> list[DiningTable]:
    """Lấy tất cả bàn đang hoạt động thuộc khu vực đang hoạt động (read-only)."""
    return list(
        db.scalars(
            select(DiningTable)
            .join(Area, DiningTable.area_id == Area.id)
            .options(joinedload(DiningTable.area))
            .where(
                DiningTable.is_deleted.is_(False),
                DiningTable.status == "active",
                Area.is_active.is_(True),
            )
            .order_by(
                DiningTable.capacity.asc(),
                Area.sort_order.asc(),
                DiningTable.code.asc(),
            )
        ).all()
    )


def _load_blocking_intervals(
    db: Session, *, now_vn: datetime
) -> dict[int, list[_BusyInterval]]:
    """Tải các khoảng giờ đang bị giữ bàn (bỏ qua các đơn pending_deposit đã hết hạn giữ chỗ)."""
    rows = db.execute(
        select(
            Reservation.table_id,
            Reservation.start_at,
            Reservation.end_at,
            Reservation.status,
            Reservation.hold_expires_at,
        ).where(Reservation.status.in_(BLOCKING_RESERVATION_STATUSES))
    ).all()

    by_table: dict[int, list[_BusyInterval]] = {}
    for table_id, start_at, end_at, res_status, hold_expires_at in rows:
        if res_status == "pending_deposit" and hold_expires_at is not None:
            if _as_gmt7(hold_expires_at) <= now_vn:
                continue
        if start_at is None or end_at is None:
            continue
        by_table.setdefault(int(table_id), []).append(
            _BusyInterval(
                table_id=int(table_id),
                start_at=_as_gmt7(start_at),
                end_at=_as_gmt7(end_at),
            )
        )
    return by_table


def _is_table_free(
    table_id: int,
    slot_start: datetime,
    slot_end: datetime,
    busy_by_table: dict[int, list[_BusyInterval]],
) -> bool:
    """Kiểm tra half-open interval [slot_start, slot_end) không giao với bất kỳ đơn giữ bàn nào."""
    for busy in busy_by_table.get(table_id, ()):
        if busy.start_at < slot_end and slot_start < busy.end_at:
            return False
    return True


def _find_free_tables_for_slot(
    tables: list[DiningTable],
    *,
    guests: int,
    slot_start: datetime,
    slot_end: datetime,
    busy_by_table: dict[int, list[_BusyInterval]],
    area_id: int | None = None,
) -> list[DiningTable]:
    """Trả về các bàn phù hợp sức chứa và trống trong khung giờ, ưu tiên best-fit."""
    matched: list[DiningTable] = []
    for tbl in tables:
        if tbl.capacity < guests:
            continue
        if area_id is not None and tbl.area_id != area_id:
            continue
        if _is_table_free(tbl.id, slot_start, slot_end, busy_by_table):
            matched.append(tbl)
    # Đã sắp sẵn theo capacity ASC, Area.sort_order ASC, code ASC
    return matched


def _find_combinable_hint(
    tables: list[DiningTable],
    *,
    guests: int,
    slot_start: datetime,
    slot_end: datetime,
    busy_by_table: dict[int, list[_BusyInterval]],
    preferred_area_id: int | None,
) -> CombinableTableHint | None:
    """Gợi ý ghép các bàn can_combine=True trong cùng khu vực nếu vượt sức chứa 1 bàn đơn."""
    by_area: dict[int, list[DiningTable]] = {}
    for tbl in tables:
        if not tbl.can_combine:
            continue
        if not _is_table_free(tbl.id, slot_start, slot_end, busy_by_table):
            continue
        by_area.setdefault(tbl.area_id, []).append(tbl)

    area_order = sorted(
        by_area.keys(),
        key=lambda aid: (
            0 if preferred_area_id is not None and aid == preferred_area_id else 1,
            by_area[aid][0].area.sort_order if by_area[aid][0].area else 999,
            aid,
        ),
    )

    for aid in area_order:
        candidates = sorted(
            by_area[aid], key=lambda t: (-t.capacity, t.code)
        )
        chosen: list[DiningTable] = []
        acc_capacity = 0
        for tbl in candidates:
            chosen.append(tbl)
            acc_capacity += tbl.capacity
            if acc_capacity >= guests:
                area_name = tbl.area.name if tbl.area else f"Khu vực #{aid}"
                codes = [t.code for t in chosen]
                return CombinableTableHint(
                    area_id=aid,
                    area_name=area_name,
                    table_codes=codes,
                    combined_capacity=acc_capacity,
                    message=(
                        f"Nhóm {guests} khách vượt sức chứa một bàn đơn. "
                        f"Nhà hàng có thể ghép các bàn {', '.join(codes)} tại {area_name} "
                        f"(tổng {acc_capacity} chỗ) — vui lòng liên hệ lễ tân để hỗ trợ ghép bàn."
                    ),
                )
    return None


def check_table_availability(
    db: Session,
    *,
    booking_date: date,
    guests: int,
    time_slot: str | None = None,
    area_id: int | None = None,
    now_override: datetime | None = None,
) -> AvailabilityCheckResponse:
    """Kiểm tra khung giờ & bàn trống theo ngày, giờ, số khách, khu vực (READ-ONLY — FR-05)."""
    if guests < 1 or guests > 50:
        raise AvailabilityError(
            code="INVALID_GUEST_COUNT",
            message="Số lượng khách phải từ 1 đến 50 người.",
        )

    rules = load_booking_rules(db)
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    earliest_allowed = now_vn + timedelta(hours=rules.min_advance_hours)
    latest_allowed = now_vn + timedelta(days=rules.max_advance_days)

    # Kiểm tra khu vực ưa thích nếu có truyền
    selected_area: Area | None = None
    if area_id is not None:
        selected_area = db.scalar(
            select(Area).where(Area.id == area_id, Area.is_active.is_(True))
        )
        if selected_area is None:
            raise AvailabilityError(
                code="AREA_NOT_FOUND",
                message="Khu vực đã chọn không tồn tại hoặc đang ngưng hoạt động.",
                status_code=404,
            )

    day_starts = _generate_day_slot_starts(booking_date, rules)
    if not day_starts:
        raise AvailabilityError(
            code="NO_OPERATING_SLOTS",
            message="Cấu hình giờ mở cửa hiện tại không có khung giờ phục vụ hợp lệ.",
        )

    # Kiểm tra ngày có nằm trong cửa sổ đặt trước (tối thiểu 2 giờ, tối đa 30 ngày)
    if booking_date < now_vn.date():
        raise AvailabilityError(
            code="BOOKING_WINDOW_OUT_OF_RANGE",
            message=(
                f"Ngày đặt bàn không hợp lệ. Chỉ cho phép đặt trước từ "
                f"{rules.min_advance_hours} giờ đến {rules.max_advance_days} ngày (GMT+7)."
            ),
        )
    if day_starts[0] > latest_allowed:
        raise AvailabilityError(
            code="BOOKING_WINDOW_OUT_OF_RANGE",
            message=(
                f"Chỉ cho phép đặt bàn trước tối đa {rules.max_advance_days} ngày "
                f"(đến ngày {latest_allowed.strftime('%d/%m/%Y')}, GMT+7)."
            ),
        )

    # Validate khung giờ cụ thể nếu khách có truyền `time_slot`
    requested_start_dt: datetime | None = None
    requested_end_dt: datetime | None = None
    requested_time_str: str | None = None
    requested_end_str: str | None = None
    duration = timedelta(minutes=rules.serving_duration_minutes)

    if time_slot is not None and time_slot.strip():
        parsed_t = _parse_hhmm(time_slot)
        open_t = _parse_hhmm(rules.opening_hour)
        minutes_from_open = (
            parsed_t.hour * 60 + parsed_t.minute
        ) - (open_t.hour * 60 + open_t.minute)
        if minutes_from_open % rules.slot_step_minutes != 0:
            raise AvailabilityError(
                code="INVALID_TIME_SLOT_STEP",
                message=(
                    f"Khung giờ đặt bàn phải chia theo bước {rules.slot_step_minutes} phút "
                    "(VD: 18:00, 18:30, 19:00)."
                ),
            )

        candidate_start = datetime.combine(booking_date, parsed_t, tzinfo=VN_TZ)
        if candidate_start not in day_starts:
            last_slot_str = day_starts[-1].strftime("%H:%M")
            raise AvailabilityError(
                code="OUTSIDE_OPERATING_HOURS",
                message=(
                    f"Nhà hàng phục vụ từ {rules.opening_hour} đến {rules.closing_hour} "
                    f"(nhận khách đặt bàn đến {last_slot_str} cho lượt {rules.serving_duration_minutes} phút)."
                ),
            )

        if candidate_start < earliest_allowed:
            raise AvailabilityError(
                code="BOOKING_WINDOW_OUT_OF_RANGE",
                message=(
                    f"Vui lòng đặt bàn trước giờ hẹn tối thiểu {rules.min_advance_hours} giờ "
                    f"(sớm nhất từ {earliest_allowed.strftime('%H:%M ngày %d/%m/%Y')}, GMT+7)."
                ),
            )
        if candidate_start > latest_allowed:
            raise AvailabilityError(
                code="BOOKING_WINDOW_OUT_OF_RANGE",
                message=(
                    f"Chỉ cho phép đặt bàn trước tối đa {rules.max_advance_days} ngày (GMT+7)."
                ),
            )

        requested_start_dt = candidate_start
        requested_end_dt = candidate_start + duration
        requested_time_str = requested_start_dt.strftime("%H:%M")
        requested_end_str = requested_end_dt.strftime("%H:%M")

    # Tải dữ liệu bàn hoạt động và đơn giữ bàn hiện hành (READ-ONLY)
    all_active_tables = _load_active_tables(db)
    busy_by_table = _load_blocking_intervals(db, now_vn=now_vn)

    # Tính tình trạng cho toàn bộ khung giờ bước 30p trong ngày
    slot_results: list[TimeSlotAvailability] = []
    slot_tables_map: dict[datetime, list[DiningTable]] = {}

    for slot_start in day_starts:
        slot_end = slot_start + duration
        in_window = earliest_allowed <= slot_start <= latest_allowed
        free_tables = (
            _find_free_tables_for_slot(
                all_active_tables,
                guests=guests,
                slot_start=slot_start,
                slot_end=slot_end,
                busy_by_table=busy_by_table,
                area_id=area_id,
            )
            if in_window
            else []
        )
        slot_tables_map[slot_start] = free_tables

        if not in_window:
            slot_status: SlotStatus = "unavailable_window"
        elif free_tables:
            slot_status = "available"
        else:
            slot_status = "full"

        slot_results.append(
            TimeSlotAvailability(
                start_time=slot_start.strftime("%H:%M"),
                end_time=slot_end.strftime("%H:%M"),
                start_at=slot_start,
                end_at=slot_end,
                is_within_booking_window=in_window,
                is_available=(slot_status == "available"),
                status=slot_status,
                available_table_count=len(free_tables),
                recommended_table=(
                    _to_available_table_item(free_tables[0])
                    if free_tables
                    else None
                ),
            )
        )

    total_available_slots = sum(1 for s in slot_results if s.is_available)

    # Kết quả cho khung giờ được chọn cụ thể
    available_tables: list[AvailableTableItem] = []
    recommended_table: AvailableTableItem | None = None
    requested_slot_available: bool | None = None

    if requested_start_dt is not None:
        matched_tables = slot_tables_map.get(requested_start_dt, [])
        available_tables = [_to_available_table_item(t) for t in matched_tables]
        recommended_table = available_tables[0] if available_tables else None
        requested_slot_available = len(available_tables) > 0

    # Gợi ý khung giờ / khu vực gần nhất khi hết bàn (AC #4)
    alternative_areas: list[AlternativeAreaSuggestion] = []
    nearby_time_slots: list[NearbyTimeSlotSuggestion] = []
    combinable_hint: CombinableTableHint | None = None
    suggestion_message: str | None = None

    needs_suggestions = (
        (requested_start_dt is not None and not requested_slot_available)
        or (requested_start_dt is None and total_available_slots == 0)
    )

    if needs_suggestions:
        anchor_dt = requested_start_dt or earliest_allowed

        # 1. Gợi ý khu vực khác cùng khung giờ (khi khách đang lọc 1 khu vực cụ thể)
        if requested_start_dt is not None and requested_end_dt is not None and area_id is not None:
            free_other_areas = _find_free_tables_for_slot(
                all_active_tables,
                guests=guests,
                slot_start=requested_start_dt,
                slot_end=requested_end_dt,
                busy_by_table=busy_by_table,
                area_id=None,
            )
            grouped_other: dict[int, list[DiningTable]] = {}
            for tbl in free_other_areas:
                if tbl.area_id == area_id:
                    continue
                grouped_other.setdefault(tbl.area_id, []).append(tbl)

            for other_area_id, tbls in sorted(
                grouped_other.items(),
                key=lambda kv: (
                    kv[1][0].area.sort_order if kv[1][0].area else 999,
                    kv[0],
                ),
            ):
                area_obj = tbls[0].area
                alternative_areas.append(
                    AlternativeAreaSuggestion(
                        area_id=other_area_id,
                        area_name=area_obj.name if area_obj else "",
                        area_code=area_obj.code if area_obj else None,
                        available_table_count=len(tbls),
                        recommended_table=_to_available_table_item(tbls[0]),
                    )
                )

        # 2. Gợi ý khung giờ gần nhất còn bàn trong cùng ngày (ưu tiên cùng khu vực)
        same_day_candidates: list[NearbyTimeSlotSuggestion] = []
        for s in slot_results:
            if not s.is_available or s.recommended_table is None:
                continue
            if requested_start_dt is not None and s.start_at == requested_start_dt:
                continue
            diff_min = int(abs((s.start_at - anchor_dt).total_seconds()) // 60)
            same_day_candidates.append(
                NearbyTimeSlotSuggestion(
                    date=booking_date,
                    start_time=s.start_time,
                    end_time=s.end_time,
                    start_at=s.start_at,
                    end_at=s.end_at,
                    area_id=s.recommended_table.area_id,
                    area_name=s.recommended_table.area_name,
                    available_table_count=s.available_table_count,
                    minutes_diff=diff_min,
                    recommended_table=s.recommended_table,
                )
            )

        same_day_candidates.sort(key=lambda item: (item.minutes_diff, item.start_at))
        nearby_time_slots.extend(same_day_candidates[:4])

        # Nếu cùng khu vực hết sạch cả ngày -> mở rộng tìm khung giờ gần nhất trên mọi khu vực cùng ngày
        if not nearby_time_slots and area_id is not None:
            any_area_same_day: list[NearbyTimeSlotSuggestion] = []
            for slot_start in day_starts:
                if not (earliest_allowed <= slot_start <= latest_allowed):
                    continue
                if requested_start_dt is not None and slot_start == requested_start_dt:
                    continue
                slot_end = slot_start + duration
                free_any = _find_free_tables_for_slot(
                    all_active_tables,
                    guests=guests,
                    slot_start=slot_start,
                    slot_end=slot_end,
                    busy_by_table=busy_by_table,
                    area_id=None,
                )
                if free_any:
                    rec = _to_available_table_item(free_any[0])
                    diff_min = int(
                        abs((slot_start - anchor_dt).total_seconds()) // 60
                    )
                    any_area_same_day.append(
                        NearbyTimeSlotSuggestion(
                            date=booking_date,
                            start_time=slot_start.strftime("%H:%M"),
                            end_time=slot_end.strftime("%H:%M"),
                            start_at=slot_start,
                            end_at=slot_end,
                            area_id=rec.area_id,
                            area_name=rec.area_name,
                            available_table_count=len(free_any),
                            minutes_diff=diff_min,
                            recommended_table=rec,
                        )
                    )
            any_area_same_day.sort(
                key=lambda item: (item.minutes_diff, item.start_at)
            )
            nearby_time_slots.extend(any_area_same_day[:4])

        # Nếu cả ngày đều hết bàn -> quét sang các ngày kế tiếp gần nhất (tối đa 7 ngày trong cửa sổ 30 ngày)
        if not nearby_time_slots:
            for offset_days in range(1, 8):
                next_day = booking_date + timedelta(days=offset_days)
                next_starts = _generate_day_slot_starts(next_day, rules)
                for slot_start in next_starts:
                    if not (earliest_allowed <= slot_start <= latest_allowed):
                        continue
                    slot_end = slot_start + duration
                    free_next = _find_free_tables_for_slot(
                        all_active_tables,
                        guests=guests,
                        slot_start=slot_start,
                        slot_end=slot_end,
                        busy_by_table=busy_by_table,
                        area_id=area_id,
                    )
                    if not free_next and area_id is not None:
                        free_next = _find_free_tables_for_slot(
                            all_active_tables,
                            guests=guests,
                            slot_start=slot_start,
                            slot_end=slot_end,
                            busy_by_table=busy_by_table,
                            area_id=None,
                        )
                    if free_next:
                        rec = _to_available_table_item(free_next[0])
                        diff_min = int(
                            abs((slot_start - anchor_dt).total_seconds()) // 60
                        )
                        nearby_time_slots.append(
                            NearbyTimeSlotSuggestion(
                                date=next_day,
                                start_time=slot_start.strftime("%H:%M"),
                                end_time=slot_end.strftime("%H:%M"),
                                start_at=slot_start,
                                end_at=slot_end,
                                area_id=rec.area_id,
                                area_name=rec.area_name,
                                available_table_count=len(free_next),
                                minutes_diff=diff_min,
                                recommended_table=rec,
                            )
                        )
                        if len(nearby_time_slots) >= 4:
                            break
                if len(nearby_time_slots) >= 4:
                    break

        # 3. Gợi ý ghép bàn nếu số khách vượt sức chứa bàn đơn lớn nhất
        max_single_cap = max((t.capacity for t in all_active_tables), default=0)
        if guests > max_single_cap and requested_start_dt is not None and requested_end_dt is not None:
            combinable_hint = _find_combinable_hint(
                all_active_tables,
                guests=guests,
                slot_start=requested_start_dt,
                slot_end=requested_end_dt,
                busy_by_table=busy_by_table,
                preferred_area_id=area_id,
            )

        # 4. Tạo thông điệp gợi ý tiếng Việt rõ ràng
        if alternative_areas and nearby_time_slots:
            alt_names = ", ".join(a.area_name for a in alternative_areas[:2])
            nearest = nearby_time_slots[0]
            suggestion_message = (
                f"Khu vực {selected_area.name if selected_area else ''} đã hết bàn lúc "
                f"{requested_time_str}. Bạn có thể chuyển sang {alt_names} cùng giờ, "
                f"hoặc chọn khung giờ gần nhất {nearest.start_time} ({nearest.date.strftime('%d/%m')})."
            )
        elif alternative_areas:
            alt_names = ", ".join(a.area_name for a in alternative_areas[:2])
            suggestion_message = (
                f"Khu vực {selected_area.name if selected_area else ''} đã hết bàn lúc "
                f"{requested_time_str}. Nhà hàng vẫn còn bàn phù hợp tại {alt_names} cùng khung giờ."
            )
        elif nearby_time_slots:
            nearest = nearby_time_slots[0]
            suggestion_message = (
                f"Khung giờ bạn chọn hiện đã hết bàn cho {guests} khách. "
                f"Gợi ý khung giờ gần nhất còn bàn: {nearest.start_time}–{nearest.end_time} "
                f"ngày {nearest.date.strftime('%d/%m/%Y')} tại {nearest.area_name}."
            )
        elif combinable_hint is not None:
            suggestion_message = combinable_hint.message
        else:
            suggestion_message = (
                f"Hiện chưa còn bàn đơn phù hợp cho {guests} khách trong khung giờ này. "
                "Vui lòng thử chọn ngày khác hoặc liên hệ lễ tân để hỗ trợ ghép bàn."
            )

    return AvailabilityCheckResponse(
        date=booking_date,
        guests=guests,
        area_id=area_id,
        area_name=selected_area.name if selected_area else None,
        requested_time=requested_time_str,
        requested_end_time=requested_end_str,
        requested_slot_available=requested_slot_available,
        total_available_slots=total_available_slots,
        rules=rules,
        slots=slot_results,
        available_tables=available_tables,
        recommended_table=recommended_table,
        suggestions=AvailabilitySuggestions(
            message=suggestion_message,
            alternative_areas=alternative_areas,
            nearby_time_slots=nearby_time_slots,
            combinable_table_hint=combinable_hint,
        ),
    )
