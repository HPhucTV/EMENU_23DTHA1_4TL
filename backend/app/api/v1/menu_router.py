"""REST API công khai xem, tìm kiếm và lọc thực đơn (FR-02 — US-09, US-10)."""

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
    InvalidMenuFilterError,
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
