"""Nghiệp vụ truy xuất, tìm kiếm và lọc thực đơn công khai (FR-02 — US-09, US-10)."""

import unicodedata

from sqlalchemy import case, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.timezone import format_vnd
from app.models.core_models import Category, Dish
from app.schemas.menu_schemas import (
    AppliedMenuFilters,
    MenuCategorySummary,
    PublicDishItem,
    PublicDishStatus,
    PublicMenuCategoriesResponse,
    PublicMenuResponse,
)

# FR-02: Chỉ hiển thị món 'available' (Đang bán) và 'out_of_stock' (Tạm hết).
# Món 'discontinued' (Ngừng bán) và món/danh mục đã xóa mềm bị loại khỏi thực đơn khách.
PUBLIC_VISIBLE_DISH_STATUSES: tuple[PublicDishStatus, ...] = (
    "available",
    "out_of_stock",
)

DISH_STATUS_LABELS: dict[PublicDishStatus, str] = {
    "available": "Đang bán",
    "out_of_stock": "Tạm hết",
}


class MenuResourceNotFoundError(Exception):
    """Ngoại lệ khi danh mục hoặc món không tồn tại / không khả dụng cho khách."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class InvalidMenuFilterError(Exception):
    """Ngoại lệ khi tham số lọc thực đơn không hợp lệ (VD: min_price > max_price)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _normalize_tags(raw_tags: object) -> list[str]:
    if not isinstance(raw_tags, list):
        return []
    return [str(tag).strip() for tag in raw_tags if str(tag).strip()]


def _normalize_search_text(value: str) -> str:
    """Chuẩn hóa chuỗi tiếng Việt về chữ thường không dấu để tìm kiếm thân thiện."""
    lowered = value.strip().lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    without_marks = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    return " ".join(without_marks.split())


def _to_public_dish_item(dish: Dish) -> PublicDishItem:
    status_value: PublicDishStatus = (
        "out_of_stock" if dish.status == "out_of_stock" else "available"
    )
    can_add = status_value == "available"
    status_label = "Đang bán" if can_add else "Tạm hết"
    return PublicDishItem(
        id=dish.id,
        code=dish.code,
        category_id=dish.category_id,
        category_name=dish.category.name if dish.category else "",
        name=dish.name,
        description=dish.description,
        price_vnd=dish.price,
        price_formatted=format_vnd(dish.price),
        currency="VND",
        image_url=dish.image_url,
        tags=_normalize_tags(dish.tags),
        status=status_value,
        status_label=status_label,
        can_add_to_order=can_add,
    )


def _fetch_public_categories_with_counts(db: Session) -> list[MenuCategorySummary]:
    """Lấy toàn bộ danh mục đang hoạt động kèm số lượng món hiển thị công khai."""
    categories = db.scalars(
        select(Category)
        .where(Category.is_deleted.is_(False))
        .order_by(Category.sort_order.asc(), Category.id.asc())
    ).all()

    if not categories:
        return []

    category_ids = [cat.id for cat in categories]
    visible_rows = db.execute(
        select(Dish.category_id, Dish.status).where(
            Dish.category_id.in_(category_ids),
            Dish.is_deleted.is_(False),
            Dish.status.in_(PUBLIC_VISIBLE_DISH_STATUSES),
        )
    ).all()

    counts: dict[int, dict[str, int]] = {
        cat_id: {"available": 0, "out_of_stock": 0} for cat_id in category_ids
    }
    for cat_id, dish_status in visible_rows:
        if cat_id in counts and dish_status in counts[cat_id]:
            counts[cat_id][dish_status] += 1

    summaries: list[MenuCategorySummary] = []
    for cat in categories:
        available_cnt = counts[cat.id]["available"]
        out_of_stock_cnt = counts[cat.id]["out_of_stock"]
        summaries.append(
            MenuCategorySummary(
                id=cat.id,
                name=cat.name,
                description=cat.description,
                sort_order=cat.sort_order,
                dish_count=available_cnt + out_of_stock_cnt,
                available_count=available_cnt,
                out_of_stock_count=out_of_stock_cnt,
            )
        )
    return summaries


def _collect_available_tags(db: Session) -> list[str]:
    """Thu thập toàn bộ nhãn món công khai duy nhất để hiển thị bộ lọc nhãn."""
    raw_tag_lists = db.scalars(
        select(Dish.tags)
        .join(Category, Dish.category_id == Category.id)
        .where(
            Category.is_deleted.is_(False),
            Dish.is_deleted.is_(False),
            Dish.status.in_(PUBLIC_VISIBLE_DISH_STATUSES),
        )
    ).all()

    seen: dict[str, str] = {}
    for raw_tags in raw_tag_lists:
        for tag in _normalize_tags(raw_tags):
            normalized = _normalize_search_text(tag)
            if normalized and normalized not in seen:
                seen[normalized] = tag

    return sorted(seen.values(), key=_normalize_search_text)


