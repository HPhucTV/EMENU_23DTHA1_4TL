"""REST API Báo cáo thống kê vận hành dành riêng Quản lý (FR-12 — US-36)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_manager
from app.models.core_models import User
from app.schemas.report_schemas import OperationalReportResponse, ReportGroupBy
from app.schemas.reservation_schemas import ReservationSource
from app.services.report_service import ReportServiceError, get_operational_report

router = APIRouter(prefix="/reports", tags=["Reports"])


def _error_response(exc: ReportServiceError) -> JSONResponse:
    payload: dict[str, object] = {
        "code": exc.code,
        "message": exc.message,
    }
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": payload, **payload},
    )


@router.get(
    "/overview",
    response_model=OperationalReportResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "description": "Khoảng thời gian không hợp lệ hoặc vượt quá 1 năm (365 ngày)",
        },
        status.HTTP_401_UNAUTHORIZED: {"description": "Chưa đăng nhập"},
        status.HTTP_403_FORBIDDEN: {
            "description": "Chỉ Quản lý được phép truy cập báo cáo thống kê (ghi audit log rbac_access_denied)",
        },
        status.HTTP_404_NOT_FOUND: {"description": "Không tìm thấy khu vực lọc"},
    },
    summary="Báo cáo đơn theo trạng thái, tỷ lệ hủy/no-show, doanh thu cọc & đặt ngoài giờ (Chỉ Quản lý — US-36)",
)
def get_operational_report_endpoint(
    date_from: date | None = Query(
        default=None,
        description="Ngày bắt đầu YYYY-MM-DD (GMT+7). Mặc định 30 ngày gần nhất.",
    ),
    date_to: date | None = Query(
        default=None,
        description="Ngày kết thúc YYYY-MM-DD (GMT+7). Mặc định hôm nay.",
    ),
    group_by: ReportGroupBy | None = Query(
        default=None,
        description="Nhóm dữ liệu biểu đồ theo ngày (day), tuần (week) hoặc tháng (month). Bỏ trống hệ thống tự chọn tối ưu.",
    ),
    area_id: int | None = Query(
        default=None,
        ge=1,
        description="Lọc theo khu vực bàn ăn (tùy chọn).",
    ),
    source: ReservationSource | None = Query(
        default=None,
        description="Lọc theo nguồn đặt chỗ: web, chat, phone (tùy chọn).",
    ),
    _manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> OperationalReportResponse | JSONResponse:
    try:
        return get_operational_report(
            db,
            date_from=date_from,
            date_to=date_to,
            group_by=group_by,
            area_id=area_id,
            source=source,
        )
    except ReportServiceError as exc:
        return _error_response(exc)
