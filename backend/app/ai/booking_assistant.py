"""Trợ lý Slot-filling đặt bàn qua Chatbot AI (gọi read-only `FR-05`, sinh URL `/booking?...`) — MC-78 / WBS 1.7.5.1.

Ranh giới tích hợp (AGENTS.md):
- Chỉ gọi hàm read-only `check_table_availability(...)` và `load_booking_rules(...)` từ `app.services.availability_service`.
- Chỉ đọc bảng `areas` để ánh xạ khu vực ưa thích; không ghi bảng `reservations`.
- Tuyệt đối không báo "đã đặt bàn thành công" khi hệ thống chưa xác nhận đơn.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime
import re
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.datetime_parser import (
    ParsedDateTimeResult,
    format_vietnamese_date,
    parse_vietnamese_datetime,
    validate_booking_datetime,
)
from app.ai.rag_retriever import normalize_vi_text
from app.core.timezone import VN_TZ, now_gmt7
from app.models.core_models import Area
from app.schemas.availability_schemas import (
    AvailabilityCheckResponse,
    BookingRulesSummary,
)
from app.services.availability_service import (
    AvailabilityError,
    check_table_availability,
    load_booking_rules,
)

SlotName = Literal["guests", "date", "time"]
BookingAssistantStatus = Literal[
    "not_booking",
    "needs_slot",
    "validation_error",
    "available",
    "suggested_alternative",
    "combinable_only",
    "unavailable",
]

_CLEAR_AREA_PHRASES: tuple[str, ...] = (
    "khu nao cung duoc",
    "khu vuc nao cung duoc",
    "o dau cung duoc",
    "cho nao cung duoc",
    "ngoi dau cung duoc",
    "khong can chon khu",
)

_CHANGE_TIME_PHRASES: tuple[str, ...] = (
    "chon khung gio khac",
    "doi gio khac",
    "khung gio khac",
)

_CHANGE_DATE_PHRASES: tuple[str, ...] = (
    "dat ban ngay khac",
    "chon ngay khac",
    "doi ngay khac",
)

_PREFERRED_MEAL_SLOTS: tuple[str, ...] = (
    "12:00",
    "18:00",
    "18:30",
    "19:00",
    "19:30",
    "20:00",
)

_NON_BOOKING_FAQ_PHRASES: tuple[str, ...] = (
    "huy dat ban",
    "hoan coc",
    "hoan tien",
    "chinh sach",
    "co can dat coc",
    "gio mo cua",
    "mo cua may gio",
    "dong cua may gio",
    "dia chi",
    "o dau",
    "thuc don",
    "goi y mon",
    "tu van mon",
    "co mon nao",
    "mon chay",
    "ngan sach",
    "combo",
    "dat coc",
    "huy don",
    "gia bao nhieu",
    "bao nhieu tien",
)

_EXPLICIT_BOOKING_PHRASES: tuple[str, ...] = (
    "dat ban",
    "giu ban",
    "dat cho",
    "book ban",
    "dat giup minh ban",
    "dat cho minh",
    "dat cho anh",
    "dat cho chi",
    "dat cho cong ty",
    "cho minh ban",
    "cho anh ban",
    "cho chi ban",
    "cho ban",
    "dat giup",
    "len lich ban",
    "con ban khong",
    "con trong k",
    "con trong khong",
)

_NOTE_HINT_PATTERNS: tuple[tuple[str, str], ...] = (
    ("tiep doi tac", "tiếp đối tác"),
    ("tat nien", "tiệc tất niên"),
    ("sinh nhat", "sinh nhật"),
    ("ky niem", "kỷ niệm"),
    ("co tre em", "có trẻ em"),
    ("cho be", "có trẻ em"),
    ("xe lan", "hỗ trợ xe lăn"),
)


def build_booking_prefill_url(
    booking_date: date | str,
    time_slot: str,
    guests: int,
    area_id: int | None = None,
) -> str:
    """Sinh URL `/booking?date=YYYY-MM-DD&time=HH:MM&guests=N[&area_id=ID]` khớp `BookingPage.tsx`."""
    date_str = booking_date.isoformat() if isinstance(booking_date, date) else booking_date.strip()
    time_str = time_slot.strip()
    url = f"/booking?date={date_str}&time={time_str}&guests={int(guests)}"
    if area_id is not None:
        url += f"&area_id={int(area_id)}"
    return url


@dataclass
class BookingSlots:
    """Trạng thái các thông tin đặt bàn thu thập dần trong `chat_sessions.context_json`."""

    date: str | None = None
    time: str | None = None
    guests: int | None = None
    area_id: int | None = None
    area_name: str | None = None
    note_hint: str | None = None
    pending_slot: SlotName | None = None

    @property
    def is_active(self) -> bool:
        return any(
            [
                self.date is not None,
                self.time is not None,
                self.guests is not None,
                self.pending_slot is not None,
            ]
        )

    def missing_required_slots(self) -> tuple[SlotName, ...]:
        missing: list[SlotName] = []
        if self.guests is None:
            missing.append("guests")
        if self.date is None:
            missing.append("date")
        if self.time is None:
            missing.append("time")
        return tuple(missing)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> BookingSlots:
        if not isinstance(data, dict):
            return cls()
        raw_pending = data.get("pending_slot")
        pending: SlotName | None = (
            raw_pending if raw_pending in {"guests", "date", "time"} else None  # type: ignore[assignment]
        )
        raw_guests = data.get("guests")
        guests = int(raw_guests) if isinstance(raw_guests, int) and 1 <= raw_guests <= 50 else None
        raw_area_id = data.get("area_id")
        area_id = int(raw_area_id) if isinstance(raw_area_id, int) and raw_area_id >= 1 else None
        return cls(
            date=str(data["date"]) if data.get("date") else None,
            time=str(data["time"]) if data.get("time") else None,
            guests=guests,
            area_id=area_id,
            area_name=str(data["area_name"]) if data.get("area_name") else None,
            note_hint=str(data["note_hint"]) if data.get("note_hint") else None,
            pending_slot=pending,
        )


@dataclass(frozen=True, slots=True)
class BookingAssistantResult:
    """Kết quả xử lý một lượt hội thoại đặt bàn (`FR-14` + read-only `FR-05`)."""

    handled: bool
    status: BookingAssistantStatus
    reply: str
    slots: BookingSlots
    missing_slots: tuple[SlotName, ...]
    booking_prefill_url: str | None
    suggested_actions: tuple[str, ...]
    availability: AvailabilityCheckResponse | None = None


def extract_guest_count(
    message: str, *, allow_bare_number: bool = False
) -> int | None:
    """Trích xuất số lượng khách (1..50), bỏ qua tuổi / giờ / ngày / tiền / số điện thoại."""
    norm = normalize_vi_text(message)
    patterns = (
        r"(?:tang\s+len|doi\s+thanh|sua\s+thanh|chuyen\s+thanh|len|them)?\s*(\d{1,2})\s*(?:nguoi|khach|ng|pax|nguoi\s+lon|cho|ban\s+cho)(?![a-z0-9])",
        r"(?:ban|nhom|doan|cho)\s+(\d{1,2})\s+(?:nguoi|khach|ng|pax)(?![a-z0-9])",
        r"(?<![a-z0-9])di\s+(\d{1,2})\s*(?:nguoi|khach|ng)(?![a-z0-9])",
    )
    for pat in patterns:
        match = re.search(pat, norm)
        if match:
            val = int(match.group(1))
            if 1 <= val <= 50:
                return val

    if allow_bare_number:
        bare = re.fullmatch(r"\s*(\d{1,2})\s*", norm)
        if bare:
            val = int(bare.group(1))
            if 1 <= val <= 50:
                return val
    return None


def extract_area_preference(
    db: Session, message: str
) -> tuple[int | None, str | None, bool]:
    """Đọc bảng `areas` (read-only) để ánh xạ khu vực khách chọn.

    Trả về `(area_id, area_name, clear_requested)`.
    """
    norm = normalize_vi_text(message)
    if any(
        re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", norm)
        for p in _CLEAR_AREA_PHRASES
    ):
        return (None, None, True)

    areas = list(
        db.scalars(
            select(Area)
            .where(Area.is_active.is_(True))
            .order_by(Area.sort_order.asc(), Area.id.asc())
        ).all()
    )
    if not areas:
        return (None, None, False)

    alias_rules: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
        (
            ("san vuon", "kv-sv", "kv sv", "ngoai troi"),
            ("san vuon", "kv-sv"),
        ),
        (
            ("tang tret", "kv-tt", "kv tt", "may lanh", "trong nha"),
            ("tang tret", "kv-tt"),
        ),
        (
            ("phong rieng vip", "phong vip", "kv-vip", "kv vip", "vip"),
            ("phong rieng vip", "kv-vip", "vip"),
        ),
    )

    for msg_aliases, area_tokens in alias_rules:
        if any(
            re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", norm)
            for alias in msg_aliases
        ):
            for area in areas:
                area_norm = normalize_vi_text(f"{area.code or ''} {area.name}")
                if any(tok in area_norm for tok in area_tokens):
                    return (area.id, area.name, False)

    # Đối chiếu trực tiếp tên khu vực nếu có khu vực mới được Quản lý thêm
    for area in areas:
        name_norm = normalize_vi_text(area.name)
        if name_norm and re.search(
            rf"(?<![a-z0-9]){re.escape(name_norm)}(?![a-z0-9])", norm
        ):
            return (area.id, area.name, False)

    return (None, None, False)


def extract_note_hint(message: str) -> str | None:
    norm = normalize_vi_text(message)
    for key, label in _NOTE_HINT_PATTERNS:
        if re.search(rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9])", norm):
            return label
    return None


def _is_non_booking_faq_or_menu(norm: str) -> bool:
    if any(
        re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", norm)
        for p in _NON_BOOKING_FAQ_PHRASES
    ):
        # Ngoại lệ: khách vừa nêu nhu cầu đặt bàn thật sự ("đặt giúp mình bàn 4 người...")
        if any(
            re.search(rf"(?<![a-z0-9]){re.escape(trig)}(?![a-z0-9])", norm)
            for trig in ("dat ban", "dat giup minh ban", "giu ban", "dat cho minh")
        ) and not any(
            re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", norm)
            for p in ("huy dat ban", "hoan coc", "hoan tien", "co can dat coc")
        ):
            return False
        return True
    return False


def is_booking_intent(
    message: str,
    current_slots: BookingSlots,
    *,
    reference_now: datetime | None = None,
) -> bool:
    """Nhận diện tin nhắn thuộc luồng đặt bàn `FR-14` hay hỏi thực đơn/chính sách."""
    norm = normalize_vi_text(message)
    if not norm:
        return False

    if _is_non_booking_faq_or_menu(norm):
        return False

    if any(
        re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", norm)
        for phrase in _EXPLICIT_BOOKING_PHRASES
    ):
        return True

    # Câu dạng "bàn 4 người 7h tối mai khu sân vườn còn trống k"
    if re.search(r"(?<![a-z0-9])ban\s+\d{1,2}\s*(?:ng|nguoi|khach)", norm):
        return True

    if any(
        re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", norm)
        for p in _CHANGE_DATE_PHRASES
    ):
        return True

    # Câu đầy đủ cả ngày + giờ + số khách (VD DLG-03: "Trưa Chủ nhật tuần này 12h cho nhà mình 6 người ăn trưa.")
    if extract_guest_count(message) is not None:
        parsed_full = parse_vietnamese_datetime(
            message, reference_now=reference_now, validate=False
        )
        if parsed_full.booking_date is not None and parsed_full.time_slot is not None:
            return True

    # Lượt trả lời nối tiếp trong phiên slot-filling đang mở (DLG-03 L2, DLG-06 L2-4, DLG-07 L2, DLG-08 L2)
    if current_slots.is_active:
        if any(
            re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", norm)
            for p in (*_CHANGE_TIME_PHRASES, *_CHANGE_DATE_PHRASES)
        ):
            return True
        if extract_guest_count(
            message, allow_bare_number=(current_slots.pending_slot == "guests")
        ) is not None:
            return True
        parsed = parse_vietnamese_datetime(
            message, reference_now=reference_now, validate=False
        )
        if (
            parsed.booking_date is not None
            or parsed.time_slot is not None
            or parsed.ambiguous_date
            or parsed.ambiguous_time
        ):
            return True
        if any(
            re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", norm)
            for kw in ("san vuon", "tang tret", "phong vip", "vip", "khu nao cung duoc")
        ):
            return True

    return False


class BookingAssistant:
    """Điều phối Slot-filling đặt bàn qua chat + gọi read-only `check_table_availability` (`FR-05`)."""

    @staticmethod
    def _extract_existing_slots(session_context: dict[str, Any] | None) -> BookingSlots:
        if not isinstance(session_context, dict):
            return BookingSlots()
        raw_slots = session_context.get("booking_slots")
        return BookingSlots.from_dict(raw_slots if isinstance(raw_slots, dict) else None)

    @staticmethod
    def _add_serving_minutes(time_slot: str, serving_minutes: int) -> str:
        hh, mm = (int(p) for p in time_slot.split(":"))
        total = hh * 60 + mm + serving_minutes
        eh, em = divmod(total, 60)
        return f"{eh % 24:02d}:{em:02d}"

    def _propose_available_time_slots(
        self,
        db: Session,
        booking_date: date,
        guests: int,
        area_id: int | None,
        ref_vn: datetime,
    ) -> tuple[list[str], AvailabilityCheckResponse | None]:
        """Tra cứu read-only FR-05 để đề xuất tối đa 4 khung giờ thực tế còn bàn."""
        try:
            avail = check_table_availability(
                db,
                booking_date=booking_date,
                guests=guests,
                time_slot=None,
                area_id=area_id,
                now_override=ref_vn,
            )
        except AvailabilityError:
            return ([], None)

        open_times = [slot.start_time for slot in avail.slots if slot.is_available]
        if not open_times:
            return ([], avail)

        chosen = [t for t in _PREFERRED_MEAL_SLOTS if t in open_times][:4]
        if len(chosen) < 4:
            for t in open_times:
                if t not in chosen:
                    chosen.append(t)
                if len(chosen) >= 4:
                    break
        chosen.sort()
        return (chosen, avail)

    def _build_missing_slot_reply(
        self,
        missing_slot: SlotName,
        slots: BookingSlots,
        rules: BookingRulesSummary,
        *,
        proposed_times: list[str] | None = None,
        day_checked_full: bool = False,
        nearby_hint: str | None = None,
    ) -> str:
        if missing_slot == "guests":
            return "Dạ, anh/chị dự kiến đặt bàn cho mấy người ạ?"

        if missing_slot == "date":
            prefix = f"Dạ bàn {slots.guests} người. " if slots.guests else "Dạ, "
            return (
                f"{prefix}Anh/chị muốn đặt vào ngày nào ạ "
                f"(trong vòng {rules.max_advance_days} ngày tới, GMT+7)?"
            )

        date_obj = date.fromisoformat(slots.date) if slots.date else None
        date_label = format_vietnamese_date(date_obj) if date_obj else "ngày đã chọn"
        if proposed_times:
            slots_str = ", ".join(proposed_times)
            return (
                f"Dạ {date_label} cho {slots.guests} người (GMT+7) hiện còn bàn các khung giờ: "
                f"{slots_str}. Anh/chị muốn chọn khung giờ nào ạ?"
            )
        if day_checked_full:
            extra = f" {nearby_hint}" if nearby_hint else ""
            return (
                f"Dạ {date_label} (GMT+7) hiện đã kín bàn cho {slots.guests} người rồi ạ.{extra} "
                "Anh/chị muốn chọn ngày khác không ạ?"
            )
        return (
            f"Dạ {date_label} cho {slots.guests} người (GMT+7). "
            f"Anh/chị muốn đến lúc mấy giờ ạ (bước {rules.slot_step_minutes} phút, "
            f"trong khung {rules.opening_hour}–{rules.closing_hour}, VD: 18:30 hoặc 19:00)?"
        )

    def handle_turn(
        self,
        db: Session,
        message: str,
        *,
        session_context: dict[str, Any] | None = None,
        now_override: datetime | None = None,
        is_authenticated: bool = True,
        pii_was_masked: bool = False,
    ) -> BookingAssistantResult:
        """Xử lý một lượt hội thoại đặt bàn (read-only FR-05, không ghi đơn vào DB)."""
        ref_vn = (
            now_override.astimezone(VN_TZ)
            if now_override and now_override.tzinfo
            else (now_override.replace(tzinfo=VN_TZ) if now_override else now_gmt7())
        )
        prior_slots = self._extract_existing_slots(session_context)

        if not is_booking_intent(message, prior_slots, reference_now=ref_vn):
            return BookingAssistantResult(
                handled=False,
                status="not_booking",
                reply="",
                slots=prior_slots,
                missing_slots=prior_slots.missing_required_slots(),
                booking_prefill_url=None,
                suggested_actions=(),
            )

        rules = load_booking_rules(db)
        slots = BookingSlots.from_dict(prior_slots.to_dict())
        norm_msg = normalize_vi_text(message)

        wants_change_date = any(
            re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", norm_msg)
            for p in _CHANGE_DATE_PHRASES
        )
        wants_change_time = any(
            re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", norm_msg)
            for p in _CHANGE_TIME_PHRASES
        )
        if wants_change_date:
            slots.date = None
            slots.time = None
            slots.pending_slot = "date"
        elif wants_change_time:
            slots.time = None
            slots.pending_slot = "time"

        # Trích xuất thông tin mới từ lượt hiện tại
        new_guests = extract_guest_count(
            message, allow_bare_number=(prior_slots.pending_slot == "guests")
        )
        if new_guests is not None:
            slots.guests = new_guests

        area_id, area_name, clear_area = extract_area_preference(db, message)
        if clear_area:
            slots.area_id = None
            slots.area_name = None
        elif area_id is not None:
            slots.area_id = area_id
            slots.area_name = area_name

        note_hint = extract_note_hint(message)
        if note_hint:
            slots.note_hint = note_hint

        parsed_dt: ParsedDateTimeResult = parse_vietnamese_datetime(
            message,
            reference_now=ref_vn,
            rules=rules,
            validate=False,
        )

        # Kiểm tra riêng trường hợp ngày tháng sai lịch (VD 31/02)
        if parsed_dt.validation_error_code == "INVALID_DATE":
            return BookingAssistantResult(
                handled=True,
                status="validation_error",
                reply=parsed_dt.validation_message
                or "Dạ ngày anh/chị nhập chưa đúng lịch ạ, vui lòng chọn ngày khác giúp em nhé!",
                slots=slots,
                missing_slots=slots.missing_required_slots(),
                booking_prefill_url=None,
                suggested_actions=("Đặt bàn ngay",),
            )

        # Xử lý câu nói mơ hồ "cuối tuần này" (DLG-07) khi khách chưa chỉ định thứ Bảy hay Chủ Nhật
        if parsed_dt.ambiguous_date and parsed_dt.ambiguous_date_options:
            slots.pending_slot = "date"
            opt_labels = [
                f"{'thứ Bảy' if d.weekday() == 5 else 'Chủ nhật'} ({d.strftime('%d/%m')})"
                for d in parsed_dt.ambiguous_date_options
            ]
            slots.date = None
            slots.time = None
            return BookingAssistantResult(
                handled=True,
                status="needs_slot",
                reply=(
                    f"Dạ cuối tuần có {' và '.join(opt_labels)}, "
                    "anh/chị muốn đặt ngày nào trước ạ?"
                ),
                slots=slots,
                missing_slots=slots.missing_required_slots(),
                booking_prefill_url=None,
                suggested_actions=tuple(d.strftime("%d/%m/%Y") for d in parsed_dt.ambiguous_date_options),
            )

        if parsed_dt.booking_date is not None:
            slots.date = parsed_dt.booking_date.isoformat()
        if parsed_dt.time_slot is not None:
            slots.time = parsed_dt.time_slot
        elif parsed_dt.booking_date is not None and parsed_dt.ambiguous_time and prior_slots.date != slots.date:
            # Đổi sang ngày mới mà chỉ nói "tầm tối" -> cần hỏi lại giờ rõ ràng
            slots.time = None

        # Kiểm tra hợp lệ ngay cho ngày/giờ mới vừa thu thập được (DLG-14, 15, 16, 17)
        date_obj = date.fromisoformat(slots.date) if slots.date else None
        if parsed_dt.time_slot is not None or parsed_dt.booking_date is not None:
            err_code, err_msg, nearest_times, _, _ = validate_booking_datetime(
                date_obj,
                slots.time if parsed_dt.time_slot is not None else None,
                reference_now=ref_vn,
                rules=rules,
            )
            if err_code is None and date_obj is not None and slots.time is not None:
                err_code, err_msg, nearest_times, _, _ = validate_booking_datetime(
                    date_obj,
                    slots.time,
                    reference_now=ref_vn,
                    rules=rules,
                )
            if err_code is not None:
                if err_code in {"INVALID_TIME_SLOT_STEP", "OUTSIDE_OPERATING_HOURS"}:
                    slots.time = None
                    slots.pending_slot = "time"
                elif date_obj is not None and (
                    date_obj < ref_vn.date()
                    or parsed_dt.booking_date is not None
                    and slots.time is None
                ):
                    slots.date = None
                    slots.pending_slot = "date"
                else:
                    slots.time = None
                    slots.pending_slot = "time"

                quick_actions = (
                    nearest_times if nearest_times else ("Xem khung giờ hợp lệ",)
                )
                return BookingAssistantResult(
                    handled=True,
                    status="validation_error",
                    reply=err_msg or "Dạ thời gian đặt bàn chưa hợp lệ theo quy định nhà hàng ạ.",
                    slots=slots,
                    missing_slots=slots.missing_required_slots(),
                    booking_prefill_url=None,
                    suggested_actions=tuple(quick_actions),
                )

        # Kiểm tra còn thiếu slot bắt buộc nào không (hỏi đúng 1 slot/lượt — Luật L2)
        missing = slots.missing_required_slots()
        if missing:
            next_slot = missing[0]
            slots.pending_slot = next_slot
            proposed_times: list[str] = []
            day_checked_full = False
            nearby_hint: str | None = None
            avail_preview: AvailabilityCheckResponse | None = None
            suggested_actions: tuple[str, ...] = ("Xem thực đơn", "Mở form đặt bàn")

            if next_slot == "time" and slots.date is not None and slots.guests is not None:
                proposed_times, avail_preview = self._propose_available_time_slots(
                    db,
                    date.fromisoformat(slots.date),
                    slots.guests,
                    slots.area_id,
                    ref_vn,
                )
                if proposed_times:
                    suggested_actions = tuple(proposed_times)
                elif avail_preview is not None:
                    day_checked_full = True
                    if avail_preview.suggestions.nearby_time_slots:
                        first_near = avail_preview.suggestions.nearby_time_slots[0]
                        nearby_hint = (
                            f"Gợi ý gần nhất còn bàn là {first_near.start_time} "
                            f"{format_vietnamese_date(first_near.date)} (GMT+7)."
                        )
                        suggested_actions = (
                            f"Đặt lúc {first_near.start_time} ({first_near.date.strftime('%d/%m')})",
                            "Đặt bàn ngày khác",
                        )
                    else:
                        suggested_actions = ("Đặt bàn ngày khác", "Xem thực đơn")

            return BookingAssistantResult(
                handled=True,
                status="needs_slot",
                reply=self._build_missing_slot_reply(
                    next_slot,
                    slots,
                    rules,
                    proposed_times=proposed_times,
                    day_checked_full=day_checked_full,
                    nearby_hint=nearby_hint,
                ),
                slots=slots,
                missing_slots=missing,
                booking_prefill_url=None,
                suggested_actions=suggested_actions,
                availability=avail_preview,
            )

        # Đủ 3 slot (date, time, guests) -> gọi READ-ONLY FR-05 check_table_availability
        slots.pending_slot = None
        assert slots.date is not None and slots.time is not None and slots.guests is not None
        booking_date = date.fromisoformat(slots.date)

        try:
            avail = check_table_availability(
                db,
                booking_date=booking_date,
                guests=slots.guests,
                time_slot=slots.time,
                area_id=slots.area_id,
                now_override=ref_vn,
            )
        except AvailabilityError as exc:
            if exc.code in {"INVALID_TIME_SLOT_STEP", "OUTSIDE_OPERATING_HOURS"}:
                slots.time = None
                slots.pending_slot = "time"
            elif exc.code == "BOOKING_WINDOW_OUT_OF_RANGE":
                slots.time = None
                slots.pending_slot = "time"
            elif exc.code == "INVALID_GUEST_COUNT":
                slots.guests = None
                slots.pending_slot = "guests"
            return BookingAssistantResult(
                handled=True,
                status="validation_error",
                reply=f"Dạ {exc.message}",
                slots=slots,
                missing_slots=slots.missing_required_slots(),
                booking_prefill_url=None,
                suggested_actions=("Mở form đặt bàn",),
            )

        end_time = avail.requested_end_time or self._add_serving_minutes(
            slots.time, avail.rules.serving_duration_minutes
        )
        date_vi_full = format_vietnamese_date(booking_date)
        privacy_note = (
            " Thông tin cá nhân của anh/chị đã được ẩn bảo mật; vui lòng điền trực tiếp trên biểu mẫu."
            if pii_was_masked
            else ""
        )
        login_note = (
            " Anh/chị cần đăng nhập tài khoản trước khi hệ thống giữ bàn 10 phút và đặt cọc nhé."
            if not is_authenticated
            else ""
        )
        hint_note = (
            f" Anh/chị nhớ ghi chú thêm \"{slots.note_hint}\" khi xác nhận đơn nhé."
            if slots.note_hint
            else ""
        )

        # Case 1: Còn bàn phù hợp ngay khung giờ & khu vực yêu cầu
        if avail.requested_slot_available:
            prefill_url = build_booking_prefill_url(
                booking_date,
                slots.time,
                slots.guests,
                area_id=slots.area_id,
            )
            area_phrase = (
                f" tại khu {avail.area_name}"
                if avail.area_name
                else (
                    f" (gợi ý tốt nhất tại khu {avail.recommended_table.area_name})"
                    if avail.recommended_table
                    else ""
                )
            )
            action_tail = (
                f"Anh/chị nhấn vào liên kết bên dưới để xác nhận giữ chỗ {avail.rules.temp_hold_minutes} phút "
                "và hoàn tất đặt cọc giúp em nhé!"
            )
            reply = (
                f"Dạ, Vườn Phố hiện còn bàn {slots.guests} người{area_phrase} "
                f"khung {slots.time}–{end_time} {date_vi_full} (GMT+7). "
                f"{action_tail}{login_note}{privacy_note}{hint_note}"
            )
            return BookingAssistantResult(
                handled=True,
                status="available",
                reply=reply.strip(),
                slots=slots,
                missing_slots=(),
                booking_prefill_url=prefill_url,
                suggested_actions=("Xác nhận đặt bàn ngay", "Xem thực đơn"),
                availability=avail,
            )

        # Case 2: Đoàn quá đông vượt sức chứa 1 bàn đơn -> gợi ý ghép bàn (DLG-12), không sinh link sai
        if (
            avail.suggestions.combinable_table_hint is not None
            and not avail.suggestions.alternative_areas
            and not avail.suggestions.nearby_time_slots
        ):
            hint = avail.suggestions.combinable_table_hint
            tables_str = ", ".join(hint.table_codes)
            reply = (
                f"Dạ hiện nhà hàng chưa có bàn đơn cho đoàn {slots.guests} người "
                f"khung {slots.time}–{end_time} {date_vi_full} (GMT+7, bàn đơn tối đa 12 chỗ). "
                f"Hệ thống gợi ý ghép các bàn {tables_str} tại {hint.area_name} "
                f"(tổng {hint.combined_capacity} chỗ) — anh/chị vui lòng liên hệ trực tiếp lễ tân "
                "(hotline mẫu 028-0000-1988) để được hỗ trợ xếp ghép bàn nhé!"
            )
            return BookingAssistantResult(
                handled=True,
                status="combinable_only",
                reply=reply,
                slots=slots,
                missing_slots=(),
                booking_prefill_url=None,
                suggested_actions=("Liên hệ lễ tân (028-0000-1988)", "Xem thực đơn"),
                availability=avail,
            )

        # Case 3: Hết bàn ở khu vực đã chọn, nhưng khu vực khác cùng giờ còn bàn (DLG-08 L2, DLG-10)
        if avail.suggestions.alternative_areas:
            alt = avail.suggestions.alternative_areas[0]
            alt_url = build_booking_prefill_url(
                booking_date,
                slots.time,
                slots.guests,
                area_id=alt.area_id,
            )
            requested_area_label = avail.area_name or "đã chọn"
            combine_extra = (
                " Hoặc anh/chị có thể liên hệ lễ tân (028-0000-1988) nếu muốn hỗ trợ ghép bàn."
                if avail.suggestions.combinable_table_hint is not None or slots.guests >= 8
                else ""
            )
            reply = (
                f"Dạ khung {slots.time}–{end_time} {date_vi_full} (GMT+7) khu {requested_area_label} "
                f"hiện đã hết bàn phù hợp cho {slots.guests} người ạ. "
                f"Tuy nhiên khu {alt.area_name} cùng giờ vẫn còn bàn trống — "
                f"anh/chị có thể chọn ngay liên kết bên dưới để đặt khu {alt.area_name} nhé!{login_note}{combine_extra}"
            )
            return BookingAssistantResult(
                handled=True,
                status="suggested_alternative",
                reply=reply,
                slots=slots,
                missing_slots=(),
                booking_prefill_url=alt_url,
                suggested_actions=(f"Chọn {alt.area_name}", "Chọn khung giờ khác"),
                availability=avail,
            )

        # Case 4: Hết bàn khung giờ này, gợi ý khung giờ gần nhất còn bàn (DLG-11)
        if avail.suggestions.nearby_time_slots:
            nearest = avail.suggestions.nearby_time_slots[0]
            target_area_id = (
                nearest.area_id
                if slots.area_id is not None and nearest.area_id == slots.area_id
                else None
            )
            nearby_url = build_booking_prefill_url(
                nearest.date,
                nearest.start_time,
                slots.guests,
                area_id=target_area_id,
            )
            nearest_date_vi = format_vietnamese_date(nearest.date)
            more_slots = avail.suggestions.nearby_time_slots[1:3]
            more_text = ""
            if more_slots:
                extra_labels = ", ".join(
                    f"{opt.start_time} ({opt.date.strftime('%d/%m')})"
                    for opt in more_slots
                )
                more_text = f" Các lựa chọn khác: {extra_labels}."
            nearby_actions = tuple(
                [
                    f"Đặt lúc {opt.start_time} ({opt.date.strftime('%d/%m')})"
                    for opt in avail.suggestions.nearby_time_slots[:3]
                ]
                + ["Đặt bàn ngày khác"]
            )
            reply = (
                f"Dạ khung {slots.time} {date_vi_full} (GMT+7) hiện đã hết bàn cho {slots.guests} người ạ. "
                f"Khung giờ gần nhất còn bàn là {nearest.start_time}–{nearest.end_time} {nearest_date_vi} "
                f"(GMT+7, khu {nearest.area_name}) — anh/chị nhấn liên kết bên dưới để đặt khung giờ này nhé!{more_text}{login_note}"
            )
            return BookingAssistantResult(
                handled=True,
                status="suggested_alternative",
                reply=reply,
                slots=slots,
                missing_slots=(),
                booking_prefill_url=nearby_url,
                suggested_actions=nearby_actions,
                availability=avail,
            )

        # Case 5: Không còn gợi ý phù hợp
        return BookingAssistantResult(
            handled=True,
            status="unavailable",
            reply=(
                f"Dạ hiện chưa còn bàn phù hợp cho {slots.guests} người vào {slots.time} {date_vi_full} (GMT+7) ạ. "
                "Anh/chị vui lòng thử ngày/giờ khác hoặc gọi hotline mẫu 028-0000-1988 để lễ tân kiểm tra hỗ trợ nhé!"
            ),
            slots=slots,
            missing_slots=(),
            booking_prefill_url=None,
            suggested_actions=("Đặt bàn ngày khác", "Xem thực đơn"),
            availability=avail,
        )


__all__ = [
    "BookingAssistant",
    "BookingAssistantResult",
    "BookingAssistantStatus",
    "BookingSlots",
    "SlotName",
    "build_booking_prefill_url",
    "extract_area_preference",
    "extract_guest_count",
    "extract_note_hint",
    "is_booking_intent",
]
