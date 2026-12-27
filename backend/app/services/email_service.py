"""Dịch vụ gửi Email (hỗ trợ Console/Test, Mailpit/SMTP và Brevo REST API kèm retry <= 3 lần)."""

from __future__ import annotations

from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid
import html
import logging
import secrets
import smtplib
import time

import httpx

from app.core.config import get_settings
from app.core.timezone import format_vnd

logger = logging.getLogger(__name__)

MAX_EMAIL_RETRY_ATTEMPTS = 3
DEFAULT_REFUND_FULL_HOURS = 24
DEFAULT_REFUND_HALF_HOURS = 2


def _build_cancellation_policy_lines(
    *,
    refund_full_hours: int = DEFAULT_REFUND_FULL_HOURS,
    refund_half_hours: int = DEFAULT_REFUND_HALF_HOURS,
) -> tuple[tuple[str, str], ...]:
    """Sinh 3 mốc chính sách hủy & hoàn cọc từ tham số cấu hình động (business_configs — US-20)."""
    return (
        (f"Trước giờ hẹn từ {refund_full_hours} giờ", "Hoàn 100% tiền cọc"),
        (
            f"Từ {refund_half_hours} đến dưới {refund_full_hours} giờ trước giờ hẹn",
            "Hoàn 50% tiền cọc",
        ),
        (
            f"Dưới {refund_half_hours} giờ hoặc không đến (No-show)",
            "Không hoàn cọc (0%)",
        ),
    )


@dataclass
class OutboxEmail:
    to_email: str
    to_name: str
    subject: str
    html_body: str
    text_body: str
    verification_url: str | None = None
    event_type: str | None = None
    reservation_code: str | None = None


@dataclass
class EmailSendResult:
    """Kết quả chi tiết một lượt gửi email kèm số lần thử lại và mã thông điệp từ nhà cung cấp."""

    success: bool
    provider: str
    attempts: int
    retries_used: int
    provider_message_id: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class ReservationEmailItem:
    """Thông tin một món đặt trước (giá chốt) hiển thị trong email gửi khách hàng."""

    dish_name: str
    quantity: int
    unit_price_locked: int
    line_total: int
    note: str | None = None


# Hộp thư bộ nhớ phục vụ kiểm tra trên môi trường dev/test khi EMAIL_PROVIDER=console
_DEV_OUTBOX: list[OutboxEmail] = []


def get_dev_outbox() -> list[OutboxEmail]:
    return list(_DEV_OUTBOX)


def clear_dev_outbox() -> None:
    _DEV_OUTBOX.clear()


def _send_via_smtp(msg: OutboxEmail) -> str:
    settings = get_settings()
    message_id = make_msgid(domain="vuonpho.vn")
    mime = EmailMessage()
    mime["Subject"] = msg.subject
    mime["From"] = f"{settings.email_from_name} <{settings.email_from_address}>"
    mime["To"] = f"{msg.to_name} <{msg.to_email}>"
    mime["Message-ID"] = message_id
    mime.set_content(msg.text_body)
    mime.add_alternative(msg.html_body, subtype="html")

    with smtplib.SMTP(
        settings.smtp_host, settings.smtp_port, timeout=8
    ) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(mime)
    return message_id[:120]


def _send_via_brevo(msg: OutboxEmail) -> str | None:
    settings = get_settings()
    if not settings.brevo_api_key:
        raise RuntimeError("Thiếu BREVO_API_KEY khi EMAIL_PROVIDER=brevo.")

    response = httpx.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={
            "api-key": settings.brevo_api_key,
            "accept": "application/json",
            "content-type": "application/json",
        },
        json={
            "sender": {
                "name": settings.email_from_name,
                "email": settings.email_from_address,
            },
            "to": [{"email": msg.to_email, "name": msg.to_name}],
            "subject": msg.subject,
            "htmlContent": msg.html_body,
            "textContent": msg.text_body,
        },
        timeout=8.0,
    )
    response.raise_for_status()
    try:
        payload = response.json()
        raw_id = payload.get("messageId") if isinstance(payload, dict) else None
        if raw_id:
            return str(raw_id)[:120]
    except ValueError:
        pass
    return None


