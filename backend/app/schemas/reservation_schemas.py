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
    cancel_reason: str | None = None
    cancelled_at: datetime | None = None
    source: ReservationSource = "web"
    total_food_amount: int = 0
    total_food_amount_formatted: str = "0 VNĐ"
    deposit_required: int = 0
    deposit_required_formatted: str = "0 VNĐ"
    deposit_paid: int = 0
    deposit_paid_formatted: str = "0 VNĐ"
    refund_amount: int = 0
    refund_amount_formatted: str = "0 VNĐ"
    item_lines_count: int = 0
    total_item_quantity: int = 0
    latest_payment_provider_label: str | None = None
    latest_payment_status_label: str | None = None
    refund_request_status: str | None = None
    refund_request_status_label: str | None = None
    refund_request_ref: str | None = None
    can_cancel: bool = False
    can_edit_items: bool = False
    edit_cutoff_at: datetime | None = None
    noshow_grace_minutes: int = 15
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


# =========================================
# Giỏ món đặt trước gắn với đơn (FR-06 — US-21)
# =========================================

MAX_PREORDER_ITEM_QUANTITY = 20
MAX_PREORDER_ITEM_NOTE_LENGTH = 300


def _clean_item_note(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        return None
    if len(cleaned) > MAX_PREORDER_ITEM_NOTE_LENGTH:
        raise ValueError(
            f"Ghi chú món ăn tối đa {MAX_PREORDER_ITEM_NOTE_LENGTH} ký tự."
        )
    return cleaned


class ReservationItemAddRequest(BaseModel):
    """Yêu cầu thêm món vào giỏ món đặt trước của đơn đặt bàn."""

    dish_id: int = Field(..., ge=1, description="Mã món cần thêm.")
    quantity: int = Field(
        default=1,
        description="Số lượng phần món (1–20).",
    )
    note: str | None = Field(
        default=None,
        description="Ghi chú riêng cho món (VD: Ít cay, không hành, để nước chấm riêng).",
    )

    @field_validator("quantity")
    @classmethod
    def validate_quantity(cls, value: int) -> int:
        if value < 1 or value > MAX_PREORDER_ITEM_QUANTITY:
            raise ValueError(
                f"Số lượng mỗi món phải từ 1 đến {MAX_PREORDER_ITEM_QUANTITY} phần."
            )
        return value

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str | None) -> str | None:
        return _clean_item_note(value)


class ReservationItemUpdateRequest(BaseModel):
    """Yêu cầu cập nhật số lượng (1–20) và/hoặc ghi chú của một món trong giỏ."""

    quantity: int | None = Field(
        default=None,
        description="Số lượng mới (1–20).",
    )
    note: str | None = Field(
        default=None,
        description="Ghi chú mới cho món (truyền chuỗi rỗng hoặc null để xóa ghi chú).",
    )

    @field_validator("quantity")
    @classmethod
    def validate_quantity(cls, value: int | None) -> int | None:
        if value is None:
            return None
        if value < 1 or value > MAX_PREORDER_ITEM_QUANTITY:
            raise ValueError(
                f"Số lượng mỗi món phải từ 1 đến {MAX_PREORDER_ITEM_QUANTITY} phần."
            )
        return value

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str | None) -> str | None:
        return _clean_item_note(value)


class ReservationItemDetail(BaseModel):
    """Chi tiết một dòng món trong giỏ đặt trước của đơn đặt bàn."""

    id: int
    dish_id: int
    dish_code: str | None = None
    dish_name: str
    dish_image_url: str | None = None
    dish_status: str
    dish_status_label: str
    quantity: int
    unit_price_locked: int
    unit_price_formatted: str
    line_total: int
    line_total_formatted: str
    note: str | None = None
    created_at: datetime
    updated_at: datetime


class ReservationCartResponse(BaseModel):
    """Tổng hợp giỏ món đặt trước gắn với đơn đặt bàn kèm tạm tính & cọc dự kiến."""

    message: str | None = None
    reservation_id: int
    reservation_code: str
    reservation_status: ReservationStatus
    status_label: str
    table_code: str
    area_name: str
    guest_count: int
    booking_date: date
    start_time: str
    end_time: str
    start_at: datetime
    hold_expires_at: datetime | None = None
    remaining_hold_seconds: int = 0
    can_edit_items: bool
    edit_locked_reason: str | None = None
    edit_cutoff_at: datetime
    preorder_edit_cutoff_hours: int = 2
    max_quantity_per_dish: int = MAX_PREORDER_ITEM_QUANTITY
    items: list[ReservationItemDetail] = Field(default_factory=list)
    total_item_lines: int = 0
    total_quantity: int = 0
    subtotal_vnd: int = 0
    subtotal_formatted: str = "0 VNĐ"
    deposit_percent_with_food: int = 30
    deposit_min_per_guest_vnd: int = 50_000
    deposit_required: int = 0
    deposit_required_formatted: str = "0 VNĐ"
    deposit_paid: int = 0
    deposit_difference: int = 0


# =========================================================
# Chốt món, khóa giá & tóm tắt đặt cọc + chính sách hủy (US-22)
# =========================================================

DepositRuleType = Literal["percentage_of_food", "min_per_guest"]


class CancellationPolicyTier(BaseModel):
    """Một mốc hoàn cọc theo chính sách hủy (đọc động từ business_configs)."""

    condition: str
    refund_percent: int
    refund_label: str


