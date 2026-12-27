"""Nghiệp vụ Quản lý Khu vực và Bàn ăn (FR-04 — US-13)."""

from datetime import date, datetime, timedelta
import unicodedata

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.timezone import VN_TZ, format_vnd, now_gmt7
from app.models.core_models import (
    Area,
    DiningTable,
    Reservation,
    ReservationAuditLog,
    User,
)
from app.schemas.reservation_schemas import RESERVATION_STATUS_LABELS
from app.schemas.table_schemas import (
    AreaActionResponse,
    AreaCreateRequest,
    AreaItem,
    AreaLayoutResponse,
    AreaLayoutUpdateRequest,
    AreaLayoutUpdateResponse,
    AreaListResponse,
    AreaUpdateRequest,
    StatusMapTimeSlotOption,
    TableActionResponse,
    TableBookableCheckResponse,
    TableCreateRequest,
    TableItem,
    TableListResponse,
    TableOperationalStatus,
    TableReservationBrief,
    TableStatus,
    TableStatusCounts,
    TableStatusItem,
    TableStatusMapResponse,
    TableUpdateRequest,
)
from app.services.availability_service import (
    AvailabilityError,
    _as_gmt7,
    _generate_day_slot_starts,
    _parse_hhmm,
    load_booking_rules,
)

# Các trạng thái đơn còn hiệu lực giữ bàn (chặn xóa / ngưng sử dụng bàn trong tương lai)
ACTIVE_RESERVATION_STATUSES: tuple[str, ...] = (
    "pending_deposit",
    "confirmed",
    "checked_in",
)

TABLE_STATUS_LABELS: dict[TableStatus, str] = {
    "active": "Đang hoạt động",
    "inactive": "Ngưng sử dụng",
}


class TableResourceNotFoundError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class TableValidationError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        field_errors: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field_errors = field_errors or {}


class TableConflictError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        field_errors: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field_errors = field_errors or {}


def _normalize_text(value: str) -> str:
    lowered = value.strip().lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    without_marks = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    return " ".join(without_marks.split())


def _as_gmt7(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=VN_TZ)
    return dt.astimezone(VN_TZ)


def _record_table_audit_log(
    db: Session,
    *,
    actor: User,
    action: str,
    old_value: dict | None = None,
    new_value: dict | None = None,
) -> None:
    db.add(
        ReservationAuditLog(
            reservation_id=None,
            actor_id=actor.id,
            action=action,
            old_value=old_value,
            new_value=new_value,
        )
    )


def _get_table_reservation_stats(
    db: Session,
    *,
    table_ids: list[int] | None = None,
) -> tuple[dict[int, int], dict[int, int]]:
    """Trả về cặp (future_active_counts, total_counts) theo từng table_id."""
    now_vn = now_gmt7()

    total_stmt = select(
        Reservation.table_id, func.count(Reservation.id)
    ).group_by(Reservation.table_id)
    if table_ids is not None:
        if not table_ids:
            return {}, {}
        total_stmt = total_stmt.where(Reservation.table_id.in_(table_ids))
    total_counts = {
        int(tid): int(cnt) for tid, cnt in db.execute(total_stmt).all()
    }

    active_stmt = select(Reservation.table_id, Reservation.end_at).where(
        Reservation.status.in_(ACTIVE_RESERVATION_STATUSES)
    )
    if table_ids is not None:
        active_stmt = active_stmt.where(Reservation.table_id.in_(table_ids))

    future_counts: dict[int, int] = {}
    for tid, end_at in db.execute(active_stmt).all():
        if end_at is not None and _as_gmt7(end_at) > now_vn:
            future_counts[int(tid)] = future_counts.get(int(tid), 0) + 1

    return future_counts, total_counts


def _count_future_reservations_for_table(db: Session, table_id: int) -> int:
    future_counts, _ = _get_table_reservation_stats(db, table_ids=[table_id])
    return future_counts.get(table_id, 0)


def _count_total_reservations_for_table(db: Session, table_id: int) -> int:
    _, total_counts = _get_table_reservation_stats(db, table_ids=[table_id])
    return total_counts.get(table_id, 0)


def _to_area_item(
    area: Area,
    *,
    active_table_count: int = 0,
    total_table_count: int = 0,
    total_capacity: int = 0,
    future_reservation_count: int = 0,
) -> AreaItem:
    return AreaItem(
        id=area.id,
        code=area.code,
        name=area.name,
        description=area.description,
        sort_order=area.sort_order,
        is_active=area.is_active,
        active_table_count=active_table_count,
        total_table_count=total_table_count,
        total_capacity=total_capacity,
        future_reservation_count=future_reservation_count,
        created_at=area.created_at,
        updated_at=area.updated_at,
    )