def send_email_with_result(
    msg: OutboxEmail,
    *,
    max_retries: int = MAX_EMAIL_RETRY_ATTEMPTS,
    retry_backoff_seconds: float | None = None,
) -> EmailSendResult:
    """Gửi email theo nhà cung cấp cấu hình, tự động thử lại tối đa `max_retries` lần và trả kết quả chi tiết."""
    settings = get_settings()
    provider = settings.email_provider.strip().lower() or "console"
    total_attempts = max(1, min(max_retries, MAX_EMAIL_RETRY_ATTEMPTS))

    if provider == "console":
        _DEV_OUTBOX.append(msg)
        msg_id = f"console-{secrets.token_hex(6)}"
        logger.info(
            "[EMAIL-CONSOLE] Đã gửi '%s' tới <%s> (id=%s)%s",
            msg.subject,
            msg.to_email,
            msg_id,
            f" | Link: {msg.verification_url}" if msg.verification_url else "",
        )
        return EmailSendResult(
            success=True,
            provider="console",
            attempts=1,
            retries_used=0,
            provider_message_id=msg_id,
            error_message=None,
        )

    base_backoff = (
        0.0
        if settings.app_env.strip().lower() == "test"
        else 0.2
    )
    effective_backoff = (
        max(0.0, retry_backoff_seconds)
        if retry_backoff_seconds is not None
        else base_backoff
    )

    last_error: str | None = None
    for attempt in range(1, total_attempts + 1):
        try:
            if provider == "brevo":
                provider_msg_id = _send_via_brevo(msg)
            else:
                provider_msg_id = _send_via_smtp(msg)
            return EmailSendResult(
                success=True,
                provider=provider,
                attempts=attempt,
                retries_used=attempt - 1,
                provider_message_id=provider_msg_id,
                error_message=None,
            )
        except Exception as exc:  # noqa: BLE001
            last_error = f"{exc.__class__.__name__}: {exc}".strip()[:500]
            logger.warning(
                "Gửi email tới %s thất bại (lần %d/%d, provider=%s): %s",
                msg.to_email,
                attempt,
                total_attempts,
                provider,
                last_error,
            )
            if attempt < total_attempts and effective_backoff > 0:
                time.sleep(effective_backoff * attempt)

    return EmailSendResult(
        success=False,
        provider=provider,
        attempts=total_attempts,
        retries_used=total_attempts,
        provider_message_id=None,
        error_message=last_error or "Không thể gửi email sau các lần thử lại.",
    )


def send_email_with_retry(msg: OutboxEmail, max_retries: int = 3) -> bool:
    """Gửi email theo nhà cung cấp cấu hình, tự động thử lại tối đa 3 lần khi lỗi mạng."""
    result = send_email_with_result(msg, max_retries=max_retries)
    return result.success


def _build_action_email_html(
    *,
    heading: str,
    full_name: str,
    intro_text: str,
    cta_label: str,
    action_url: str,
    expiry_note: str,
) -> str:
    """Tạo mẫu HTML thống nhất mang nhận diện Vườn Phố cho các email có liên kết hành động."""
    safe_name = html.escape(full_name)
    safe_heading = html.escape(heading)
    safe_cta = html.escape(cta_label)
    safe_url = html.escape(action_url, quote=True)
    return f"""
    <div style="font-family: 'Be Vietnam Pro', Arial, sans-serif; background:#F8F7F3; padding:24px; color:#1C2420;">
      <div style="max-width:560px; margin:0 auto; background:#FFFFFF; border-radius:16px; padding:32px; border:1px solid #E5E2DC;">
        <p style="font-size:12px; letter-spacing:0.16em; text-transform:uppercase; color:#1E4332; margin:0 0 8px;">
          Nhà hàng Ẩm thực Vườn Phố
        </p>
        <h2 style="margin:0 0 16px; color:#1E4332;">{safe_heading}</h2>
        <p>Xin chào <strong>{safe_name}</strong>,</p>
        <p>{intro_text}</p>
        <p style="margin:24px 0;">
          <a href="{safe_url}"
             style="display:inline-block; background:#1E4332; color:#FFFFFF; text-decoration:none; padding:12px 24px; border-radius:8px; font-weight:600;">
            {safe_cta}
          </a>
        </p>
        <p style="font-size:13px; color:#57534E;">
          {expiry_note}<br/>
          Hoặc sao chép đường dẫn: <a href="{safe_url}" style="color:#1E4332;">{safe_url}</a>
        </p>
      </div>
    </div>
    """.strip()


