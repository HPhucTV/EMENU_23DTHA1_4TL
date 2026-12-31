"""REST API Đặt cọc trực tuyến & Callback/IPN VNPay Sandbox (FR-07 — US-24, US-25)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.core_models import User
from app.schemas.payment_schemas import (
    DepositCreateRequest,
    DepositCreateResponse,
    DepositTransactionDetail,
    DepositTransactionListResponse,
    PaymentModeResponse,
    PaymentReturnResponse,
    VNPayIpnResponse,
)
from app.services.payment_service import (
    PaymentServiceError,
    create_deposit_payment,
    get_deposit_transaction_by_ref,
    get_payment_mode,
    list_reservation_deposit_transactions,
    process_vnpay_callback,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/payments", tags=["Payments"])


def _error_response(exc: PaymentServiceError) -> JSONResponse:
    payload: dict[str, object] = {
        "code": exc.code,
        "message": exc.message,
    }
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": payload, **payload},
    )


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip
    if request.client is not None and request.client.host:
        return request.client.host
    return "127.0.0.1"


@router.get(
    "/mode",
    response_model=PaymentModeResponse,
    summary="Kiểm tra trạng thái cổng thanh toán (đang bật VNPay Sandbox hay tạm khóa chuyển khoản)",
)
def get_payment_mode_endpoint() -> PaymentModeResponse:
    return get_payment_mode()


@router.post(
    "/create",
    response_model=DepositCreateResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "description": "Chưa đồng ý chính sách hủy hoặc số tiền cọc không hợp lệ",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "description": "Chưa đăng nhập",
        },
        status.HTTP_403_FORBIDDEN: {
            "description": "Không phải chủ đơn đặt chỗ (đã ghi audit log rbac_access_denied)",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Không tìm thấy đơn đặt chỗ",
        },
        status.HTTP_409_CONFLICT: {
            "description": "Đơn đã hết hạn giữ chỗ, đã xác nhận/hủy, đã có cọc thành công hoặc có món vừa hết hàng",
        },
        422: {
            "description": "Dữ liệu không hợp lệ hoặc chứa trường thẻ thanh toán / số tiền bị từ chối",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "Cổng thanh toán VNPay Sandbox chưa được cấu hình hoặc URL không thuộc Sandbox",
        },
    },
    summary="Tạo giao dịch đặt cọc (pending) và sinh URL chuyển hướng sang cổng VNPay Sandbox",
)
def create_deposit_payment_endpoint(
    payload: DepositCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DepositCreateResponse | JSONResponse:
    try:
        return create_deposit_payment(
            db,
            current_user=current_user,
            payload=payload,
            client_ip=_extract_client_ip(request),
        )
    except PaymentServiceError as exc:
        return _error_response(exc)


@router.get(
    "/vnpay/ipn",
    response_model=VNPayIpnResponse,
    summary="Webhook/IPN VNPay Sandbox (xác thực HMAC-SHA512, idempotent — trả RspCode chuẩn VNPay)",
)
def vnpay_ipn_callback_endpoint(
    request: Request,
    db: Session = Depends(get_db),
) -> VNPayIpnResponse:
    """Endpoint server-to-server do VNPay Sandbox gọi ngầm để chốt trạng thái giao dịch.

    Luôn trả HTTP 200 kèm JSON `{"RspCode", "Message"}` theo hợp đồng VNPay v2.1.0:
    - `00`: Confirm Success (xác nhận, ghi nhận thất bại, hoặc đánh dấu `need_refund`)
    - `01`: Order not found
    - `02`: Order already confirmed (idempotent — gửi trùng không ghi nhận cọc 2 lần)
    - `04`: Invalid amount
    - `97`: Invalid signature (sai chữ ký HMAC-SHA512 hoặc `vnp_TmnCode`)
    - `99`: Unknown / gateway config error
    """
    try:
        result = process_vnpay_callback(
            db,
            raw_params=request.query_params,
            source="ipn",
        )
        return VNPayIpnResponse(RspCode=result.rsp_code, Message=result.rsp_message)
    except Exception:  # noqa: BLE001
        db.rollback()
        logger.exception("Lỗi không mong đợi khi xử lý VNPay IPN callback.")
        return VNPayIpnResponse(RspCode="99", Message="Unknown error")


@router.get(
    "/vnpay/return",
    response_model=PaymentReturnResponse,
    summary="Xác thực chữ ký HMAC-SHA512 cho ReturnURL VNPay Sandbox và trả kết quả hiển thị (không lộ PII)",
)
def vnpay_return_callback_endpoint(
    request: Request,
    db: Session = Depends(get_db),
) -> PaymentReturnResponse:
    """Tiếp nhận tham số `vnp_*` từ trình duyệt sau khi rời cổng VNPay Sandbox.

    Không bao giờ tin `vnp_ResponseCode` thô từ trình duyệt: server bắt buộc kiểm chứng
    `vnp_SecureHash` (`HMAC-SHA512`) và chạy chung bộ xử lý idempotent với `/vnpay/ipn`.
    """
    return process_vnpay_callback(
        db,
        raw_params=request.query_params,
        source="return",
    )


@router.get(
    "/reservations/{reservation_id}/transactions",
    response_model=DepositTransactionListResponse,
    responses={
        status.HTTP_403_FORBIDDEN: {
            "description": "Không có quyền xem giao dịch của đơn đặt chỗ khác",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Không tìm thấy đơn đặt chỗ",
        },
    },
    summary="Liệt kê các giao dịch đặt cọc/hoàn cọc của một đơn đặt chỗ",
)
def list_reservation_deposit_transactions_endpoint(
    reservation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DepositTransactionListResponse | JSONResponse:
    try:
        return list_reservation_deposit_transactions(
            db,
            current_user=current_user,
            reservation_id=reservation_id,
        )
    except PaymentServiceError as exc:
        return _error_response(exc)


@router.get(
    "/transactions/{txn_ref}",
    response_model=DepositTransactionDetail,
    responses={
        status.HTTP_403_FORBIDDEN: {
            "description": "Không có quyền xem giao dịch đặt cọc của khách hàng khác",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Không tìm thấy giao dịch đặt cọc",
        },
    },
    summary="Tra cứu chi tiết giao dịch đặt cọc theo mã txn_ref",
)
def get_deposit_transaction_by_ref_endpoint(
    txn_ref: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DepositTransactionDetail | JSONResponse:
    try:
        return get_deposit_transaction_by_ref(
            db,
            current_user=current_user,
            txn_ref=txn_ref,
        )
    except PaymentServiceError as exc:
        return _error_response(exc)
