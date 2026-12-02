"""Pydantic schemas cho phân hệ Xem, tìm kiếm và lọc thực đơn công khai (FR-02 — US-09, US-10)."""

from typing import Literal

from pydantic import BaseModel, Field

PublicDishStatus = Literal["available", "out_of_stock"]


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