def _render_policy_html_and_text(
    *,
    refund_full_hours: int = DEFAULT_REFUND_FULL_HOURS,
    refund_half_hours: int = DEFAULT_REFUND_HALF_HOURS,
) -> tuple[str, str]:
    """Tạo khối HTML và văn bản thuần cho chính sách hủy & hoàn cọc theo cấu hình động."""
    policy_lines = _build_cancellation_policy_lines(
        refund_full_hours=refund_full_hours,
        refund_half_hours=refund_half_hours,
    )
    html_rows = "".join(
        (
            "<tr>"
            f'<td style="padding:6px 0; color:#44403C; font-size:13px;">{html.escape(cond)}</td>'
            f'<td style="padding:6px 0; text-align:right; font-weight:600; color:#1E4332; font-size:13px;">{html.escape(label)}</td>'
            "</tr>"
        )
        for cond, label in policy_lines
    )
    policy_html = (
        '<div style="margin-top:20px; padding:16px; background:#F8F7F3; border-radius:12px; border:1px solid #E5E2DC;">'
        '<p style="margin:0 0 8px; font-size:12px; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:#1E4332;">'
        "Chính sách hủy đặt chỗ &amp; hoàn cọc"
        "</p>"
        f'<table style="width:100%; border-collapse:collapse;">{html_rows}</table>'
        '<p style="margin:8px 0 0; font-size:12px; color:#57534E;">'
        "Khoản cọc được trừ trực tiếp vào hóa đơn khi dùng bữa tại nhà hàng. "
        "Môi trường thử nghiệm (Sandbox) — không lưu thông tin thẻ thanh toán."
        "</p>"
        "</div>"
    )
    policy_text = "\n".join(
        [
            "Chính sách hủy đặt chỗ & hoàn cọc:",
            *[f"- {cond}: {label}" for cond, label in policy_lines],
            "- Khoản cọc được trừ trực tiếp vào hóa đơn khi dùng bữa.",
        ]
    )
    return policy_html, policy_text


def _render_preorder_items_html_and_text(
    items: list[ReservationEmailItem],
    total_food_amount: int,
) -> tuple[str, str]:
    if not items:
        return "", "Món đặt trước: Chưa đặt món trước (có thể chọn tại nhà hàng)."

    rows_html = "".join(
        (
            "<tr>"
            f'<td style="padding:6px 0; font-size:13px; color:#1C2420;">'
            f"{html.escape(it.dish_name)} × {it.quantity}"
            + (
                f'<div style="font-size:11px; color:#78716C;">Ghi chú: {html.escape(it.note)}</div>'
                if it.note
                else ""
            )
            + "</td>"
            f'<td style="padding:6px 0; text-align:right; font-size:13px; font-weight:600; color:#1C2420;">{html.escape(format_vnd(it.line_total))}</td>'
            "</tr>"
        )
        for it in items
    )
    items_html = (
        '<div style="margin-top:16px; padding-top:14px; border-top:1px solid #ECE9E2;">'
        '<p style="margin:0 0 8px; font-size:12px; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:#57534E;">'
        f"Món đặt trước (giá đã chốt — Tổng {html.escape(format_vnd(total_food_amount))})"
        "</p>"
        f'<table style="width:100%; border-collapse:collapse;">{rows_html}</table>'
        "</div>"
    )
    text_lines = [f"Món đặt trước (Tổng {format_vnd(total_food_amount)}):"]
    for it in items:
        note_part = f" ({it.note})" if it.note else ""
        text_lines.append(
            f"- {it.dish_name} × {it.quantity} (giá chốt {format_vnd(it.unit_price_locked)}): {format_vnd(it.line_total)}{note_part}"
        )
    return items_html, "\n".join(text_lines)