def _to_table_item(
    table: DiningTable,
    *,
    future_reservation_count: int = 0,
    total_reservation_count: int = 0,
) -> TableItem:
    status_value: TableStatus = (
        "inactive" if table.status == "inactive" else "active"
    )
    area_active = bool(table.area.is_active) if table.area else False
    can_accept = (
        status_value == "active" and not table.is_deleted and area_active
    )
    return TableItem(
        id=table.id,
        area_id=table.area_id,
        area_name=table.area.name if table.area else "",
        area_is_active=area_active,
        code=table.code,
        capacity=table.capacity,
        can_combine=table.can_combine,
        pos_x=table.pos_x,
        pos_y=table.pos_y,
        status=status_value,
        status_label=TABLE_STATUS_LABELS[status_value],  # type: ignore[arg-type]
        is_deleted=table.is_deleted,
        can_accept_new_orders=can_accept,
        future_reservation_count=future_reservation_count,
        has_future_reservations=future_reservation_count > 0,
        total_reservation_count=total_reservation_count,
        has_any_reservations=total_reservation_count > 0,
        created_at=table.created_at,
        updated_at=table.updated_at,
    )


# ====================================
# Quản lý Khu vực (Areas)
# ====================================


def _check_duplicate_area(
    db: Session,
    *,
    name: str | None = None,
    code: str | None = None,
    exclude_id: int | None = None,
) -> None:
    areas = db.scalars(select(Area)).all()
    target_name = _normalize_text(name) if name is not None else None
    target_code = code.upper() if code else None

    for existing in areas:
        if exclude_id is not None and existing.id == exclude_id:
            continue
        if target_name and _normalize_text(existing.name) == target_name:
            raise TableConflictError(
                code="DUPLICATE_AREA_NAME",
                message=f"Tên khu vực '{name}' đã tồn tại.",
                field_errors={"name": f"Tên khu vực '{name}' đã tồn tại."},
            )
        if target_code and existing.code and existing.code.upper() == target_code:
            raise TableConflictError(
                code="DUPLICATE_AREA_CODE",
                message=f"Mã khu vực '{code}' đã được sử dụng.",
                field_errors={"code": f"Mã khu vực '{code}' đã tồn tại."},
            )


def list_areas(
    db: Session, *, include_inactive: bool = True
) -> AreaListResponse:
    stmt = select(Area).order_by(
        Area.is_active.desc(), Area.sort_order.asc(), Area.id.asc()
    )
    if not include_inactive:
        stmt = stmt.where(Area.is_active.is_(True))

    areas = db.scalars(stmt).all()
    if not areas:
        return AreaListResponse(total=0, active_count=0, inactive_count=0, items=[])

    area_ids = [a.id for a in areas]
    tables = db.scalars(
        select(DiningTable).where(DiningTable.area_id.in_(area_ids))
    ).all()
    future_counts, _ = _get_table_reservation_stats(
        db, table_ids=[t.id for t in tables]
    )

    stats: dict[int, dict[str, int]] = {
        aid: {"active": 0, "total": 0, "capacity": 0, "future": 0}
        for aid in area_ids
    }
    for tbl in tables:
        bucket = stats[tbl.area_id]
        if not tbl.is_deleted:
            bucket["total"] += 1
            if tbl.status == "active":
                bucket["active"] += 1
                bucket["capacity"] += tbl.capacity
        bucket["future"] += future_counts.get(tbl.id, 0)

    items = [
        _to_area_item(
            area,
            active_table_count=stats[area.id]["active"],
            total_table_count=stats[area.id]["total"],
            total_capacity=stats[area.id]["capacity"],
            future_reservation_count=stats[area.id]["future"],
        )
        for area in areas
    ]
    return AreaListResponse(
        total=len(items),
        active_count=sum(1 for i in items if i.is_active),
        inactive_count=sum(1 for i in items if not i.is_active),
        items=items,
    )


def create_area(
    db: Session, *, manager: User, payload: AreaCreateRequest
) -> AreaActionResponse:
    _check_duplicate_area(db, name=payload.name, code=payload.code)

    area = Area(
        code=payload.code,
        name=payload.name,
        description=payload.description,
        sort_order=payload.sort_order,
        is_active=True,
    )
    db.add(area)
    db.flush()

    _record_table_audit_log(
        db,
        actor=manager,
        action="area_created",
        new_value={
            "area_id": area.id,
            "code": area.code,
            "name": area.name,
            "sort_order": area.sort_order,
        },
    )
    db.commit()
    db.refresh(area)

    return AreaActionResponse(
        message=f"Đã tạo khu vực '{area.name}' thành công.",
        area=_to_area_item(area),
    )


def _count_future_reservations_in_area(db: Session, area_id: int) -> int:
    table_ids = list(
        db.scalars(
            select(DiningTable.id).where(DiningTable.area_id == area_id)
        ).all()
    )
    if not table_ids:
        return 0
    future_counts, _ = _get_table_reservation_stats(db, table_ids=table_ids)
    return sum(future_counts.values())


