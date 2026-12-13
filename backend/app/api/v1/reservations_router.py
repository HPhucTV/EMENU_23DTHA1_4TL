"""REST API Giữ chỗ tạm thời 10 phút, chống trùng bàn & giải phóng đơn quá hạn (FR-05 — US-18)."""

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_staff_or_manager
from app.models.core_models import User
from app.schemas.reservation_schemas import (
    ExpireHoldsResponse,
    ReservationActionResponse,
    ReservationDetail,
    ReservationHoldCreateRequest,
    ReservationListResponse,
    ReservationStatus,
)
from app.services.reservation_service import (
    ReservationServiceError,
    create_reservation_hold,
    expire_overdue_holds,
    get_reservation_detail,
    list_my_reservations,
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
