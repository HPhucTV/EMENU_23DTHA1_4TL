"""Cấu hình trung tâm của Back-end (Pydantic Settings v2)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Nhà hàng Ẩm thực Vườn Phố — E-Menu API"
    app_env: str = "development"
    app_version: str = "0.1.0"
    restaurant_name: str = "Nhà hàng Ẩm thực Vườn Phố"
    timezone: str = "Asia/Ho_Chi_Minh"
    currency: str = "VND"

    database_url: str = "postgresql+psycopg://emenu_user@localhost:5432/emenu_db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cors_origin_regex: str = ""

    jwt_secret_key: str = "changeme"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    jwt_remember_expire_days: int = 7
    max_failed_login_attempts: int = 5
    account_lockout_minutes: int = 15
    frontend_base_url: str = "http://localhost:5173"
    email_verify_expire_hours: int = 24
    password_reset_expire_minutes: int = 15

    email_provider: str = "console"  # console | smtp | brevo
    brevo_api_key: str = ""
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = False
    email_from_name: str = "Nhà hàng Ẩm thực Vườn Phố"
    email_from_address: str = "no-reply@vuonpho.vn"

    # Cổng thanh toán đặt cọc Sandbox (FR-07 — US-24, US-25; không lưu số thẻ)
    payment_provider: str = "vnpay"
    vnpay_tmn_code: str = ""
    vnpay_hash_secret: str = ""
    vnpay_payment_url: str = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
    vnpay_api_url: str = (
        "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction"
    )
    vnpay_return_url: str = ""
    vnpay_ipn_url: str = ""
    vnpay_version: str = "2.1.0"
    vnpay_order_type: str = "other"
    # Tạm khóa bước chuyển khoản/cổng thanh toán và xác nhận đặt bàn thành công ngay
    # (mặc định False để giữ chuẩn VNPay Sandbox US-24/US-25; bật True qua env khi cần)
    payment_auto_confirm_bypass: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def sqlalchemy_database_url(self) -> str:
        """Chuẩn hóa URL PostgreSQL sang driver psycopg v3 cho SQLAlchemy 2.0."""
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def effective_vnpay_return_url(self) -> str:
        """URL trình duyệt quay về sau khi thao tác trên cổng VNPay Sandbox."""
        configured = self.vnpay_return_url.strip()
        if configured:
            return configured
        return f"{self.frontend_base_url.rstrip('/')}/payment/vnpay-return"


@lru_cache
def get_settings() -> Settings:
    return Settings()
