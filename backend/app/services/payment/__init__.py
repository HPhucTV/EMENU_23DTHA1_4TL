"""Factory khởi tạo cổng thanh toán Sandbox theo cấu hình `PAYMENT_PROVIDER` (FR-07)."""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.services.payment.base import (
    CallbackVerificationResult,
    PaymentGatewayBase,
    PaymentGatewayError,
    PaymentUrlRequest,
    PaymentUrlResult,
    normalize_client_ip,
    sanitize_ascii_order_info,
)
from app.services.payment.vnpay_gateway import VNPayGateway


def get_payment_gateway(
    provider: str | None = None,
    settings: Settings | None = None,
) -> PaymentGatewayBase:
    """Trả về adapter cổng thanh toán Sandbox tương ứng với `provider`."""
    cfg = settings or get_settings()
    selected = (provider or cfg.payment_provider or "vnpay").strip().lower()

    if selected == "vnpay":
        return VNPayGateway(
            tmn_code=cfg.vnpay_tmn_code,
            hash_secret=cfg.vnpay_hash_secret,
            payment_url=cfg.vnpay_payment_url,
            version=cfg.vnpay_version,
            order_type=cfg.vnpay_order_type,
        )

    raise PaymentGatewayError(
        code="UNSUPPORTED_PAYMENT_PROVIDER",
        message=(
            f"Cổng thanh toán '{selected}' chưa được hỗ trợ. "
            "Hệ thống hiện hỗ trợ VNPay Sandbox (vnpay)."
        ),
        status_code=400,
    )


__all__ = [
    "CallbackVerificationResult",
    "PaymentGatewayBase",
    "PaymentGatewayError",
    "PaymentUrlRequest",
    "PaymentUrlResult",
    "VNPayGateway",
    "get_payment_gateway",
    "normalize_client_ip",
    "sanitize_ascii_order_info",
]