def update_area(
    db: Session,
    *,
    manager: User,
    area_id: int,
    payload: AreaUpdateRequest,
) -> AreaActionResponse:
    area = db.get(Area, area_id)
    if area is None:
        raise TableResourceNotFoundError(
            code="AREA_NOT_FOUND",
            message="Không tìm thấy khu vực cần cập nhật.",
        )

    old_snapshot = {
        "code": area.code,
        "name": area.name,
        "description": area.description,
        "sort_order": area.sort_order,
        "is_active": area.is_active,
    }

    fields_set = payload.model_fields_set
    if "name" in fields_set and payload.name is not None:
        _check_duplicate_area(db, name=payload.name, exclude_id=area.id)
        area.name = payload.name
    if "code" in fields_set:
        _check_duplicate_area(db, code=payload.code, exclude_id=area.id)
        area.code = payload.code
    if "description" in fields_set:
        area.description = payload.description
    if "sort_order" in fields_set and payload.sort_order is not None:
        area.sort_order = payload.sort_order
    if "is_active" in fields_set and payload.is_active is not None:
        if not payload.is_active and area.is_active:
            future_cnt = _count_future_reservations_in_area(db, area.id)
            if future_cnt > 0:
                raise TableConflictError(
                    code="AREA_HAS_FUTURE_RESERVATIONS",
                    message=(
                        f"Không thể ngưng khu vực '{area.name}' vì đang có "
                        f"{future_cnt} đơn đặt chỗ trong tương lai. Vui lòng chuyển bàn trước."
                    ),
                )
        area.is_active = payload.is_active

    _record_table_audit_log(
        db,
        actor=manager,
        action="area_updated",
        old_value=old_snapshot,
        new_value={
            "area_id": area.id,
            "code": area.code,
            "name": area.name,
            "sort_order": area.sort_order,
            "is_active": area.is_active,
        },
    )
    db.commit()
    db.refresh(area)

    refreshed_list = list_areas(db, include_inactive=True)
    matched = next(i for i in refreshed_list.items if i.id == area.id)
    return AreaActionResponse(
        message=f"Đã cập nhật khu vực '{area.name}'.",
        area=matched,
    )


def deactivate_area(
    db: Session, *, manager: User, area_id: int
) -> AreaActionResponse:
    """Ẩn / ngưng khu vực (soft); chặn nếu có bàn đang có đơn tương lai hoặc còn bàn hoạt động."""
    area = db.get(Area, area_id)
    if area is None:
        raise TableResourceNotFoundError(
            code="AREA_NOT_FOUND",
            message="Không tìm thấy khu vực cần ẩn.",
        )
    if not area.is_active:
        raise TableConflictError(
            code="AREA_ALREADY_INACTIVE",
            message="Khu vực này đã ở trạng thái ngưng hoạt động.",
        )

    future_cnt = _count_future_reservations_in_area(db, area.id)
    if future_cnt > 0:
        raise TableConflictError(
            code="AREA_HAS_FUTURE_RESERVATIONS",
            message=(
                f"Không thể ẩn khu vực '{area.name}' vì còn {future_cnt} đơn đặt chỗ trong tương lai."
            ),
        )

    active_tables = int(
        db.scalar(
            select(func.count(DiningTable.id)).where(
                DiningTable.area_id == area.id,
                DiningTable.is_deleted.is_(False),
                DiningTable.status == "active",
            )
        )
        or 0
    )
    if active_tables > 0:
        raise TableConflictError(
            code="AREA_HAS_ACTIVE_TABLES",
            message=(
                f"Khu vực đang có {active_tables} bàn hoạt động. "
                "Vui lòng chuyển hoặc ngưng sử dụng các bàn trước."
            ),
        )

    area.is_active = False
    _record_table_audit_log(
        db,
        actor=manager,
        action="area_deactivated",
        old_value={"area_id": area.id, "is_active": True},
        new_value={"area_id": area.id, "is_active": False},
    )
    db.commit()
    db.refresh(area)

    refreshed_list = list_areas(db, include_inactive=True)
    matched = next(i for i in refreshed_list.items if i.id == area.id)
    return AreaActionResponse(
        message=f"Đã ngưng hoạt động khu vực '{area.name}'.",
        area=matched,
    )


# ====================================
# Quản lý Bàn ăn (DiningTables)
# ====================================


def _check_duplicate_table_code(
    db: Session, *, code: str, exclude_id: int | None = None
) -> None:
    stmt = select(DiningTable).where(
        func.upper(DiningTable.code) == code.upper()
    )
    if exclude_id is not None:
        stmt = stmt.where(DiningTable.id != exclude_id)
    existing = db.scalar(stmt)
    if existing is not None:
        raise TableConflictError(
            code="DUPLICATE_TABLE_CODE",
            message=f"Mã bàn '{code}' đã tồn tại trong nhà hàng.",
            field_errors={"code": f"Mã bàn '{code}' đã được sử dụng."},
        )


def _compute_default_table_position(
    db: Session, *, area_id: int
) -> tuple[float, float]:
    """Tự sắp tọa độ lưới gọn gàng cho bàn mới tạo để hiển thị đẹp trên sơ đồ bàn."""
    count_in_area = int(
        db.scalar(
            select(func.count(DiningTable.id)).where(
                DiningTable.area_id == area_id,
                DiningTable.is_deleted.is_(False),
            )
        )
        or 0
    )
    col = count_in_area % 3
    row = count_in_area // 3
    return float(80 + col * 240), float(80 + row * 170)