def build_reservation_confirmed_email(
    *,
    to_email: str,
    customer_name: str,
    reservation_code: str,
    booking_date_str: str,
    start_time: str,
    end_time: str,
    area_name: str,
    table_code: str,
    guest_count: int,
    deposit_paid: int,
    total_food_amount: int,
    items: list[ReservationEmailItem],
    note: str | None = None,
    refund_full_hours: int = DEFAULT_REFUND_FULL_HOURS,
    refund_half_hours: int = DEFAULT_REFUND_HALF_HOURS,
    my_bookings_url: str | None = None,
) -> OutboxEmail:
    """Soạn email xác nhận đặt bàn sau khi đặt cọc thành công (FR-10 — US-27)."""
    settings = get_settings()
    base_url = settings.frontend_base_url.rstrip("/")
    manage_url = my_bookings_url or f"{base_url}/my-bookings"
    policy_html, policy_text = _render_policy_html_and_text(
        refund_full_hours=refund_full_hours,
        refund_half_hours=refund_half_hours,
    )
    items_html, items_text = _render_preorder_items_html_and_text(
        items, total_food_amount
    )

    subject = f"[Vườn Phố] Xác nhận đặt chỗ {reservation_code} — {booking_date_str} lúc {start_time}"
    safe_name = html.escape(customer_name)
    safe_code = html.escape(reservation_code)
    safe_area = html.escape(area_name)
    safe_table = html.escape(table_code)
    safe_note = html.escape(note) if note else "Không có ghi chú"
    safe_manage_url = html.escape(manage_url, quote=True)

    html_body = f"""
    <div style="font-family: 'Be Vietnam Pro', Arial, sans-serif; background:#F8F7F3; padding:24px; color:#1C2420;">
      <div style="max-width:600px; margin:0 auto; background:#FFFFFF; border-radius:16px; padding:32px; border:1px solid #E5E2DC;">
        <p style="font-size:12px; letter-spacing:0.16em; text-transform:uppercase; color:#1E4332; margin:0 0 8px;">
          {html.escape(settings.restaurant_name)} · TP. Hồ Chí Minh
        </p>
        <h2 style="margin:0 0 12px; color:#1E4332;">Đặt chỗ của bạn đã được xác nhận</h2>
        <p style="margin:0 0 16px; font-size:14px;">Xin chào <strong>{safe_name}</strong>, cảm ơn bạn đã hoàn tất đặt cọc. Nhà hàng đã giữ bàn chính thức cho cuộc hẹn của bạn:</p>
        <div style="padding:16px; background:#E9EFEA; border-radius:12px; text-align:center; margin-bottom:18px;">
          <p style="margin:0; font-size:11px; letter-spacing:0.14em; text-transform:uppercase; color:#1E4332;">Mã đặt chỗ</p>
          <p style="margin:6px 0 0; font-size:24px; font-weight:700; font-family:monospace; color:#163325;">{safe_code}</p>
        </div>
        <table style="width:100%; border-collapse:collapse; font-size:14px;">
          <tr><td style="padding:6px 0; color:#57534E;">Ngày dùng bữa</td><td style="padding:6px 0; text-align:right; font-weight:600;">{html.escape(booking_date_str)}</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Khung giờ</td><td style="padding:6px 0; text-align:right; font-weight:600;">{html.escape(start_time)}–{html.escape(end_time)} (GMT+7)</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Khu vực &amp; Bàn</td><td style="padding:6px 0; text-align:right; font-weight:600;">{safe_area} · Bàn {safe_table} ({guest_count} khách)</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Tiền cọc đã thanh toán</td><td style="padding:6px 0; text-align:right; font-weight:700; color:#1E4332;">{html.escape(format_vnd(deposit_paid))}</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Ghi chú</td><td style="padding:6px 0; text-align:right;">{safe_note}</td></tr>
        </table>
        {items_html}
        {policy_html}
        <p style="margin:22px 0 0;">
          <a href="{safe_manage_url}" style="display:inline-block; background:#1E4332; color:#FFFFFF; text-decoration:none; padding:12px 22px; border-radius:10px; font-weight:600; font-size:14px;">
            Xem Đặt chỗ của tôi →
          </a>
        </p>
      </div>
    </div>
    """.strip()

    text_body = (
        f"Xin chào {customer_name},\n\n"
        f"Đặt chỗ của bạn tại {settings.restaurant_name} đã được xác nhận.\n"
        f"- Mã đặt chỗ: {reservation_code}\n"
        f"- Ngày dùng bữa: {booking_date_str}\n"
        f"- Khung giờ: {start_time}–{end_time} (GMT+7)\n"
        f"- Khu vực & Bàn: {area_name} · Bàn {table_code} ({guest_count} khách)\n"
        f"- Tiền cọc đã thanh toán: {format_vnd(deposit_paid)}\n"
        f"- Ghi chú: {note or 'Không có ghi chú'}\n\n"
        f"{items_text}\n\n"
        f"{policy_text}\n\n"
        f"Quản lý đơn tại: {manage_url}\n"
        f"— {settings.restaurant_name} (TP.HCM · GMT+7)"
    )

    return OutboxEmail(
        to_email=to_email,
        to_name=customer_name,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        event_type="deposit_confirmed",
        reservation_code=reservation_code,
    )


