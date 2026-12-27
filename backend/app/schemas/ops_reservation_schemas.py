"""Pydantic schemas cho phân hệ Vận hành quản lý đơn đặt chỗ (FR-08 — US-31, US-32, US-33)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.notification_schemas import NotificationLogItem
from app.schemas.payment_schemas import DepositTransactionDetail
from app.schemas.reservation_schemas import (
    RefundRequestBrief,
    ReservationDetail,
    ReservationItemDetail,
    ReservationStatus,
)

RESERVATION_SOURCE_LABELS: dict[str, str] = {
    "web": "Website",
    "chat": "Trợ lý AI",
    "phone": "Điện thoại",
}

USER_ROLE_LABELS: dict[str, str] = {
    "customer": "Khách hàng",
    "staff": "Nhân viên",
    "manager": "Quản lý",
}

TABLE_STATUS_LABELS: dict[str, str] = {
    "active": "Đang hoạt động",
    "inactive": "Ngưng sử dụng",
}

AUDIT_ACTION_LABELS: dict[str, str] = {
    "reservation_hold_created": "Tạo đơn giữ chỗ tạm thời",
    "reservation_hold_expired": "Hết hạn giữ chỗ tự động",
    "preorder_item_added": "Thêm món đặt trước",
    "preorder_item_updated": "Cập nhật món đặt trước",
    "preorder_item_removed": "Xóa món đặt trước",
    "preorder_confirmed": "Chốt danh sách món & khóa giá",
    "deposit_payment_created": "Khởi tạo giao dịch đặt cọc",
    "deposit_payment_confirmed": "Thanh toán cọc thành công",
    "deposit_payment_confirmed_late": "Xác nhận cọc (callback đến muộn)",
    "deposit_payment_failed": "Thanh toán cọc thất bại / hủy",
    "deposit_payment_need_refund": "Cần hoàn cọc (bàn không còn trống)",
    "reservation_cancelled": "Hủy đơn đặt chỗ",
    "reservation_cancelled_exception": "Hủy ngoại lệ đơn đã cọc (Quản lý)",
    "refund_request_created": "Tạo yêu cầu hoàn cọc",
    "notification_email_sent": "Đã gửi email thông báo",
    "notification_email_failed": "Gửi email thông báo thất bại",
    "reservation_checked_in": "Check-in khách đã đến",
    "reservation_completed": "Hoàn thành phục vụ",
    "reservation_marked_no_show": "Đánh dấu khách không đến",
    "reservation_reassigned": "Đổi bàn / khung giờ đặt chỗ",
    "rbac_access_denied": "Chặn truy cập ngoài quyền",
}


class OpsReservationSummary(BaseModel):
    """Chỉ số KPI tổng quan của đơn đặt chỗ trong phạm vi ngày/khu vực đang xem."""

    total_count: int = 0
    pending_deposit_count: int = 0
    confirmed_count: int = 0
    checked_in_count: int = 0
    completed_count: int = 0
    cancelled_count: int = 0
    no_show_count: int = 0
    expired_count: int = 0
    overdue_checkin_count: int = 0
    noshow_grace_minutes: int = 15
    total_deposit_paid: int = 0
    total_deposit_paid_formatted: str = "0 VNĐ"
    successful_deposit_count: int = 0


class OpsReservationListItem(ReservationDetail):
    """Một dòng đơn đặt chỗ hiển thị trên bảng vận hành Nhân viên / Quản lý."""

    source_label: str = "Website"
    checked_in_at: datetime | None = None
    completed_at: datetime | None = None
    is_overdue_checkin: bool = False
    overdue_minutes: int = 0
    is_terminal: bool = False
    can_check_in: bool = False
    can_complete: bool = False
    can_mark_no_show: bool = False
    can_reassign: bool = False
    can_cancel_by_ops: bool = False


class OpsReservationListResponse(BaseModel):
    """Danh sách đơn đặt chỗ đã lọc, phân trang kèm bộ chỉ số KPI vận hành (US-31)."""

    checked_at: datetime
    booking_date: date | None = None
    status: ReservationStatus | None = None
    area_id: int | None = None
    code: str | None = None
    phone: str | None = None
    q: str | None = None
    overdue_only: bool = False
    page: int = 1
    page_size: int = 10
    total: int = 0
    total_pages: int = 1
    summary: OpsReservationSummary
    items: list[OpsReservationListItem] = Field(default_factory=list)


class OpsCustomerSummary(BaseModel):
    """Thông tin khách hàng của đơn đặt chỗ dành cho Nhân viên & Quản lý."""

    user_id: int | None = None
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    account_role: str | None = None
    account_role_label: str | None = None
    is_active: bool | None = None


class OpsTableSummary(BaseModel):
    """Thông tin bàn & khu vực gắn với đơn đặt chỗ."""

    table_id: int
    table_code: str
    table_capacity: int
    table_status: str
    table_status_label: str
    can_combine: bool = False
    area_id: int
    area_name: str


class OpsDepositSummary(BaseModel):
    """Tổng hợp khoản cọc, hoàn cọc và lịch sử giao dịch của đơn đặt chỗ."""

    total_food_amount: int = 0
    total_food_amount_formatted: str = "0 VNĐ"
    deposit_required: int = 0
    deposit_required_formatted: str = "0 VNĐ"
    deposit_paid: int = 0
    deposit_paid_formatted: str = "0 VNĐ"
    refund_amount: int = 0
    refund_amount_formatted: str = "0 VNĐ"
    remaining_food_balance: int = 0
    remaining_food_balance_formatted: str = "0 VNĐ"
    transactions: list[DepositTransactionDetail] = Field(default_factory=list)


class ReservationAuditLogItem(BaseModel):
    """Một dòng lịch sử thay đổi (audit log) của đơn đặt chỗ."""

    id: int
    reservation_id: int | None = None
    actor_id: int | None = None
    actor_name: str | None = None
    actor_role: str | None = None
    actor_role_label: str = "Hệ thống"
    action: str
    action_label: str
    old_value: dict[str, Any] | None = None
    new_value: dict[str, Any] | None = None
    reason: str | None = None
    created_at: datetime


class OpsReservationFullDetailResponse(BaseModel):
    """Hồ sơ chi tiết đầy đủ một đơn đặt chỗ cho Nhân viên & Quản lý (US-31):
    khách, bàn, món đặt trước, khoản cọc/giao dịch, lịch sử thay đổi và thông báo."""

    checked_at: datetime
    reservation: OpsReservationListItem
    customer: OpsCustomerSummary
    table: OpsTableSummary
    items: list[ReservationItemDetail] = Field(default_factory=list)
    deposit_summary: OpsDepositSummary
    audit_logs: list[ReservationAuditLogItem] = Field(default_factory=list)
    notifications: list[NotificationLogItem] = Field(default_factory=list)


# =========================================================
# Check-in, Hoàn thành & Đánh dấu Không đến (FR-08 — US-32)
# =========================================================

OpsStatusActionType = Literal["check_in", "complete", "no_show"]

TERMINAL_RESERVATION_STATUSES: tuple[ReservationStatus, ...] = (
    "completed",
    "cancelled",
    "no_show",
    "expired",
)


class OpsStatusActionRequest(BaseModel):
    """Ghi chú/lý do tùy chọn của Nhân viên hoặc Quản lý khi cập nhật trạng thái đơn."""

    note: str | None = Field(
        default=None,
        max_length=500,
        description="Ghi chú vận hành hoặc lý do đánh dấu (tùy chọn, tối đa 500 ký tự).",
    )

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None


class OpsReservationActionResponse(BaseModel):
    """Phản hồi sau khi Nhân viên/Quản lý Check-in, Hoàn thành hoặc đánh dấu Không đến."""

    message: str
    action: OpsStatusActionType
    previous_status: ReservationStatus
    new_status: ReservationStatus
    table_released: bool = False
    detail: OpsReservationFullDetailResponse


class OpsOverdueCheckinListResponse(BaseModel):
    """Danh sách đơn Đã xác nhận đã trễ quá ngưỡng check-in (mặc định 15 phút) cần nhắc xử lý."""

    checked_at: datetime
    booking_date: date | None = None
    area_id: int | None = None
    noshow_grace_minutes: int = 15
    total: int = 0
    items: list[OpsReservationListItem] = Field(default_factory=list)


# =========================================================================
# Đổi bàn / giờ, hủy bởi Nhân viên / ngoại lệ Quản lý & nhật ký (FR-08 — US-33)
# =========================================================================


class OpsReassignTableOption(BaseModel):
    """Thông tin khả dụng của một bàn cho khung giờ mục tiêu khi Nhân viên đổi bàn/giờ."""

    table_id: int
    code: str
    area_id: int
    area_name: str
    capacity: int
    can_combine: bool = False
    is_current_table: bool = False
    capacity_ok: bool = True
    is_available: bool = True
    conflict_reason: str | None = None


class OpsReassignOptionsResponse(BaseModel):
    """Danh sách khung giờ hợp lệ và tình trạng khả dụng từng bàn để đổi bàn/giờ cho đơn."""

    checked_at: datetime
    reservation_id: int
    reservation_code: str
    reservation_status: ReservationStatus
    guest_count: int
    current_table_id: int
    current_table_code: str
    current_area_name: str
    current_booking_date: date
    current_start_time: str
    current_end_time: str
    can_change_time: bool = True
    target_date: date
    target_time: str
    target_end_time: str
    available_time_slots: list[str] = Field(default_factory=list)
    tables: list[OpsReassignTableOption] = Field(default_factory=list)


class OpsReassignReservationRequest(BaseModel):
    """Yêu cầu đổi bàn và/hoặc đổi ngày giờ của Nhân viên hoặc Quản lý (US-33)."""

    model_config = ConfigDict(populate_by_name=True)

    table_id: int | None = Field(
        default=None,
        ge=1,
        description="Mã bàn mới (bỏ trống để giữ nguyên bàn hiện tại và chỉ đổi giờ).",
    )
    booking_date: date | None = Field(
        default=None,
        alias="date",
        description="Ngày dùng bữa mới YYYY-MM-DD (GMT+7). Bỏ trống để giữ nguyên ngày hiện tại.",
    )
    time: str | None = Field(
        default=None,
        min_length=4,
        max_length=5,
        description="Giờ bắt đầu mới HH:MM theo bước 30 phút (bỏ trống để giữ nguyên giờ hiện tại).",
    )
    reason: str | None = Field(
        default=None,
        max_length=500,
        description="Lý do đổi bàn / khung giờ (hiển thị trong nhật ký & email gửi khách).",
    )

    @field_validator("time")
    @classmethod
    def clean_time(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None


class OpsReassignReservationResponse(BaseModel):
    """Phản hồi sau khi Nhân viên/Quản lý đổi bàn hoặc khung giờ thành công."""

    message: str
    old_table_code: str
    new_table_code: str
    old_area_name: str
    new_area_name: str
    old_booking_date: date
    new_booking_date: date
    old_start_time: str
    new_start_time: str
    old_end_time: str
    new_end_time: str
    customer_notified: bool = False
    detail: OpsReservationFullDetailResponse


class OpsCancelReservationRequest(BaseModel):
    """Yêu cầu hủy đơn bởi Nhân viên (theo chính sách) hoặc hủy ngoại lệ bởi Quản lý (US-33)."""

    reason: str | None = Field(
        default=None,
        max_length=500,
        description="Lý do hủy đơn (bắt buộc nhập tối thiểu 3 ký tự để lưu nhật ký).",
    )
    is_exception: bool = Field(
        default=False,
        description="Bật hủy ngoại lệ đơn đã cọc (chỉ Quản lý được phép, bắt buộc kèm lý do).",
    )
    override_refund_percent: int | None = Field(
        default=None,
        ge=0,
        le=100,
        description="Tỷ lệ hoàn cọc ngoại lệ 0–100% (chỉ Quản lý được phép áp dụng).",
    )

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None


class OpsCancelReservationResponse(BaseModel):
    """Phản hồi sau khi Nhân viên/Quản lý hủy đơn đặt chỗ và ghi nhật ký."""

    message: str
    previous_status: ReservationStatus
    new_status: ReservationStatus
    is_exception: bool = False
    table_released: bool = True
    policy_refund_percent: int = 0
    applied_refund_percent: int = 0
    refund_amount: int = 0
    refund_amount_formatted: str = "0 VNĐ"
    retained_amount: int = 0
    retained_amount_formatted: str = "0 VNĐ"
    refund_request: RefundRequestBrief | None = None
    customer_notified: bool = False
    detail: OpsReservationFullDetailResponse
