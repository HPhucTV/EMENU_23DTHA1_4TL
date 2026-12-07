"""Pydantic schemas cho dịch vụ Kiểm tra bàn trống theo khung giờ (FR-05 — US-17)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

SlotStatus = Literal["available", "full", "unavailable_window"]


class BookingRulesSummary(BaseModel):
    """Tham số nghiệp vụ đặt bàn hiện hành (đọc từ business_configs / mặc định SRS)."""

    timezone: str = "Asia/Ho_Chi_Minh"
    opening_hour: str = "10:00"
    closing_hour: str = "22:00"
    slot_step_minutes: int = 30
    serving_duration_minutes: int = 90
    min_advance_hours: int = 2
    max_advance_days: int = 30
    temp_hold_minutes: int = 10


class AvailableTableItem(BaseModel):
    """Thông tin một bàn phù hợp sức chứa và đang trống trong khung giờ."""

    id: int
    code: str
    area_id: int
    area_name: str
    area_code: str | None = None
    capacity: int
    can_combine: bool
    pos_x: float
    pos_y: float


class TimeSlotAvailability(BaseModel):
    """Trạng thái từng khung giờ bước 30 phút (lượt 90 phút) trong ngày."""

    start_time: str = Field(..., description="Giờ bắt đầu HH:MM (GMT+7).")
    end_time: str = Field(..., description="Giờ kết thúc HH:MM (sau lượt 90 phút).")
    start_at: datetime
    end_at: datetime
    is_within_booking_window: bool
    is_available: bool
    status: SlotStatus
    available_table_count: int = 0
    recommended_table: AvailableTableItem | None = None


class AlternativeAreaSuggestion(BaseModel):
    """Gợi ý khu vực khác gần nhất còn bàn ở cùng khung giờ."""

    area_id: int
    area_name: str
    area_code: str | None = None
    available_table_count: int
    recommended_table: AvailableTableItem


class NearbyTimeSlotSuggestion(BaseModel):
    """Gợi ý khung giờ gần nhất còn bàn (cùng ngày hoặc ngày kế tiếp)."""

    date: date
    start_time: str
    end_time: str
    start_at: datetime
    end_at: datetime
    area_id: int | None = None
    area_name: str
    available_table_count: int
    minutes_diff: int = Field(
        ...,
        description="Khoảng chênh lệch tuyệt đối theo phút so với khung giờ khách yêu cầu.",
    )
    recommended_table: AvailableTableItem


class CombinableTableHint(BaseModel):
    """Gợi ý ghép bàn khi số khách vượt sức chứa 1 bàn đơn."""

    area_id: int
    area_name: str
    table_codes: list[str]
    combined_capacity: int
    message: str


class AvailabilitySuggestions(BaseModel):
    """Tập hợp gợi ý khung giờ hoặc khu vực gần nhất khi hết bàn."""

    message: str | None = None
    alternative_areas: list[AlternativeAreaSuggestion] = Field(
        default_factory=list
    )
    nearby_time_slots: list[NearbyTimeSlotSuggestion] = Field(
        default_factory=list
    )
    combinable_table_hint: CombinableTableHint | None = None


class AvailabilityCheckResponse(BaseModel):
    """Phản hồi kiểm tra bàn trống & khung giờ theo ngày, giờ, số khách (FR-05 — US-17)."""

    date: date
    guests: int
    area_id: int | None = None
    area_name: str | None = None
    requested_time: str | None = None
    requested_end_time: str | None = None
    requested_slot_available: bool | None = None
    total_available_slots: int = 0
    rules: BookingRulesSummary
    slots: list[TimeSlotAvailability] = Field(default_factory=list)
    available_tables: list[AvailableTableItem] = Field(default_factory=list)
    recommended_table: AvailableTableItem | None = None
    suggestions: AvailabilitySuggestions = Field(
        default_factory=AvailabilitySuggestions
    )
