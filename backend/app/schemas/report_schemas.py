"""Pydantic schemas cho phân hệ Báo cáo thống kê vận hành dành riêng Quản lý (FR-12 — US-36)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.reservation_schemas import ReservationSource, ReservationStatus

ReportGroupBy = Literal["day", "week", "month"]


class ReportStatusBreakdownItem(BaseModel):
    """Số lượng đơn, tỷ trọng và dòng tiền cọc tương ứng từng trạng thái trong 7 trạng thái."""

    status: ReservationStatus
    status_label: str
    count: int = 0
    percentage: float = 0.0
    deposit_collected_vnd: int = 0
    deposit_collected_formatted: str = "0 VNĐ"
    refund_total_vnd: int = 0
    refund_total_formatted: str = "0 VNĐ"


class ReportSourceBreakdownItem(BaseModel):
    """Phân bổ đơn trong giờ / ngoài giờ làm việc theo từng nguồn đặt (Website, Trợ lý AI, Điện thoại)."""

    source: ReservationSource
    source_label: str
    total_count: int = 0
    in_hours_count: int = 0
    off_hours_count: int = 0
    off_hours_rate_percent: float = 0.0


class ReportPeriodSeriesItem(BaseModel):
    """Một kỳ dữ liệu (theo ngày, tuần hoặc tháng) phục vụ biểu đồ và bảng chi tiết."""

    period_key: str
    period_label: str
    start_date: date
    end_date: date
    total_reservations: int = 0
    confirmed_count: int = 0
    checked_in_count: int = 0
    completed_count: int = 0
    cancelled_count: int = 0
    no_show_count: int = 0
    expired_count: int = 0
    pending_deposit_count: int = 0
    off_hours_count: int = 0
    cancellation_rate_percent: float = 0.0
    no_show_rate_percent: float = 0.0
    deposit_collected_vnd: int = 0
    deposit_collected_formatted: str = "0 VNĐ"
    refund_total_vnd: int = 0
    refund_total_formatted: str = "0 VNĐ"
    net_deposit_vnd: int = 0
    net_deposit_formatted: str = "0 VNĐ"


class ReportSummaryMetrics(BaseModel):
    """Các chỉ số KPI tổng hợp cốt lõi của FR-12 (US-36)."""

    total_reservations: int = 0
    total_guests: int = 0
    completed_count: int = 0
    cancelled_count: int = 0
    cancellation_rate_percent: float = 0.0
    no_show_count: int = 0
    no_show_denominator: int = 0
    no_show_rate_percent: float = 0.0
    deposit_collected_vnd: int = 0
    deposit_collected_formatted: str = "0 VNĐ"
    successful_deposit_count: int = 0
    refund_total_vnd: int = 0
    refund_total_formatted: str = "0 VNĐ"
    refund_completed_vnd: int = 0
    refund_completed_formatted: str = "0 VNĐ"
    refund_pending_vnd: int = 0
    refund_pending_formatted: str = "0 VNĐ"
    refund_count: int = 0
    net_deposit_vnd: int = 0
    net_deposit_formatted: str = "0 VNĐ"
    total_food_preorder_vnd: int = 0
    total_food_preorder_formatted: str = "0 VNĐ"
    off_hours_count: int = 0
    in_hours_count: int = 0
    off_hours_rate_percent: float = 0.0


class OperationalReportResponse(BaseModel):
    """Phản hồi toàn bộ dữ liệu báo cáo đơn, tỷ lệ hủy/không đến, doanh thu cọc & ngoài giờ (US-36)."""

    generated_at: datetime
    timezone: str = "Asia/Ho_Chi_Minh"
    date_from: date
    date_to: date
    days_count: int
    group_by: ReportGroupBy
    area_id: int | None = None
    area_name: str | None = None
    source: ReservationSource | None = None
    opening_hour: str = "10:00"
    closing_hour: str = "22:00"
    has_data: bool = False
    empty_message: str | None = None
    summary: ReportSummaryMetrics
    status_breakdown: list[ReportStatusBreakdownItem] = Field(default_factory=list)
    source_breakdown: list[ReportSourceBreakdownItem] = Field(default_factory=list)
    time_series: list[ReportPeriodSeriesItem] = Field(default_factory=list)
