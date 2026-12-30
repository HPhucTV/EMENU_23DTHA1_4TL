"""Pydantic schemas cho phân hệ Đặt cọc trực tuyến qua cổng Sandbox (FR-07 — US-24)."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.reservation_schemas import ReservationStatus

PaymentProvider = Literal["vnpay"]
PaymentLocale = Literal["vn", "en"]
DepositTransactionType = Literal["deposit", "refund"]
DepositTransactionStatus = Literal[
    "pending",
    "success",
    "failed",
    "need_refund",
    "refunded",
    "manual_refund",
]

PAYMENT_PROVIDER_LABELS: dict[str, str] = {
    "vnpay": "VNPay Sandbox",
}

DEPOSIT_TXN_STATUS_LABELS: dict[str, str] = {
    "pending": "Chờ thanh toán",
    "success": "Thành công",
    "failed": "Thất bại",
    "need_refund": "Cần hoàn cọc",
    "refunded": "Đã hoàn cọc",
    "manual_refund": "Chờ hoàn thủ công",
}

_BANK_CODE_PATTERN = re.compile(r"^[A-Z0-9]{2,20}$")

# Danh sách trường thẻ/bảo mật thanh toán bị cấm tuyệt đối tiếp nhận hoặc lưu trữ (NFR-02, US-24)
FORBIDDEN_CARD_FIELD_NAMES: frozenset[str] = frozenset(
    {
        "card",
        "card_number",
        "cardnumber",
        "card_no",
        "cardno",
        "card_holder",
        "cardholder",
        "card_name",
        "pan",
        "primary_account_number",
        "cvv",
        "cvv2",
        "cvc",
        "cvc2",
        "cvn",
        "security_code",
        "expiry",
        "expiry_date",
        "expiration",
        "expiration_date",
        "exp_month",
        "exp_year",
        "pin",
        "otp",
        "bank_account",
        "account_number",
    }
)


def _is_forbidden_card_key(raw_key: str) -> bool:
    normalized = raw_key.strip().lower().replace("-", "_").replace(" ", "_")
    if normalized in FORBIDDEN_CARD_FIELD_NAMES:
        return True
    return any(
        token in normalized for token in ("card_num", "cardnum", "cvv", "cvc", "expiry")
    )


class DepositCreateRequest(BaseModel):
    """Yêu cầu khởi tạo giao dịch đặt cọc và sinh URL chuyển hướng sang cổng Sandbox (US-24).

    Lưu ý bảo mật:
    - Hệ thống từ chối mọi trường thẻ thanh toán (số thẻ, CVV, ngày hết hạn, OTP...).
    - Số tiền cọc luôn được tính phía server từ đơn đặt chỗ; client không được truyền `amount`.
    """

    model_config = ConfigDict(extra="forbid")

    reservation_id: int = Field(
        ...,
        ge=1,
        description="ID đơn đặt chỗ đang ở trạng thái Chờ cọc (pending_deposit) và còn hạn giữ.",
    )
    accepted_cancellation_policy: bool = Field(
        ...,
        description="Bắt buộc true: xác nhận khách hàng đã đọc và đồng ý chính sách đặt cọc & hủy đặt chỗ.",
    )
    provider: PaymentProvider = Field(
        default="vnpay",
        description="Cổng thanh toán Sandbox sử dụng (mặc định: vnpay).",
    )
    bank_code: str | None = Field(
        default=None,
        max_length=20,
        description=(
            "Mã phương thức / ngân hàng tùy chọn trên VNPay Sandbox "
            "(VD: VNBANK, VNPAYQR, INTCARD, NCB). Bỏ trống để chọn trực tiếp trên cổng."
        ),
    )
    locale: PaymentLocale = Field(
        default="vn",
        description="Ngôn ngữ hiển thị tại cổng thanh toán (vn | en).",
    )

    @model_validator(mode="before")
    @classmethod
    def reject_card_and_tampered_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        for key in data.keys():
            key_str = str(key)
            if _is_forbidden_card_key(key_str):
                # Tuyệt đối không phản hồi lại giá trị thẻ trong thông báo lỗi
                raise ValueError(
                    "Hệ thống không tiếp nhận hay lưu trữ thông tin thẻ thanh toán. "
                    "Vui lòng nhập thông tin thẻ trực tiếp tại cổng thanh toán Sandbox."
                )
            if key_str.strip().lower() in ("amount", "vnp_amount", "deposit_required"):
                raise ValueError(
                    "Số tiền cọc được hệ thống tự tính từ đơn đặt chỗ, không cho phép truyền từ client."
                )
        return data

    @field_validator("bank_code")
    @classmethod
    def validate_bank_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        if not cleaned:
            return None
        if not _BANK_CODE_PATTERN.match(cleaned):
            raise ValueError(
                "Mã phương thức/ngân hàng không hợp lệ (chỉ gồm 2–20 ký tự chữ in hoa và số)."
            )
        return cleaned


class DepositTransactionDetail(BaseModel):
    """Thông tin một giao dịch đặt cọc/hoàn cọc đã lưu trong CSDL (không chứa số thẻ)."""

    id: int
    reservation_id: int
    reservation_code: str
    provider: str
    provider_label: str
    txn_ref: str
    provider_txn_id: str | None = None
    amount: int
    amount_formatted: str
    txn_type: DepositTransactionType
    status: DepositTransactionStatus
    status_label: str
    hmac_verified: bool = False
    response_code: str | None = None
    created_at: datetime
    processed_at: datetime | None = None


class DepositCreateResponse(BaseModel):
    """Phản hồi sau khi tạo giao dịch đặt cọc `pending` và sinh URL cổng thanh toán Sandbox."""

    message: str
    transaction: DepositTransactionDetail
    payment_url: str
    provider: str
    provider_label: str
    is_sandbox: bool = True
    auto_confirmed: bool = False
    expires_at: datetime
    remaining_seconds: int
    reservation_status: ReservationStatus
    reservation_status_label: str


class PaymentModeResponse(BaseModel):
    """Trạng thái chế độ thanh toán hiện hành của hệ thống (có đang tạm khóa chuyển khoản hay không)."""

    payment_transfer_locked: bool = False
    auto_confirm_enabled: bool = False
    provider: str = "vnpay"
    provider_label: str = "VNPay Sandbox"
    notice: str | None = None


class DepositTransactionListResponse(BaseModel):
    """Danh sách giao dịch đặt cọc/hoàn cọc gắn với một đơn đặt chỗ."""

    reservation_id: int
    reservation_code: str
    total: int
    items: list[DepositTransactionDetail] = Field(default_factory=list)


# =========================================================
# Xử lý kết quả thanh toán Callback / IPN VNPay (US-25)
# =========================================================

VNPayIpnRspCode = Literal["00", "01", "02", "04", "97", "99"]

PaymentCallbackOutcome = Literal[
    "confirmed",
    "confirmed_late",
    "need_refund",
    "failed",
    "invalid_signature",
    "amount_mismatch",
    "not_found",
    "error",
]


class VNPayIpnResponse(BaseModel):
    """Phản hồi JSON chuẩn VNPay IPN server-to-server (`RspCode`, `Message`)."""

    RspCode: VNPayIpnRspCode
    Message: str


class PaymentReturnResponse(BaseModel):
    """Kết quả xác thực callback/ReturnURL VNPay (đã verify HMAC-SHA512 phía server, không lộ PII)."""

    rsp_code: VNPayIpnRspCode
    rsp_message: str
    is_valid: bool
    is_duplicate: bool = False
    outcome: PaymentCallbackOutcome
    message: str
    is_late_callback: bool = False
    needs_refund: bool = False
    can_retry: bool = False
    txn_ref: str | None = None
    provider_txn_id: str | None = None
    response_code: str | None = None
    amount: int | None = None
    amount_formatted: str | None = None
    transaction_status: DepositTransactionStatus | None = None
    transaction_status_label: str | None = None
    reservation_id: int | None = None
    reservation_code: str | None = None
    reservation_status: ReservationStatus | None = None
    reservation_status_label: str | None = None
    remaining_hold_seconds: int = 0
    created_at: datetime | None = None
    processed_at: datetime | None = None
