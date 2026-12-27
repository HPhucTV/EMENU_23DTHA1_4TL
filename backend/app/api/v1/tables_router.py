"""REST API Quản lý Khu vực và Bàn ăn (FR-04 — US-13)."""

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_manager, require_staff_or_manager
from app.models.core_models import User
from app.schemas.table_schemas import (
    AreaActionResponse,
    AreaCreateRequest,
    AreaLayoutResponse,
    AreaLayoutUpdateRequest,
    AreaLayoutUpdateResponse,
    AreaListResponse,
    AreaUpdateRequest,
    TableActionResponse,
    TableBookableCheckResponse,
    TableCreateRequest,
    TableListResponse,
    TableStatusMapResponse,
    TableUpdateRequest,
)
from app.services.table_service import (
    TableConflictError,
    TableResourceNotFoundError,
    TableValidationError,
    check_table_bookable,
    create_area,
    create_table,
    deactivate_area,
    get_area_layout,
    get_table_status_map,
    list_areas,
    list_tables,
    restore_table,
    soft_delete_table,
    update_area,
    update_area_layout,
    update_table,
)

router = APIRouter(prefix="/tables", tags=["Areas & Tables"])


def _error_response(
    status_code: int,
    *,
    code: str,
    message: str,
    field_errors: dict[str, str] | None = None,
) -> JSONResponse:
    payload: dict[str, object] = {"code": code, "message": message}
    if field_errors:
        payload["field_errors"] = field_errors
    return JSONResponse(
        status_code=status_code, content={"detail": payload, **payload}
    )


# ====================================
# Công khai (cho luồng đặt bàn FR-05)
# ====================================


@router.get(
    "/public/areas",
    response_model=AreaListResponse,
    summary="Danh sách khu vực đang hoạt động cho khách tham khảo khi đặt bàn",
)
def get_public_areas_endpoint(
    db: Session = Depends(get_db),
) -> AreaListResponse:
    return list_areas(db, include_inactive=False)


# ====================================
# Quản lý Khu vực (FR-04 — US-13)
# ====================================


