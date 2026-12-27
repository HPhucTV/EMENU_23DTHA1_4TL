"""REST API Nhật ký & Gửi lại thông báo Email xác nhận/hủy đặt chỗ (FR-10 — US-27)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_staff_or_manager
from app.models.core_models import User
from app.schemas.notification_schemas import (
    NotificationDispatchResponse,
    NotificationLogItem,
    ReservationNotificationListResponse,
)
from app.services.notification_service import (
    NotificationServiceError,
    dispatch_pending_email_notifications,
    list_reservation_notifications,
    resend_notification,
)

router = APIRouter(tags=["Notifications"])


def _error_response(exc: NotificationServiceError) -> JSONResponse:
    payload: dict[str, object] = {
        "code": exc.code,
        "message": exc.message,
    }
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": payload, **payload},
    )


@router.get(
    "/reservations/{reservation_id}/notifications",
    response_model=ReservationNotificationListResponse,
    responses={
        status.HTTP_403_FORBIDDEN: {
            "description": "Không có quyền xem nhật ký thông báo của đơn người khác",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Không tìm thấy đơn đặt chỗ",
        },
    },
    summary="Xem nhật ký trạng thái gửi Email/SMS gắn với đơn đặt chỗ",
)
def list_reservation_notifications_endpoint(
    reservation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationNotificationListResponse | JSONResponse:
    try:
        return list_reservation_notifications(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
        )
    except NotificationServiceError as exc:
        return _error_response(exc)


@router.post(
    "/notifications/dispatch",
    response_model=NotificationDispatchResponse,
    summary="Kích hoạt gửi ngay hàng đợi Email xác nhận/hủy đang chờ (Nhân viên / Quản lý)",
)
def dispatch_pending_notifications_endpoint(
    reservation_id: int | None = Query(
        default=None,
        ge=1,
        description="Lọc chỉ gửi thông báo của một đơn đặt chỗ cụ thể (tùy chọn).",
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=200,
        description="Số lượng thông báo tối đa xử lý trong một lượt.",
    ),
    _actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> NotificationDispatchResponse:
    return dispatch_pending_email_notifications(
        db,
        reservation_id=reservation_id,
        limit=limit,
    )


@router.post(
    "/notifications/{notification_id}/resend",
    response_model=NotificationLogItem,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "description": "Không tìm thấy bản ghi thông báo",
        },
        status.HTTP_409_CONFLICT: {
            "description": "Thông báo đã gửi thành công hoặc đã bị bỏ qua",
        },
    },
    summary="Gửi lại một Email thông báo thất bại (Nhân viên / Quản lý)",
)
def resend_notification_endpoint(
    notification_id: int,
    actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> NotificationLogItem | JSONResponse:
    try:
        return resend_notification(
            db,
            actor=actor,
            notification_id=notification_id,
        )
    except NotificationServiceError as exc:
        return _error_response(exc)
