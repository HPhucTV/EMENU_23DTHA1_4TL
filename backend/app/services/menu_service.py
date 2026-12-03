"""Nghiệp vụ truy xuất, tìm kiếm, lọc và Quản lý thực đơn (FR-02, FR-03 — US-09..US-11)."""

from pathlib import Path
import unicodedata
import uuid

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.timezone import format_vnd
from app.models.core_models import (
    Category,
    Dish,
    DishPriceHistory,
    ReservationAuditLog,
    ReservationItem,
    User,
)
from app.schemas.menu_schemas import (
    AdminCategoryActionResponse,
    AdminCategoryItem,
    AdminCategoryListResponse,
    AdminDishActionResponse,
    AdminDishItem,
    AdminDishListResponse,
    AdminDishStatus,
    AppliedMenuFilters,
    CategoryCreateRequest,
    CategoryUpdateRequest,
    DishCreateRequest,
    DishImageUploadResponse,
    DishPriceHistoryItem,
    DishPriceHistoryListResponse,
    DishSelectionItemRequest,
    DishSelectionValidateResponse,
    DishUpdateRequest,
    MenuCategorySummary,
    PublicDishItem,
    PublicDishStatus,
    PublicMenuCategoriesResponse,
    PublicMenuResponse,
    UnavailableDishSelectionDetail,
)

# FR-02: Chỉ hiển thị món 'available' (Đang bán) và 'out_of_stock' (Tạm hết).
# Món 'discontinued' (Ngừng bán) và món/danh mục đã xóa mềm bị loại khỏi thực đơn khách.
PUBLIC_VISIBLE_DISH_STATUSES: tuple[PublicDishStatus, ...] = (
    "available",
    "out_of_stock",
)

DISH_STATUS_LABELS: dict[AdminDishStatus, str] = {
    "available": "Đang bán",
    "out_of_stock": "Tạm hết",
    "discontinued": "Ngừng bán",
}

ALLOWED_IMAGE_CONTENT_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
ALLOWED_IMAGE_EXTENSIONS: set[str] = {".jpg", ".jpeg", ".png", ".webp"}
MAX_DISH_IMAGE_SIZE_BYTES = 2 * 1024 * 1024  # 2 MB
DEFAULT_DISH_UPLOAD_DIR = (
    Path(__file__).resolve().parents[2] / "uploads" / "dishes"
)


