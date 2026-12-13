"""Pydantic v2 schemas cho Cấu hình Tham số Nghiệp vụ Động (FR-05, FR-07, FR-09, FR-10 — US-20)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ConfigGroupKey = Literal[
    "system",
    "booking",
    "preorder_deposit",
    "cancellation",
    "notifications_noshow",
]
ConfigValueType = Literal["string", "time", "integer", "boolean"]


class BusinessConfigItemRead(BaseModel):
    key: str
    label: str
    group: ConfigGroupKey
    group_label: str
    value: Any
    default_value: Any
    value_type: ConfigValueType
    unit: str | None = None
    description: str
    editable: bool
    min_value: int | None = None
    max_value: int | None = None
    allowed_values: list[int] | None = None
    updated_by: int | None = None
    updated_by_name: str | None = None
    updated_at: datetime | None = None


class BusinessConfigGroupRead(BaseModel):
    group: ConfigGroupKey
    label: str
    description: str
    items: list[BusinessConfigItemRead]


class BusinessConfigListResponse(BaseModel):
    timezone: str
    currency: str
    non_retroactive_notice: str
    values: dict[str, Any]
    items: list[BusinessConfigItemRead]
    groups: list[BusinessConfigGroupRead]


class PublicBookingConfigResponse(BaseModel):
    timezone: str
    currency: str
    opening_hour: str
    closing_hour: str
    slot_step_minutes: int
    serving_duration_minutes: int
    min_advance_hours: int
    max_advance_days: int
    temp_hold_minutes: int
    preorder_edit_cutoff_hours: int
    max_quantity_per_dish: int
    deposit_percent_with_food: int
    deposit_min_per_guest_vnd: int
    refund_full_hours: int
    refund_half_hours: int


class BusinessConfigUpdateRequest(BaseModel):
    """Payload cập nhật tham số nghiệp vụ (chặn khóa lạ & khóa hệ thống bất biến)."""

    model_config = ConfigDict(extra="forbid")

    opening_hour: str | None = None
    closing_hour: str | None = None
    slot_step_minutes: int | None = None
    serving_duration_minutes: int | None = None
    min_advance_hours: int | None = None
    max_advance_days: int | None = None
    temp_hold_minutes: int | None = None
    preorder_edit_cutoff_hours: int | None = None
    max_quantity_per_dish: int | None = None
    deposit_percent_with_food: int | None = None
    deposit_min_per_guest_vnd: int | None = None
    refund_full_hours: int | None = None
    refund_half_hours: int | None = None
    reminder_first_hours: int | None = None
    reminder_second_hours: int | None = None
    sms_reminder_2h_enabled: bool | None = None
    noshow_grace_minutes: int | None = None
    reason: str | None = Field(default=None, max_length=500)


class BusinessConfigResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)


class BusinessConfigUpdateResponse(BaseModel):
    message: str
    updated_keys: list[str]
    config: BusinessConfigListResponse


class ConfigAuditLogRead(BaseModel):
    id: int
    actor_id: int | None
    actor_name: str | None
    action: str
    old_value: dict[str, Any] | None
    new_value: dict[str, Any] | None
    reason: str | None
    created_at: datetime


class ConfigAuditLogListResponse(BaseModel):
    items: list[ConfigAuditLogRead]
    total: int