def build_reservation_cancelled_email(
    *,
    to_email: str,
    customer_name: str,
    reservation_code: str,
    booking_date_str: str,
    start_time: str,
    end_time: str,
    area_name: str,
    table_code: str,
    guest_count: int,
    cancelled_at_str: str,
    deposit_paid: int,
    refund_amount: int,
    refund_txn_ref: str | None = None,
    cancel_reason: str | None = None,
    refund_full_hours: int = DEFAULT_REFUND_FULL_HOURS,
    refund_half_hours: int = DEFAULT_REFUND_HALF_HOURS,
    my_bookings_url: str | None = None,
) -> OutboxEmail:
    """Soạn email thông báo hủy đặt chỗ kèm thông tin giải phóng bàn, hoàn cọc & chính sách hủy (FR-10 — US-27)."""
    settings = get_settings()
    base_url = settings.frontend_base_url.rstrip("/")
    manage_url = my_bookings_url or f"{base_url}/my-bookings"
    policy_html, policy_text = _render_policy_html_and_text(
        refund_full_hours=refund_full_hours,
        refund_half_hours=refund_half_hours,
    )

    subject = f"[Vườn Phố] Xác nhận hủy đặt chỗ {reservation_code}"
    safe_name = html.escape(customer_name)
    safe_code = html.escape(reservation_code)
    safe_area = html.escape(area_name)
    safe_table = html.escape(table_code)
    safe_reason = html.escape(cancel_reason) if cancel_reason else "Không ghi lý do"
    safe_manage_url = html.escape(manage_url, quote=True)

    if refund_amount > 0:
        refund_summary = (
            f"Yêu cầu hoàn cọc {format_vnd(refund_amount)}"
            + (f" (mã {refund_txn_ref})" if refund_txn_ref else "")
            + " đã được gửi tới Quản lý nhà hàng xử lý."
        )
    elif deposit_paid > 0:
        refund_summary = (
            f"Theo chính sách hủy hiện hành, khoản cọc {format_vnd(deposit_paid)} "
            "không phát sinh hoàn lại."
        )
    else:
        refund_summary = "Đơn chưa thanh toán cọc nên không phát sinh yêu cầu hoàn tiền."

    html_body = f"""
    <div style="font-family: 'Be Vietnam Pro', Arial, sans-serif; background:#F8F7F3; padding:24px; color:#1C2420;">
      <div style="max-width:600px; margin:0 auto; background:#FFFFFF; border-radius:16px; padding:32px; border:1px solid #E5E2DC;">
        <p style="font-size:12px; letter-spacing:0.16em; text-transform:uppercase; color:#8F3A2E; margin:0 0 8px;">
          {html.escape(settings.restaurant_name)} · Thông báo hủy đặt chỗ
        </p>
        <h2 style="margin:0 0 12px; color:#1C2420;">Đơn đặt chỗ {safe_code} đã được hủy</h2>
        <p style="margin:0 0 16px; font-size:14px;">Xin chào <strong>{safe_name}</strong>, hệ thống đã ghi nhận yêu cầu hủy đặt chỗ của bạn và giải phóng bàn <strong>{safe_table}</strong>.</p>
        <table style="width:100%; border-collapse:collapse; font-size:14px;">
          <tr><td style="padding:6px 0; color:#57534E;">Mã đặt chỗ</td><td style="padding:6px 0; text-align:right; font-weight:700; font-family:monospace;">{safe_code}</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Ngày &amp; giờ hẹn cũ</td><td style="padding:6px 0; text-align:right; font-weight:600;">{html.escape(booking_date_str)} · {html.escape(start_time)}–{html.escape(end_time)} (GMT+7)</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Khu vực &amp; Bàn</td><td style="padding:6px 0; text-align:right; font-weight:600;">{safe_area} · Bàn {safe_table} ({guest_count} khách)</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Thời điểm hủy</td><td style="padding:6px 0; text-align:right;">{html.escape(cancelled_at_str)} (GMT+7)</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Lý do hủy</td><td style="padding:6px 0; text-align:right;">{safe_reason}</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Tiền cọc đã thanh toán</td><td style="padding:6px 0; text-align:right;">{html.escape(format_vnd(deposit_paid))}</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Số tiền hoàn cọc</td><td style="padding:6px 0; text-align:right; font-weight:700; color:#1E4332;">{html.escape(format_vnd(refund_amount))}</td></tr>
        </table>
        <div style="margin-top:16px; padding:12px 14px; background:#F6E4E1; border-radius:10px; font-size:13px; color:#8F3A2E;">
          {html.escape(refund_summary)}
        </div>
        {policy_html}
        <p style="margin:22px 0 0;">
          <a href="{safe_manage_url}" style="display:inline-block; background:#1E4332; color:#FFFFFF; text-decoration:none; padding:12px 22px; border-radius:10px; font-weight:600; font-size:14px;">
            Xem lịch sử Đặt chỗ của tôi →
          </a>
        </p>
      </div>
    </div>
    """.strip()

    text_body = (
        f"Xin chào {customer_name},\n\n"
        f"Đơn đặt chỗ {reservation_code} tại {settings.restaurant_name} đã được chuyển sang trạng thái Đã hủy và bàn {table_code} đã được giải phóng.\n"
        f"- Mã đặt chỗ: {reservation_code}\n"
        f"- Ngày & giờ hẹn cũ: {booking_date_str} · {start_time}–{end_time} (GMT+7)\n"
        f"- Khu vực & Bàn: {area_name} · Bàn {table_code} ({guest_count} khách)\n"
        f"- Thời điểm hủy: {cancelled_at_str} (GMT+7)\n"
        f"- Lý do hủy: {cancel_reason or 'Không ghi lý do'}\n"
        f"- Tiền cọc đã thanh toán: {format_vnd(deposit_paid)}\n"
        f"- Số tiền hoàn cọc: {format_vnd(refund_amount)}\n"
        f"- Ghi nhận hoàn cọc: {refund_summary}\n\n"
        f"{policy_text}\n\n"
        f"Xem chi tiết tại: {manage_url}\n"
        f"— {settings.restaurant_name} (TP.HCM · GMT+7)"
    )

    return OutboxEmail(
        to_email=to_email,
        to_name=customer_name,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        event_type="reservation_cancelled",
        reservation_code=reservation_code,
    )