class MenuResourceNotFoundError(Exception):
    """Ngoại lệ khi danh mục hoặc món không tồn tại / không khả dụng."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class InvalidMenuFilterError(Exception):
    """Ngoại lệ khi tham số lọc hoặc dữ liệu đầu vào thực đơn không hợp lệ."""

    def __init__(
        self,
        code: str,
        message: str,
        field_errors: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field_errors = field_errors or {}


class MenuConflictError(Exception):
    """Ngoại lệ xung đột nghiệp vụ (trùng tên/mã hoặc chặn xóa/đặt món không khả dụng)."""

    def __init__(
        self,
        code: str,
        message: str,
        field_errors: dict[str, str] | None = None,
        extra: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field_errors = field_errors or {}
        self.extra = extra or {}


class MenuPermissionError(Exception):
    """Ngoại lệ khi Nhân viên thao tác trạng thái/nghiệp vụ chỉ dành cho Quản lý (403)."""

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


def _detect_image_format(content: bytes) -> tuple[str, str] | None:
    """Kiểm tra magic bytes thực tế để xác thực định dạng JPEG, PNG hoặc WebP."""
    if len(content) >= 3 and content[:3] == b"\xff\xd8\xff":
        return ("image/jpeg", ".jpg")
    if len(content) >= 8 and content[:8] == b"\x89PNG\r\n\x1a\n":
        return ("image/png", ".png")
    if (
        len(content) >= 12
        and content[:4] == b"RIFF"
        and content[8:12] == b"WEBP"
    ):
        return ("image/webp", ".webp")
    return None


def validate_and_save_dish_image(
    *,
    filename: str | None,
    content_type: str | None,
    content: bytes,
    upload_dir: Path | None = None,
) -> DishImageUploadResponse:
    """Kiểm tra định dạng (JPG/PNG/WebP), dung lượng (<= 2 MB) và lưu ảnh món ăn."""
    if not content:
        raise InvalidMenuFilterError(
            code="EMPTY_IMAGE_FILE",
            message="Tệp hình ảnh trống. Vui lòng chọn ảnh hợp lệ.",
            field_errors={"image": "Tệp hình ảnh trống."},
        )

    if len(content) > MAX_DISH_IMAGE_SIZE_BYTES:
        raise InvalidMenuFilterError(
            code="IMAGE_TOO_LARGE",
            message="Dung lượng hình ảnh vượt quá giới hạn tối đa 2 MB.",
            field_errors={
                "image": "Dung lượng hình ảnh vượt quá giới hạn 2 MB."
            },
        )

    detected = _detect_image_format(content)
    if detected is None:
        raise InvalidMenuFilterError(
            code="INVALID_IMAGE_FORMAT",
            message="Hình ảnh không đúng định dạng. Chỉ chấp nhận JPG, PNG hoặc WebP.",
            field_errors={
                "image": "Chỉ chấp nhận hình ảnh định dạng JPG, PNG hoặc WebP."
            },
        )

    detected_mime, ext = detected

    if content_type:
        normalized_ct = content_type.split(";", 1)[0].strip().lower()
        if normalized_ct not in ALLOWED_IMAGE_CONTENT_TYPES:
            raise InvalidMenuFilterError(
                code="INVALID_IMAGE_FORMAT",
                message="Hình ảnh không đúng định dạng. Chỉ chấp nhận JPG, PNG hoặc WebP.",
                field_errors={
                    "image": "Chỉ chấp nhận hình ảnh định dạng JPG, PNG hoặc WebP."
                },
            )

    if filename:
        suffix = Path(filename).suffix.lower()
        if suffix and suffix not in ALLOWED_IMAGE_EXTENSIONS:
            raise InvalidMenuFilterError(
                code="INVALID_IMAGE_FORMAT",
                message="Đuôi tệp hình ảnh không hợp lệ. Chỉ chấp nhận .jpg, .jpeg, .png hoặc .webp.",
                field_errors={
                    "image": "Đuôi tệp phải là .jpg, .jpeg, .png hoặc .webp."
                },
            )

    target_dir = upload_dir or DEFAULT_DISH_UPLOAD_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"dish_{uuid.uuid4().hex[:16]}{ext}"
    (target_dir / stored_filename).write_bytes(content)

    return DishImageUploadResponse(
        message="Tải lên hình ảnh món ăn thành công.",
        image_url=f"/uploads/dishes/{stored_filename}",
        filename=stored_filename,
        content_type=detected_mime,
        size_bytes=len(content),
    )


def _record_menu_audit_log(
    db: Session,
    *,
    actor: User,
    action: str,
    old_value: dict | None = None,
    new_value: dict | None = None,
) -> None:
    db.add(
        ReservationAuditLog(
            reservation_id=None,
            actor_id=actor.id,
            action=action,
            old_value=old_value,
            new_value=new_value,
        )
    )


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


def _to_admin_dish_item(dish: Dish, *, order_item_count: int = 0) -> AdminDishItem:
    status_value: AdminDishStatus = (
        dish.status
        if dish.status in ("available", "out_of_stock", "discontinued")
        else "available"
    )
    status_label = DISH_STATUS_LABELS[status_value]
    return AdminDishItem(
        id=dish.id,
        code=dish.code,
        category_id=dish.category_id,
        category_name=dish.category.name if dish.category else "",
        category_is_deleted=bool(dish.category.is_deleted)
        if dish.category
        else False,
        name=dish.name,
        description=dish.description,
        price_vnd=dish.price,
        price_formatted=format_vnd(dish.price),
        currency="VND",
        image_url=dish.image_url,
        tags=_normalize_tags(dish.tags),
        status=status_value,
        status_label=status_label,  # type: ignore[arg-type]
        is_deleted=dish.is_deleted,
        has_orders=order_item_count > 0,
        order_item_count=order_item_count,
        created_at=dish.created_at,
        updated_at=dish.updated_at,
    )


def _to_admin_category_item(
    category: Category,
    *,
    active_dish_count: int = 0,
    total_dish_count: int = 0,
) -> AdminCategoryItem:
    return AdminCategoryItem(
        id=category.id,
        name=category.name,
        description=category.description,
        sort_order=category.sort_order,
        is_deleted=category.is_deleted,
        active_dish_count=active_dish_count,
        total_dish_count=total_dish_count,
        created_at=category.created_at,
        updated_at=category.updated_at,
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


# ==================================================
# Nghiệp vụ Quản trị Danh mục & Món ăn — FR-03 (US-11)
# ==================================================


def _get_category_dish_counts(db: Session) -> dict[int, tuple[int, int]]:
    rows = db.execute(
        select(Dish.category_id, Dish.is_deleted)
    ).all()
    counts: dict[int, list[int]] = {}
    for cat_id, is_del in rows:
        bucket = counts.setdefault(cat_id, [0, 0])
        bucket[1] += 1  # total
        if not is_del:
            bucket[0] += 1  # active
    return {k: (v[0], v[1]) for k, v in counts.items()}


def _get_dish_order_counts(db: Session) -> dict[int, int]:
    rows = db.execute(
        select(ReservationItem.dish_id, func.count(ReservationItem.id)).group_by(
            ReservationItem.dish_id
        )
    ).all()
    return {int(dish_id): int(cnt) for dish_id, cnt in rows}


def _check_duplicate_category_name(
    db: Session, *, name: str, exclude_id: int | None = None
) -> None:
    target_norm = _normalize_search_text(name)
    active_categories = db.scalars(
        select(Category).where(Category.is_deleted.is_(False))
    ).all()
    for cat in active_categories:
        if exclude_id is not None and cat.id == exclude_id:
            continue
        if _normalize_search_text(cat.name) == target_norm:
            raise MenuConflictError(
                code="DUPLICATE_CATEGORY_NAME",
                message=f"Danh mục '{name}' đã tồn tại trong thực đơn.",
                field_errors={
                    "name": f"Tên danh mục '{name}' đã tồn tại."
                },
            )


def list_admin_categories(
    db: Session, *, include_deleted: bool = True
) -> AdminCategoryListResponse:
    stmt = select(Category).order_by(
        Category.is_deleted.asc(),
        Category.sort_order.asc(),
        Category.id.asc(),
    )
    if not include_deleted:
        stmt = stmt.where(Category.is_deleted.is_(False))

    categories = db.scalars(stmt).all()
    dish_counts = _get_category_dish_counts(db)

    items = [
        _to_admin_category_item(
            cat,
            active_dish_count=dish_counts.get(cat.id, (0, 0))[0],
            total_dish_count=dish_counts.get(cat.id, (0, 0))[1],
        )
        for cat in categories
    ]
    active_count = sum(1 for item in items if not item.is_deleted)
    deleted_count = sum(1 for item in items if item.is_deleted)

    return AdminCategoryListResponse(
        total=len(items),
        active_count=active_count,
        deleted_count=deleted_count,
        items=items,
    )


def create_category(
    db: Session, *, manager: User, payload: CategoryCreateRequest
) -> AdminCategoryActionResponse:
    _check_duplicate_category_name(db, name=payload.name)

    category = Category(
        name=payload.name,
        description=payload.description,
        sort_order=payload.sort_order,
        is_deleted=False,
    )
    db.add(category)
    db.flush()

    _record_menu_audit_log(
        db,
        actor=manager,
        action="menu_category_created",
        new_value={
            "category_id": category.id,
            "name": category.name,
            "sort_order": category.sort_order,
        },
    )
    db.commit()
    db.refresh(category)

    return AdminCategoryActionResponse(
        message=f"Đã thêm danh mục '{category.name}' thành công.",
        category=_to_admin_category_item(category),
    )


def update_category(
    db: Session,
    *,
    manager: User,
    category_id: int,
    payload: CategoryUpdateRequest,
) -> AdminCategoryActionResponse:
    category = db.get(Category, category_id)
    if category is None:
        raise MenuResourceNotFoundError(
            code="CATEGORY_NOT_FOUND",
            message="Không tìm thấy danh mục cần cập nhật.",
        )

    old_snapshot = {
        "name": category.name,
        "description": category.description,
        "sort_order": category.sort_order,
    }

    fields_set = payload.model_fields_set
    if "name" in fields_set and payload.name is not None:
        _check_duplicate_category_name(
            db, name=payload.name, exclude_id=category.id
        )
        category.name = payload.name
    if "description" in fields_set:
        category.description = payload.description
    if "sort_order" in fields_set and payload.sort_order is not None:
        category.sort_order = payload.sort_order

    _record_menu_audit_log(
        db,
        actor=manager,
        action="menu_category_updated",
        old_value=old_snapshot,
        new_value={
            "category_id": category.id,
            "name": category.name,
            "description": category.description,
            "sort_order": category.sort_order,
        },
    )
    db.commit()
    db.refresh(category)

    dish_counts = _get_category_dish_counts(db)
    active_cnt, total_cnt = dish_counts.get(category.id, (0, 0))
    return AdminCategoryActionResponse(
        message=f"Đã cập nhật danh mục '{category.name}'.",
        category=_to_admin_category_item(
            category,
            active_dish_count=active_cnt,
            total_dish_count=total_cnt,
        ),
    )


def soft_delete_category(
    db: Session, *, manager: User, category_id: int
) -> AdminCategoryActionResponse:
    category = db.get(Category, category_id)
    if category is None:
        raise MenuResourceNotFoundError(
            code="CATEGORY_NOT_FOUND",
            message="Không tìm thấy danh mục cần ẩn.",
        )

    if category.is_deleted:
        raise MenuConflictError(
            code="CATEGORY_ALREADY_DELETED",
            message="Danh mục này đã ở trạng thái ẩn.",
        )

    ordered_dish_count = db.scalar(
        select(func.count(ReservationItem.id))
        .join(Dish, ReservationItem.dish_id == Dish.id)
        .where(Dish.category_id == category.id)
    )
    if ordered_dish_count and ordered_dish_count > 0:
        raise MenuConflictError(
            code="CATEGORY_HAS_ORDERED_DISHES",
            message=(
                "Không thể ẩn danh mục vì có món đã phát sinh đơn đặt chỗ. "
                "Vui lòng chuyển món sang danh mục khác hoặc chuyển món sang Ngừng bán."
            ),
        )

    active_dishes_in_cat = db.scalar(
        select(func.count(Dish.id)).where(
            Dish.category_id == category.id,
            Dish.is_deleted.is_(False),
        )
    )
    if active_dishes_in_cat and active_dishes_in_cat > 0:
        raise MenuConflictError(
            code="CATEGORY_HAS_ACTIVE_DISHES",
            message=(
                f"Danh mục đang chứa {active_dishes_in_cat} món hoạt động. "
                "Vui lòng chuyển hoặc ẩn các món trong danh mục trước."
            ),
        )

    category.is_deleted = True
    _record_menu_audit_log(
        db,
        actor=manager,
        action="menu_category_soft_deleted",
        old_value={"category_id": category.id, "is_deleted": False},
        new_value={"category_id": category.id, "is_deleted": True},
    )
    db.commit()
    db.refresh(category)

    dish_counts = _get_category_dish_counts(db)
    active_cnt, total_cnt = dish_counts.get(category.id, (0, 0))
    return AdminCategoryActionResponse(
        message=f"Đã ẩn (xóa mềm) danh mục '{category.name}'.",
        category=_to_admin_category_item(
            category,
            active_dish_count=active_cnt,
            total_dish_count=total_cnt,
        ),
    )


def restore_category(
    db: Session, *, manager: User, category_id: int
) -> AdminCategoryActionResponse:
    category = db.get(Category, category_id)
    if category is None:
        raise MenuResourceNotFoundError(
            code="CATEGORY_NOT_FOUND",
            message="Không tìm thấy danh mục cần khôi phục.",
        )

    if not category.is_deleted:
        raise MenuConflictError(
            code="CATEGORY_NOT_DELETED",
            message="Danh mục này đang hiển thị bình thường.",
        )

    _check_duplicate_category_name(db, name=category.name, exclude_id=category.id)
    category.is_deleted = False
    _record_menu_audit_log(
        db,
        actor=manager,
        action="menu_category_restored",
        old_value={"category_id": category.id, "is_deleted": True},
        new_value={"category_id": category.id, "is_deleted": False},
    )
    db.commit()
    db.refresh(category)

    dish_counts = _get_category_dish_counts(db)
    active_cnt, total_cnt = dish_counts.get(category.id, (0, 0))
    return AdminCategoryActionResponse(
        message=f"Đã khôi phục danh mục '{category.name}'.",
        category=_to_admin_category_item(
            category,
            active_dish_count=active_cnt,
            total_dish_count=total_cnt,
        ),
    )


def list_admin_dishes(
    db: Session,
    *,
    q: str | None = None,
    category_id: int | None = None,
    status_filter: str | None = None,
    include_deleted: bool = False,
) -> AdminDishListResponse:
    stmt = (
        select(Dish)
        .join(Category, Dish.category_id == Category.id)
        .options(joinedload(Dish.category))
        .order_by(
            Dish.is_deleted.asc(),
            Category.sort_order.asc(),
            Dish.id.desc(),
        )
    )
    if not include_deleted:
        stmt = stmt.where(Dish.is_deleted.is_(False))
    if category_id is not None:
        stmt = stmt.where(Dish.category_id == category_id)
    if status_filter in ("available", "out_of_stock", "discontinued"):
        stmt = stmt.where(Dish.status == status_filter)

    dishes = db.scalars(stmt).all()
    if q and q.strip():
        normalized_q = _normalize_search_text(q)
        dishes = [d for d in dishes if _matches_keyword(d, normalized_q)]

    order_counts = _get_dish_order_counts(db)
    items = [
        _to_admin_dish_item(d, order_item_count=order_counts.get(d.id, 0))
        for d in dishes
    ]

    return AdminDishListResponse(
        currency="VND",
        total=len(items),
        available_count=sum(
            1 for i in items if not i.is_deleted and i.status == "available"
        ),
        out_of_stock_count=sum(
            1 for i in items if not i.is_deleted and i.status == "out_of_stock"
        ),
        discontinued_count=sum(
            1 for i in items if not i.is_deleted and i.status == "discontinued"
        ),
        deleted_count=sum(1 for i in items if i.is_deleted),
        items=items,
    )


def _check_duplicate_dish_code(
    db: Session, *, code: str | None, exclude_id: int | None = None
) -> None:
    if not code:
        return
    stmt = select(Dish).where(func.upper(Dish.code) == code.upper())
    if exclude_id is not None:
        stmt = stmt.where(Dish.id != exclude_id)
    existing = db.scalar(stmt)
    if existing is not None:
        raise MenuConflictError(
            code="DUPLICATE_DISH_CODE",
            message=f"Mã món '{code}' đã được sử dụng cho món '{existing.name}'.",
            field_errors={"code": f"Mã món '{code}' đã tồn tại."},
        )


def create_dish(
    db: Session, *, manager: User, payload: DishCreateRequest
) -> AdminDishActionResponse:
    category = db.scalar(
        select(Category).where(
            Category.id == payload.category_id,
            Category.is_deleted.is_(False),
        )
    )
    if category is None:
        raise InvalidMenuFilterError(
            code="INVALID_CATEGORY",
            message="Danh mục đã chọn không tồn tại hoặc đang bị ẩn.",
            field_errors={"category_id": "Vui lòng chọn danh mục hợp lệ."},
        )

    _check_duplicate_dish_code(db, code=payload.code)

    dish = Dish(
        category_id=category.id,
        code=payload.code,
        name=payload.name,
        description=payload.description,
        price=payload.price_vnd,
        image_url=payload.image_url,
        tags=list(payload.tags),
        status=payload.status,
        is_deleted=False,
    )
    db.add(dish)
    db.flush()

    _record_menu_audit_log(
        db,
        actor=manager,
        action="menu_dish_created",
        new_value={
            "dish_id": dish.id,
            "name": dish.name,
            "price_vnd": dish.price,
            "category_id": dish.category_id,
            "status": dish.status,
        },
    )
    db.commit()

    refreshed = db.scalar(
        select(Dish).options(joinedload(Dish.category)).where(Dish.id == dish.id)
    )
    assert refreshed is not None
    return AdminDishActionResponse(
        message=f"Đã thêm món '{refreshed.name}' vào thực đơn.",
        dish=_to_admin_dish_item(refreshed, order_item_count=0),
    )


def update_dish(
    db: Session,
    *,
    manager: User,
    dish_id: int,
    payload: DishUpdateRequest,
) -> AdminDishActionResponse:
    dish = db.scalar(
        select(Dish).options(joinedload(Dish.category)).where(Dish.id == dish_id)
    )
    if dish is None:
        raise MenuResourceNotFoundError(
            code="DISH_NOT_FOUND",
            message="Không tìm thấy món ăn cần cập nhật.",
        )

    old_snapshot = {
        "category_id": dish.category_id,
        "code": dish.code,
        "name": dish.name,
        "price_vnd": dish.price,
        "status": dish.status,
        "image_url": dish.image_url,
    }

    fields_set = payload.model_fields_set
    if "category_id" in fields_set and payload.category_id is not None:
        target_cat = db.scalar(
            select(Category).where(
                Category.id == payload.category_id,
                Category.is_deleted.is_(False),
            )
        )
        if target_cat is None:
            raise InvalidMenuFilterError(
                code="INVALID_CATEGORY",
                message="Danh mục đích không tồn tại hoặc đang bị ẩn.",
                field_errors={"category_id": "Vui lòng chọn danh mục hợp lệ."},
            )
        dish.category_id = target_cat.id

    if "code" in fields_set:
        _check_duplicate_dish_code(db, code=payload.code, exclude_id=dish.id)
        dish.code = payload.code

    if "name" in fields_set and payload.name is not None:
        dish.name = payload.name

    if "description" in fields_set:
        dish.description = payload.description

    if "image_url" in fields_set:
        dish.image_url = payload.image_url

    if "tags" in fields_set and payload.tags is not None:
        dish.tags = list(payload.tags)

    if "status" in fields_set and payload.status is not None:
        dish.status = payload.status

    if "price_vnd" in fields_set and payload.price_vnd is not None:
        if payload.price_vnd != dish.price:
            db.add(
                DishPriceHistory(
                    dish_id=dish.id,
                    old_price=dish.price,
                    new_price=payload.price_vnd,
                    changed_by=manager.id,
                )
            )
            dish.price = payload.price_vnd

    _record_menu_audit_log(
        db,
        actor=manager,
        action="menu_dish_updated",
        old_value=old_snapshot,
        new_value={
            "dish_id": dish.id,
            "category_id": dish.category_id,
            "code": dish.code,
            "name": dish.name,
            "price_vnd": dish.price,
            "status": dish.status,
            "image_url": dish.image_url,
        },
    )
    db.commit()

    refreshed = db.scalar(
        select(Dish).options(joinedload(Dish.category)).where(Dish.id == dish.id)
    )
    assert refreshed is not None
    order_count = int(
        db.scalar(
            select(func.count(ReservationItem.id)).where(
                ReservationItem.dish_id == dish.id
            )
        )
        or 0
    )
    return AdminDishActionResponse(
        message=f"Đã cập nhật món '{refreshed.name}'.",
        dish=_to_admin_dish_item(refreshed, order_item_count=order_count),
    )


def soft_delete_dish(
    db: Session, *, manager: User, dish_id: int
) -> AdminDishActionResponse:
    dish = db.scalar(
        select(Dish).options(joinedload(Dish.category)).where(Dish.id == dish_id)
    )
    if dish is None:
        raise MenuResourceNotFoundError(
            code="DISH_NOT_FOUND",
            message="Không tìm thấy món ăn cần ẩn.",
        )

    if dish.is_deleted:
        raise MenuConflictError(
            code="DISH_ALREADY_DELETED",
            message="Món ăn này đã ở trạng thái ẩn.",
        )

    order_count = int(
        db.scalar(
            select(func.count(ReservationItem.id)).where(
                ReservationItem.dish_id == dish.id
            )
        )
        or 0
    )
    if order_count > 0:
        raise MenuConflictError(
            code="DISH_HAS_ORDERS",
            message=(
                "Món ăn đã phát sinh đơn đặt chỗ nên không thể xóa. "
                "Vui lòng chuyển trạng thái sang Ngừng bán để ẩn khỏi thực đơn khách."
            ),
        )

    dish.is_deleted = True
    _record_menu_audit_log(
        db,
        actor=manager,
        action="menu_dish_soft_deleted",
        old_value={"dish_id": dish.id, "name": dish.name, "is_deleted": False},
        new_value={"dish_id": dish.id, "name": dish.name, "is_deleted": True},
    )
    db.commit()
    db.refresh(dish)

    return AdminDishActionResponse(
        message=f"Đã ẩn (xóa mềm) món '{dish.name}' khỏi thực đơn.",
        dish=_to_admin_dish_item(dish, order_item_count=0),
    )


def restore_dish(
    db: Session, *, manager: User, dish_id: int
) -> AdminDishActionResponse:
    dish = db.scalar(
        select(Dish).options(joinedload(Dish.category)).where(Dish.id == dish_id)
    )
    if dish is None:
        raise MenuResourceNotFoundError(
            code="DISH_NOT_FOUND",
            message="Không tìm thấy món ăn cần khôi phục.",
        )

    if not dish.is_deleted:
        raise MenuConflictError(
            code="DISH_NOT_DELETED",
            message="Món ăn này đang hiển thị bình thường.",
        )

    if dish.category is not None and dish.category.is_deleted:
        raise MenuConflictError(
            code="PARENT_CATEGORY_DELETED",
            message="Danh mục của món đang bị ẩn. Vui lòng khôi phục danh mục trước.",
        )

    dish.is_deleted = False
    _record_menu_audit_log(
        db,
        actor=manager,
        action="menu_dish_restored",
        old_value={"dish_id": dish.id, "name": dish.name, "is_deleted": True},
        new_value={"dish_id": dish.id, "name": dish.name, "is_deleted": False},
    )
    db.commit()
    db.refresh(dish)

    order_count = int(
        db.scalar(
            select(func.count(ReservationItem.id)).where(
                ReservationItem.dish_id == dish.id
            )
        )
        or 0
    )
    return AdminDishActionResponse(
        message=f"Đã khôi phục món '{dish.name}' về thực đơn.",
        dish=_to_admin_dish_item(dish, order_item_count=order_count),
    )


# ==================================================
# Tình trạng món, Lịch sử giá & Chặn món hết/ngừng bán — FR-03 (US-12)
# ==================================================


def update_dish_status(
    db: Session,
    *,
    actor: User,
    dish_id: int,
    new_status: AdminDishStatus,
) -> AdminDishActionResponse:
    """Cập nhật tình trạng món: Quản lý đổi 3 trạng thái; Nhân viên chỉ đổi Đang bán <-> Tạm hết."""
    dish = db.scalar(
        select(Dish).options(joinedload(Dish.category)).where(Dish.id == dish_id)
    )
    if dish is None:
        raise MenuResourceNotFoundError(
            code="DISH_NOT_FOUND",
            message="Không tìm thấy món ăn cần cập nhật tình trạng.",
        )

    if dish.is_deleted:
        raise MenuConflictError(
            code="DISH_ALREADY_DELETED",
            message="Món ăn đang bị ẩn (xóa mềm). Vui lòng khôi phục trước khi đổi tình trạng.",
        )

    if actor.role == "staff" and (
        new_status == "discontinued" or dish.status == "discontinued"
    ):
        _record_menu_audit_log(
            db,
            actor=actor,
            action="rbac_access_denied",
            old_value={"dish_id": dish.id, "status": dish.status},
            new_value={
                "dish_id": dish.id,
                "attempted_status": new_status,
                "user_role": actor.role,
                "allowed_roles": ["manager"],
            },
        )
        db.commit()
        raise MenuPermissionError(
            code="STAFF_STATUS_FORBIDDEN",
            message=(
                "Nhân viên chỉ được chuyển trạng thái giữa Đang bán và Tạm hết. "
                "Trạng thái Ngừng bán chỉ dành cho Quản lý."
            ),
        )

    old_status = dish.status
    dish.status = new_status
    _record_menu_audit_log(
        db,
        actor=actor,
        action="menu_dish_status_updated",
        old_value={
            "dish_id": dish.id,
            "name": dish.name,
            "status": old_status,
        },
        new_value={
            "dish_id": dish.id,
            "name": dish.name,
            "status": new_status,
            "actor_role": actor.role,
        },
    )
    db.commit()
    db.refresh(dish)

    order_count = int(
        db.scalar(
            select(func.count(ReservationItem.id)).where(
                ReservationItem.dish_id == dish.id
            )
        )
        or 0
    )
    return AdminDishActionResponse(
        message=(
            f"Đã cập nhật tình trạng món '{dish.name}' thành "
            f"'{DISH_STATUS_LABELS[new_status]}'."
        ),
        dish=_to_admin_dish_item(dish, order_item_count=order_count),
    )


def update_dish_price(
    db: Session,
    *,
    manager: User,
    dish_id: int,
    new_price_vnd: int,
) -> AdminDishActionResponse:
    """Quản lý cập nhật nhanh giá món và tự động lưu bản ghi lịch sử đổi giá."""
    dish = db.scalar(
        select(Dish).options(joinedload(Dish.category)).where(Dish.id == dish_id)
    )
    if dish is None:
        raise MenuResourceNotFoundError(
            code="DISH_NOT_FOUND",
            message="Không tìm thấy món ăn cần cập nhật giá.",
        )

    old_price = dish.price
    if new_price_vnd != old_price:
        db.add(
            DishPriceHistory(
                dish_id=dish.id,
                old_price=old_price,
                new_price=new_price_vnd,
                changed_by=manager.id,
            )
        )
        dish.price = new_price_vnd
        _record_menu_audit_log(
            db,
            actor=manager,
            action="menu_dish_price_updated",
            old_value={
                "dish_id": dish.id,
                "name": dish.name,
                "price_vnd": old_price,
            },
            new_value={
                "dish_id": dish.id,
                "name": dish.name,
                "price_vnd": new_price_vnd,
            },
        )
        db.commit()
        db.refresh(dish)
        msg = (
            f"Đã cập nhật giá món '{dish.name}' từ {format_vnd(old_price)} "
            f"thành {format_vnd(new_price_vnd)} và lưu lịch sử đổi giá."
        )
    else:
        msg = f"Giá món '{dish.name}' giữ nguyên {format_vnd(old_price)}."

    order_count = int(
        db.scalar(
            select(func.count(ReservationItem.id)).where(
                ReservationItem.dish_id == dish.id
            )
        )
        or 0
    )
    return AdminDishActionResponse(
        message=msg,
        dish=_to_admin_dish_item(dish, order_item_count=order_count),
    )


def list_dish_price_history(
    db: Session,
    *,
    dish_id: int | None = None,
    limit: int = 50,
) -> DishPriceHistoryListResponse:
    """Truy vấn lịch sử đổi giá kèm thông tin người sửa, thời điểm, giá cũ và giá mới."""
    if dish_id is not None:
        existing_dish = db.get(Dish, dish_id)
        if existing_dish is None:
            raise MenuResourceNotFoundError(
                code="DISH_NOT_FOUND",
                message="Không tìm thấy món ăn cần tra cứu lịch sử giá.",
            )

    stmt = (
        select(
            DishPriceHistory,
            Dish.name,
            Dish.code,
            User.full_name,
            User.role,
        )
        .join(Dish, DishPriceHistory.dish_id == Dish.id)
        .outerjoin(User, DishPriceHistory.changed_by == User.id)
        .order_by(DishPriceHistory.changed_at.desc(), DishPriceHistory.id.desc())
        .limit(limit)
    )
    if dish_id is not None:
        stmt = stmt.where(DishPriceHistory.dish_id == dish_id)

    rows = db.execute(stmt).all()
    items: list[DishPriceHistoryItem] = []
    for history, dish_name, dish_code, actor_name, actor_role in rows:
        items.append(
            DishPriceHistoryItem(
                id=history.id,
                dish_id=history.dish_id,
                dish_name=dish_name,
                dish_code=dish_code,
                old_price_vnd=history.old_price,
                old_price_formatted=format_vnd(history.old_price),
                new_price_vnd=history.new_price,
                new_price_formatted=format_vnd(history.new_price),
                price_diff_vnd=history.new_price - history.old_price,
                changed_by_id=history.changed_by,
                changed_by_name=actor_name or "Hệ thống",
                changed_by_role=actor_role,
                changed_at=history.changed_at,
            )
        )

    return DishPriceHistoryListResponse(
        currency="VND",
        total=len(items),
        items=items,
    )


def validate_dishes_for_order(
    db: Session,
    *,
    items: list[DishSelectionItemRequest],
) -> DishSelectionValidateResponse:
    """Kiểm tra danh sách món đặt trước: chặn mọi món Tạm hết, Ngừng bán hoặc đã ẩn."""
    dish_ids = list({item.dish_id for item in items})
    dishes = db.scalars(
        select(Dish)
        .options(joinedload(Dish.category))
        .where(Dish.id.in_(dish_ids))
    ).all()
    dishes_by_id = {dish.id: dish for dish in dishes}

    unavailable: list[UnavailableDishSelectionDetail] = []
    subtotal_vnd = 0

    for requested in items:
        dish = dishes_by_id.get(requested.dish_id)
        if dish is None or dish.is_deleted or (
            dish.category is not None and dish.category.is_deleted
        ):
            unavailable.append(
                UnavailableDishSelectionDetail(
                    dish_id=requested.dish_id,
                    dish_name=dish.name if dish else None,
                    status="deleted",
                    reason="Món ăn không tồn tại hoặc đã bị ẩn khỏi thực đơn.",
                )
            )
            continue

        if dish.status == "out_of_stock":
            unavailable.append(
                UnavailableDishSelectionDetail(
                    dish_id=dish.id,
                    dish_name=dish.name,
                    status="out_of_stock",
                    reason=f"Món '{dish.name}' hiện đang Tạm hết, không thể thêm vào đơn mới.",
                )
            )
            continue

        if dish.status == "discontinued":
            unavailable.append(
                UnavailableDishSelectionDetail(
                    dish_id=dish.id,
                    dish_name=dish.name,
                    status="discontinued",
                    reason=f"Món '{dish.name}' đã Ngừng bán, không thể thêm vào đơn mới.",
                )
            )
            continue

        subtotal_vnd += dish.price * requested.quantity

    if unavailable:
        raise MenuConflictError(
            code="DISH_UNAVAILABLE_FOR_ORDER",
            message=(
                "Có món Tạm hết, Ngừng bán hoặc không còn phục vụ nên không thể thêm vào đơn mới."
            ),
            extra={
                "unavailable_items": [item.model_dump() for item in unavailable]
            },
        )

    return DishSelectionValidateResponse(
        valid=True,
        message="Tất cả món đã chọn đều đang bán và hợp lệ cho đơn mới.",
        subtotal_vnd=subtotal_vnd,
        subtotal_formatted=format_vnd(subtotal_vnd),
        currency="VND",
        unavailable_items=[],
    )
