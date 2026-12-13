"""Tác vụ nền APScheduler: tự động hết hạn đơn giữ chỗ quá 10 phút và giải phóng bàn (US-18)."""

import logging
from typing import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.timezone import VN_TZ
from app.services.reservation_service import expire_overdue_holds

logger = logging.getLogger(__name__)

HOLD_EXPIRATION_JOB_ID = "expire_overdue_reservation_holds"
DEFAULT_HOLD_EXPIRATION_INTERVAL_SECONDS = 30


def run_hold_expiration_job(
    session_factory: Callable[[], Session] | None = None,
) -> int:
    """Thực thi 1 lượt quét và chuyển các đơn `pending_deposit` quá hạn sang `expired`."""
    factory = session_factory or SessionLocal
    db = factory()
    try:
        result = expire_overdue_holds(db, commit=True)
        if result.expired_count > 0:
            logger.info(
                "Đã tự động chuyển %d đơn giữ chỗ quá hạn sang 'expired': %s",
                result.expired_count,
                ", ".join(result.expired_codes),
            )
        return result.expired_count
    except SQLAlchemyError as exc:
        db.rollback()
        logger.warning(
            "Bỏ qua lượt quét hết hạn giữ chỗ do CSDL chưa sẵn sàng: %s",
            exc.__class__.__name__,
        )
        return 0
    finally:
        db.close()


def create_background_scheduler(
    *,
    interval_seconds: int = DEFAULT_HOLD_EXPIRATION_INTERVAL_SECONDS,
    session_factory: Callable[[], Session] | None = None,
) -> BackgroundScheduler:
    """Khởi tạo APScheduler với job định kỳ giải phóng đơn giữ bàn hết hạn."""
    scheduler = BackgroundScheduler(timezone=VN_TZ)
    scheduler.add_job(
        run_hold_expiration_job,
        trigger="interval",
        seconds=max(5, interval_seconds),
        kwargs={"session_factory": session_factory},
        id=HOLD_EXPIRATION_JOB_ID,
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    return scheduler