def build_refund_notice_email(
    *,
    to_email: str,
    customer_name: str,
    reservation_code: str,
    booking_date_str: str,
    start_time: str,
    end_time: str,
    area_name: str,
    table_code: str,
    refund_amount: int,
    refund_txn_ref: str | None = None,
    refund_full_hours: int = DEFAULT_REFUND_FULL_HOURS,
    refund_half_hours: int = DEFAULT_REFUND_HALF_HOURS,
    my_bookings_url: str | None = None,
) -> OutboxEmail:
    """Soạn email thông báo đã tiếp nhận yêu cầu hoàn cọc để Quản lý xử lý (FR-09, FR-10)."""
    settings = get_settings()
    base_url = settings.frontend_base_url.rstrip("/")
    manage_url = my_bookings_url or f"{base_url}/my-bookings"
    policy_html, policy_text = _render_policy_html_and_text(
        refund_full_hours=refund_full_hours,
        refund_half_hours=refund_half_hours,
    )

    subject = f"[Vườn Phố] Thông báo yêu cầu hoàn cọc cho đơn {reservation_code}"
    safe_name = html.escape(customer_name)
    safe_code = html.escape(reservation_code)
    safe_ref = html.escape(refund_txn_ref) if refund_txn_ref else "Đang đối soát"
    safe_manage_url = html.escape(manage_url, quote=True)

    html_body = f"""
    <div style="font-family: 'Be Vietnam Pro', Arial, sans-serif; background:#F8F7F3; padding:24px; color:#1C2420;">
      <div style="max-width:600px; margin:0 auto; background:#FFFFFF; border-radius:16px; padding:32px; border:1px solid #E5E2DC;">
        <p style="font-size:12px; letter-spacing:0.16em; text-transform:uppercase; color:#1E4332; margin:0 0 8px;">
          {html.escape(settings.restaurant_name)} · Yêu cầu hoàn cọc
        </p>
        <h2 style="margin:0 0 12px; color:#1E4332;">Đã ghi nhận yêu cầu hoàn cọc</h2>
        <p style="margin:0 0 16px; font-size:14px;">Xin chào <strong>{safe_name}</strong>, hệ thống đã tạo yêu cầu hoàn cọc cho đơn đặt chỗ <strong>{safe_code}</strong> để Quản lý kiểm tra và xử lý.</p>
        <table style="width:100%; border-collapse:collapse; font-size:14px;">
          <tr><td style="padding:6px 0; color:#57534E;">Mã đặt chỗ</td><td style="padding:6px 0; text-align:right; font-weight:700; font-family:monospace;">{safe_code}</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Mã yêu cầu hoàn</td><td style="padding:6px 0; text-align:right; font-family:monospace; font-weight:600;">{safe_ref}</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Khung giờ &amp; Bàn</td><td style="padding:6px 0; text-align:right;">{html.escape(booking_date_str)} · {html.escape(start_time)}–{html.escape(end_time)} · {html.escape(area_name)} ({html.escape(table_code)})</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Số tiền hoàn dự kiến</td><td style="padding:6px 0; text-align:right; font-weight:700; color:#1E4332;">{html.escape(format_vnd(refund_amount))}</td></tr>
        </table>
        {policy_html}
        <p style="margin:22px 0 0;">
          <a href="{safe_manage_url}" style="display:inline-block; background:#1E4332; color:#FFFFFF; text-decoration:none; padding:12px 22px; border-radius:10px; font-weight:600; font-size:14px;">
            Theo dõi tại Đặt chỗ của tôi →
          </a>
        </p>
      </div>
    </div>
    """.strip()

    text_body = (
        f"Xin chào {customer_name},\n\n"
        f"Hệ thống {settings.restaurant_name} đã ghi nhận yêu cầu hoàn cọc cho đơn {reservation_code}.\n"
        f"- Mã đặt chỗ: {reservation_code}\n"
        f"- Mã yêu cầu hoàn: {refund_txn_ref or 'Đang đối soát'}\n"
        f"- Khung giờ & Bàn: {booking_date_str} · {start_time}–{end_time} (GMT+7) · {area_name} ({table_code})\n"
        f"- Số tiền hoàn dự kiến: {format_vnd(refund_amount)}\n\n"
        f"{policy_text}\n\n"
        f"Theo dõi tại: {manage_url}\n"
        f"— {settings.restaurant_name} (TP.HCM · GMT+7)"
    )

    return OutboxEmail(
        to_email=to_email,
        to_name=customer_name,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        event_type="refund_notice",
        reservation_code=reservation_code,
    )