def list_tables(
    db: Session,
    *,
    area_id: int | None = None,
    status_filter: str | None = None,
    can_combine: bool | None = None,
    q: str | None = None,
    include_deleted: bool = False,
) -> TableListResponse:
    stmt = (
        select(DiningTable)
        .join(Area, DiningTable.area_id == Area.id)
        .options(joinedload(DiningTable.area))
        .order_by(
            DiningTable.is_deleted.asc(),
            Area.sort_order.asc(),
            DiningTable.code.asc(),
        )
    )
    if not include_deleted:
        stmt = stmt.where(DiningTable.is_deleted.is_(False))
    if area_id is not None:
        stmt = stmt.where(DiningTable.area_id == area_id)
    if status_filter in ("active", "inactive"):
        stmt = stmt.where(DiningTable.status == status_filter)
    if can_combine is not None:
        stmt = stmt.where(DiningTable.can_combine.is_(can_combine))

    tables = db.scalars(stmt).all()
    if q and q.strip():
        needle = _normalize_text(q)
        tables = [
            tbl
            for tbl in tables
            if needle in _normalize_text(tbl.code)
            or (tbl.area and needle in _normalize_text(tbl.area.name))
        ]

    future_counts, total_counts = _get_table_reservation_stats(
        db, table_ids=[t.id for t in tables]
    )

    items = [
        _to_table_item(
            tbl,
            future_reservation_count=future_counts.get(tbl.id, 0),
            total_reservation_count=total_counts.get(tbl.id, 0),
        )
        for tbl in tables
    ]
    return TableListResponse(
        total=len(items),
        active_count=sum(
            1 for i in items if not i.is_deleted and i.status == "active"
        ),
        inactive_count=sum(
            1 for i in items if not i.is_deleted and i.status == "inactive"
        ),
        deleted_count=sum(1 for i in items if i.is_deleted),
        combinable_count=sum(
            1 for i in items if not i.is_deleted and i.can_combine
        ),
        total_active_capacity=sum(
            i.capacity
            for i in items
            if not i.is_deleted and i.status == "active"
        ),
        items=items,
    )


def create_table(
    db: Session, *, manager: User, payload: TableCreateRequest
) -> TableActionResponse:
    area = db.scalar(
        select(Area).where(Area.id == payload.area_id, Area.is_active.is_(True))
    )
    if area is None:
        raise TableValidationError(
            code="INVALID_AREA",
            message="Khu vực đã chọn không tồn tại hoặc đang ngưng hoạt động.",
            field_errors={"area_id": "Vui lòng chọn khu vực đang hoạt động."},
        )

    _check_duplicate_table_code(db, code=payload.code)

    default_x, default_y = _compute_default_table_position(
        db, area_id=area.id
    )
    table = DiningTable(
        area_id=area.id,
        code=payload.code,
        capacity=payload.capacity,
        can_combine=payload.can_combine,
        pos_x=payload.pos_x if payload.pos_x is not None else default_x,
        pos_y=payload.pos_y if payload.pos_y is not None else default_y,
        status=payload.status,
        is_deleted=False,
    )
    db.add(table)
    db.flush()

    _record_table_audit_log(
        db,
        actor=manager,
        action="table_created",
        new_value={
            "table_id": table.id,
            "code": table.code,
            "area_id": table.area_id,
            "capacity": table.capacity,
            "can_combine": table.can_combine,
            "status": table.status,
        },
    )
    db.commit()

    refreshed = db.scalar(
        select(DiningTable)
        .options(joinedload(DiningTable.area))
        .where(DiningTable.id == table.id)
    )
    assert refreshed is not None
    return TableActionResponse(
        message=f"Đã thêm bàn '{refreshed.code}' ({refreshed.capacity} chỗ) vào khu vực '{area.name}'.",
        table=_to_table_item(refreshed),
    )