class CancellationPolicySummary(BaseModel):
    """Toàn bộ chính sách hủy & hoàn cọc hiển thị trước bước đặt cọc."""

    refund_full_hours: int = 24
    refund_half_hours: int = 2
    tiers: list[CancellationPolicyTier] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class PreorderConfirmRequest(BaseModel):
    """Yêu cầu chốt danh sách món (có thể không đặt món), khóa giá & tính tiền cọc."""

    accepted_cancellation_policy: bool = Field(
        default=False,
        description="Xác nhận khách đã đọc & đồng ý chính sách đặt cọc và hủy đặt chỗ.",
    )


class ReservationPreDepositSummaryResponse(BaseModel):
    """Tóm tắt đầy đủ trước khi thanh toán cọc: bàn, món giá chốt, tiền cọc & chính sách hủy (US-22)."""

    message: str | None = None
    reservation_id: int
    reservation_code: str
    reservation_status: ReservationStatus
    status_label: str
    preorder_confirmed: bool = False
    preorder_confirmed_at: datetime | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    customer_email: str | None = None
    table_code: str
    table_capacity: int
    area_name: str
    guest_count: int
    booking_date: date
    start_time: str
    end_time: str
    start_at: datetime
    end_at: datetime
    serving_duration_minutes: int
    note: str | None = None
    hold_expires_at: datetime | None = None
    remaining_hold_seconds: int = 0
    temp_hold_minutes: int = 10
    can_edit_items: bool = True
    edit_locked_reason: str | None = None
    edit_cutoff_at: datetime
    preorder_edit_cutoff_hours: int = 2
    items: list[ReservationItemDetail] = Field(default_factory=list)
    has_preorder_food: bool = False
    total_item_lines: int = 0
    total_quantity: int = 0
    total_food_amount: int = 0
    total_food_amount_formatted: str = "0 VNĐ"
    deposit_rule_type: DepositRuleType = "min_per_guest"
    deposit_rule_label: str = ""
    deposit_percent_with_food: int = 30
    deposit_min_per_guest_vnd: int = 50_000
    deposit_required: int = 0
    deposit_required_formatted: str = "0 VNĐ"
    deposit_paid: int = 0
    deposit_difference: int = 0
    cancellation_policy: CancellationPolicySummary


# =========================================================
# Đặt chỗ của tôi, hủy đơn & yêu cầu hoàn cọc (FR-09 — US-26)
# =========================================================

MAX_CANCEL_REASON_LENGTH = 500


class ReservationCancelRequest(BaseModel):
    """Yêu cầu khách hàng xác nhận hủy đơn đặt chỗ kèm lý do tùy chọn."""

    reason: str | None = Field(
        default=None,
        description="Lý do hủy đặt chỗ (tùy chọn, tối đa 500 ký tự).",
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            return None
        if len(cleaned) > MAX_CANCEL_REASON_LENGTH:
            raise ValueError(
                f"Lý do hủy đặt chỗ tối đa {MAX_CANCEL_REASON_LENGTH} ký tự."
            )
        return cleaned


class ReservationCancelPreviewResponse(BaseModel):
    """Thông tin xem trước mức hoàn cọc theo chính sách trước khi khách xác nhận hủy."""

    reservation_id: int
    reservation_code: str
    reservation_status: ReservationStatus
    status_label: str
    can_cancel: bool
    cannot_cancel_reason: str | None = None
    table_code: str
    area_name: str
    booking_date: date
    start_time: str
    end_time: str
    start_at: datetime
    checked_at: datetime
    remaining_minutes: int = 0
    remaining_label: str
    deposit_required: int = 0
    deposit_required_formatted: str = "0 VNĐ"
    deposit_paid: int = 0
    deposit_paid_formatted: str = "0 VNĐ"
    refund_percent: int = 0
    refund_tier_label: str
    refund_tier_description: str
    refund_amount: int = 0
    refund_amount_formatted: str = "0 VNĐ"
    retained_amount: int = 0
    retained_amount_formatted: str = "0 VNĐ"
    will_create_refund_request: bool = False
    is_forfeiting_deposit: bool = False
    policy: CancellationPolicySummary
    notice: str


class RefundRequestBrief(BaseModel):
    """Bản ghi yêu cầu hoàn cọc (`txn_type='refund'`) tạo cho Quản lý xử lý."""

    id: int
    txn_ref: str
    reservation_id: int
    reservation_code: str
    customer_name: str | None = None
    customer_phone: str | None = None
    provider: str
    provider_label: str
    amount: int
    amount_formatted: str
    refund_percent: int | None = None
    status: str
    status_label: str
    reason: str | None = None
    original_deposit_txn_ref: str | None = None
    created_at: datetime
    processed_at: datetime | None = None


class ReservationCancelResponse(BaseModel):
    """Kết quả sau khi hủy đơn đặt chỗ, giải phóng bàn và tạo yêu cầu hoàn cọc (nếu có)."""

    message: str
    reservation: ReservationDetail
    table_released: bool = True
    refund_percent: int = 0
    refund_amount: int = 0
    refund_amount_formatted: str = "0 VNĐ"
    retained_amount: int = 0
    retained_amount_formatted: str = "0 VNĐ"
    refund_request: RefundRequestBrief | None = None


class RefundRequestListResponse(BaseModel):
    """Danh sách yêu cầu hoàn cọc chờ/đã xử lý dành cho Quản lý."""

    total: int
    items: list[RefundRequestBrief] = Field(default_factory=list)

