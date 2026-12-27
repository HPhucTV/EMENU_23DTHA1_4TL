"""Pydantic schemas cho phân hệ Thông báo Email xác nhận, hủy đơn & trạng thái gửi (FR-10 — US-27)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

NotificationChannel = Literal["email", "sms"]
NotificationEventType = Literal[
    "deposit_confirmed",
    "reservation_cancelled",
    "reservation_updated",
    "reminder_24h",
    "reminder_2h",
    "refund_notice",
]
NotificationStatus = Literal["pending", "sent", "failed", "skipped"]

NOTIFICATION_EVENT_LABELS: dict[str, str] = {
    "deposit_confirmed": "Email xác nhận đặt cọc",
    "reservation_cancelled": "Email xác nhận hủy đặt chỗ",
    "reservation_updated": "Thông báo cập nhật đơn đặt chỗ",
    "reminder_24h": "Nhắc lịch trước 24 giờ",
    "reminder_2h": "Nhắc lịch trước 2 giờ",
    "refund_notice": "Email thông báo yêu cầu hoàn cọc",
}

NOTIFICATION_STATUS_LABELS: dict[str, str] = {
    "pending": "Đang chờ gửi",
    "sent": "Đã gửi",
    "failed": "Gửi thất bại",
    "skipped": "Đã bỏ qua",
}


class NotificationLogItem(BaseModel):
    """Một bản ghi trạng thái gửi thông báo gắn với đơn đặt chỗ."""

    id: int
    reservation_id: int
    reservation_code: str
    channel: NotificationChannel
    recipient: str | None = None
    event_type: NotificationEventType
    event_label: str
    status: NotificationStatus
    status_label: str
    retry_count: int = 0
    max_retries: int = 3
    provider_message_id: str | None = None
    scheduled_at: datetime | None = None
    sent_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime


class ReservationNotificationListResponse(BaseModel):
    """Nhật ký gửi thông báo (Email/SMS) hiển thị trong chi tiết đơn đặt chỗ."""

    reservation_id: int
    reservation_code: str
    total: int
    items: list[NotificationLogItem] = Field(default_factory=list)


class NotificationDispatchResponse(BaseModel):
    """Kết quả một lượt gửi & thử lại các thông báo Email đang chờ trong hàng đợi."""

    processed_count: int = 0
    sent_count: int = 0
    failed_count: int = 0
    skipped_count: int = 0
    checked_at: datetime
    items: list[NotificationLogItem] = Field(default_factory=list)