def update_table(
    db: Session,
    *,
    manager: User,
    table_id: int,
    payload: TableUpdateRequest,
) -> TableActionResponse:
    table = db.scalar(
        select(DiningTable)
        .options(joinedload(DiningTable.area))
        .where(DiningTable.id == table_id)
    )
    if table is None:
        raise TableResourceNotFoundError(
            code="TABLE_NOT_FOUND",
            message="Không tìm thấy bàn ăn cần cập nhật.",
        )

    old_snapshot = {
        "area_id": table.area_id,
        "code": table.code,
        "capacity": table.capacity,
        "can_combine": table.can_combine,
        "status": table.status,
        "pos_x": table.pos_x,
        "pos_y": table.pos_y,
    }

    fields_set = payload.model_fields_set
    if "area_id" in fields_set and payload.area_id is not None:
        target_area = db.scalar(
            select(Area).where(
                Area.id == payload.area_id, Area.is_active.is_(True)
            )
        )
        if target_area is None:
            raise TableValidationError(
                code="INVALID_AREA",
                message="Khu vực đích không tồn tại hoặc đang ngưng hoạt động.",
                field_errors={"area_id": "Vui lòng chọn khu vực hợp lệ."},
            )
        table.area_id = target_area.id

    if "code" in fields_set and payload.code is not None:
        _check_duplicate_table_code(db, code=payload.code, exclude_id=table.id)
        table.code = payload.code

    if "capacity" in fields_set and payload.capacity is not None:
        table.capacity = payload.capacity

    if "can_combine" in fields_set and payload.can_combine is not None:
        table.can_combine = payload.can_combine

    if "pos_x" in fields_set and payload.pos_x is not None:
        table.pos_x = payload.pos_x

    if "pos_y" in fields_set and payload.pos_y is not None:
        table.pos_y = payload.pos_y

    if "status" in fields_set and payload.status is not None:
        if payload.status == "inactive" and table.status != "inactive":
            future_cnt = _count_future_reservations_for_table(db, table.id)
            if future_cnt > 0:
                raise TableConflictError(
                    code="TABLE_HAS_FUTURE_RESERVATIONS",
                    message=(
                        f"Không thể chuyển bàn '{table.code}' sang Ngưng sử dụng vì đang có "
                        f"{future_cnt} đơn đặt chỗ trong tương lai. Vui lòng chuyển bàn cho đơn đó trước."
                    ),
                )
        table.status = payload.status

    _record_table_audit_log(
        db,
        actor=manager,
        action="table_updated",
        old_value=old_snapshot,
        new_value={
            "table_id": table.id,
            "area_id": table.area_id,
            "code": table.code,
            "capacity": table.capacity,
            "can_combine": table.can_combine,
            "status": table.status,
        },
    )
    db.commit()

    refreshed = db.scalar(
        select(DiningTable)
        .options(joinedload(DiningTable.area))
        .where(DiningTable.id == table.id)
    )
    assert refreshed is not None
    future_cnt = _count_future_reservations_for_table(db, refreshed.id)
    total_cnt = _count_total_reservations_for_table(db, refreshed.id)
    return TableActionResponse(
        message=f"Đã cập nhật bàn '{refreshed.code}'.",
        table=_to_table_item(
            refreshed,
            future_reservation_count=future_cnt,
            total_reservation_count=total_cnt,
        ),
    )


def soft_delete_table(
    db: Session, *, manager: User, table_id: int
) -> TableActionResponse:
    """Xóa mềm bàn; chặn xóa nếu bàn có đơn trong tương lai hoặc đã phát sinh đơn liên quan."""
    table = db.scalar(
        select(DiningTable)
        .options(joinedload(DiningTable.area))
        .where(DiningTable.id == table_id)
    )
    if table is None:
        raise TableResourceNotFoundError(
            code="TABLE_NOT_FOUND",
            message="Không tìm thấy bàn ăn cần xóa.",
        )

    if table.is_deleted:
        raise TableConflictError(
            code="TABLE_ALREADY_DELETED",
            message=f"Bàn '{table.code}' đã ở trạng thái ẩn.",
        )

    future_cnt = _count_future_reservations_for_table(db, table.id)
    if future_cnt > 0:
        raise TableConflictError(
            code="TABLE_HAS_FUTURE_RESERVATIONS",
            message=(
                f"Không thể xóa bàn '{table.code}' vì đang có {future_cnt} đơn đặt chỗ trong tương lai. "
                "Vui lòng chuyển bàn cho các đơn đó trước."
            ),
        )

    total_cnt = _count_total_reservations_for_table(db, table.id)
    if total_cnt > 0:
        raise TableConflictError(
            code="TABLE_HAS_RESERVATIONS",
            message=(
                f"Bàn '{table.code}' đã có lịch sử đơn đặt chỗ ({total_cnt} đơn) nên không thể xóa. "
                "Vui lòng chuyển sang trạng thái Ngưng sử dụng để không nhận đơn mới."
            ),
        )

    table.is_deleted = True
    table.status = "inactive"
    _record_table_audit_log(
        db,
        actor=manager,
        action="table_soft_deleted",
        old_value={"table_id": table.id, "code": table.code, "is_deleted": False},
        new_value={"table_id": table.id, "code": table.code, "is_deleted": True},
    )
    db.commit()
    db.refresh(table)

    return TableActionResponse(
        message=f"Đã ẩn (xóa mềm) bàn '{table.code}'.",
        table=_to_table_item(table),
    )


def restore_table(
    db: Session, *, manager: User, table_id: int
) -> TableActionResponse:
    table = db.scalar(
        select(DiningTable)
        .options(joinedload(DiningTable.area))
        .where(DiningTable.id == table_id)
    )
    if table is None:
        raise TableResourceNotFoundError(
            code="TABLE_NOT_FOUND",
            message="Không tìm thấy bàn ăn cần khôi phục.",
        )
    if not table.is_deleted:
        raise TableConflictError(
            code="TABLE_NOT_DELETED",
            message=f"Bàn '{table.code}' hiện chưa bị ẩn.",
        )
    if table.area is not None and not table.area.is_active:
        raise TableConflictError(
            code="PARENT_AREA_INACTIVE",
            message="Khu vực của bàn đang ngưng hoạt động. Vui lòng bật lại khu vực trước.",
        )

    table.is_deleted = False
    table.status = "active"
    _record_table_audit_log(
        db,
        actor=manager,
        action="table_restored",
        old_value={"table_id": table.id, "code": table.code, "is_deleted": True},
        new_value={"table_id": table.id, "code": table.code, "is_deleted": False},
    )
    db.commit()
    db.refresh(table)

    return TableActionResponse(
        message=f"Đã khôi phục bàn '{table.code}' về trạng thái Đang hoạt động.",
        table=_to_table_item(table),
    )


