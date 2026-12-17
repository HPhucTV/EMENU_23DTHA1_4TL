"""Pydantic schemas cho phân hệ Quản lý Khu vực và Bàn (FR-04 — US-13)."""

from datetime import date, datetime
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

TableStatus = Literal["active", "inactive"]

TABLE_CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_-]{0,29}$")
AREA_CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_-]{0,19}$")


def _clean_required_text(value: str, *, label: str, max_length: int) -> str:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValueError(f"{label} không được để trống.")
    if len(cleaned) > max_length:
        raise ValueError(f"{label} tối đa {max_length} ký tự.")
    return cleaned


def _clean_area_code(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().upper()
    if not cleaned:
        return None
    if not AREA_CODE_PATTERN.match(cleaned):
        raise ValueError(
            "Mã khu vực chỉ gồm chữ cái không dấu, số, dấu '-' hoặc '_' (tối đa 20 ký tự)."
        )
    return cleaned


def _clean_table_code(value: str) -> str:
    cleaned = value.strip().upper()
    if not cleaned:
        raise ValueError("Mã bàn không được để trống.")
    if not TABLE_CODE_PATTERN.match(cleaned):
        raise ValueError(
            "Mã bàn chỉ gồm chữ cái không dấu, số, dấu '-' hoặc '_' (VD: SV-01, T1-04, VIP-01)."
        )
    return cleaned


# =========================
# Schemas Khu vực (Area)
# =========================


class AreaCreateRequest(BaseModel):
    name: str = Field(..., description="Tên khu vực (VD: Sân vườn, Tầng trệt, Phòng VIP).")
    code: str | None = Field(default=None, description="Mã viết tắt khu vực (VD: SV, T1, VIP).")
    description: str | None = Field(default=None, max_length=1000)
    sort_order: int = Field(default=0, ge=0, le=9999)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _clean_required_text(value, label="Tên khu vực", max_length=100)

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str | None) -> str | None:
        return _clean_area_code(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class AreaUpdateRequest(BaseModel):
    name: str | None = Field(default=None)
    code: str | None = Field(default=None)
    description: str | None = Field(default=None, max_length=1000)
    sort_order: int | None = Field(default=None, ge=0, le=9999)
    is_active: bool | None = Field(default=None)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_required_text(value, label="Tên khu vực", max_length=100)

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str | None) -> str | None:
        return _clean_area_code(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class AreaItem(BaseModel):
    id: int
    code: str | None = None
    name: str
    description: str | None = None
    sort_order: int
    is_active: bool
    active_table_count: int = 0
    total_table_count: int = 0
    total_capacity: int = 0
    future_reservation_count: int = 0
    created_at: datetime
    updated_at: datetime


class AreaListResponse(BaseModel):
    total: int
    active_count: int
    inactive_count: int
    items: list[AreaItem]


class AreaActionResponse(BaseModel):
    message: str
    area: AreaItem


# =========================
# Schemas Bàn ăn (DiningTable)
# =========================


class TableCreateRequest(BaseModel):
    area_id: int = Field(..., ge=1)
    code: str = Field(..., description="Mã bàn duy nhất (VD: SV-01).")
    capacity: int = Field(..., description="Số chỗ ngồi (>= 1).")
    can_combine: bool = Field(
        default=False, description="Đánh dấu bàn có thể ghép cho đoàn đông."
    )
    status: TableStatus = "active"
    pos_x: float | None = Field(default=None, ge=0, le=2000)
    pos_y: float | None = Field(default=None, ge=0, le=2000)

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        return _clean_table_code(value)

    @field_validator("capacity")
    @classmethod
    def validate_capacity(cls, value: int) -> int:
        if value < 1:
            raise ValueError("Sức chứa bàn phải từ 1 chỗ trở lên.")
        if value > 50:
            raise ValueError("Sức chứa một bàn tối đa 50 chỗ.")
        return value


class TableUpdateRequest(BaseModel):
    area_id: int | None = Field(default=None, ge=1)
    code: str | None = Field(default=None)
    capacity: int | None = Field(default=None)
    can_combine: bool | None = Field(default=None)
    status: TableStatus | None = Field(default=None)
    pos_x: float | None = Field(default=None, ge=0, le=2000)
    pos_y: float | None = Field(default=None, ge=0, le=2000)

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_table_code(value)

    @field_validator("capacity")
    @classmethod
    def validate_capacity(cls, value: int | None) -> int | None:
        if value is None:
            return None
        if value < 1:
            raise ValueError("Sức chứa bàn phải từ 1 chỗ trở lên.")
        if value > 50:
            raise ValueError("Sức chứa một bàn tối đa 50 chỗ.")
        return value


class TableItem(BaseModel):
    id: int
    area_id: int
    area_name: str
    area_is_active: bool
    code: str
    capacity: int
    can_combine: bool
    pos_x: float
    pos_y: float
    status: TableStatus
    status_label: Literal["Đang hoạt động", "Ngưng sử dụng"]
    is_deleted: bool
    can_accept_new_orders: bool = Field(
        ...,
        description="False nếu bàn Ngưng sử dụng, đã ẩn hoặc thuộc khu vực ngưng hoạt động.",
    )
    future_reservation_count: int = 0
    has_future_reservations: bool = False
    total_reservation_count: int = 0
    has_any_reservations: bool = False
    created_at: datetime
    updated_at: datetime


class TableListResponse(BaseModel):
    total: int
    active_count: int
    inactive_count: int
    deleted_count: int
    combinable_count: int
    total_active_capacity: int
    items: list[TableItem]


class TableActionResponse(BaseModel):
    message: str
    table: TableItem


class TableBookableCheckResponse(BaseModel):
    table_id: int
    table_code: str
    bookable: bool
    code: str
    message: str


# =========================
# Schemas Sơ đồ bàn trực quan kéo thả — FR-04 (US-14)
# =========================


class TablePositionUpdate(BaseModel):
    """Tọa độ mới (pos_x, pos_y) của một bàn trên sơ đồ khu vực."""

    table_id: int = Field(..., ge=1)
    pos_x: float = Field(..., ge=0, le=2000)
    pos_y: float = Field(..., ge=0, le=2000)


class AreaLayoutUpdateRequest(BaseModel):
    """Lưu đồng loạt vị trí các bàn trong cùng một khu vực sau khi kéo thả."""

    positions: list[TablePositionUpdate] = Field(..., min_length=1, max_length=200)


class AreaLayoutResponse(BaseModel):
    """Phản hồi sơ đồ bàn trực quan của một khu vực."""

    area_id: int
    area_name: str
    area_code: str | None = None
    total_tables: int
    items: list[TableItem]


class AreaLayoutUpdateResponse(BaseModel):
    """Kết quả lưu tọa độ sơ đồ bàn trực quan."""

    message: str
    area_id: int
    area_name: str
    updated_count: int
    items: list[TableItem]


# =========================================
# Xem trạng thái bàn 5 mức theo ngày/giờ — FR-04 (US-23)
# =========================================

TableOperationalStatus = Literal[
    "available",
    "holding",
    "booked",
    "occupied",
    "inactive",
]


class StatusMapTimeSlotOption(BaseModel):
    """Một khung giờ phục vụ (bước 30p, lượt 90p) dùng cho bộ lọc sơ đồ bàn."""

    start_time: str
    end_time: str
    label: str


class TableReservationBrief(BaseModel):
    """Thông tin tóm tắt đơn đặt chỗ đang gắn với bàn tại khung giờ được chọn."""

    id: int
    code: str
    status: str
    status_label: str
    customer_name: str | None = None
    customer_phone: str | None = None
    guest_count: int
    start_time: str
    end_time: str
    start_at: datetime
    end_at: datetime
    hold_expires_at: datetime | None = None
    remaining_hold_seconds: int = 0
    deposit_required: int = 0
    deposit_paid: int = 0
    deposit_status_label: str = ""
    note: str | None = None


class TableStatusCounts(BaseModel):
    """Tổng số bàn theo từng trạng thái vận hành 5 mức."""

    available: int = 0
    holding: int = 0
    booked: int = 0
    occupied: int = 0
    inactive: int = 0


class TableStatusItem(TableItem):
    """Thông tin bàn trên sơ đồ kèm trạng thái vận hành thực tế theo ngày/giờ."""

    operational_status: TableOperationalStatus
    operational_status_label: str
    current_reservation: TableReservationBrief | None = None
    day_reservation_count: int = 0


class TableStatusMapResponse(BaseModel):
    """Phản hồi bản đồ trạng thái 5 mức của bàn theo ngày & khung giờ (FR-04 — US-23)."""

    date: date
    start_time: str
    end_time: str
    start_at: datetime
    end_at: datetime
    serving_duration_minutes: int
    slot_step_minutes: int
    timezone: str = "Asia/Ho_Chi_Minh"
    checked_at: datetime
    area_id: int | None = None
    area_name: str | None = None
    area_code: str | None = None
    total_tables: int
    counts: TableStatusCounts
    time_slots: list[StatusMapTimeSlotOption] = Field(default_factory=list)
    items: list[TableStatusItem] = Field(default_factory=list)
