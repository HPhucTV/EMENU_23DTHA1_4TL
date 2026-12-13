"""Bộ phân tích ngày giờ tiếng Việt tự nhiên chuẩn hóa `GMT+7` (`Asia/Ho_Chi_Minh`) — MC-78 / WBS 1.7.5.1."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import re
from typing import Literal

from app.ai.rag_retriever import normalize_vi_text
from app.core.timezone import VN_TZ, now_gmt7
from app.schemas.availability_schemas import BookingRulesSummary

PeriodHint = Literal["sang", "trua", "chieu", "toi"]

_WEEKDAY_VI_LOWER: tuple[str, ...] = (
    "thứ Hai",
    "thứ Ba",
    "thứ Tư",
    "thứ Năm",
    "thứ Sáu",
    "thứ Bảy",
    "Chủ Nhật",
)

_WEEKDAY_MAP: dict[str, int] = {
    "thu hai": 0,
    "thu 2": 0,
    "t2": 0,
    "thu ba": 1,
    "thu 3": 1,
    "t3": 1,
    "thu tu": 2,
    "thu 4": 2,
    "t4": 2,
    "thu nam": 3,
    "thu 5": 3,
    "t5": 3,
    "thu sau": 4,
    "thu 6": 4,
    "t6": 4,
    "thu bay": 5,
    "thu 7": 5,
    "t7": 5,
    "chu nhat": 6,
    "cn": 6,
}

_DURATION_PREFIX_RE = re.compile(
    r"(?<![a-z0-9])(?:truoc|toi thieu|toi da|cach|(?<!thu\s)(?<!tuan\s)sau|trong|qua|luot|moi|hon|duoi)\s*$"
)


def _as_gmt7(dt: datetime | None) -> datetime:
    if dt is None:
        return now_gmt7()
    if dt.tzinfo is None:
        return dt.replace(tzinfo=VN_TZ)
    return dt.astimezone(VN_TZ)


def format_vietnamese_date(target_date: date) -> str:
    """Định dạng ngày kèm thứ tiếng Việt, VD: `thứ Sáu 11/12/2026`."""
    return f"{_WEEKDAY_VI_LOWER[target_date.weekday()]} {target_date.strftime('%d/%m/%Y')}"


@dataclass(frozen=True, slots=True)
class ParsedDateTimeResult:
    """Kết quả trích xuất & chuẩn hóa ngày/giờ đặt bàn theo `GMT+7`."""

    raw_text: str
    reference_now: datetime
    booking_date: date | None
    time_slot: str | None
    start_at: datetime | None
    period_hint: PeriodHint | None = None
    ambiguous_date: bool = False
    ambiguous_date_options: tuple[date, ...] = ()
    ambiguous_time: bool = False
    validation_error_code: str | None = None
    validation_message: str | None = None
    nearest_valid_times: tuple[str, ...] = ()
    earliest_valid_dt: datetime | None = None
    latest_valid_date: date | None = None

    @property
    def is_complete(self) -> bool:
        return self.booking_date is not None and self.time_slot is not None

    @property
    def is_valid(self) -> bool:
        return self.validation_error_code is None

    @property
    def date_iso(self) -> str | None:
        return self.booking_date.isoformat() if self.booking_date else None

    @property
    def date_vi(self) -> str | None:
        return self.booking_date.strftime("%d/%m/%Y") if self.booking_date else None


def _detect_period_hint(raw_text: str, norm_text: str) -> PeriodHint | None:
    """Nhận diện buổi trong ngày mà không bắt nhầm 'chuyển sang' / 'Tôi' / 'tối đa'."""
    raw_lower = " ".join(raw_text.strip().lower().split())

    # Tối / Đêm
    toi_raw = re.search(
        r"(?<![a-zà-ỹđ])(?:tối(?!\s+(?:đa|thiểu))|đêm|khuya)(?![a-zà-ỹđ])",
        raw_lower,
    )
    toi_unaccented = re.search(
        r"(?<![a-z0-9])"
        r"(?:"
        r"(?:buoi|tam)\s+toi"
        r"|toi\s+(?:nay|mai|mot|hom\s+nay|hom\s+qua|ngay\s+mai|thu\s+[2-7]|thu\s+(?:hai|ba|tu|nam|sau|bay)|t[2-7]|cn|chu\s+nhat|cuoi\s+tuan|\d{1,2}[/-]\d{1,2}|\d{1,2}(?:h|:|\s*gio))"
        r"|(?:\d{1,2}(?:h\d{0,2}|:\d{2}|\s*gio(?:\s*(?:ruoi|\d{1,2}))?))\s+toi"
        r")(?![a-z0-9])",
        norm_text,
    )
    if toi_raw or toi_unaccented:
        return "toi"

    # Chiều
    if re.search(r"(?<![a-zà-ỹđ])chiều(?![a-zà-ỹđ])", raw_lower) or re.search(
        r"(?<![a-z0-9])chieu(?![a-z0-9])", norm_text
    ):
        return "chieu"

    # Trưa
    if re.search(r"(?<![a-zà-ỹđ])trưa(?![a-zà-ỹđ])", raw_lower) or re.search(
        r"(?<![a-z0-9])trua(?![a-z0-9])", norm_text
    ):
        return "trua"

    # Sáng (không bắt nhầm "chuyển sang" / "đổi sang" / "dời sang")
    sang_raw = re.search(r"(?<![a-zà-ỹđ])sáng(?![a-zà-ỹđ])", raw_lower)
    sang_unaccented = re.search(
        r"(?<![a-z0-9])"
        r"(?:"
        r"(?:buoi|tam)\s+sang"
        r"|sang\s+(?:nay|mai|mot|thu\s+[2-7]|thu\s+(?:hai|ba|tu|nam|sau|bay)|t[2-7]|cn|chu\s+nhat)"
        r"|(?:\d{1,2}(?:h\d{0,2}|:\d{2}|\s*gio(?:\s*(?:ruoi|\d{1,2}))?))\s+sang"
        r")(?![a-z0-9])",
        norm_text,
    )
    if sang_raw or sang_unaccented:
        return "sang"

    return None


def _resolve_year_for_day_month(
    day: int, month: int, ref_date: date
) -> date | None:
    try:
        candidate = date(ref_date.year, month, day)
    except ValueError:
        return None
    if candidate < ref_date - timedelta(days=7):
        try:
            candidate = date(ref_date.year + 1, month, day)
        except ValueError:
            return None
    return candidate


def _extract_date_from_text(
    raw_text: str, norm_text: str, ref_date: date
) -> tuple[date | None, bool, tuple[date, ...], str | None]:
    """Trả về `(booking_date, ambiguous_date, ambiguous_options, error_code)`."""
    raw_lower = " ".join(raw_text.strip().lower().split())

    # D1.1: ISO YYYY-MM-DD
    iso_m = re.search(r"(?<![0-9])(20\d{2})-(\d{1,2})-(\d{1,2})(?![0-9])", norm_text)
    if iso_m:
        y, m, d = int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))
        try:
            return (date(y, m, d), False, (), None)
        except ValueError:
            return (None, False, (), "INVALID_DATE")

    # D1.2: "ngày DD tháng MM (năm YYYY)"
    vn_word_date = re.search(
        r"(?<![a-z0-9])ngay\s+(\d{1,2})\s+thang\s+(\d{1,2})(?:\s+nam\s+(20\d{2}))?(?![0-9])",
        norm_text,
    )
    if vn_word_date:
        d, m = int(vn_word_date.group(1)), int(vn_word_date.group(2))
        y_str = vn_word_date.group(3)
        if y_str:
            try:
                return (date(int(y_str), m, d), False, (), None)
            except ValueError:
                return (None, False, (), "INVALID_DATE")
        resolved = _resolve_year_for_day_month(d, m, ref_date)
        return (resolved, False, (), None if resolved else "INVALID_DATE")

    # D1.3: DD/MM/YYYY hoặc DD-MM-YYYY hoặc DD/MM hoặc DD-MM
    slash_m = re.search(
        r"(?<![0-9/.-])(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?(?![0-9/-])",
        norm_text,
    )
    if slash_m:
        d, m = int(slash_m.group(1)), int(slash_m.group(2))
        y_str = slash_m.group(3)
        if y_str:
            year = int(y_str) if len(y_str) == 4 else 2000 + int(y_str)
            try:
                return (date(year, m, d), False, (), None)
            except ValueError:
                return (None, False, (), "INVALID_DATE")
        resolved = _resolve_year_for_day_month(d, m, ref_date)
        return (resolved, False, (), None if resolved else "INVALID_DATE")

    # D2: Cụm tương đối (hôm qua, hôm nay, ngày mai, ngày mốt, ngày kia, N ngày nữa)
    if re.search(r"(?<![a-z0-9])hom qua(?![a-z0-9])", norm_text):
        return (ref_date - timedelta(days=1), False, (), None)

    if re.search(
        r"(?<![a-z0-9])(?:hom nay|(?:sang|trua|chieu|toi|bua)\s+nay)(?![a-z0-9])",
        norm_text,
    ):
        return (ref_date, False, (), None)

    # Ngày mốt / chiều mốt / ngày kia (+2 ngày) — tránh bắt nhầm "một người"
    if (
        re.search(
            r"(?<![a-z0-9])(?:ngay\s+(?:mot|kia)|(?:sang|trua|chieu|toi)\s+mot)(?![a-z0-9])",
            norm_text,
        )
        or re.search(r"(?<![a-zà-ỹđ])mốt(?![a-zà-ỹđ])", raw_lower)
    ):
        return (ref_date + timedelta(days=2), False, (), None)

    # Ngày mai / tối mai / sáng mai / mai (trừ "mãi" / "khuyến mãi")
    if re.search(
        r"(?<![a-z0-9])(?:ngay\s+mai|(?:sang|trua|chieu|toi)\s+mai)(?![a-z0-9])",
        norm_text,
    ) or re.search(r"(?<![a-zà-ỹđ])mai(?![a-zà-ỹđ])", raw_lower):
        return (ref_date + timedelta(days=1), False, (), None)

    rel_days = re.search(
        r"(?<![a-z0-9])(?:sau\s+(\d{1,2})\s+ngay(?:\s+nua)?|(\d{1,2})\s+ngay\s+nua)(?![a-z0-9])",
        norm_text,
    )
    if rel_days and not _DURATION_PREFIX_RE.search(norm_text[: rel_days.start()]):
        days_val = int(rel_days.group(1) or rel_days.group(2))
        return (ref_date + timedelta(days=days_val), False, (), None)

    # D3: Thứ trong tuần
    weekday_keys = "|".join(re.escape(k) for k in sorted(_WEEKDAY_MAP.keys(), key=len, reverse=True))
    wd_match = re.search(
        rf"(?<![a-z0-9])({weekday_keys})(?:\s+(tuan nay|tuan sau|tuan toi))?(?![a-z0-9])",
        norm_text,
    )
    if wd_match:
        target_wd = _WEEKDAY_MAP[wd_match.group(1)]
        modifier = wd_match.group(2)
        ref_wd = ref_date.weekday()
        week_monday = ref_date - timedelta(days=ref_wd)
        if modifier in {"tuan sau", "tuan toi"}:
            return (week_monday + timedelta(days=7 + target_wd), False, (), None)
        if modifier == "tuan nay":
            return (week_monday + timedelta(days=target_wd), False, (), None)
        delta = (target_wd - ref_wd) % 7
        return (ref_date + timedelta(days=delta), False, (), None)

    # D4: Cuối tuần (mơ hồ giữa Thứ Bảy & Chủ Nhật — DLG-07)
    wk_match = re.search(
        r"(?<![a-z0-9])cuoi\s+tuan(?:\s+(nay|sau|toi))?(?![a-z0-9])",
        norm_text,
    )
    if wk_match:
        mod = wk_match.group(1)
        week_monday = ref_date - timedelta(days=ref_date.weekday())
        if mod in {"sau", "toi"}:
            sat = week_monday + timedelta(days=12)
            sun = week_monday + timedelta(days=13)
        else:
            sat = week_monday + timedelta(days=5)
            sun = week_monday + timedelta(days=6)
        options = tuple(d for d in (sat, sun) if d >= ref_date) or (sat, sun)
        return (None, True, options, None)

    return (None, False, (), None)


def _convert_hour_to_24h(hour: int, period_hint: PeriodHint | None) -> int | None:
    if hour < 0 or hour > 23:
        return None
    if hour >= 13:
        return hour
    if hour == 0:
        return 0
    if period_hint in {"toi", "chieu"}:
        return hour + 12 if 1 <= hour <= 11 else hour
    if period_hint == "trua":
        return hour + 12 if 1 <= hour <= 3 else hour
    if period_hint == "sang":
        return 0 if hour == 12 else hour
    # Không ghi buổi cụ thể: giờ ăn nhà hàng 10:00-22:00 => 1..9 mặc định là chiều/tối (13:00-21:00)
    if 1 <= hour <= 9:
        return hour + 12
    return hour


def _extract_time_from_text(
    raw_text: str, norm_text: str, global_period: PeriodHint | None
) -> tuple[str | None, bool, PeriodHint | None]:
    """Trả về `(time_slot_hhmm, ambiguous_time, refined_period_hint)`."""
    patterns: list[tuple[str, re.Pattern[str]]] = [
        # 19:00, 11:30
        (
            "colon",
            re.compile(
                r"(?<![0-9])([01]?\d|2[0-3]):([0-5]\d)(?:\s*(sang|trua|chieu|toi))?(?![0-9])"
            ),
        ),
        # 6 giờ rưỡi chiều, 7 giờ rưỡi tối, 7h rưỡi
        (
            "half",
            re.compile(
                r"(?<![0-9])([01]?\d|2[0-3])\s*(?:h|gio)\s*ruoi(?:\s*(sang|trua|chieu|toi))?(?![a-z0-9])"
            ),
        ),
        # 7 giờ kém 30 tối
        (
            "kem",
            re.compile(
                r"(?<![0-9])([01]?\d|2[0-3])\s*(?:h|gio)\s*kem\s*([0-5]?\d)(?:\s*(sang|trua|chieu|toi))?(?![0-9])"
            ),
        ),
        # 7h30, 19h15, 21h30, 12h, 19h
        (
            "h_fmt",
            re.compile(
                r"(?<![0-9])([01]?\d|2[0-3])h([0-5]\d)?(?:\s*(sang|trua|chieu|toi))?(?![a-z0-9])"
            ),
        ),
        # 7 giờ, 19 giờ, 3 giờ sáng, 7 giờ 30 tối
        (
            "gio_fmt",
            re.compile(
                r"(?<![0-9])([01]?\d|2[0-3])\s*gio(?:\s*([0-5]\d))?(?:\s*(sang|trua|chieu|toi))?(?![a-z0-9])"
            ),
        ),
    ]

    for kind, pattern in patterns:
        for match in pattern.finditer(norm_text):
            prefix = norm_text[max(0, match.start() - 25) : match.start()]
            if _DURATION_PREFIX_RE.search(prefix):
                continue

            raw_h = int(match.group(1))
            if kind == "colon":
                minute = int(match.group(2))
                local_period = match.group(3)
            elif kind == "half":
                minute = 30
                local_period = match.group(2)
            elif kind == "kem":
                kem_min = int(match.group(2))
                minute = (60 - kem_min) % 60
                raw_h = (raw_h - 1) % 24 if kem_min > 0 else raw_h
                local_period = match.group(3)
            elif kind == "h_fmt":
                minute = int(match.group(2)) if match.group(2) else 0
                local_period = match.group(3)
            else:
                minute = int(match.group(2)) if match.group(2) else 0
                local_period = match.group(3)

            # Bảo vệ không nuốt "19h sang 20h" thành local_period="sang" nếu trước đó nói "chuyển sang"
            if local_period == "sang" and "chuyen sang" in norm_text[match.start() : match.end() + 15]:
                local_period = None

            effective_period: PeriodHint | None = (
                local_period if local_period in {"sang", "trua", "chieu", "toi"} else global_period  # type: ignore[assignment]
            )
            hour_24 = _convert_hour_to_24h(raw_h, effective_period)
            if hour_24 is not None and 0 <= minute <= 59:
                return (f"{hour_24:02d}:{minute:02d}", False, effective_period)

    # Không có giờ số nhưng có cụm mô tả buổi ("tầm tối", "buổi tối", "buổi trưa"...)
    raw_lower = " ".join(raw_text.strip().lower().split())
    if (
        re.search(r"(?<![a-z0-9])(?:tam|buoi)\s+(?:sang|trua|chieu|toi)(?![a-z0-9])", norm_text)
        or re.search(r"(?<![a-zà-ỹđ])(?:tầm|buổi)\s+(?:sáng|trưa|chiều|tối)(?![a-zà-ỹđ])", raw_lower)
    ):
        return (None, True, global_period)

    return (None, False, global_period)


def _parse_hhmm_tuple(value: str) -> tuple[int, int]:
    parts = value.strip().split(":")
    return (int(parts[0]), int(parts[1]))


def _compute_nearest_step_times(
    target_time: time, rules: BookingRulesSummary, booking_date: date
) -> tuple[str, ...]:
    open_h, open_m = _parse_hhmm_tuple(rules.opening_hour)
    close_h, close_m = _parse_hhmm_tuple(rules.closing_hour)
    open_dt = datetime.combine(booking_date, time(open_h, open_m), tzinfo=VN_TZ)
    close_dt = datetime.combine(booking_date, time(close_h, close_m), tzinfo=VN_TZ)
    duration = timedelta(minutes=rules.serving_duration_minutes)
    step = timedelta(minutes=rules.slot_step_minutes)

    valid_slots: list[datetime] = []
    cursor = open_dt
    while cursor + duration <= close_dt:
        valid_slots.append(cursor)
        cursor += step

    if not valid_slots:
        return ()

    target_dt = datetime.combine(booking_date, target_time, tzinfo=VN_TZ)
    ranked = sorted(
        valid_slots,
        key=lambda dt: (abs((dt - target_dt).total_seconds()), dt),
    )
    return tuple(dt.strftime("%H:%M") for dt in ranked[:2])


def validate_booking_datetime(
    booking_date: date | None,
    time_slot: str | None,
    *,
    reference_now: datetime | None = None,
    rules: BookingRulesSummary | None = None,
) -> tuple[
    str | None,
    str | None,
    tuple[str, ...],
    datetime | None,
    date | None,
]:
    """Kiểm tra ngày/giờ đặt bàn theo quy tắc FR-05 (bước 30p, lượt 90p, 10:00-22:00, 2h-30 ngày)."""
    effective_rules = rules or BookingRulesSummary()
    ref_vn = _as_gmt7(reference_now)
    earliest_allowed = ref_vn + timedelta(hours=effective_rules.min_advance_hours)
    latest_allowed = ref_vn + timedelta(days=effective_rules.max_advance_days)
    latest_date = latest_allowed.date()

    if booking_date is None:
        return (None, None, (), earliest_allowed, latest_date)

    # 1. Ngày quá khứ hoặc vượt quá 30 ngày
    if booking_date < ref_vn.date():
        return (
            "BOOKING_WINDOW_OUT_OF_RANGE",
            (
                f"Ngày {booking_date.strftime('%d/%m/%Y')} đã qua rồi ạ. "
                f"Hệ thống hỗ trợ đặt bàn trước từ {effective_rules.min_advance_hours} giờ "
                f"đến tối đa {effective_rules.max_advance_days} ngày "
                f"(tối đa đến {latest_date.strftime('%d/%m/%Y')}, GMT+7)."
            ),
            (),
            earliest_allowed,
            latest_date,
        )

    open_h, open_m = _parse_hhmm_tuple(effective_rules.opening_hour)
    close_h, close_m = _parse_hhmm_tuple(effective_rules.closing_hour)
    day_open_dt = datetime.combine(booking_date, time(open_h, open_m), tzinfo=VN_TZ)
    day_close_dt = datetime.combine(booking_date, time(close_h, close_m), tzinfo=VN_TZ)
    duration = timedelta(minutes=effective_rules.serving_duration_minutes)
    last_slot_dt = day_close_dt - duration

    if day_open_dt > latest_allowed:
        return (
            "BOOKING_WINDOW_OUT_OF_RANGE",
            (
                f"Dạ ngày {booking_date.strftime('%d/%m/%Y')} vượt quá giới hạn đặt trước "
                f"{effective_rules.max_advance_days} ngày. Hệ thống chỉ hỗ trợ đặt trước "
                f"từ {effective_rules.min_advance_hours} giờ đến ngày {latest_date.strftime('%d/%m/%Y')} (GMT+7)."
            ),
            (),
            earliest_allowed,
            latest_date,
        )

    if not time_slot:
        return (None, None, (), earliest_allowed, latest_date)

    th, tm = _parse_hhmm_tuple(time_slot)
    parsed_time = time(th, tm)
    candidate_dt = datetime.combine(booking_date, parsed_time, tzinfo=VN_TZ)

    # 2. Bước 30 phút
    minutes_from_open = (th * 60 + tm) - (open_h * 60 + open_m)
    if minutes_from_open % effective_rules.slot_step_minutes != 0:
        nearest = _compute_nearest_step_times(parsed_time, effective_rules, booking_date)
        opts_text = " hoặc ".join(nearest) if nearest else "19:00 hoặc 19:30"
        return (
            "INVALID_TIME_SLOT_STEP",
            (
                f"Dạ nhà hàng chia khung giờ theo bước {effective_rules.slot_step_minutes} phút "
                f"(lượt dùng bữa {effective_rules.serving_duration_minutes} phút) "
                f"nên chưa có mốc {time_slot} ạ. Anh/chị muốn chọn khung {opts_text} "
                f"ngày {booking_date.strftime('%d/%m/%Y')} không ạ?"
            ),
            nearest,
            earliest_allowed,
            latest_date,
        )

    # 3. Ngoài giờ phục vụ (10:00 - 22:00, lượt cuối 20:30 cho 90p)
    if candidate_dt < day_open_dt or candidate_dt + duration > day_close_dt:
        return (
            "OUTSIDE_OPERATING_HOURS",
            (
                f"Dạ nhà hàng phục vụ hằng ngày từ {effective_rules.opening_hour} – "
                f"{effective_rules.closing_hour} (GMT+7), khung giờ nhận đặt bàn cuối cùng "
                f"trong ngày cho lượt {effective_rules.serving_duration_minutes} phút là "
                f"{last_slot_dt.strftime('%H:%M')} ạ. Anh/chị vui lòng chọn khung giờ phù hợp giúp em nhé!"
            ),
            (last_slot_dt.strftime("%H:%M"),),
            earliest_allowed,
            latest_date,
        )

    # 4. Cửa sổ 2 giờ – 30 ngày
    if candidate_dt < earliest_allowed:
        step_min = effective_rules.slot_step_minutes
        # Làm tròn lên bước 30p từ earliest_allowed
        open_minutes = open_h * 60 + open_m
        earliest_minutes = earliest_allowed.hour * 60 + earliest_allowed.minute
        remainder = (earliest_minutes - open_minutes) % step_min
        rounded_minutes = (
            earliest_minutes if remainder == 0 else earliest_minutes + (step_min - remainder)
        )
        rounded_h, rounded_m = divmod(rounded_minutes, 60)
        earliest_slot_dt = datetime.combine(
            earliest_allowed.date(), time(rounded_h, rounded_m), tzinfo=VN_TZ
        )
        suggested_slot = (
            (earliest_slot_dt.strftime("%H:%M"),)
            if earliest_slot_dt.date() == booking_date
            and earliest_slot_dt <= last_slot_dt
            else ()
        )
        hint = (
            f" Khung sớm nhất hôm nay anh/chị có thể đặt là {suggested_slot[0]} ạ."
            if suggested_slot
            else ""
        )
        return (
            "BOOKING_WINDOW_OUT_OF_RANGE",
            (
                f"Dạ hệ thống yêu cầu đặt bàn trước tối thiểu {effective_rules.min_advance_hours} giờ "
                f"(sớm nhất từ {earliest_allowed.strftime('%H:%M ngày %d/%m/%Y')}, GMT+7).{hint}"
            ),
            suggested_slot,
            earliest_allowed,
            latest_date,
        )

    if candidate_dt > latest_allowed:
        return (
            "BOOKING_WINDOW_OUT_OF_RANGE",
            (
                f"Dạ hệ thống chỉ hỗ trợ đặt bàn trước tối đa {effective_rules.max_advance_days} ngày "
                f"(đến {latest_allowed.strftime('%H:%M ngày %d/%m/%Y')}, GMT+7). "
                "Anh/chị vui lòng chọn ngày sớm hơn giúp em nhé!"
            ),
            (),
            earliest_allowed,
            latest_date,
        )

    return (None, None, (), earliest_allowed, latest_date)


def parse_vietnamese_datetime(
    text: str,
    *,
    reference_now: datetime | None = None,
    rules: BookingRulesSummary | None = None,
    validate: bool = True,
) -> ParsedDateTimeResult:
    """Phân tích ngày & giờ tiếng Việt sang chuẩn `GMT+7` và tùy chọn kiểm tra biên FR-05."""
    ref_vn = _as_gmt7(reference_now)
    cleaned = (text or "").strip()
    norm = normalize_vi_text(cleaned)

    period_hint = _detect_period_hint(cleaned, norm)
    booking_date, ambiguous_date, ambiguous_options, date_err = _extract_date_from_text(
        cleaned, norm, ref_vn.date()
    )
    time_slot, ambiguous_time, refined_period = _extract_time_from_text(
        cleaned, norm, period_hint
    )

    if refined_period is not None:
        period_hint = refined_period

    start_at: datetime | None = None
    if booking_date is not None and time_slot is not None:
        th, tm = _parse_hhmm_tuple(time_slot)
        start_at = datetime.combine(booking_date, time(th, tm), tzinfo=VN_TZ)

    err_code: str | None = date_err
    err_msg: str | None = (
        "Dạ ngày tháng anh/chị nhập chưa hợp lệ, vui lòng kiểm tra lại giúp em ạ."
        if date_err == "INVALID_DATE"
        else None
    )
    nearest_times: tuple[str, ...] = ()
    earliest_dt: datetime | None = None
    latest_d: date | None = None

    if validate and err_code is None:
        err_code, err_msg, nearest_times, earliest_dt, latest_d = validate_booking_datetime(
            booking_date,
            time_slot,
            reference_now=ref_vn,
            rules=rules,
        )

    return ParsedDateTimeResult(
        raw_text=cleaned,
        reference_now=ref_vn,
        booking_date=booking_date,
        time_slot=time_slot,
        start_at=start_at,
        period_hint=period_hint,
        ambiguous_date=ambiguous_date,
        ambiguous_date_options=ambiguous_options,
        ambiguous_time=ambiguous_time,
        validation_error_code=err_code,
        validation_message=err_msg,
        nearest_valid_times=nearest_times,
        earliest_valid_dt=earliest_dt,
        latest_valid_date=latest_d,
    )


__all__ = [
    "ParsedDateTimeResult",
    "PeriodHint",
    "format_vietnamese_date",
    "parse_vietnamese_datetime",
    "validate_booking_datetime",
]