def check_table_bookable(
    db: Session, *, table_id: int
) -> TableBookableCheckResponse:
    """Kiểm tra bàn có đủ điều kiện nhận đơn đặt chỗ mới hay không (FR-04 / FR-05)."""
    table = db.scalar(
        select(DiningTable)
        .options(joinedload(DiningTable.area))
        .where(DiningTable.id == table_id)
    )
    if table is None or table.is_deleted:
        raise TableResourceNotFoundError(
            code="TABLE_NOT_FOUND",
            message="Bàn ăn không tồn tại hoặc đã bị ẩn.",
        )

    if table.status != "active":
        return TableBookableCheckResponse(
            table_id=table.id,
            table_code=table.code,
            bookable=False,
            code="TABLE_INACTIVE",
            message=f"Bàn '{table.code}' hiện đang Ngưng sử dụng nên không nhận đơn mới.",
        )

    if table.area is None or not table.area.is_active:
        return TableBookableCheckResponse(
            table_id=table.id,
            table_code=table.code,
            bookable=False,
            code="AREA_INACTIVE",
            message=f"Khu vực chứa bàn '{table.code}' hiện đang ngưng hoạt động nên không nhận đơn mới.",
        )

    return TableBookableCheckResponse(
        table_id=table.id,
        table_code=table.code,
        bookable=True,
        code="TABLE_BOOKABLE",
        message=f"Bàn '{table.code}' đang hoạt động và sẵn sàng nhận đơn đặt chỗ mới.",
    )


# ====================================
# Sơ đồ bàn trực quan kéo thả — FR-04 (US-14)
# ====================================


def get_area_layout(db: Session, *, area_id: int) -> AreaLayoutResponse:
    """Lấy bố trí sơ đồ bàn (tọa độ pos_x, pos_y) của một khu vực."""
    area = db.get(Area, area_id)
    if area is None:
        raise TableResourceNotFoundError(
            code="AREA_NOT_FOUND",
            message="Không tìm thấy khu vực cần xem sơ đồ bàn.",
        )

    tables = db.scalars(
        select(DiningTable)
        .options(joinedload(DiningTable.area))
        .where(
            DiningTable.area_id == area.id,
            DiningTable.is_deleted.is_(False),
        )
        .order_by(DiningTable.code.asc())
    ).all()

    future_counts, total_counts = _get_table_reservation_stats(
        db, table_ids=[t.id for t in tables]
    )
    items = [
        _to_table_item(
            tbl,
            future_reservation_count=future_counts.get(tbl.id, 0),
            total_reservation_count=total_counts.get(tbl.id, 0),
        )
        for tbl in tables
    ]
    return AreaLayoutResponse(
        area_id=area.id,
        area_name=area.name,
        area_code=area.code,
        total_tables=len(items),
        items=items,
    )


def update_area_layout(
    db: Session,
    *,
    manager: User,
    area_id: int,
    payload: AreaLayoutUpdateRequest,
) -> AreaLayoutUpdateResponse:
    """Quản lý lưu vị trí (pos_x, pos_y) sau khi kéo thả bàn trên sơ đồ theo khu vực."""
    area = db.get(Area, area_id)
    if area is None:
        raise TableResourceNotFoundError(
            code="AREA_NOT_FOUND",
            message="Không tìm thấy khu vực cần lưu sơ đồ bàn.",
        )

    requested_ids = [pos.table_id for pos in payload.positions]
    if len(requested_ids) != len(set(requested_ids)):
        raise TableValidationError(
            code="DUPLICATE_TABLE_IN_LAYOUT",
            message="Danh sách tọa độ chứa mã bàn bị trùng lặp.",
        )

    tables = db.scalars(
        select(DiningTable)
        .options(joinedload(DiningTable.area))
        .where(
            DiningTable.id.in_(requested_ids),
            DiningTable.is_deleted.is_(False),
        )
    ).all()
    tables_by_id = {tbl.id: tbl for tbl in tables}

    for pos in payload.positions:
        tbl = tables_by_id.get(pos.table_id)
        if tbl is None or tbl.area_id != area.id:
            raise TableValidationError(
                code="TABLE_NOT_IN_AREA",
                message=(
                    f"Bàn #{pos.table_id} không tồn tại hoặc không thuộc khu vực '{area.name}'."
                ),
            )

    old_positions: dict[str, dict[str, float]] = {}
    new_positions: dict[str, dict[str, float]] = {}

    for pos in payload.positions:
        tbl = tables_by_id[pos.table_id]
        rounded_x = round(float(pos.pos_x), 1)
        rounded_y = round(float(pos.pos_y), 1)
        old_positions[tbl.code] = {"pos_x": tbl.pos_x, "pos_y": tbl.pos_y}
        new_positions[tbl.code] = {"pos_x": rounded_x, "pos_y": rounded_y}
        tbl.pos_x = rounded_x
        tbl.pos_y = rounded_y

    _record_table_audit_log(
        db,
        actor=manager,
        action="area_layout_updated",
        old_value={"area_id": area.id, "positions": old_positions},
        new_value={"area_id": area.id, "positions": new_positions},
    )
    db.commit()

    refreshed_layout = get_area_layout(db, area_id=area.id)
    return AreaLayoutUpdateResponse(
        message=(
            f"Đã lưu vị trí sơ đồ cho {len(payload.positions)} bàn "
            f"tại khu vực '{area.name}'."
        ),
        area_id=area.id,
        area_name=area.name,
        updated_count=len(payload.positions),
        items=refreshed_layout.items,
    )


