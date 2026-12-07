"""REST API Kiểm tra bàn trống & khung giờ phục vụ (FR-05 — US-17)."""

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.availability_schemas import AvailabilityCheckResponse
from app.services.availability_service import (
    AvailabilityError,
    check_table_availability,
)

router = APIRouter(prefix="/availability", tags=["Availability"])


@router.get(
    "",
    response_model=AvailabilityCheckResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "description": "Tham số ngày/giờ/số khách sai quy tắc (bước 30p, đặt trước 2h–30 ngày, giờ mở cửa)",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Khu vực lọc không tồn tại hoặc đang ngưng hoạt động",
        },
    },
    summary="Kiểm tra bàn trống theo ngày, giờ, số khách và khu vực (bước 30p, lượt 90p, GMT+7)",
)
def check_availability_endpoint(
    booking_date: date = Query(
        ...,
        alias="date",
        description="Ngày dùng bữa định dạng YYYY-MM-DD (GMT+7).",
    ),
    guests: int = Query(
        ...,
        ge=1,
        le=50,
        description="Số lượng khách (1–50).",
    ),
    time_slot: str | None = Query(
        default=None,
        alias="time",
        description="Giờ đến HH:MM bước 30 phút (VD: 19:00). Bỏ trống để xem toàn bộ khung giờ trong ngày.",
    ),
    area_id: int | None = Query(
        default=None,
        ge=1,
        description="Mã khu vực yêu thích (tùy chọn).",
    ),
    db: Session = Depends(get_db),
) -> AvailabilityCheckResponse | JSONResponse:
    """API read-only trả danh sách khung giờ 30p, bàn phù hợp và gợi ý khung giờ/khu vực gần nhất khi hết bàn."""
    try:
        return check_table_availability(
            db,
            booking_date=booking_date,
            guests=guests,
            time_slot=time_slot,
            area_id=area_id,
        )
    except AvailabilityError as exc:
        payload = {"code": exc.code, "message": exc.message}
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": payload, **payload},
        )