def build_reservation_updated_email(
    *,
    to_email: str,
    customer_name: str,
    reservation_code: str,
    old_booking_date_str: str,
    old_start_time: str,
    old_end_time: str,
    old_area_name: str,
    old_table_code: str,
    new_booking_date_str: str,
    new_start_time: str,
    new_end_time: str,
    new_area_name: str,
    new_table_code: str,
    guest_count: int,
    updated_at_str: str,
    change_reason: str | None = None,
    my_bookings_url: str | None = None,
) -> OutboxEmail:
    """Soạn email thông báo thay đổi bàn / khung giờ đặt chỗ từ nhà hàng (FR-08, FR-10 — US-33)."""
    settings = get_settings()
    base_url = settings.frontend_base_url.rstrip("/")
    manage_url = my_bookings_url or f"{base_url}/my-bookings"

    subject = f"[Vườn Phố] Cập nhật bàn / giờ cho đơn đặt chỗ {reservation_code}"
    safe_name = html.escape(customer_name)
    safe_code = html.escape(reservation_code)
    safe_reason = (
        html.escape(change_reason)
        if change_reason
        else "Điều chỉnh sắp xếp phục vụ theo tình hình thực tế."
    )
    safe_manage_url = html.escape(manage_url, quote=True)

    old_slot = f"{old_booking_date_str} · {old_start_time}–{old_end_time} (GMT+7)"
    new_slot = f"{new_booking_date_str} · {new_start_time}–{new_end_time} (GMT+7)"
    old_loc = f"{old_area_name} · Bàn {old_table_code}"
    new_loc = f"{new_area_name} · Bàn {new_table_code}"

    html_body = f"""
    <div style="font-family: 'Be Vietnam Pro', Arial, sans-serif; background:#F8F7F3; padding:24px; color:#1C2420;">
      <div style="max-width:600px; margin:0 auto; background:#FFFFFF; border-radius:16px; padding:32px; border:1px solid #E5E2DC;">
        <p style="font-size:12px; letter-spacing:0.16em; text-transform:uppercase; color:#1E4332; margin:0 0 8px;">
          {html.escape(settings.restaurant_name)} · Cập nhật đơn đặt chỗ
        </p>
        <h2 style="margin:0 0 12px; color:#1E4332;">Thông tin đặt bàn của bạn đã được cập nhật</h2>
        <p style="margin:0 0 16px; font-size:14px;">Xin chào <strong>{safe_name}</strong>, nhà hàng vừa cập nhật bàn hoặc khung giờ cho đơn đặt chỗ <strong>{safe_code}</strong> ({guest_count} khách):</p>

        <div style="background:#F8F7F3; border-radius:12px; padding:16px; border:1px solid #E5E2DC; margin-bottom:16px;">
          <p style="margin:0 0 8px; font-size:12px; text-transform:uppercase; letter-spacing:0.1em; color:#78716C; font-weight:700;">Thông tin trước khi đổi</p>
          <p style="margin:0 0 4px; font-size:14px; color:#57534E; text-decoration:line-through;">{html.escape(old_slot)}</p>
          <p style="margin:0; font-size:14px; color:#57534E; text-decoration:line-through;">{html.escape(old_loc)}</p>
        </div>

        <div style="background:#F0FDF4; border-radius:12px; padding:16px; border:1px solid #BBF7D0; margin-bottom:16px;">
          <p style="margin:0 0 8px; font-size:12px; text-transform:uppercase; letter-spacing:0.1em; color:#15803D; font-weight:700;">Thông tin mới đã xác nhận</p>
          <p style="margin:0 0 4px; font-size:15px; font-weight:700; color:#1C2420;">{html.escape(new_slot)}</p>
          <p style="margin:0; font-size:15px; font-weight:700; color:#1E4332;">{html.escape(new_loc)}</p>
        </div>

        <table style="width:100%; border-collapse:collapse; font-size:14px;">
          <tr><td style="padding:6px 0; color:#57534E;">Mã đặt chỗ</td><td style="padding:6px 0; text-align:right; font-weight:700; font-family:monospace;">{safe_code}</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Thời điểm cập nhật</td><td style="padding:6px 0; text-align:right;">{html.escape(updated_at_str)} (GMT+7)</td></tr>
          <tr><td style="padding:6px 0; color:#57534E;">Lý do / ghi chú</td><td style="padding:6px 0; text-align:right;">{safe_reason}</td></tr>
        </table>

        <p style="margin:22px 0 0;">
          <a href="{safe_manage_url}" style="display:inline-block; background:#1E4332; color:#FFFFFF; text-decoration:none; padding:12px 22px; border-radius:10px; font-weight:600; font-size:14px;">
            Xem đơn tại Đặt chỗ của tôi →
          </a>
        </p>
      </div>
    </div>
    """.strip()

    text_body = (
        f"Xin chào {customer_name},\n\n"
        f"Nhà hàng {settings.restaurant_name} vừa cập nhật bàn / khung giờ cho đơn đặt chỗ {reservation_code} ({guest_count} khách).\n"
        f"- Thông tin cũ: {old_slot} | {old_loc}\n"
        f"- Thông tin mới: {new_slot} | {new_loc}\n"
        f"- Thời điểm cập nhật: {updated_at_str} (GMT+7)\n"
        f"- Lý do / ghi chú: {change_reason or 'Điều chỉnh sắp xếp phục vụ theo tình hình thực tế.'}\n\n"
        f"Xem chi tiết tại: {manage_url}\n"
        f"— {settings.restaurant_name} (TP.HCM · GMT+7)"
    )

    return OutboxEmail(
        to_email=to_email,
        to_name=customer_name,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        event_type="reservation_updated",
        reservation_code=reservation_code,
    )


