"""Lớp trừu tượng PaymentGatewayBase (Strategy Pattern) & tiện ích chung (FR-07 — US-24, US-25).

Thiết kế theo `docs/PAYMENT_EMAIL_SMS_RESEARCH.md` (§2.3):
- Tách biệt logic `Reservation` & `DepositTransaction` khỏi nhà cung cấp cụ thể.
- Cung cấp 3 phương thức chuẩn: `create_payment_url()`, `verify_callback()`, `refund_transaction()`.
- Không bao giờ tiếp nhận, ghi log hay lưu trữ số thẻ thanh toán.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
import ipaddress
import re
from typing import Any
import unicodedata

_NON_ASCII_ORDER_INFO_RE = re.compile(r"[^A-Za-z0-9 -]+")
_MULTI_SPACE_RE = re.compile(r"\s+")


class PaymentGatewayError(Exception):
    """Ngoại lệ tầng cổng thanh toán (thiếu cấu hình, URL ngoài Sandbox, lỗi tạo yêu cầu)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 503,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class PaymentUrlRequest:
    """Tham số chuẩn để khởi tạo URL thanh toán tại cổng Sandbox (không chứa số thẻ)."""

    txn_ref: str
    amount_vnd: int
    order_info: str
    client_ip: str
    created_at: datetime
    expires_at: datetime
    return_url: str
    locale: str = "vn"
    bank_code: str | None = None


@dataclass(frozen=True)
class PaymentUrlResult:
    """Kết quả tạo URL chuyển hướng sang cổng thanh toán Sandbox."""

    payment_url: str
    provider: str
    provider_label: str
    is_sandbox: bool
    expires_at: datetime


@dataclass(frozen=True)
class CallbackVerificationResult:
    """Kết quả xác thực chữ ký HMAC cho callback/IPN (dùng lại ở US-25)."""

    is_valid: bool
    txn_ref: str | None = None
    provider_txn_id: str | None = None
    amount_vnd: int | None = None
    response_code: str | None = None
    transaction_status: str | None = None
    is_success: bool = False
    reason: str | None = None


def normalize_client_ip(raw_ip: str | None) -> str:
    """Chuẩn hóa địa chỉ IP client về IPv4 hợp lệ theo yêu cầu cổng VNPay Sandbox."""
    if not raw_ip:
        return "127.0.0.1"

    first_hop = raw_ip.split(",", 1)[0].strip()
    if not first_hop:
        return "127.0.0.1"

    # Gỡ ngoặc vuông IPv6 hoặc cổng nếu reverse proxy đính kèm
    if first_hop.startswith("[") and "]" in first_hop:
        first_hop = first_hop[1 : first_hop.index("]")]
    elif first_hop.count(":") == 1 and "." in first_hop:
        first_hop = first_hop.split(":", 1)[0]

    try:
        addr = ipaddress.ip_address(first_hop)
    except ValueError:
        return "127.0.0.1"

    if isinstance(addr, ipaddress.IPv4Address):
        return str(addr)
    if addr.ipv4_mapped is not None:
        return str(addr.ipv4_mapped)
    return "127.0.0.1"


def sanitize_ascii_order_info(text: str, *, max_length: int = 255) -> str:
    """Chuyển mô tả giao dịch sang ASCII không dấu, không ký tự đặc biệt cho cổng thanh toán."""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    normalized = (
        unicodedata.normalize("NFKD", replaced)
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    cleaned = _NON_ASCII_ORDER_INFO_RE.sub(" ", normalized)
    collapsed = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    if not collapsed:
        return "Dat coc ban Nha hang Vuon Pho"
    return collapsed[:max_length].strip()


class PaymentGatewayBase(ABC):
    """Giao diện Strategy chung cho mọi cổng thanh toán Sandbox."""

    provider_code: str
    provider_label: str
    is_sandbox: bool = True

    @abstractmethod
    def ensure_configured(self) -> None:
        """Kiểm tra biến môi trường & ràng buộc chỉ dùng cổng Sandbox."""

    @abstractmethod
    def create_payment_url(self, request: PaymentUrlRequest) -> PaymentUrlResult:
        """Tạo URL chuyển hướng đã ký chữ ký điện tử sang cổng thanh toán Sandbox."""

    @abstractmethod
    def verify_callback(
        self, params: Mapping[str, str]
    ) -> CallbackVerificationResult:
        """Xác thực chữ ký HMAC-SHA512/256 của dữ liệu callback/IPN (phục vụ US-25)."""

    @abstractmethod
    def refund_transaction(self, **kwargs: Any) -> dict[str, Any]:
        """Gọi API hoàn cọc tự động (Backlog dự phòng US-48)."""
