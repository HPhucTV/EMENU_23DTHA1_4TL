"""Pydantic schemas cho phân hệ Xem, tìm kiếm, lọc và Quản lý thực đơn (FR-02, FR-03 — US-09..US-11)."""

from datetime import datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

PublicDishStatus = Literal["available", "out_of_stock"]
AdminDishStatus = Literal["available", "out_of_stock", "discontinued"]

ALLOWED_IMAGE_URL_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
DISALLOWED_URL_EXTENSIONS = (
    ".exe",
    ".sh",
    ".bat",
    ".js",
    ".html",
    ".htm",
    ".php",
    ".svg",
    ".gif",
    ".txt",
    ".pdf",
    ".zip",
)


def _validate_clean_name(value: str, *, field_label: str, max_length: int) -> str:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValueError(f"{field_label} không được để trống.")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_label} tối đa {max_length} ký tự.")
    return cleaned


def _validate_optional_image_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > 500:
        raise ValueError("Đường dẫn hình ảnh tối đa 500 ký tự.")

    if cleaned.startswith("/uploads/"):
        path_lower = cleaned.lower().split("?", 1)[0]
        if not path_lower.endswith(ALLOWED_IMAGE_URL_EXTENSIONS):
            raise ValueError(
                "Hình ảnh chỉ chấp nhận định dạng JPG, PNG hoặc WebP."
            )
        return cleaned

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(
            "Đường dẫn hình ảnh không hợp lệ (chỉ chấp nhận http/https hoặc ảnh tải lên hệ thống)."
        )

    path_lower = parsed.path.lower()
    if any(path_lower.endswith(ext) for ext in DISALLOWED_URL_EXTENSIONS):
        raise ValueError(
            "Định dạng hình ảnh không được hỗ trợ. Chỉ chấp nhận JPG, PNG hoặc WebP."
        )
    return cleaned


