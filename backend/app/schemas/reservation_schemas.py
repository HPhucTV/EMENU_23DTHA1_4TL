"""Pydantic schemas cho phân hệ Đặt bàn & Giữ chỗ tạm thời chống trùng bàn (FR-05 — US-18)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.availability_schemas import (
    AvailabilitySuggestions,
    AvailableTableItem,
)

ReservationStatus = Literal[
    "pending_deposit",
    "confirmed",
    "checked_in",
    "completed",
    "cancelled",
    "no_show",
    "expired",
]

ReservationSource = Literal["web", "chat", "phone"]

RESERVATION_STATUS_LABELS: dict[str, str] = {
    "pending_deposit": "Chờ cọc",
    "confirmed": "Đã xác nhận",
    "checked_in": "Đã đến",
    "completed": "Hoàn thành",
    "cancelled": "Đã hủy",
    "no_show": "Không đến",
    "expired": "Hết hạn",
}


class ReservationHoldCreateRequest(BaseModel):
    """Yêu cầu tạo đơn giữ chỗ tạm thời 10 phút (chống trùng bàn trong cùng transaction)."""

    booking_date: date = Field(
        ...,
        alias="date",
        description="Ngày dùng bữa định dạng YYYY-MM-DD (GMT+7).",
    )
    time: str = Field(
        ...,
        description="Giờ đến HH:MM theo bước 30 phút (VD: 19:00, GMT+7).",
    )
    guests: int = Field(
        ...,
        ge=1,
        le=50,
        description="Số lượng khách (1–50).",
    )
    table_id: int | None = Field(
        default=None,
        ge=1,
        description="Mã bàn muốn giữ cụ thể (tùy chọn; bỏ trống để hệ thống tự chọn bàn phù hợp nhất).",
    )
    area_id: int | None = Field(
        default=None,
        ge=1,
        description="Khu vực ưu tiên (tùy chọn).",
    )
    note: str | None = Field(
        default=None,
        max_length=500,
        description="Ghi chú của khách cho nhà hàng (VD: sinh nhật, ghế trẻ em).",
    )
    source: ReservationSource = Field(
        default="web",
        description="Nguồn tạo đơn: web | chat | phone.",
    )

    model_config = {"populate_by_name": True}

    @field_validator("time")
    @classmethod
    def validate_time(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Vui lòng chọn giờ đến (định dạng HH:MM).")
        return cleaned

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ReservationDetail(BaseModel):
    """Thông tin chi tiết một đơn đặt chỗ kèm thời gian giữ bàn còn lại."""

    id: int
    code: str
    status: ReservationStatus
    status_label: str
    user_id: int | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    customer_email: str | None = None
    table_id: int
    table_code: str
    table_capacity: int
    area_id: int
    area_name: str
    guest_count: int
    booking_date: date
    start_time: str
    end_time: str
    start_at: datetime
    end_at: datetime
    serving_duration_minutes: int
    hold_expires_at: datetime | None = None
    remaining_hold_seconds: int = 0
    temp_hold_minutes: int = 10
    note: str | None = None
    source: ReservationSource = "web"
    total_food_amount: int = 0
    deposit_required: int = 0
    deposit_required_formatted: str = "0 VNĐ"
    deposit_paid: int = 0
    refund_amount: int = 0
    created_at: datetime
    updated_at: datetime


class ReservationActionResponse(BaseModel):
    """Phản hồi sau khi tạo giữ chỗ tạm thời hoặc cập nhật đơn đặt chỗ."""

    message: str
    reservation: ReservationDetail


class ReservationListResponse(BaseModel):
    """Danh sách đơn đặt chỗ của người dùng."""

    total: int
    items: list[ReservationDetail] = Field(default_factory=list)


class ReservationConflictDetail(BaseModel):
    """Chi tiết lỗi 409 Conflict khi bàn/khung giờ vừa có người khác giữ trước."""

    code: str = "TABLE_SLOT_CONFLICT"
    message: str
    alternative_tables: list[AvailableTableItem] = Field(default_factory=list)
    suggestions: AvailabilitySuggestions = Field(
        default_factory=AvailabilitySuggestions
    )


class ExpireHoldsResponse(BaseModel):
    """Kết quả quét và giải phóng các đơn giữ chỗ tạm thời đã quá hạn."""

    expired_count: int
    expired_codes: list[str] = Field(default_factory=list)
    checked_at: datetime
