"""REST API Giữ chỗ tạm thời 10 phút, chống trùng bàn & Giỏ món đặt trước (FR-05, FR-06 — US-18, US-21)."""

from fastapi import APIRouter, Body, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_staff_or_manager
from app.models.core_models import User
from app.schemas.reservation_schemas import (
    ExpireHoldsResponse,
    PreorderConfirmRequest,
    ReservationActionResponse,
    ReservationCartResponse,
    ReservationDetail,
    ReservationHoldCreateRequest,
    ReservationItemAddRequest,
    ReservationItemUpdateRequest,
    ReservationListResponse,
    ReservationPreDepositSummaryResponse,
    ReservationStatus,
)
from app.services.reservation_service import (
    ReservationServiceError,
    add_reservation_item,
    confirm_reservation_preorder,
    create_reservation_hold,
    delete_reservation_item,
    expire_overdue_holds,
    get_reservation_cart,
    get_reservation_detail,
    get_reservation_pre_deposit_summary,
    list_my_reservations,
    update_reservation_item,
)

router = APIRouter(prefix="/reservations", tags=["Reservations"])


def _error_response(exc: ReservationServiceError) -> JSONResponse:
    payload: dict[str, object] = {
        "code": exc.code,
        "message": exc.message,
    }
    if exc.alternative_tables:
        payload["alternative_tables"] = [
            item.model_dump(mode="json") for item in exc.alternative_tables
        ]
    if exc.suggestions is not None:
        payload["suggestions"] = exc.suggestions.model_dump(mode="json")
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": payload, **payload},
    )


@router.post(
    "",
    response_model=ReservationActionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "description": "Tham số ngày/giờ/số khách/sức chứa bàn không hợp lệ",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Chưa đăng nhập — khách vãng lai cần đăng nhập trước khi giữ bàn",
        },
        status.HTTP_409_CONFLICT: {
            "description": "Bàn hoặc khung giờ vừa có người khác giữ trước (kèm gợi ý thay thế)",
        },
    },
    summary="Tạo đơn Chờ cọc và giữ bàn tạm thời 10 phút (chống trùng bàn trong cùng transaction)",
)
def create_reservation_hold_endpoint(
    payload: ReservationHoldCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationActionResponse | JSONResponse:
    try:
        return create_reservation_hold(
            db,
            current_user=current_user,
            payload=payload,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.get(
    "/me",
    response_model=ReservationListResponse,
    summary="Danh sách đơn đặt chỗ của tài khoản đang đăng nhập",
)
def list_my_reservations_endpoint(
    status_filter: ReservationStatus | None = Query(
        default=None,
        alias="status",
        description="Lọc theo trạng thái đơn (VD: pending_deposit, confirmed, expired).",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationListResponse:
    return list_my_reservations(
        db,
        current_user=current_user,
        status_filter=status_filter,
    )


@router.post(
    "/expire-holds",
    response_model=ExpireHoldsResponse,
    summary="Quét và chuyển trạng thái Hết hạn ngay cho các đơn giữ chỗ quá 10 phút (Nhân viên / Quản lý)",
)
def expire_overdue_holds_endpoint(
    _actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> ExpireHoldsResponse:
    return expire_overdue_holds(db, commit=True)


@router.get(
    "/{reservation_id}",
    response_model=ReservationDetail,
    responses={
        status.HTTP_403_FORBIDDEN: {
            "description": "Không có quyền xem đơn đặt chỗ của khách hàng khác",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Không tìm thấy đơn đặt chỗ",
        },
    },
    summary="Xem chi tiết đơn đặt chỗ và thời gian giữ bàn còn lại",
)
def get_reservation_detail_endpoint(
    reservation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationDetail | JSONResponse:
    try:
        return get_reservation_detail(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


# =========================================
# Giỏ món đặt trước gắn với đơn (FR-06 — US-21)
# =========================================


@router.get(
    "/{reservation_id}/items",
    response_model=ReservationCartResponse,
    summary="Xem giỏ món đặt trước, tạm tính và trạng thái hạn chót sửa món 2 giờ",
)
def get_reservation_cart_endpoint(
    reservation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationCartResponse | JSONResponse:
    try:
        return get_reservation_cart(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.post(
    "/{reservation_id}/items",
    response_model=ReservationCartResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "description": "Số lượng vượt giới hạn 1–20 phần mỗi món",
        },
        status.HTTP_409_CONFLICT: {
            "description": "Món Tạm hết / Ngừng bán hoặc đã quá hạn chót sửa món trước 2 giờ",
        },
    },
    summary="Thêm món vào giỏ đặt trước của đơn đặt bàn (SL 1–20, kèm ghi chú từng món)",
)
def add_reservation_item_endpoint(
    reservation_id: int,
    payload: ReservationItemAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationCartResponse | JSONResponse:
    try:
        return add_reservation_item(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
            payload=payload,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.patch(
    "/{reservation_id}/items/{item_id}",
    response_model=ReservationCartResponse,
    responses={
        status.HTTP_409_CONFLICT: {
            "description": "Món hết hàng khi tăng số lượng hoặc đã quá hạn chót sửa món 2 giờ",
        },
    },
    summary="Cập nhật số lượng (1–20) hoặc ghi chú của một món trong giỏ đặt trước",
)
def update_reservation_item_endpoint(
    reservation_id: int,
    item_id: int,
    payload: ReservationItemUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationCartResponse | JSONResponse:
    try:
        return update_reservation_item(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
            item_id=item_id,
            payload=payload,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.delete(
    "/{reservation_id}/items/{item_id}",
    response_model=ReservationCartResponse,
    responses={
        status.HTTP_409_CONFLICT: {
            "description": "Đã quá hạn chót sửa/hủy món trước 2 giờ hoặc đơn không thể sửa",
        },
    },
    summary="Xóa một món khỏi giỏ đặt trước và tính lại tạm tính ngay lập tức",
)
def delete_reservation_item_endpoint(
    reservation_id: int,
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationCartResponse | JSONResponse:
    try:
        return delete_reservation_item(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
            item_id=item_id,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


# =========================================================
# Chốt món, khóa giá, tính cọc & chính sách hủy (FR-06 — US-22)
# =========================================================


@router.get(
    "/{reservation_id}/summary",
    response_model=ReservationPreDepositSummaryResponse,
    summary="Xem tóm tắt xác nhận & đặt cọc (giá chốt, tổng tiền, mức cọc & chính sách hủy)",
)
def get_reservation_pre_deposit_summary_endpoint(
    reservation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationPreDepositSummaryResponse | JSONResponse:
    try:
        return get_reservation_pre_deposit_summary(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.post(
    "/{reservation_id}/confirm-preorder",
    response_model=ReservationPreDepositSummaryResponse,
    responses={
        status.HTTP_409_CONFLICT: {
            "description": "Đơn đã hết hạn giữ chỗ, quá hạn chót 2 giờ hoặc có món vừa hết hàng",
        },
    },
    summary="Chốt danh sách món (hoặc đặt bàn không món), lưu giá chốt unit_price_locked & tính tiền cọc",
)
def confirm_reservation_preorder_endpoint(
    reservation_id: int,
    payload: PreorderConfirmRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationPreDepositSummaryResponse | JSONResponse:
    try:
        return confirm_reservation_preorder(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
            payload=payload or PreorderConfirmRequest(),
        )
    except ReservationServiceError as exc:
        return _error_response(exc)