def send_verification_email(
    *, to_email: str, full_name: str, raw_token: str
) -> bool:
    """Soạn và gửi email xác thực tài khoản mới cho khách hàng (FR-01 — US-04)."""
    settings = get_settings()
    base_url = settings.frontend_base_url.rstrip("/")
    verify_url = f"{base_url}/verify-email?token={raw_token}"
    expire_hours = settings.email_verify_expire_hours

    subject = "[Vườn Phố] Xác thực tài khoản đặt bàn của bạn"
    text_body = (
        f"Xin chào {full_name},\n\n"
        f"Cảm ơn bạn đã tạo tài khoản tại {settings.restaurant_name}.\n"
        f"Vui lòng mở liên kết dưới đây để xác thực địa chỉ email (hiệu lực {expire_hours} giờ, dùng 1 lần):\n"
        f"{verify_url}\n\n"
        "Nếu bạn không thực hiện đăng ký này, vui lòng bỏ qua email.\n"
        "— Nhà hàng Ẩm thực Vườn Phố (TP.HCM · GMT+7)"
    )
    html_body = _build_action_email_html(
        heading="Xác thực tài khoản của bạn",
        full_name=full_name,
        intro_text=(
            "Cảm ơn bạn đã đăng ký tài khoản tại Vườn Phố. "
            "Nhấn vào nút bên dưới để xác thực email và bắt đầu đặt bàn:"
        ),
        cta_label="Xác thực địa chỉ Email →",
        action_url=verify_url,
        expiry_note=(
            f"Liên kết có hiệu lực trong <strong>{expire_hours} giờ</strong> "
            "và chỉ sử dụng <strong>1 lần</strong>."
        ),
    )

    return send_email_with_retry(
        OutboxEmail(
            to_email=to_email,
            to_name=full_name,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            verification_url=verify_url,
        )
    )


def send_password_reset_email(
    *, to_email: str, full_name: str, raw_token: str
) -> bool:
    """Soạn và gửi email liên kết đặt lại mật khẩu có thời hạn, dùng 1 lần (FR-01 — US-06)."""
    settings = get_settings()
    base_url = settings.frontend_base_url.rstrip("/")
    reset_url = f"{base_url}/reset-password?token={raw_token}"
    expire_minutes = settings.password_reset_expire_minutes

    subject = "[Vườn Phố] Đặt lại mật khẩu tài khoản của bạn"
    text_body = (
        f"Xin chào {full_name},\n\n"
        f"Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản của bạn tại {settings.restaurant_name}.\n"
        f"Vui lòng mở liên kết dưới đây để tạo mật khẩu mới (hiệu lực {expire_minutes} phút, chỉ dùng 1 lần):\n"
        f"{reset_url}\n\n"
        "Nếu bạn không yêu cầu đặt lại mật khẩu, vui lòng bỏ qua email này.\n"
        "— Nhà hàng Ẩm thực Vườn Phố (TP.HCM · GMT+7)"
    )
    html_body = _build_action_email_html(
        heading="Yêu cầu đặt lại mật khẩu",
        full_name=full_name,
        intro_text=(
            "Bạn vừa yêu cầu đặt lại mật khẩu tài khoản tại Vườn Phố. "
            "Nhấn vào nút bên dưới để thiết lập mật khẩu mới:"
        ),
        cta_label="Đặt lại mật khẩu →",
        action_url=reset_url,
        expiry_note=(
            f"Liên kết có hiệu lực trong <strong>{expire_minutes} phút</strong> "
            "và chỉ sử dụng được <strong>1 lần</strong>."
        ),
    )

    return send_email_with_retry(
        OutboxEmail(
            to_email=to_email,
            to_name=full_name,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            verification_url=reset_url,
        )
    )
