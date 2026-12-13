"""Dịch vụ quản lý & kiểm tra ràng buộc chéo tham số nghiệp vụ động (FR-05, FR-07, FR-09, FR-10 — US-20).

Nguyên tắc bất biến (Non-retroactive):
- Thay đổi cấu hình trong `business_configs` chỉ áp dụng cho các đơn đặt chỗ được tạo mới sau thời điểm lưu.
- Các đơn đã tạo trước đó vẫn giữ nguyên `end_at`, `hold_expires_at`, `deposit_required` và `unit_price_locked` đã chốt.
"""

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.timezone import VN_TZ, now_gmt7
from app.models.core_models import BusinessConfig, ReservationAuditLog, User
from app.schemas.config_schemas import (
    BusinessConfigGroupRead,
    BusinessConfigItemRead,
    BusinessConfigListResponse,
    BusinessConfigUpdateRequest,
    BusinessConfigUpdateResponse,
    ConfigAuditLogListResponse,
    ConfigAuditLogRead,
    ConfigGroupKey,
    ConfigValueType,
    PublicBookingConfigResponse,
)

HHMM_REGEX = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

NON_RETROACTIVE_NOTICE = (
    "Mọi thay đổi tham số chỉ áp dụng cho các đơn đặt chỗ tạo mới sau thời điểm lưu. "
    "Các đơn đã tạo trước đó giữ nguyên khung giờ phục vụ, hạn giữ chỗ, tiền cọc và giá món đã chốt."
)