def _validate_optional_code(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().upper()
    if not cleaned:
        return None
    if len(cleaned) > 30:
        raise ValueError("Mã món tối đa 30 ký tự.")
    return cleaned


def _validate_tags_list(value: list[str] | None) -> list[str]:
    if not value:
        return []
    cleaned: list[str] = []
    seen_lower: set[str] = set()
    for raw in value:
        item = " ".join(str(raw).strip().split())
        if not item:
            continue
        if len(item) > 40:
            raise ValueError("Mỗi nhãn món tối đa 40 ký tự.")
        key = item.lower()
        if key not in seen_lower:
            seen_lower.add(key)
            cleaned.append(item)
    if len(cleaned) > 10:
        raise ValueError("Mỗi món tối đa 10 nhãn.")
    return cleaned


class MenuCategorySummary(BaseModel):
    """Thông tin danh mục thực đơn công khai kèm số lượng món hiển thị."""

    id: int
    name: str
    description: str | None = None
    sort_order: int = 0
    dish_count: int = Field(
        default=0,
        description="Tổng số món hiển thị trên thực đơn khách (Đang bán + Tạm hết).",
    )
    available_count: int = Field(
        default=0,
        description="Số món đang bán (có thể thêm vào đơn).",
    )
    out_of_stock_count: int = Field(
        default=0,
        description="Số món tạm hết (hiển thị nhãn Tạm hết và khóa thêm vào đơn).",
    )


class PublicDishItem(BaseModel):
    """Thông tin món ăn hiển thị cho khách vãng lai & khách hàng (FR-02)."""

    id: int
    code: str | None = None
    category_id: int
    category_name: str
    name: str
    description: str | None = None
    price_vnd: int = Field(..., gt=0, description="Đơn giá nguyên tính bằng VNĐ.")
    price_formatted: str = Field(..., description="Đơn giá định dạng hiển thị VNĐ.")
    currency: Literal["VND"] = "VND"
    image_url: str | None = None
    tags: list[str] = Field(default_factory=list)
    status: PublicDishStatus
    status_label: Literal["Đang bán", "Tạm hết"]
    can_add_to_order: bool = Field(
        ...,
        description="True nếu món đang bán; False nếu món Tạm hết (khóa thêm vào đơn).",
    )


class AppliedMenuFilters(BaseModel):
    """Tổng hợp các bộ lọc thực đơn đang được áp dụng (US-10)."""

    q: str | None = None
    category_id: int | None = None
    min_price: int | None = None
    max_price: int | None = None
    tag: str | None = None
    active_filter_count: int = 0


class PublicMenuCategoriesResponse(BaseModel):
    """Phản hồi danh sách danh mục thực đơn công khai."""

    currency: Literal["VND"] = "VND"
    timezone: str = "Asia/Ho_Chi_Minh"
    total_categories: int
    items: list[MenuCategorySummary]


class PublicMenuResponse(BaseModel):
    """Phản hồi tổng hợp thực đơn công khai có hỗ trợ tìm kiếm & lọc (US-09, US-10)."""

    currency: Literal["VND"] = "VND"
    timezone: str = "Asia/Ho_Chi_Minh"
    selected_category_id: int | None = None
    categories: list[MenuCategorySummary]
    available_tags: list[str] = Field(default_factory=list)
    applied_filters: AppliedMenuFilters = Field(default_factory=AppliedMenuFilters)
    total_dishes: int
    available_dishes: int
    out_of_stock_dishes: int
    items: list[PublicDishItem]


# =========================
# Schemas quản trị FR-03 (US-11)
# =========================


class CategoryCreateRequest(BaseModel):
    """Payload tạo danh mục thực đơn mới (chỉ Quản lý)."""

    name: str = Field(..., description="Tên danh mục (không được rỗng).")
    description: str | None = Field(default=None, max_length=1000)
    sort_order: int = Field(default=0, ge=0, le=9999)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _validate_clean_name(
            value, field_label="Tên danh mục", max_length=120
        )

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CategoryUpdateRequest(BaseModel):
    """Payload cập nhật danh mục thực đơn (chỉ Quản lý)."""

    name: str | None = Field(default=None)
    description: str | None = Field(default=None, max_length=1000)
    sort_order: int | None = Field(default=None, ge=0, le=9999)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_clean_name(
            value, field_label="Tên danh mục", max_length=120
        )

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class AdminCategoryItem(BaseModel):
    """Bản ghi danh mục dành cho màn hình quản trị thực đơn."""

    id: int
    name: str
    description: str | None = None
    sort_order: int
    is_deleted: bool
    active_dish_count: int = 0
    total_dish_count: int = 0
    created_at: datetime
    updated_at: datetime


class AdminCategoryListResponse(BaseModel):
    total: int
    active_count: int
    deleted_count: int
    items: list[AdminCategoryItem]


class AdminCategoryActionResponse(BaseModel):
    message: str
    category: AdminCategoryItem


class DishCreateRequest(BaseModel):
    """Payload thêm món ăn mới (chỉ Quản lý — FR-03 / US-11)."""

    category_id: int = Field(..., ge=1)
    name: str = Field(..., description="Tên món ăn (không được rỗng).")
    code: str | None = Field(default=None)
    description: str | None = Field(default=None, max_length=2000)
    price_vnd: int = Field(..., description="Đơn giá nguyên VNĐ (> 0).")
    image_url: str | None = Field(default=None)
    tags: list[str] = Field(default_factory=list)
    status: AdminDishStatus = "available"

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _validate_clean_name(
            value, field_label="Tên món ăn", max_length=150
        )

    @field_validator("price_vnd")
    @classmethod
    def validate_price(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Giá món phải lớn hơn 0 VNĐ.")
        if value > 100_000_000:
            raise ValueError("Giá món vượt quá giới hạn cho phép.")
        return value

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str | None) -> str | None:
        return _validate_optional_code(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("image_url")
    @classmethod
    def validate_image_url(cls, value: str | None) -> str | None:
        return _validate_optional_image_url(value)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        return _validate_tags_list(value)


class DishUpdateRequest(BaseModel):
    """Payload cập nhật thông tin món ăn (chỉ Quản lý — FR-03 / US-11)."""

    category_id: int | None = Field(default=None, ge=1)
    name: str | None = Field(default=None)
    code: str | None = Field(default=None)
    description: str | None = Field(default=None, max_length=2000)
    price_vnd: int | None = Field(default=None)
    image_url: str | None = Field(default=None)
    tags: list[str] | None = Field(default=None)
    status: AdminDishStatus | None = Field(default=None)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_clean_name(
            value, field_label="Tên món ăn", max_length=150
        )

    @field_validator("price_vnd")
    @classmethod
    def validate_price(cls, value: int | None) -> int | None:
        if value is None:
            return None
        if value <= 0:
            raise ValueError("Giá món phải lớn hơn 0 VNĐ.")
        if value > 100_000_000:
            raise ValueError("Giá món vượt quá giới hạn cho phép.")
        return value

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str | None) -> str | None:
        return _validate_optional_code(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("image_url")
    @classmethod
    def validate_image_url(cls, value: str | None) -> str | None:
        return _validate_optional_image_url(value)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _validate_tags_list(value)


class AdminDishItem(BaseModel):
    """Bản ghi món ăn đầy đủ dành cho màn hình quản trị (FR-03)."""

    id: int
    code: str | None = None
    category_id: int
    category_name: str
    category_is_deleted: bool = False
    name: str
    description: str | None = None
    price_vnd: int
    price_formatted: str
    currency: Literal["VND"] = "VND"
    image_url: str | None = None
    tags: list[str] = Field(default_factory=list)
    status: AdminDishStatus
    status_label: Literal["Đang bán", "Tạm hết", "Ngừng bán"]
    is_deleted: bool
    has_orders: bool = False
    order_item_count: int = 0
    created_at: datetime
    updated_at: datetime


class AdminDishListResponse(BaseModel):
    currency: Literal["VND"] = "VND"
    total: int
    available_count: int
    out_of_stock_count: int
    discontinued_count: int
    deleted_count: int
    items: list[AdminDishItem]


class AdminDishActionResponse(BaseModel):
    message: str
    dish: AdminDishItem


class DishImageUploadResponse(BaseModel):
    message: str
    image_url: str
    filename: str
    content_type: str
    size_bytes: int


# =========================
# Schemas Tình trạng món & Lịch sử giá — FR-03 (US-12)
# =========================


class DishStatusUpdateRequest(BaseModel):
    """Payload đổi nhanh trạng thái bán món (US-12)."""

    status: AdminDishStatus = Field(
        ...,
        description="Trạng thái mới: available (Đang bán) | out_of_stock (Tạm hết) | discontinued (Ngừng bán).",
    )


class DishPriceUpdateRequest(BaseModel):
    """Payload cập nhật nhanh đơn giá món (chỉ Quản lý — tự ghi lịch sử đổi giá)."""

    price_vnd: int = Field(..., description="Đơn giá mới (VNĐ > 0).")

    @field_validator("price_vnd")
    @classmethod
    def validate_price(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Giá món phải lớn hơn 0 VNĐ.")
        if value > 100_000_000:
            raise ValueError("Giá món vượt quá giới hạn cho phép.")
        return value


class DishPriceHistoryItem(BaseModel):
    """Bản ghi lịch sử đổi giá: người sửa, thời điểm, giá cũ, giá mới."""

    id: int
    dish_id: int
    dish_name: str
    dish_code: str | None = None
    old_price_vnd: int
    old_price_formatted: str
    new_price_vnd: int
    new_price_formatted: str
    price_diff_vnd: int
    changed_by_id: int | None = None
    changed_by_name: str
    changed_by_role: str | None = None
    changed_at: datetime


class DishPriceHistoryListResponse(BaseModel):
    currency: Literal["VND"] = "VND"
    total: int
    items: list[DishPriceHistoryItem]


class DishSelectionItemRequest(BaseModel):
    """Một dòng món khách muốn thêm vào đơn mới."""

    dish_id: int = Field(..., ge=1)
    quantity: int = Field(default=1, ge=1, le=20)


class DishSelectionValidateRequest(BaseModel):
    """Kiểm tra danh sách món đặt trước có đủ điều kiện thêm vào đơn mới hay không."""

    items: list[DishSelectionItemRequest] = Field(..., min_length=1, max_length=50)


class UnavailableDishSelectionDetail(BaseModel):
    dish_id: int
    dish_name: str | None = None
    status: str
    reason: str


class DishSelectionValidateResponse(BaseModel):
    valid: bool
    message: str
    subtotal_vnd: int
    subtotal_formatted: str
    currency: Literal["VND"] = "VND"
    unavailable_items: list[UnavailableDishSelectionDetail] = Field(
        default_factory=list
    )
