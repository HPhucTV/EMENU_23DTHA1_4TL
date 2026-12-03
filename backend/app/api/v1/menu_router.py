"""REST API Thực đơn công khai (FR-02) và Quản trị danh mục, món (FR-03 — US-09..US-11)."""

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_manager
from app.models.core_models import User
from app.schemas.menu_schemas import (
    AdminCategoryActionResponse,
    AdminCategoryListResponse,
    AdminDishActionResponse,
    AdminDishListResponse,
    CategoryCreateRequest,
    CategoryUpdateRequest,
    DishCreateRequest,
    DishImageUploadResponse,
    DishUpdateRequest,
    PublicDishItem,
    PublicMenuCategoriesResponse,
    PublicMenuResponse,
)
from app.services.menu_service import (
    InvalidMenuFilterError,
<<<<<<< HEAD
=======
    MenuConflictError,
>>>>>>> f38e1b0e9c240029d103c10fef768e59bc336721
    MenuResourceNotFoundError,
    create_category,
    create_dish,
    get_public_dish_detail,
    get_public_menu,
    list_admin_categories,
    list_admin_dishes,
    list_public_categories,
    restore_category,
    restore_dish,
    soft_delete_category,
    soft_delete_dish,
    update_category,
    update_dish,
    validate_and_save_dish_image,
)

router = APIRouter(prefix="/menu", tags=["Menu"])


def _error_response(
    status_code: int,
    *,
    code: str,
    message: str,
    field_errors: dict[str, str] | None = None,
) -> JSONResponse:
    payload: dict[str, object] = {"code": code, "message": message}
    if field_errors:
        payload["field_errors"] = field_errors
    return JSONResponse(status_code=status_code, content={"detail": payload, **payload})


# ====================================
# Endpoints công khai (FR-02 — US-09, US-10)
# ====================================


@router.get(
    "/categories",
    response_model=PublicMenuCategoriesResponse,
    summary="Danh sách danh mục thực đơn công khai (khách vãng lai xem được)",
)
def get_public_categories_endpoint(
    db: Session = Depends(get_db),
) -> PublicMenuCategoriesResponse:
    """Trả về toàn bộ danh mục đang hoạt động kèm số lượng món hiển thị."""
    return list_public_categories(db)


@router.get(
    "/dishes",
    response_model=PublicMenuResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "description": "Khoảng giá lọc không hợp lệ (min_price > max_price)",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Danh mục lọc không tồn tại hoặc đã bị ẩn",
        },
    },
    summary="Xem, tìm kiếm từ khóa và lọc thực đơn theo danh mục, khoảng giá, nhãn món",
)
def get_public_menu_endpoint(
    q: str | None = Query(
        default=None,
        max_length=100,
        description="Tìm kiếm theo tên món, mô tả, mã món hoặc nhãn món.",
    ),
    category_id: int | None = Query(
        default=None,
        ge=1,
        description="Lọc theo mã danh mục (bỏ trống để lấy toàn bộ thực đơn).",
    ),
    min_price: int | None = Query(
        default=None,
        ge=0,
        description="Mức giá tối thiểu (VNĐ).",
    ),
    max_price: int | None = Query(
        default=None,
        ge=0,
        description="Mức giá tối đa (VNĐ).",
    ),
    tag: str | None = Query(
        default=None,
        max_length=50,
        description="Lọc theo nhãn món (VD: Chay, Hải sản, Đặc sản, Cay nhẹ).",
    ),
    db: Session = Depends(get_db),
) -> PublicMenuResponse | JSONResponse:
    """API công khai (không cần đăng nhập): chỉ hiện món Đang bán & Tạm hết."""
    try:
        return get_public_menu(
            db,
            q=q,
            category_id=category_id,
            min_price=min_price,
            max_price=max_price,
            tag=tag,
        )
    except InvalidMenuFilterError as exc:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"code": exc.code, "message": exc.message},
        )
    except MenuResourceNotFoundError as exc:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": exc.code, "message": exc.message},
        )


@router.get(
    "/dishes/{dish_id}",
    response_model=PublicDishItem,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "description": "Món ăn không tồn tại, đã xóa mềm hoặc đã ngừng bán",
        }
    },
    summary="Xem chi tiết một món ăn trên thực đơn công khai",
)
def get_public_dish_detail_endpoint(
    dish_id: int,
    db: Session = Depends(get_db),
) -> PublicDishItem | JSONResponse:
    try:
        return get_public_dish_detail(db, dish_id=dish_id)
    except MenuResourceNotFoundError as exc:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"code": exc.code, "message": exc.message},
        )


# ====================================
# Endpoints Quản trị Thực đơn (FR-03 — US-11, chỉ Quản lý)
# ====================================


@router.post(
    "/admin/upload-image",
    response_model=DishImageUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Quản lý tải lên hình ảnh món ăn (JPG, PNG, WebP <= 2 MB)",
)
async def upload_dish_image_endpoint(
    file: UploadFile = File(...),
    _manager: User = Depends(require_manager),
) -> DishImageUploadResponse | JSONResponse:
    content = await file.read()
    try:
        return validate_and_save_dish_image(
            filename=file.filename,
            content_type=file.content_type,
            content=content,
        )
    except InvalidMenuFilterError as exc:
        return _error_response(
            status.HTTP_400_BAD_REQUEST,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )


@router.get(
    "/admin/categories",
    response_model=AdminCategoryListResponse,
    summary="Quản lý xem danh sách toàn bộ danh mục (bao gồm cả đã ẩn)",
)
def list_admin_categories_endpoint(
    include_deleted: bool = Query(default=True),
    _manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminCategoryListResponse:
    return list_admin_categories(db, include_deleted=include_deleted)


@router.post(
    "/admin/categories",
    response_model=AdminCategoryActionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Quản lý thêm danh mục thực đơn mới",
)
def create_category_endpoint(
    payload: CategoryCreateRequest,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminCategoryActionResponse | JSONResponse:
    try:
        return create_category(db, manager=manager, payload=payload)
    except MenuConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )


@router.patch(
    "/admin/categories/{category_id}",
    response_model=AdminCategoryActionResponse,
    summary="Quản lý cập nhật thông tin danh mục",
)
def update_category_endpoint(
    category_id: int,
    payload: CategoryUpdateRequest,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminCategoryActionResponse | JSONResponse:
    try:
        return update_category(
            db, manager=manager, category_id=category_id, payload=payload
        )
    except MenuResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except MenuConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )


@router.delete(
    "/admin/categories/{category_id}",
    response_model=AdminCategoryActionResponse,
    summary="Quản lý ẩn (xóa mềm) danh mục; chặn nếu có món hoạt động/đã phát sinh đơn",
)
def soft_delete_category_endpoint(
    category_id: int,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminCategoryActionResponse | JSONResponse:
    try:
        return soft_delete_category(
            db, manager=manager, category_id=category_id
        )
    except MenuResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except MenuConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT, code=exc.code, message=exc.message
        )


@router.patch(
    "/admin/categories/{category_id}/restore",
    response_model=AdminCategoryActionResponse,
    summary="Quản lý khôi phục danh mục đã ẩn",
)
def restore_category_endpoint(
    category_id: int,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminCategoryActionResponse | JSONResponse:
    try:
        return restore_category(db, manager=manager, category_id=category_id)
    except MenuResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except MenuConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT, code=exc.code, message=exc.message
        )


@router.get(
    "/admin/dishes",
    response_model=AdminDishListResponse,
    summary="Quản lý xem danh sách toàn bộ món ăn (kèm trạng thái đơn liên quan)",
)
def list_admin_dishes_endpoint(
    q: str | None = Query(default=None, max_length=100),
    category_id: int | None = Query(default=None, ge=1),
    status_filter: str | None = Query(
        default=None,
        description="Lọc trạng thái: available | out_of_stock | discontinued",
    ),
    include_deleted: bool = Query(default=True),
    _manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminDishListResponse:
    return list_admin_dishes(
        db,
        q=q,
        category_id=category_id,
        status_filter=status_filter,
        include_deleted=include_deleted,
    )


@router.post(
    "/admin/dishes",
    response_model=AdminDishActionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Quản lý thêm món ăn mới vào thực đơn",
)
def create_dish_endpoint(
    payload: DishCreateRequest,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminDishActionResponse | JSONResponse:
    try:
        return create_dish(db, manager=manager, payload=payload)
    except InvalidMenuFilterError as exc:
        return _error_response(
            status.HTTP_400_BAD_REQUEST,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )
    except MenuConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )


@router.patch(
    "/admin/dishes/{dish_id}",
    response_model=AdminDishActionResponse,
    summary="Quản lý cập nhật thông tin món ăn (tự lưu lịch sử nếu đổi giá)",
)
def update_dish_endpoint(
    dish_id: int,
    payload: DishUpdateRequest,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminDishActionResponse | JSONResponse:
    try:
        return update_dish(
            db, manager=manager, dish_id=dish_id, payload=payload
        )
    except MenuResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except InvalidMenuFilterError as exc:
        return _error_response(
            status.HTTP_400_BAD_REQUEST,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )
    except MenuConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )


@router.delete(
    "/admin/dishes/{dish_id}",
    response_model=AdminDishActionResponse,
    summary="Quản lý ẩn (xóa mềm) món ăn; chặn xóa món đã phát sinh đơn đặt chỗ",
)
def soft_delete_dish_endpoint(
    dish_id: int,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminDishActionResponse | JSONResponse:
    try:
        return soft_delete_dish(db, manager=manager, dish_id=dish_id)
    except MenuResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except MenuConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT, code=exc.code, message=exc.message
        )


@router.patch(
    "/admin/dishes/{dish_id}/restore",
    response_model=AdminDishActionResponse,
    summary="Quản lý khôi phục món ăn đã ẩn",
)
def restore_dish_endpoint(
    dish_id: int,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AdminDishActionResponse | JSONResponse:
    try:
        return restore_dish(db, manager=manager, dish_id=dish_id)
    except MenuResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except MenuConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT, code=exc.code, message=exc.message
        )
