"""REST API công khai xem thực đơn theo danh mục (FR-02 — US-09)."""

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.menu_schemas import (
    PublicDishItem,
    PublicMenuCategoriesResponse,
    PublicMenuResponse,
)
from app.services.menu_service import (
    MenuResourceNotFoundError,
    get_public_dish_detail,
    get_public_menu,
    list_public_categories,
)

router = APIRouter(prefix="/menu", tags=["Menu (Public)"])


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
        status.HTTP_404_NOT_FOUND: {
            "description": "Danh mục lọc không tồn tại hoặc đã bị ẩn",
        }
    },
    summary="Xem thực đơn theo danh mục kèm hình ảnh, mô tả, giá VNĐ và trạng thái",
)
def get_public_menu_endpoint(
    category_id: int | None = Query(
        default=None,
        ge=1,
        description="Lọc theo mã danh mục (bỏ trống để lấy toàn bộ thực đơn).",
    ),
    db: Session = Depends(get_db),
) -> PublicMenuResponse | JSONResponse:
    """API công khai (không cần đăng nhập): chỉ hiện món Đang bán & Tạm hết."""
    try:
        return get_public_menu(db, category_id=category_id)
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