@router.get(
    "/areas",
    response_model=AreaListResponse,
    summary="Quản lý & Nhân viên xem danh sách khu vực bàn ăn",
)
def list_areas_endpoint(
    include_inactive: bool = Query(default=True),
    _actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> AreaListResponse:
    return list_areas(db, include_inactive=include_inactive)


@router.post(
    "/areas",
    response_model=AreaActionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Quản lý tạo khu vực bàn ăn mới",
)
def create_area_endpoint(
    payload: AreaCreateRequest,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AreaActionResponse | JSONResponse:
    try:
        return create_area(db, manager=manager, payload=payload)
    except TableConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )


@router.patch(
    "/areas/{area_id}",
    response_model=AreaActionResponse,
    summary="Quản lý cập nhật thông tin hoặc bật/tắt khu vực",
)
def update_area_endpoint(
    area_id: int,
    payload: AreaUpdateRequest,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AreaActionResponse | JSONResponse:
    try:
        return update_area(
            db, manager=manager, area_id=area_id, payload=payload
        )
    except TableResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except TableConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )


@router.delete(
    "/areas/{area_id}",
    response_model=AreaActionResponse,
    summary="Quản lý ngưng hoạt động khu vực; chặn nếu còn bàn hoạt động hoặc đơn tương lai",
)
def deactivate_area_endpoint(
    area_id: int,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AreaActionResponse | JSONResponse:
    try:
        return deactivate_area(db, manager=manager, area_id=area_id)
    except TableResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except TableConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT, code=exc.code, message=exc.message
        )


@router.get(
    "/status-map",
    response_model=TableStatusMapResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "description": "Định dạng giờ không hợp lệ (phải là HH:MM)",
        },
        status.HTTP_404_NOT_FOUND: {
            "description": "Không tìm thấy khu vực lọc",
        },
    },
    summary="Nhân viên & Quản lý xem trạng thái 5 mức của bàn theo ngày và khung giờ (US-23)",
)
def get_table_status_map_endpoint(
    target_date: date | None = Query(
        default=None,
        alias="date",
        description="Ngày cần xem trạng thái YYYY-MM-DD (GMT+7). Mặc định hôm nay.",
    ),
    time_slot: str | None = Query(
        default=None,
        alias="time",
        description="Giờ bắt đầu khung phục vụ HH:MM (VD: 19:00). Mặc định khung giờ gần hiện tại.",
    ),
    area_id: int | None = Query(
        default=None,
        ge=1,
        description="Lọc theo mã khu vực (tùy chọn).",
    ),
    _actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> TableStatusMapResponse | JSONResponse:
    try:
        return get_table_status_map(
            db,
            target_date=target_date,
            time_slot=time_slot,
            area_id=area_id,
        )
    except TableResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except TableValidationError as exc:
        return _error_response(
            status.HTTP_400_BAD_REQUEST,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )


@router.get(
    "/areas/{area_id}/layout",
    response_model=AreaLayoutResponse,
    summary="Quản lý & Nhân viên xem sơ đồ bố trí bàn trực quan theo khu vực (US-14)",
)
def get_area_layout_endpoint(
    area_id: int,
    _actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> AreaLayoutResponse | JSONResponse:
    try:
        return get_area_layout(db, area_id=area_id)
    except TableResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )


@router.put(
    "/areas/{area_id}/layout",
    response_model=AreaLayoutUpdateResponse,
    summary="Quản lý lưu vị trí tọa độ (pos_x, pos_y) sau khi kéo thả sơ đồ bàn (chỉ Quản lý)",
)
def update_area_layout_endpoint(
    area_id: int,
    payload: AreaLayoutUpdateRequest,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> AreaLayoutUpdateResponse | JSONResponse:
    try:
        return update_area_layout(
            db, manager=manager, area_id=area_id, payload=payload
        )
    except TableResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except TableValidationError as exc:
        return _error_response(
            status.HTTP_400_BAD_REQUEST, code=exc.code, message=exc.message
        )


# ====================================
# Quản lý Bàn ăn (FR-04 — US-13)
# ====================================


@router.get(
    "",
    response_model=TableListResponse,
    summary="Quản lý & Nhân viên xem danh sách bàn ăn (kèm sức chứa, ghép bàn, đơn tương lai)",
)
def list_tables_endpoint(
    area_id: int | None = Query(default=None, ge=1),
    status_filter: str | None = Query(
        default=None, description="Lọc trạng thái: active | inactive"
    ),
    can_combine: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=60),
    include_deleted: bool = Query(default=False),
    _actor: User = Depends(require_staff_or_manager),
    db: Session = Depends(get_db),
) -> TableListResponse:
    return list_tables(
        db,
        area_id=area_id,
        status_filter=status_filter,
        can_combine=can_combine,
        q=q,
        include_deleted=include_deleted,
    )


@router.post(
    "",
    response_model=TableActionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Quản lý thêm bàn mới (mã duy nhất, sức chứa >= 1, khu vực, có thể ghép)",
)
def create_table_endpoint(
    payload: TableCreateRequest,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> TableActionResponse | JSONResponse:
    try:
        return create_table(db, manager=manager, payload=payload)
    except TableValidationError as exc:
        return _error_response(
            status.HTTP_400_BAD_REQUEST,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )
    except TableConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )


@router.patch(
    "/{table_id}",
    response_model=TableActionResponse,
    summary="Quản lý sửa bàn (chặn chuyển Ngưng sử dụng nếu bàn có đơn trong tương lai)",
)
def update_table_endpoint(
    table_id: int,
    payload: TableUpdateRequest,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> TableActionResponse | JSONResponse:
    try:
        return update_table(
            db, manager=manager, table_id=table_id, payload=payload
        )
    except TableResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except TableValidationError as exc:
        return _error_response(
            status.HTTP_400_BAD_REQUEST,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )
    except TableConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT,
            code=exc.code,
            message=exc.message,
            field_errors=exc.field_errors,
        )


@router.delete(
    "/{table_id}",
    response_model=TableActionResponse,
    summary="Quản lý ẩn (xóa mềm) bàn; chặn xóa bàn có đơn tương lai hoặc lịch sử đơn",
)
def soft_delete_table_endpoint(
    table_id: int,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> TableActionResponse | JSONResponse:
    try:
        return soft_delete_table(db, manager=manager, table_id=table_id)
    except TableResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except TableConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT, code=exc.code, message=exc.message
        )


@router.patch(
    "/{table_id}/restore",
    response_model=TableActionResponse,
    summary="Quản lý khôi phục bàn đã ẩn",
)
def restore_table_endpoint(
    table_id: int,
    manager: User = Depends(require_manager),
    db: Session = Depends(get_db),
) -> TableActionResponse | JSONResponse:
    try:
        return restore_table(db, manager=manager, table_id=table_id)
    except TableResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
    except TableConflictError as exc:
        return _error_response(
            status.HTTP_409_CONFLICT, code=exc.code, message=exc.message
        )


@router.get(
    "/{table_id}/bookable-check",
    response_model=TableBookableCheckResponse,
    summary="Kiểm tra bàn có được phép nhận đơn đặt chỗ mới hay không (bàn Ngưng sử dụng -> False)",
)
def check_table_bookable_endpoint(
    table_id: int,
    db: Session = Depends(get_db),
) -> TableBookableCheckResponse | JSONResponse:
    try:
        return check_table_bookable(db, table_id=table_id)
    except TableResourceNotFoundError as exc:
        return _error_response(
            status.HTTP_404_NOT_FOUND, code=exc.code, message=exc.message
        )
