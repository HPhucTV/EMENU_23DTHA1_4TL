"""REST API Cấu hình Tham số Nghiệp vụ Động (FR-05, FR-07, FR-09, FR-10 — US-20)."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_manager
from app.models.core_models import User
from app.schemas.config_schemas import (
    BusinessConfigListResponse,
    BusinessConfigResetRequest,
    BusinessConfigUpdateRequest,
    BusinessConfigUpdateResponse,
    ConfigAuditLogListResponse,
    PublicBookingConfigResponse,
)
from app.services.config_service import (
    BusinessConfigError,
    get_business_configs,
    get_public_business_configs,
    list_config_audit_logs,
    reset_business_configs_to_defaults,
    update_business_configs,
)

router = APIRouter(prefix="/configs", tags=["Business Configs"])


@router.get(
    "/public",
    response_model=PublicBookingConfigResponse,
    summary="Tham số quy tắc đặt bàn, đặt món & hoàn cọc công khai (chỉ đọc)",
)
def get_public_business_configs_endpoint(
    db: Session = Depends(get_db),
) -> PublicBookingConfigResponse:
    return get_public_business_configs(db)


@router.get(
    "",
    response_model=BusinessConfigListResponse,
    summary="Lấy toàn bộ tham số nghiệp vụ kèm giới hạn kiểm tra (chỉ Quản lý)",
)
def get_business_configs_endpoint(
    _manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> BusinessConfigListResponse:
    return get_business_configs(db)


@router.put(
    "",
    response_model=BusinessConfigUpdateResponse,
    summary="Cập nhật tham số nghiệp vụ động (chỉ Quản lý; áp dụng cho đơn mới)",
)
def update_business_configs_endpoint(
    payload: BusinessConfigUpdateRequest,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> BusinessConfigUpdateResponse | JSONResponse:
    try:
        return update_business_configs(db, manager=manager, payload=payload)
    except BusinessConfigError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": {
                    "code": exc.code,
                    "message": exc.message,
                    "field_errors": exc.field_errors,
                }
            },
        )


@router.post(
    "/reset-defaults",
    response_model=BusinessConfigUpdateResponse,
    summary="Khôi phục toàn bộ tham số nghiệp vụ về mặc định chuẩn SRS (chỉ Quản lý)",
)
def reset_business_configs_endpoint(
    payload: BusinessConfigResetRequest | None = None,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> BusinessConfigUpdateResponse:
    return reset_business_configs_to_defaults(
        db, manager=manager, reason=payload.reason if payload is not None else None
    )


@router.get(
    "/audit-logs",
    response_model=ConfigAuditLogListResponse,
    summary="Lịch sử thay đổi tham số nghiệp vụ (chỉ Quản lý)",
)
def list_config_audit_logs_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    _manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> ConfigAuditLogListResponse:
    return list_config_audit_logs(db, limit=limit)
