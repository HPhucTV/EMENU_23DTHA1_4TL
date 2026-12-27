"""Adapter VNPay Sandbox v2.1.0 ký & xác thực HMAC-SHA512 (FR-07 — US-24, US-25).

Thuật toán chuẩn VNPay 2.1.0:
- Lọc bỏ `vnp_SecureHash`, `vnp_SecureHashType` và giá trị rỗng.
- Sắp xếp tham số tăng dần theo khóa alphabet (`sorted`).
- Mã hóa giá trị bằng `urllib.parse.quote_plus` (dấu cách thành `+`), ghép `k=v` bằng `&`.
- Tính `HMAC-SHA512(vnp_HashSecret, hash_data).hexdigest()` và gắn `vnp_SecureHash`.
- Chặn tuyệt đối URL cổng thu tiền thật (chỉ chấp nhận `sandbox.vnpayment.vn`).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta
import hashlib
import hmac
from typing import Any
from urllib.parse import quote_plus, urlparse

from app.core.timezone import VN_TZ
from app.services.payment.base import (
    CallbackVerificationResult,
    PaymentGatewayBase,
    PaymentGatewayError,
    PaymentUrlRequest,
    PaymentUrlResult,
    normalize_client_ip,
    sanitize_ascii_order_info,
)

VNPAY_DATETIME_FORMAT = "%Y%m%d%H%M%S"
_VNPAY_MAX_AMOUNT_VND = 999_999_999


def _build_vnpay_signed_query(
    params: Mapping[str, str], hash_secret: str
) -> tuple[str, str]:
    """Tạo chuỗi query đã sắp xếp/encode chuẩn VNPay v2.1.0 và chữ ký HMAC-SHA512."""
    filtered = {
        key: str(value)
        for key, value in params.items()
        if key.startswith("vnp_")
        and key not in ("vnp_SecureHash", "vnp_SecureHashType")
        and value is not None
        and str(value) != ""
    }
    sorted_items = sorted(filtered.items(), key=lambda item: item[0])
    query_string = "&".join(
        f"{key}={quote_plus(value)}" for key, value in sorted_items
    )
    signature = hmac.new(
        hash_secret.encode("utf-8"),
        query_string.encode("utf-8"),
        hashlib.sha512,
    ).hexdigest()
    return query_string, signature


def _is_allowed_vnpay_sandbox_host(hostname: str) -> bool:
    host = hostname.strip().lower()
    if host == "sandbox.vnpayment.vn":
        return True
    return host.endswith(".vnpayment.vn") and "sandbox" in host


class VNPayGateway(PaymentGatewayBase):
    """Cổng thanh toán VNPay Sandbox (không thu tiền thật, không lưu số thẻ)."""

    provider_code = "vnpay"
    provider_label = "VNPay Sandbox"
    is_sandbox = True

    def __init__(
        self,
        *,
        tmn_code: str,
        hash_secret: str,
        payment_url: str = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
        version: str = "2.1.0",
        order_type: str = "other",
    ) -> None:
        self.tmn_code = tmn_code.strip()
        self.hash_secret = hash_secret.strip()
        self.payment_url = payment_url.strip()
        self.version = version.strip() or "2.1.0"
        self.order_type = order_type.strip() or "other"

    def ensure_configured(self) -> None:
        if not self.tmn_code or not self.hash_secret:
            raise PaymentGatewayError(
                code="PAYMENT_GATEWAY_NOT_CONFIGURED",
                message=(
                    "Cổng thanh toán VNPay Sandbox chưa được cấu hình đầy đủ "
                    "(thiếu VNPAY_TMN_CODE hoặc VNPAY_HASH_SECRET). "
                    "Vui lòng liên hệ quản trị viên."
                ),
                status_code=503,
            )

        parsed = urlparse(self.payment_url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise PaymentGatewayError(
                code="INVALID_PAYMENT_GATEWAY_URL",
                message="Cấu hình VNPAY_PAYMENT_URL không hợp lệ (bắt buộc sử dụng HTTPS).",
                status_code=503,
            )
        if not _is_allowed_vnpay_sandbox_host(parsed.hostname):
            raise PaymentGatewayError(
                code="LIVE_PAYMENT_GATEWAY_BLOCKED",
                message=(
                    "Hệ thống chỉ cho phép kết nối cổng thanh toán VNPay Sandbox "
                    "(sandbox.vnpayment.vn), không hỗ trợ giao dịch tiền thật."
                ),
                status_code=503,
            )

    def create_payment_url(self, request: PaymentUrlRequest) -> PaymentUrlResult:
        self.ensure_configured()

        if request.amount_vnd <= 0 or request.amount_vnd > _VNPAY_MAX_AMOUNT_VND:
            raise PaymentGatewayError(
                code="INVALID_DEPOSIT_AMOUNT",
                message="Số tiền cọc không nằm trong phạm vi hợp lệ của cổng thanh toán VNPay Sandbox.",
                status_code=400,
            )

        parsed_return = urlparse(request.return_url.strip())
        if parsed_return.scheme not in ("http", "https") or not parsed_return.hostname:
            raise PaymentGatewayError(
                code="INVALID_RETURN_URL",
                message="Cấu hình VNPAY_RETURN_URL không hợp lệ.",
                status_code=503,
            )

        created_vn = (
            request.created_at.replace(tzinfo=VN_TZ)
            if request.created_at.tzinfo is None
            else request.created_at.astimezone(VN_TZ)
        )
        expires_vn = (
            request.expires_at.replace(tzinfo=VN_TZ)
            if request.expires_at.tzinfo is None
            else request.expires_at.astimezone(VN_TZ)
        )
        if expires_vn.strftime(VNPAY_DATETIME_FORMAT) <= created_vn.strftime(
            VNPAY_DATETIME_FORMAT
        ):
            expires_vn = created_vn + timedelta(seconds=1)

        locale = "en" if request.locale == "en" else "vn"
        params: dict[str, str] = {
            "vnp_Version": self.version,
            "vnp_Command": "pay",
            "vnp_TmnCode": self.tmn_code,
            "vnp_Amount": str(request.amount_vnd * 100),
            "vnp_CurrCode": "VND",
            "vnp_TxnRef": request.txn_ref.strip(),
            "vnp_OrderInfo": sanitize_ascii_order_info(request.order_info),
            "vnp_OrderType": self.order_type,
            "vnp_Locale": locale,
            "vnp_ReturnUrl": request.return_url.strip(),
            "vnp_IpAddr": normalize_client_ip(request.client_ip),
            "vnp_CreateDate": created_vn.strftime(VNPAY_DATETIME_FORMAT),
            "vnp_ExpireDate": expires_vn.strftime(VNPAY_DATETIME_FORMAT),
        }
        if request.bank_code:
            params["vnp_BankCode"] = request.bank_code.strip().upper()

        query_string, signature = _build_vnpay_signed_query(params, self.hash_secret)
        full_url = f"{self.payment_url}?{query_string}&vnp_SecureHash={signature}"

        return PaymentUrlResult(
            payment_url=full_url,
            provider=self.provider_code,
            provider_label=self.provider_label,
            is_sandbox=True,
            expires_at=expires_vn,
        )

    def verify_callback(
        self, params: Mapping[str, str]
    ) -> CallbackVerificationResult:
        """Xác thực chữ ký HMAC-SHA512 của tham số callback/IPN VNPay (dùng ở US-25)."""
        self.ensure_configured()

        received_hash = str(params.get("vnp_SecureHash", "") or "").strip()
        if not received_hash:
            return CallbackVerificationResult(
                is_valid=False,
                reason="Thiếu chữ ký vnp_SecureHash.",
            )

        _, expected_hash = _build_vnpay_signed_query(params, self.hash_secret)
        if not hmac.compare_digest(expected_hash.lower(), received_hash.lower()):
            return CallbackVerificationResult(
                is_valid=False,
                txn_ref=params.get("vnp_TxnRef"),
                reason="Chữ ký HMAC-SHA512 không khớp.",
            )

        raw_tmn_code = str(params.get("vnp_TmnCode", "") or "").strip()
        if raw_tmn_code and raw_tmn_code != self.tmn_code:
            return CallbackVerificationResult(
                is_valid=False,
                txn_ref=params.get("vnp_TxnRef"),
                reason="Mã website vnp_TmnCode không khớp cấu hình hệ thống.",
            )

        amount_vnd: int | None = None
        raw_amount = str(params.get("vnp_Amount", "") or "").strip()
        if raw_amount.isdigit():
            raw_int = int(raw_amount)
            if raw_int % 100 == 0:
                amount_vnd = raw_int // 100

        raw_provider_txn = str(params.get("vnp_TransactionNo", "") or "").strip()
        # VNPay trả "0" khi giao dịch thất bại/khách hủy -> chuẩn hóa về None để tránh trùng UNIQUE
        provider_txn_id = (
            raw_provider_txn if raw_provider_txn and raw_provider_txn != "0" else None
        )

        raw_response_code = str(params.get("vnp_ResponseCode", "") or "").strip()
        response_code = raw_response_code or None

        raw_txn_status = str(params.get("vnp_TransactionStatus", "") or "").strip()
        txn_status = raw_txn_status or None

        is_success = response_code == "00" and (
            txn_status is None or txn_status == "00"
        )
        return CallbackVerificationResult(
            is_valid=True,
            txn_ref=str(params.get("vnp_TxnRef", "") or "").strip() or None,
            provider_txn_id=provider_txn_id,
            amount_vnd=amount_vnd,
            response_code=response_code,
            transaction_status=txn_status,
            is_success=is_success,
        )

    def refund_transaction(self, **kwargs: Any) -> dict[str, Any]:
        raise NotImplementedError(
            "API hoàn cọc tự động thuộc Backlog dự phòng US-48 (chưa kích hoạt ở MVP)."
        )