class BusinessConfigError(Exception):
    """Ngoại lệ kiểm tra giá trị và ràng buộc chéo cấu hình nghiệp vụ."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 422,
        field_errors: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.field_errors = field_errors or {}


@dataclass(frozen=True)
class ConfigSpec:
    key: str
    label: str
    group: ConfigGroupKey
    default_value: Any
    value_type: ConfigValueType
    unit: str | None
    description: str
    editable: bool = True
    min_value: int | None = None
    max_value: int | None = None
    allowed_values: tuple[int, ...] | None = None


GROUP_METADATA: tuple[tuple[ConfigGroupKey, str, str], ...] = (
    (
        "booking",
        "Giờ phục vụ & Khung giờ đặt bàn",
        "Kiểm soát giờ mở/đóng cửa (GMT+7), bước khung giờ, thời lượng lượt dùng bữa, cửa sổ đặt trước và thời gian giữ chỗ.",
    ),
    (
        "preorder_deposit",
        "Đặt món trước & Mức đặt cọc",
        "Quy định hạn chót sửa món trước giờ hẹn, giới hạn số lượng/món và công thức tính tiền cọc (VNĐ).",
    ),
    (
        "cancellation",
        "Chính sách hủy & Hoàn cọc",
        "Thiết lập các mốc thời gian hoàn cọc 100% / 50% / 0% trước giờ hẹn cho đơn mới.",
    ),
    (
        "notifications_noshow",
        "Nhắc lịch tự động & No-show",
        "Thiết lập mốc gửi Email/SMS nhắc lịch 24h/2h và thời gian ân hạn đánh dấu không đến (No-show).",
    ),
)
GROUP_LABEL_MAP: dict[ConfigGroupKey, str] = {
    "system": "Hằng số hệ thống",
    **{g: label for g, label, _ in GROUP_METADATA},
}

CONFIG_SPECS: tuple[ConfigSpec, ...] = (
    ConfigSpec(
        key="timezone",
        label="Múi giờ chuẩn hệ thống",
        group="system",
        default_value="Asia/Ho_Chi_Minh",
        value_type="string",
        unit="GMT+7",
        description="Chuẩn hóa toàn bộ khung giờ đặt bàn, giữ chỗ và nhắc lịch theo Asia/Ho_Chi_Minh (GMT+7).",
        editable=False,
    ),
    ConfigSpec(
        key="currency",
        label="Đơn vị tiền tệ",
        group="system",
        default_value="VND",
        value_type="string",
        unit="VNĐ",
        description="Chuẩn hóa tiền tệ hiển thị và thanh toán cọc theo số nguyên VNĐ.",
        editable=False,
    ),
    ConfigSpec(
        key="opening_hour",
        label="Giờ mở cửa phục vụ",
        group="booking",
        default_value="10:00",
        value_type="time",
        unit="HH:MM",
        description="Giờ bắt đầu nhận khách hằng ngày (GMT+7).",
    ),
    ConfigSpec(
        key="closing_hour",
        label="Giờ đóng cửa phục vụ",
        group="booking",
        default_value="22:00",
        value_type="time",
        unit="HH:MM",
        description="Giờ đóng cửa hằng ngày (GMT+7). Lượt đặt cuối phải kết thúc trước hoặc đúng giờ này.",
    ),
    ConfigSpec(
        key="slot_step_minutes",
        label="Bước chia khung giờ đặt bàn",
        group="booking",
        default_value=30,
        value_type="integer",
        unit="phút",
        description="Khoảng cách giữa hai khung giờ đặt bàn liên tiếp (hỗ trợ 15, 30 hoặc 60 phút).",
        min_value=15,
        max_value=60,
        allowed_values=(15, 30, 60),
    ),
    ConfigSpec(
        key="serving_duration_minutes",
        label="Thời lượng mỗi lượt phục vụ",
        group="booking",
        default_value=90,
        value_type="integer",
        unit="phút",
        description="Khoảng thời gian khóa bàn chống trùng [start_at, end_at) cho mỗi lượt đặt.",
        min_value=30,
        max_value=240,
    ),
    ConfigSpec(
        key="min_advance_hours",
        label="Thời gian đặt trước tối thiểu",
        group="booking",
        default_value=2,
        value_type="integer",
        unit="giờ",
        description="Số giờ tối thiểu khách phải đặt trước tính từ thời điểm hiện tại (GMT+7).",
        min_value=1,
        max_value=168,
    ),
    ConfigSpec(
        key="max_advance_days",
        label="Thời gian đặt trước tối đa",
        group="booking",
        default_value=30,
        value_type="integer",
        unit="ngày",
        description="Số ngày tối đa cho phép đặt bàn trước tính từ ngày hiện tại.",
        min_value=1,
        max_value=90,
    ),
    ConfigSpec(
        key="temp_hold_minutes",
        label="Thời gian giữ bàn tạm thời",
        group="booking",
        default_value=10,
        value_type="integer",
        unit="phút",
        description="Thời lượng giữ bàn ở trạng thái Chờ đặt cọc trước khi tự động hết hạn.",
        min_value=5,
        max_value=30,
    ),
    ConfigSpec(
        key="preorder_edit_cutoff_hours",
        label="Hạn chót sửa/hủy món đặt trước",
        group="preorder_deposit",
        default_value=2,
        value_type="integer",
        unit="giờ",
        description="Số giờ trước giờ hẹn mà khách vẫn được thêm, sửa hoặc xóa món đặt trước.",
        min_value=1,
        max_value=72,
    ),
    ConfigSpec(
        key="max_quantity_per_dish",
        label="Số lượng tối đa mỗi món",
        group="preorder_deposit",
        default_value=20,
        value_type="integer",
        unit="phần/món",
        description="Giới hạn số lượng tối đa của một món ăn trong mỗi đơn đặt trước (1–20 phần theo ràng buộc CSDL).",
        min_value=1,
        max_value=20,
    ),
    ConfigSpec(
        key="deposit_percent_with_food",
        label="Tỷ lệ tiền cọc khi có đặt món",
        group="preorder_deposit",
        default_value=30,
        value_type="integer",
        unit="%",
        description="Phần trăm tiền cọc tính trên tổng giá trị món đặt trước của đơn.",
        min_value=1,
        max_value=100,
    ),
    ConfigSpec(
        key="deposit_min_per_guest_vnd",
        label="Mức cọc tối thiểu theo đầu khách",
        group="preorder_deposit",
        default_value=50_000,
        value_type="integer",
        unit="VNĐ/khách",
        description="Số tiền cọc áp dụng cho mỗi khách khi đơn đặt bàn không đặt món trước.",
        min_value=0,
        max_value=5_000_000,
    ),
    ConfigSpec(
        key="refund_full_hours",
        label="Mốc hủy hoàn cọc 100%",
        group="cancellation",
        default_value=24,
        value_type="integer",
        unit="giờ trước hẹn",
        description="Khách hủy đơn trước giờ hẹn từ số giờ này trở lên được hoàn 100% tiền cọc.",
        min_value=2,
        max_value=720,
    ),
    ConfigSpec(
        key="refund_half_hours",
        label="Mốc hủy hoàn cọc 50%",
        group="cancellation",
        default_value=2,
        value_type="integer",
        unit="giờ trước hẹn",
        description="Hủy trong khoảng từ mốc này đến dưới mốc hoàn 100% sẽ hoàn 50%; dưới mốc này hoàn 0%.",
        min_value=0,
        max_value=719,
    ),
    ConfigSpec(
        key="reminder_first_hours",
        label="Mốc nhắc lịch lần 1 (Email)",
        group="notifications_noshow",
        default_value=24,
        value_type="integer",
        unit="giờ trước hẹn",
        description="Hệ thống tự động gửi Email nhắc lịch lần đầu trước giờ hẹn.",
        min_value=2,
        max_value=168,
    ),
    ConfigSpec(
        key="reminder_second_hours",
        label="Mốc nhắc lịch lần 2 (Email / SMS)",
        group="notifications_noshow",
        default_value=2,
        value_type="integer",
        unit="giờ trước hẹn",
        description="Hệ thống tự động gửi nhắc lịch sát giờ qua Email (và SMS nếu được bật).",
        min_value=1,
        max_value=167,
    ),
    ConfigSpec(
        key="sms_reminder_2h_enabled",
        label="Bật gửi SMS ở mốc nhắc lịch 2 giờ",
        group="notifications_noshow",
        default_value=False,
        value_type="boolean",
        unit=None,
        description="Kiểm soát kênh SMS ở mốc nhắc trước 2 giờ để tối ưu chi phí vận hành.",
    ),
    ConfigSpec(
        key="noshow_grace_minutes",
        label="Thời gian ân hạn đánh dấu Không đến (No-show)",
        group="notifications_noshow",
        default_value=15,
        value_type="integer",
        unit="phút",
        description="Sau giờ hẹn quá số phút này mà khách chưa check-in, hệ thống nhắc nhân viên xử lý No-show.",
        min_value=5,
        max_value=60,
    ),
)

CONFIG_SPEC_MAP: dict[str, ConfigSpec] = {spec.key: spec for spec in CONFIG_SPECS}


def _as_gmt7(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=VN_TZ)
    return dt.astimezone(VN_TZ)


def _parse_hhmm_minutes(raw: Any) -> int | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    match = HHMM_REGEX.match(text)
    if match is None:
        return None
    return int(match.group(1)) * 60 + int(match.group(2))


def _coerce_stored_value(spec: ConfigSpec, raw: Any) -> Any:
    if raw is None:
        return spec.default_value
    if spec.value_type == "boolean":
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            lowered = raw.strip().lower()
            if lowered in ("true", "1", "yes"):
                return True
            if lowered in ("false", "0", "no"):
                return False
        return spec.default_value
    if spec.value_type == "integer":
        if isinstance(raw, bool):
            return spec.default_value
        try:
            return int(raw)
        except (TypeError, ValueError):
            return spec.default_value
    if spec.value_type == "time":
        if isinstance(raw, str) and HHMM_REGEX.match(raw.strip()):
            return raw.strip()
        return spec.default_value
    return str(raw) if raw is not None else spec.default_value


def _load_effective_rows(
    db: Session,
) -> tuple[dict[str, BusinessConfig], dict[int, str], dict[str, Any]]:
    rows = list(db.scalars(select(BusinessConfig)).all())
    row_map = {row.key: row for row in rows}
    actor_ids = {row.updated_by for row in rows if row.updated_by is not None}
    actor_names: dict[int, str] = {}
    if actor_ids:
        actors = db.scalars(select(User).where(User.id.in_(actor_ids))).all()
        actor_names = {u.id: u.full_name for u in actors}

    values: dict[str, Any] = {}
    for spec in CONFIG_SPECS:
        row = row_map.get(spec.key)
        values[spec.key] = _coerce_stored_value(
            spec, row.value if row is not None else None
        )
    return row_map, actor_names, values


def _build_list_response(db: Session) -> BusinessConfigListResponse:
    row_map, actor_names, values = _load_effective_rows(db)
    items: list[BusinessConfigItemRead] = []
    items_by_group: dict[ConfigGroupKey, list[BusinessConfigItemRead]] = {
        group_key: [] for group_key, _, _ in GROUP_METADATA
    }

    for spec in CONFIG_SPECS:
        row = row_map.get(spec.key)
        item = BusinessConfigItemRead(
            key=spec.key,
            label=spec.label,
            group=spec.group,
            group_label=GROUP_LABEL_MAP[spec.group],
            value=values[spec.key],
            default_value=spec.default_value,
            value_type=spec.value_type,
            unit=spec.unit,
            description=spec.description,
            editable=spec.editable,
            min_value=spec.min_value,
            max_value=spec.max_value,
            allowed_values=list(spec.allowed_values)
            if spec.allowed_values is not None
            else None,
            updated_by=row.updated_by if row is not None else None,
            updated_by_name=(
                actor_names.get(row.updated_by)
                if row is not None and row.updated_by is not None
                else None
            ),
            updated_at=_as_gmt7(row.updated_at)
            if row is not None and row.updated_at is not None
            else None,
        )
        items.append(item)
        if spec.group in items_by_group:
            items_by_group[spec.group].append(item)

    groups = [
        BusinessConfigGroupRead(
            group=group_key,
            label=label,
            description=description,
            items=items_by_group[group_key],
        )
        for group_key, label, description in GROUP_METADATA
    ]

    return BusinessConfigListResponse(
        timezone=str(values["timezone"]),
        currency=str(values["currency"]),
        non_retroactive_notice=NON_RETROACTIVE_NOTICE,
        values=values,
        items=items,
        groups=groups,
    )


def get_business_configs(db: Session) -> BusinessConfigListResponse:
    """Lấy toàn bộ 19 tham số nghiệp vụ kèm metadata và ràng buộc cho Quản lý."""
    return _build_list_response(db)


def get_public_business_configs(db: Session) -> PublicBookingConfigResponse:
    """Cung cấp bộ tham số đặt bàn & chính sách công khai (read-only) cho khách hàng/AI."""
    _, _, values = _load_effective_rows(db)
    return PublicBookingConfigResponse(
        timezone=str(values["timezone"]),
        currency=str(values["currency"]),
        opening_hour=str(values["opening_hour"]),
        closing_hour=str(values["closing_hour"]),
        slot_step_minutes=int(values["slot_step_minutes"]),
        serving_duration_minutes=int(values["serving_duration_minutes"]),
        min_advance_hours=int(values["min_advance_hours"]),
        max_advance_days=int(values["max_advance_days"]),
        temp_hold_minutes=int(values["temp_hold_minutes"]),
        preorder_edit_cutoff_hours=int(values["preorder_edit_cutoff_hours"]),
        max_quantity_per_dish=int(values["max_quantity_per_dish"]),
        deposit_percent_with_food=int(values["deposit_percent_with_food"]),
        deposit_min_per_guest_vnd=int(values["deposit_min_per_guest_vnd"]),
        refund_full_hours=int(values["refund_full_hours"]),
        refund_half_hours=int(values["refund_half_hours"]),
    )


def _validate_single_field(
    spec: ConfigSpec, raw: Any, field_errors: dict[str, str]
) -> Any:
    if spec.value_type == "time":
        if not isinstance(raw, str) or HHMM_REGEX.match(raw.strip()) is None:
            field_errors[spec.key] = (
                f"{spec.label} phải đúng định dạng giờ 24h HH:MM (ví dụ: {spec.default_value})."
            )
            return raw
        return raw.strip()

    if spec.value_type == "boolean":
        if not isinstance(raw, bool):
            field_errors[spec.key] = f"{spec.label} phải là giá trị đúng/sai (boolean)."
        return raw

    if spec.value_type == "integer":
        if isinstance(raw, bool) or not isinstance(raw, int):
            field_errors[spec.key] = f"{spec.label} phải là số nguyên hợp lệ."
            return raw
        if spec.allowed_values is not None and raw not in spec.allowed_values:
            allowed_str = ", ".join(str(v) for v in spec.allowed_values)
            field_errors[spec.key] = (
                f"{spec.label} chỉ chấp nhận các giá trị: {allowed_str} {spec.unit or ''}."
            ).strip()
            return raw
        if spec.min_value is not None and raw < spec.min_value:
            field_errors[spec.key] = (
                f"{spec.label} phải lớn hơn hoặc bằng {spec.min_value} {spec.unit or ''}."
            ).strip()
            return raw
        if spec.max_value is not None and raw > spec.max_value:
            field_errors[spec.key] = (
                f"{spec.label} không được vượt quá {spec.max_value} {spec.unit or ''}."
            ).strip()
            return raw
        return raw

    return raw


def _validate_cross_field_rules(
    effective: dict[str, Any], field_errors: dict[str, str]
) -> None:
    open_min = _parse_hhmm_minutes(effective.get("opening_hour"))
    close_min = _parse_hhmm_minutes(effective.get("closing_hour"))
    serving_min = effective.get("serving_duration_minutes")

    if open_min is not None and close_min is not None:
        if open_min >= close_min:
            field_errors.setdefault(
                "closing_hour",
                "Giờ đóng cửa phải lớn hơn giờ mở cửa phục vụ.",
            )
        elif (
            isinstance(serving_min, int)
            and not isinstance(serving_min, bool)
            and (close_min - open_min) < serving_min
        ):
            field_errors.setdefault(
                "serving_duration_minutes",
                "Khoảng thời gian mở cửa phải đủ cho tối thiểu 1 lượt phục vụ.",
            )

    min_adv = effective.get("min_advance_hours")
    max_days = effective.get("max_advance_days")
    if (
        isinstance(min_adv, int)
        and isinstance(max_days, int)
        and max_days * 24 <= min_adv
    ):
        field_errors.setdefault(
            "max_advance_days",
            "Số ngày đặt trước tối đa phải lớn hơn thời gian đặt trước tối thiểu.",
        )

    refund_full = effective.get("refund_full_hours")
    refund_half = effective.get("refund_half_hours")
    if (
        isinstance(refund_full, int)
        and isinstance(refund_half, int)
        and refund_half >= refund_full
    ):
        field_errors.setdefault(
            "refund_half_hours",
            "Mốc hoàn cọc 50% phải nhỏ hơn mốc hoàn cọc 100%.",
        )

    rem_first = effective.get("reminder_first_hours")
    rem_second = effective.get("reminder_second_hours")
    if (
        isinstance(rem_first, int)
        and isinstance(rem_second, int)
        and rem_second >= rem_first
    ):
        field_errors.setdefault(
            "reminder_second_hours",
            "Mốc nhắc lịch lần 2 (sát giờ) phải nhỏ hơn mốc nhắc lịch lần 1.",
        )


def _upsert_config_values(
    db: Session,
    *,
    row_map: dict[str, BusinessConfig],
    current_values: dict[str, Any],
    candidate_updates: dict[str, Any],
    manager: User,
    audit_action: str,
    reason_text: str,
    now_vn: datetime,
) -> list[str]:
    old_diff: dict[str, Any] = {}
    new_diff: dict[str, Any] = {}
    updated_keys: list[str] = []

    for spec in CONFIG_SPECS:
        if not spec.editable or spec.key not in candidate_updates:
            continue
        new_val = candidate_updates[spec.key]
        old_val = current_values[spec.key]
        row = row_map.get(spec.key)
        if row is None:
            db.add(
                BusinessConfig(
                    key=spec.key,
                    value=new_val,
                    description=spec.description,
                    updated_by=manager.id,
                    updated_at=now_vn,
                )
            )
            if new_val != old_val:
                old_diff[spec.key] = old_val
                new_diff[spec.key] = new_val
                updated_keys.append(spec.key)
        elif row.value != new_val or type(row.value) is not type(new_val):
            old_diff[spec.key] = old_val
            new_diff[spec.key] = new_val
            row.value = new_val
            row.description = spec.description
            row.updated_by = manager.id
            row.updated_at = now_vn
            updated_keys.append(spec.key)

    if updated_keys:
        db.add(
            ReservationAuditLog(
                reservation_id=None,
                actor_id=manager.id,
                action=audit_action,
                old_value=old_diff,
                new_value=new_diff,
                reason=reason_text,
                created_at=now_vn,
            )
        )
    db.commit()
    return updated_keys


def update_business_configs(
    db: Session,
    *,
    manager: User,
    payload: BusinessConfigUpdateRequest,
) -> BusinessConfigUpdateResponse:
    """Xác thực miền & ràng buộc chéo, cập nhật `business_configs` và ghi nhật ký audit (chỉ áp dụng đơn mới)."""
    raw_updates = payload.model_dump(exclude_none=True, exclude={"reason"})
    if not raw_updates:
        raise BusinessConfigError(
            code="NO_CONFIG_CHANGES",
            message="Vui lòng cung cấp ít nhất một tham số nghiệp vụ cần cập nhật.",
            status_code=422,
        )

    row_map, _, current_values = _load_effective_rows(db)
    effective = dict(current_values)
    field_errors: dict[str, str] = {}

    normalized_updates: dict[str, Any] = {}
    for key, raw_val in raw_updates.items():
        spec = CONFIG_SPEC_MAP[key]
        normalized = _validate_single_field(spec, raw_val, field_errors)
        normalized_updates[key] = normalized
        effective[key] = normalized

    _validate_cross_field_rules(effective, field_errors)
    if field_errors:
        first_msg = next(iter(field_errors.values()))
        raise BusinessConfigError(
            code="INVALID_BUSINESS_CONFIG",
            message=first_msg,
            status_code=422,
            field_errors=field_errors,
        )

    now_vn = now_gmt7()
    reason_text = (payload.reason or "").strip()
    updated_keys = _upsert_config_values(
        db,
        row_map=row_map,
        current_values=current_values,
        candidate_updates=normalized_updates,
        manager=manager,
        audit_action="business_config_updated",
        reason_text=reason_text
        or "Cập nhật tham số nghiệp vụ (chỉ áp dụng cho đơn đặt mới).",
        now_vn=now_vn,
    )

    msg = (
        f"Đã lưu {len(updated_keys)} tham số nghiệp vụ (áp dụng cho các đơn đặt mới từ thời điểm này)."
        if updated_keys
        else "Không có tham số nào thay đổi so với cấu hình hiện hành."
    )
    return BusinessConfigUpdateResponse(
        message=msg,
        updated_keys=updated_keys,
        config=_build_list_response(db),
    )


def reset_business_configs_to_defaults(
    db: Session,
    *,
    manager: User,
    reason: str | None = None,
) -> BusinessConfigUpdateResponse:
    """Khôi phục 17 tham số có thể chỉnh sửa về giá trị mặc định chuẩn SRS & BA."""
    row_map, _, current_values = _load_effective_rows(db)
    defaults_map = {
        spec.key: spec.default_value for spec in CONFIG_SPECS if spec.editable
    }
    now_vn = now_gmt7()
    reason_text = (reason or "").strip()
    updated_keys = _upsert_config_values(
        db,
        row_map=row_map,
        current_values=current_values,
        candidate_updates=defaults_map,
        manager=manager,
        audit_action="business_config_reset",
        reason_text=reason_text
        or "Khôi phục toàn bộ tham số nghiệp vụ về mặc định chuẩn SRS.",
        now_vn=now_vn,
    )

    msg = (
        f"Đã khôi phục {len(updated_keys)} tham số về giá trị mặc định chuẩn SRS (áp dụng cho đơn đặt mới)."
        if updated_keys
        else "Toàn bộ tham số hiện đã ở đúng giá trị mặc định chuẩn SRS."
    )
    return BusinessConfigUpdateResponse(
        message=msg,
        updated_keys=updated_keys,
        config=_build_list_response(db),
    )


def list_config_audit_logs(
    db: Session, *, limit: int = 20
) -> ConfigAuditLogListResponse:
    """Trả về nhật ký các lần điều chỉnh hoặc khôi phục tham số nghiệp vụ (GMT+7)."""
    logs = (
        db.scalars(
            select(ReservationAuditLog)
            .where(
                ReservationAuditLog.action.in_(
                    ("business_config_updated", "business_config_reset")
                )
            )
            .order_by(
                desc(ReservationAuditLog.created_at), desc(ReservationAuditLog.id)
            )
            .limit(limit)
        )
        .all()
    )
    actor_ids = {log.actor_id for log in logs if log.actor_id is not None}
    actor_names: dict[int, str] = {}
    if actor_ids:
        actors = db.scalars(select(User).where(User.id.in_(actor_ids))).all()
        actor_names = {u.id: u.full_name for u in actors}

    items = [
        ConfigAuditLogRead(
            id=log.id,
            actor_id=log.actor_id,
            actor_name=actor_names.get(log.actor_id)
            if log.actor_id is not None
            else None,
            action=log.action,
            old_value=log.old_value,
            new_value=log.new_value,
            reason=log.reason,
            created_at=_as_gmt7(log.created_at),
        )
        for log in logs
    ]
    return ConfigAuditLogListResponse(items=items, total=len(items))