# ============================================================
# Xem trạng thái bàn 5 mức theo ngày & khung giờ — FR-04 (US-23)
# ============================================================

OPERATIONAL_STATUS_LABELS: dict[TableOperationalStatus, str] = {
    "available": "Trống",
    "holding": "Đang giữ",
    "booked": "Đã đặt",
    "occupied": "Đang phục vụ",
    "inactive": "Ngưng sử dụng",
}

_RESERVATION_TO_OPERATIONAL: dict[str, tuple[int, TableOperationalStatus]] = {
    "pending_deposit": (1, "holding"),
    "confirmed": (2, "booked"),
    "checked_in": (3, "occupied"),
}


def _pick_default_slot_start(
    day_starts: list[datetime], *, now_vn: datetime, target_date: date
) -> datetime:
    """Chọn khung giờ mặc định cho nhân viên: khung gần giờ hiện tại nhất nếu là hôm nay, ngược lại 19:00."""
    if not day_starts:
        return datetime(
            target_date.year, target_date.month, target_date.day, 19, 0, tzinfo=VN_TZ
        )
    if target_date == now_vn.date():
        # Ưu tiên khung giờ đang diễn ra (start <= now < start + step) hoặc gần nhất
        return min(
            day_starts,
            key=lambda dt: abs((dt - now_vn).total_seconds()),
        )
    for dt in day_starts:
        if dt.hour == 19 and dt.minute == 0:
            return dt
    return day_starts[0]


def _format_deposit_status_label(res: Reservation) -> str:
    if res.deposit_paid > 0:
        return f"Đã nhận {format_vnd(res.deposit_paid)}"
    if res.status == "pending_deposit" and res.deposit_required > 0:
        return f"Chờ cọc {format_vnd(res.deposit_required)}"
    if res.deposit_required > 0:
        return f"Cần cọc {format_vnd(res.deposit_required)}"
    return "Không yêu cầu cọc"


def _to_reservation_brief(
    res: Reservation, *, now_vn: datetime
) -> TableReservationBrief:
    start_vn = _as_gmt7(res.start_at)
    end_vn = _as_gmt7(res.end_at)
    hold_exp = (
        _as_gmt7(res.hold_expires_at) if res.hold_expires_at is not None else None
    )
    remaining_seconds = (
        max(0, int((hold_exp - now_vn).total_seconds()))
        if res.status == "pending_deposit" and hold_exp is not None
        else 0
    )
    return TableReservationBrief(
        id=res.id,
        code=res.code,
        status=res.status,
        status_label=RESERVATION_STATUS_LABELS.get(res.status, res.status),
        customer_name=res.customer_name,
        customer_phone=res.customer_phone,
        guest_count=res.guest_count,
        start_time=start_vn.strftime("%H:%M"),
        end_time=end_vn.strftime("%H:%M"),
        start_at=start_vn,
        end_at=end_vn,
        hold_expires_at=hold_exp,
        remaining_hold_seconds=remaining_seconds,
        deposit_required=res.deposit_required,
        deposit_paid=res.deposit_paid,
        deposit_status_label=_format_deposit_status_label(res),
        note=res.note,
    )


