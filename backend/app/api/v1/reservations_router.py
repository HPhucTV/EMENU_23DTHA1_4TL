"""REST API Giữ chỗ tạm thời 10 phút, chống trùng bàn & Giỏ món đặt trước (FR-05, FR-06 — US-18, US-21)."""

from datetime import date

from fastapi import APIRouter, Body, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_manager, require_staff_or_manager
from app.models.core_models import User
from app.schemas.ops_reservation_schemas import (
    OpsCancelReservationRequest,
    OpsCancelReservationResponse,
    OpsOverdueCheckinListResponse,
    OpsReassignOptionsResponse,
    OpsReassignReservationRequest,
    OpsReassignReservationResponse,
    OpsReservationActionResponse,
    OpsReservationFullDetailResponse,
    OpsReservationListResponse,
    OpsStatusActionRequest,
)
from app.schemas.payment_schemas import DepositTransactionStatus
from app.schemas.reservation_schemas import (
    ExpireHoldsResponse,
    PreorderConfirmRequest,
    RefundRequestListResponse,
    ReservationActionResponse,
    ReservationCancelPreviewResponse,
    ReservationCancelRequest,
    ReservationCancelResponse,
    ReservationCartResponse,
    ReservationDetail,
    ReservationHoldCreateRequest,
    ReservationItemAddRequest,
    ReservationItemUpdateRequest,
    ReservationListResponse,
    ReservationPreDepositSummaryResponse,
    ReservationStatus,
)
from app.services.ops_reservation_service import (
    cancel_ops_reservation,
    check_in_ops_reservation,
    complete_ops_reservation,
    get_ops_reassign_options,
    get_ops_reservation_detail,
    list_ops_overdue_checkins,
    list_ops_reservations,
    mark_ops_reservation_no_show,
    reassign_ops_reservation,
)
from app.services.reservation_service import (
    ReservationServiceError,
    add_reservation_item,
    cancel_reservation,
    confirm_reservation_preorder,
    create_reservation_hold,
    delete_reservation_item,
    expire_overdue_holds,
    get_reservation_cancel_preview,
    get_reservation_cart,
    get_reservation_detail,
    get_reservation_pre_deposit_summary,
    list_my_reservations,
    list_refund_requests,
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
    "/refund-requests",
    response_model=RefundRequestListResponse,
    responses={
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Quản lý được phép xem hàng đợi yêu cầu hoàn cọc",
        },
    },
    summary="Danh sách yêu cầu hoàn cọc chờ/đã xử lý (Chỉ Quản lý — FR-09)",
)
def list_refund_requests_endpoint(
    status_filter: DepositTransactionStatus | None = Query(
        default=None,
        alias="status",
        description="Lọc theo trạng thái hoàn cọc (VD: need_refund, manual_refund, refunded).",
    ),
    _manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> RefundRequestListResponse:
    return list_refund_requests(db, status_filter=status_filter)


# =========================================================
# Vận hành Nhân viên & Quản lý: Danh sách, lọc & chi tiết đơn (FR-08 — US-31)
# =========================================================


@router.get(
    "/ops",
    response_model=OpsReservationListResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Chưa đăng nhập",
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Nhân viên và Quản lý được phép truy cập danh sách vận hành đơn đặt chỗ",
        },
    },
    summary="Danh sách & lọc đơn đặt chỗ vận hành theo ngày, trạng thái, khu vực, mã đơn, SĐT (Nhân viên / Quản lý)",
)
def list_ops_reservations_endpoint(
    booking_date: date | None = Query(
        default=None,
        alias="date",
        description="Lọc theo ngày dùng bữa YYYY-MM-DD (GMT+7). Bỏ trống để xem tất cả ngày.",
    ),
    status_filter: ReservationStatus | None = Query(
        default=None,
        alias="status",
        description="Lọc theo trạng thái đơn đặt chỗ.",
    ),
    area_id: int | None = Query(
        default=None,
        ge=1,
        description="Lọc theo mã khu vực (tầng trệt, sân vườn, VIP...).",
    ),
    code: str | None = Query(
        default=None,
        max_length=60,
        description="Lọc theo mã đơn đặt chỗ (VD: VP-261223).",
    ),
    phone: str | None = Query(
        default=None,
        max_length=30,
        description="Lọc theo số điện thoại khách hàng.",
    ),
    q: str | None = Query(
        default=None,
        max_length=100,
        description="Tìm nhanh theo mã đơn, số điện thoại hoặc tên khách hàng.",
    ),
    overdue_only: bool = Query(
        default=False,
        description="Chỉ lọc các đơn Đã xác nhận đã trễ quá ngưỡng check-in (mặc định 15 phút).",
    ),
    page: int = Query(default=1, ge=1, description="Số trang (mặc định 1)."),
    page_size: int = Query(
        default=10,
        ge=1,
        le=100,
        description="Số đơn hiển thị mỗi trang (1–100, mặc định 10).",
    ),
    _actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> OpsReservationListResponse:
    return list_ops_reservations(
        db,
        booking_date=booking_date,
        status_filter=status_filter,
        area_id=area_id,
        code=code,
        phone=phone,
        q=q,
        overdue_only=overdue_only,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/ops/overdue-checkins",
    response_model=OpsOverdueCheckinListResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Chưa đăng nhập",
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Nhân viên và Quản lý được phép xem danh sách nhắc quá hạn check-in",
        },
    },
    summary="Danh sách đơn Đã xác nhận quá giờ hẹn 15 phút chưa check-in cần nhắc xử lý (Nhân viên / Quản lý — US-32)",
)
def list_ops_overdue_checkins_endpoint(
    booking_date: date | None = Query(
        default=None,
        alias="date",
        description="Lọc theo ngày dùng bữa YYYY-MM-DD (GMT+7). Bỏ trống để kiểm tra toàn bộ các ngày.",
    ),
    area_id: int | None = Query(
        default=None,
        ge=1,
        description="Lọc theo mã khu vực (tùy chọn).",
    ),
    _actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> OpsOverdueCheckinListResponse:
    return list_ops_overdue_checkins(
        db,
        booking_date=booking_date,
        area_id=area_id,
    )


@router.get(
    "/ops/{reservation_id}",
    response_model=OpsReservationFullDetailResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Chưa đăng nhập",
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Nhân viên và Quản lý được phép xem hồ sơ vận hành chi tiết đơn đặt chỗ",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Không tìm thấy đơn đặt chỗ",
        },
    },
    summary="Xem chi tiết đầy đủ đơn đặt chỗ vận hành: khách, bàn, món, khoản cọc & lịch sử thay đổi (Nhân viên / Quản lý)",
)
def get_ops_reservation_detail_endpoint(
    reservation_id: int,
    _actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> OpsReservationFullDetailResponse | JSONResponse:
    try:
        return get_ops_reservation_detail(
            db,
            reservation_id=reservation_id,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.post(
    "/ops/{reservation_id}/check-in",
    response_model=OpsReservationActionResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Chưa đăng nhập"},
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Nhân viên và Quản lý được phép check-in đơn đặt chỗ",
        },
        status.HTTP_404_NOT_FOUND: {"description": "Không tìm thấy đơn đặt chỗ"},
        status.HTTP_409_CONFLICT: {
            "description": "Đơn đang ở trạng thái cuối hoặc không ở trạng thái Đã xác nhận",
        },
    },
    summary="Check-in khách đến: chuyển đơn Đã xác nhận -> Đã đến (Nhân viên / Quản lý — US-32)",
)
def check_in_ops_reservation_endpoint(
    reservation_id: int,
    payload: OpsStatusActionRequest | None = Body(default=None),
    actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> OpsReservationActionResponse | JSONResponse:
    try:
        return check_in_ops_reservation(
            db,
            actor=actor,
            reservation_id=reservation_id,
            payload=payload,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.post(
    "/ops/{reservation_id}/complete",
    response_model=OpsReservationActionResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Chưa đăng nhập"},
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Nhân viên và Quản lý được phép đánh dấu hoàn thành đơn",
        },
        status.HTTP_404_NOT_FOUND: {"description": "Không tìm thấy đơn đặt chỗ"},
        status.HTTP_409_CONFLICT: {
            "description": "Đơn đang ở trạng thái cuối hoặc chưa check-in (Đã đến)",
        },
    },
    summary="Hoàn thành phục vụ: chuyển đơn Đã đến -> Hoàn thành và giải phóng bàn (Nhân viên / Quản lý — US-32)",
)
def complete_ops_reservation_endpoint(
    reservation_id: int,
    payload: OpsStatusActionRequest | None = Body(default=None),
    actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> OpsReservationActionResponse | JSONResponse:
    try:
        return complete_ops_reservation(
            db,
            actor=actor,
            reservation_id=reservation_id,
            payload=payload,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.post(
    "/ops/{reservation_id}/no-show",
    response_model=OpsReservationActionResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Chưa đăng nhập"},
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Nhân viên và Quản lý được phép đánh dấu Không đến",
        },
        status.HTTP_404_NOT_FOUND: {"description": "Không tìm thấy đơn đặt chỗ"},
        status.HTTP_409_CONFLICT: {
            "description": "Đơn đang ở trạng thái cuối hoặc không ở trạng thái Đã xác nhận",
        },
    },
    summary="Đánh dấu Không đến (No-show): chuyển đơn Đã xác nhận -> Không đến, hoàn cọc 0% và giải phóng bàn (US-32)",
)
def mark_ops_reservation_no_show_endpoint(
    reservation_id: int,
    payload: OpsStatusActionRequest | None = Body(default=None),
    actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> OpsReservationActionResponse | JSONResponse:
    try:
        return mark_ops_reservation_no_show(
            db,
            actor=actor,
            reservation_id=reservation_id,
            payload=payload,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.get(
    "/ops/{reservation_id}/reassign-options",
    response_model=OpsReassignOptionsResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Chưa đăng nhập"},
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Nhân viên và Quản lý được phép xem lựa chọn đổi bàn / khung giờ",
        },
        status.HTTP_404_NOT_FOUND: {"description": "Không tìm thấy đơn đặt chỗ"},
        status.HTTP_409_CONFLICT: {"description": "Đơn đang ở trạng thái cuối"},
    },
    summary="Lấy danh sách khung giờ hợp lệ và bàn khả dụng để đổi bàn / giờ cho đơn (Nhân viên / Quản lý — US-33)",
)
def get_ops_reassign_options_endpoint(
    reservation_id: int,
    target_date: date | None = Query(
        default=None,
        alias="date",
        description="Ngày muốn đổi sang YYYY-MM-DD (GMT+7). Bỏ trống lấy ngày hiện tại của đơn.",
    ),
    target_time: str | None = Query(
        default=None,
        alias="time",
        description="Giờ muốn đổi sang HH:MM. Bỏ trống lấy giờ hiện tại của đơn.",
    ),
    _actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> OpsReassignOptionsResponse | JSONResponse:
    try:
        return get_ops_reassign_options(
            db,
            reservation_id=reservation_id,
            target_date=target_date,
            target_time=target_time,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.post(
    "/ops/{reservation_id}/reassign",
    response_model=OpsReassignReservationResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "description": "Khung giờ, sức chứa bàn không hợp lệ hoặc không có thay đổi",
        },
        status.HTTP_401_UNAUTHORIZED: {"description": "Chưa đăng nhập"},
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Nhân viên và Quản lý được phép đổi bàn / giờ",
        },
        status.HTTP_404_NOT_FOUND: {"description": "Không tìm thấy đơn đặt chỗ hoặc bàn"},
        status.HTTP_409_CONFLICT: {
            "description": "Trùng bàn / khung giờ, bàn ngưng hoạt động hoặc đơn ở trạng thái cuối",
        },
    },
    summary="Đổi bàn và/hoặc khung giờ cho đơn đặt chỗ, chặn trùng, ghi nhật ký & gửi email thông báo khách (US-33)",
)
def reassign_ops_reservation_endpoint(
    reservation_id: int,
    payload: OpsReassignReservationRequest,
    actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> OpsReassignReservationResponse | JSONResponse:
    try:
        return reassign_ops_reservation(
            db,
            actor=actor,
            reservation_id=reservation_id,
            payload=payload,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.post(
    "/ops/{reservation_id}/cancel",
    response_model=OpsCancelReservationResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "description": "Thiếu lý do hủy đơn (tối thiểu 3 ký tự)",
        },
        status.HTTP_401_UNAUTHORIZED: {"description": "Chưa đăng nhập"},
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Nhân viên/Quản lý được hủy; hủy ngoại lệ đơn đã cọc chỉ Quản lý",
        },
        status.HTTP_404_NOT_FOUND: {"description": "Không tìm thấy đơn đặt chỗ"},
        status.HTTP_409_CONFLICT: {
            "description": "Đơn đang ở trạng thái cuối, đã check-in hoặc đã qua giờ hẹn",
        },
    },
    summary="Hủy đơn bởi Nhân viên (theo chính sách) hoặc hủy ngoại lệ bởi Quản lý kèm lý do & nhật ký (US-33)",
)
def cancel_ops_reservation_endpoint(
    reservation_id: int,
    payload: OpsCancelReservationRequest,
    actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> OpsCancelReservationResponse | JSONResponse:
    try:
        return cancel_ops_reservation(
            db,
            actor=actor,
            reservation_id=reservation_id,
            payload=payload,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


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


# =========================================================
# Hủy đặt chỗ & tạo yêu cầu hoàn cọc (FR-09 — US-26)
# =========================================================


@router.get(
    "/{reservation_id}/cancel-preview",
    response_model=ReservationCancelPreviewResponse,
    responses={
        status.HTTP_403_FORBIDDEN: {
            "description": "Không có quyền xem thông tin hủy của đơn đặt chỗ khác",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Không tìm thấy đơn đặt chỗ",
        },
    },
    summary="Xem trước mức hoàn cọc theo chính sách (100% / 50% / 0%) trước khi xác nhận hủy",
)
def get_reservation_cancel_preview_endpoint(
    reservation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationCancelPreviewResponse | JSONResponse:
    try:
        return get_reservation_cancel_preview(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
        )
    except ReservationServiceError as exc:
        return _error_response(exc)


@router.post(
    "/{reservation_id}/cancel",
    response_model=ReservationCancelResponse,
    responses={
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ chủ đơn mới được hủy đơn đặt chỗ của mình (ghi audit log rbac_access_denied)",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Không tìm thấy đơn đặt chỗ",
        },
        status.HTTP_409_CONFLICT: {
            "description": "Đơn đã hủy, đã hết hạn, đã qua giờ hẹn hoặc đang ở trạng thái không thể hủy",
        },
    },
    summary="Xác nhận hủy đơn đặt chỗ của tôi, giải phóng bàn và tạo yêu cầu hoàn cọc (nếu có)",
)
def cancel_reservation_endpoint(
    reservation_id: int,
    payload: ReservationCancelRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationCancelResponse | JSONResponse:
    try:
        return cancel_reservation(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
            payload=payload or ReservationCancelRequest(),
        )
    except ReservationServiceError as exc:
        return _error_response(exc)