def _matches_keyword(dish: Dish, normalized_keyword: str) -> bool:
    searchable_parts = [
        dish.name or "",
        dish.description or "",
        dish.code or "",
        dish.category.name if dish.category else "",
        " ".join(_normalize_tags(dish.tags)),
    ]
    haystack = _normalize_search_text(" ".join(searchable_parts))
    return normalized_keyword in haystack


def _matches_tag(dish: Dish, normalized_tag: str) -> bool:
    dish_tags = _normalize_tags(dish.tags)
    return any(
        _normalize_search_text(existing_tag) == normalized_tag
        for existing_tag in dish_tags
    )


def list_public_categories(db: Session) -> PublicMenuCategoriesResponse:
    """Trả về danh mục thực đơn công khai cho khách vãng lai & khách hàng."""
    categories = _fetch_public_categories_with_counts(db)
    return PublicMenuCategoriesResponse(
        currency="VND",
        timezone=get_settings().timezone,
        total_categories=len(categories),
        items=categories,
    )


def get_public_menu(
    db: Session,
    *,
    q: str | None = None,
    category_id: int | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    tag: str | None = None,
) -> PublicMenuResponse:
    """Trả về danh mục và danh sách món hiển thị công khai kèm tìm kiếm & lọc (US-09, US-10)."""
    categories = _fetch_public_categories_with_counts(db)
    available_tags = _collect_available_tags(db)

    if category_id is not None:
        valid_category_ids = {cat.id for cat in categories}
        if category_id not in valid_category_ids:
            raise MenuResourceNotFoundError(
                code="CATEGORY_NOT_FOUND",
                message="Danh mục thực đơn không tồn tại hoặc đã ngừng hiển thị.",
            )

    if (
        min_price is not None
        and max_price is not None
        and min_price > max_price
    ):
        raise InvalidMenuFilterError(
            code="INVALID_PRICE_RANGE",
            message="Giá tối thiểu không được lớn hơn giá tối đa.",
        )

    cleaned_q = q.strip() if q and q.strip() else None
    cleaned_tag = tag.strip() if tag and tag.strip() else None

    status_priority = case(
        (Dish.status == "available", 0),
        else_=1,
    )
    stmt = (
        select(Dish)
        .join(Category, Dish.category_id == Category.id)
        .options(joinedload(Dish.category))
        .where(
            Category.is_deleted.is_(False),
            Dish.is_deleted.is_(False),
            Dish.status.in_(PUBLIC_VISIBLE_DISH_STATUSES),
        )
    )
    if category_id is not None:
        stmt = stmt.where(Dish.category_id == category_id)
    if min_price is not None:
        stmt = stmt.where(Dish.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)

    stmt = stmt.order_by(
        Category.sort_order.asc(),
        Category.id.asc(),
        status_priority.asc(),
        Dish.id.asc(),
    )

    dishes = db.scalars(stmt).all()

    if cleaned_q is not None:
        normalized_q = _normalize_search_text(cleaned_q)
        dishes = [
            dish for dish in dishes if _matches_keyword(dish, normalized_q)
        ]

    if cleaned_tag is not None:
        normalized_tag = _normalize_search_text(cleaned_tag)
        dishes = [
            dish for dish in dishes if _matches_tag(dish, normalized_tag)
        ]

    items = [_to_public_dish_item(dish) for dish in dishes]
    available_dishes = sum(1 for item in items if item.status == "available")
    out_of_stock_dishes = sum(1 for item in items if item.status == "out_of_stock")

    active_filter_count = sum(
        [
            1 if cleaned_q is not None else 0,
            1 if category_id is not None else 0,
            1 if (min_price is not None or max_price is not None) else 0,
            1 if cleaned_tag is not None else 0,
        ]
    )

    return PublicMenuResponse(
        currency="VND",
        timezone=get_settings().timezone,
        selected_category_id=category_id,
        categories=categories,
        available_tags=available_tags,
        applied_filters=AppliedMenuFilters(
            q=cleaned_q,
            category_id=category_id,
            min_price=min_price,
            max_price=max_price,
            tag=cleaned_tag,
            active_filter_count=active_filter_count,
        ),
        total_dishes=len(items),
        available_dishes=available_dishes,
        out_of_stock_dishes=out_of_stock_dishes,
        items=items,
    )


def get_public_dish_detail(db: Session, *, dish_id: int) -> PublicDishItem:
    """Lấy chi tiết một món ăn công khai (ẩn món đã xóa mềm hoặc ngừng bán)."""
    dish = db.scalar(
        select(Dish)
        .join(Category, Dish.category_id == Category.id)
        .options(joinedload(Dish.category))
        .where(
            Dish.id == dish_id,
            Dish.is_deleted.is_(False),
            Category.is_deleted.is_(False),
            Dish.status.in_(PUBLIC_VISIBLE_DISH_STATUSES),
        )
    )
    if dish is None:
        raise MenuResourceNotFoundError(
            code="DISH_NOT_FOUND",
            message="Món ăn không tồn tại hoặc hiện không còn phục vụ.",
        )
    return _to_public_dish_item(dish)