def get_table_status_map(
    db: Session,
    *,
    target_date: date | None = None,
    time_slot: str | None = None,
    area_id: int | None = None,
    now_override: datetime | None = None,
) -> TableStatusMapResponse:
    """Tính trạng thái 5 mức của bàn theo ngày & khung giờ (Trống, Đang giữ, Đã đặt, Đang phục vụ, Ngưng sử dụng)."""
    now_vn = _as_gmt7(now_override) if now_override is not None else now_gmt7()
    rules = load_booking_rules(db)
    resolved_date = target_date or now_vn.date()
    duration = timedelta(minutes=rules.serving_duration_minutes)
    day_starts = _generate_day_slot_starts(resolved_date, rules)

    if time_slot is not None and time_slot.strip():
        try:
            parsed_t = _parse_hhmm(time_slot, field_label="Giờ xem trạng thái")
        except AvailabilityError as exc:
            raise TableValidationError(
                code=exc.code,
                message=exc.message,
                field_errors={"time": exc.message},
            ) from exc
        slot_start = datetime.combine(resolved_date, parsed_t, tzinfo=VN_TZ)
    else:
        slot_start = _pick_default_slot_start(
            day_starts, now_vn=now_vn, target_date=resolved_date
        )
    slot_end = slot_start + duration

    selected_area: Area | None = None
    if area_id is not None:
        selected_area = db.get(Area, area_id)
        if selected_area is None:
            raise TableResourceNotFoundError(
                code="AREA_NOT_FOUND",
                message="Không tìm thấy khu vực cần xem trạng thái bàn.",
            )

    table_stmt = (
        select(DiningTable)
        .join(Area, DiningTable.area_id == Area.id)
        .options(joinedload(DiningTable.area))
        .where(DiningTable.is_deleted.is_(False))
        .order_by(Area.sort_order.asc(), DiningTable.code.asc())
    )
    if selected_area is not None:
        table_stmt = table_stmt.where(DiningTable.area_id == selected_area.id)

    tables = list(db.scalars(table_stmt).all())
    table_ids = [t.id for t in tables]

    future_counts, total_counts = _get_table_reservation_stats(
        db, table_ids=table_ids
    )

    # Tải toàn bộ đơn đang hiệu lực trên các bàn này (so sánh GMT+7 bằng Python để đồng nhất SQLite & PostgreSQL)
    reservations_by_table: dict[int, list[Reservation]] = {}
    if table_ids:
        active_rows = db.scalars(
            select(Reservation).where(
                Reservation.table_id.in_(table_ids),
                Reservation.status.in_(ACTIVE_RESERVATION_STATUSES),
            )
        ).all()
        for res in active_rows:
            if res.status == "pending_deposit" and res.hold_expires_at is not None:
                if _as_gmt7(res.hold_expires_at) <= now_vn:
                    continue
            reservations_by_table.setdefault(res.table_id, []).append(res)

    counts = {
        "available": 0,
        "holding": 0,
        "booked": 0,
        "occupied": 0,
        "inactive": 0,
    }
    status_items: list[TableStatusItem] = []

    for tbl in tables:
        base_item = _to_table_item(
            tbl,
            future_reservation_count=future_counts.get(tbl.id, 0),
            total_reservation_count=total_counts.get(tbl.id, 0),
        )
        table_reservations = reservations_by_table.get(tbl.id, [])
        day_count = sum(
            1
            for res in table_reservations
            if _as_gmt7(res.start_at).date() == resolved_date
        )

        # Kiểm tra các đơn giao khung giờ [slot_start, slot_end) (half-open)
        overlapping: list[Reservation] = [
            res
            for res in table_reservations
            if _as_gmt7(res.start_at) < slot_end and slot_start < _as_gmt7(res.end_at)
        ]

        chosen_res: Reservation | None = None
        if overlapping:
            overlapping.sort(
                key=lambda r: (
                    -_RESERVATION_TO_OPERATIONAL.get(r.status, (0, "available"))[0],
                    _as_gmt7(r.start_at),
                    r.id,
                )
            )
            chosen_res = overlapping[0]

        area_active = tbl.area.is_active if tbl.area is not None else False
        if tbl.status != "active" or not area_active:
            op_status: TableOperationalStatus = "inactive"
        elif chosen_res is not None:
            op_status = _RESERVATION_TO_OPERATIONAL.get(
                chosen_res.status, (0, "available")
            )[1]
        else:
            op_status = "available"

        counts[op_status] += 1
        status_items.append(
            TableStatusItem(
                **base_item.model_dump(),
                operational_status=op_status,
                operational_status_label=OPERATIONAL_STATUS_LABELS[op_status],
                current_reservation=(
                    _to_reservation_brief(chosen_res, now_vn=now_vn)
                    if chosen_res is not None
                    else None
                ),
                day_reservation_count=day_count,
            )
        )

    slot_options = [
        StatusMapTimeSlotOption(
            start_time=dt.strftime("%H:%M"),
            end_time=(dt + duration).strftime("%H:%M"),
            label=f"{dt.strftime('%H:%M')}–{(dt + duration).strftime('%H:%M')}",
        )
        for dt in day_starts
    ]

    return TableStatusMapResponse(
        date=resolved_date,
        start_time=slot_start.strftime("%H:%M"),
        end_time=slot_end.strftime("%H:%M"),
        start_at=slot_start,
        end_at=slot_end,
        serving_duration_minutes=rules.serving_duration_minutes,
        slot_step_minutes=rules.slot_step_minutes,
        timezone=rules.timezone,
        checked_at=now_vn,
        area_id=selected_area.id if selected_area is not None else None,
        area_name=selected_area.name if selected_area is not None else None,
        area_code=selected_area.code if selected_area is not None else None,
        total_tables=len(status_items),
        counts=TableStatusCounts(**counts),
        time_slots=slot_options,
        items=status_items,
    )
