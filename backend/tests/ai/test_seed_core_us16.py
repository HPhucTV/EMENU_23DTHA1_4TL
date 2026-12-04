"""Kiểm thử tự động độc lập cho MC-74: seed_core.py nạp dữ liệu mẫu BA US-16 không trùng lặp."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import build_engine
from app.models.core_models import (
    Area,
    BusinessConfig,
    Category,
    DiningTable,
    Dish,
)
from scripts.seed_core import (
    SAMPLE_AREAS,
    SAMPLE_BUSINESS_CONFIGS,
    SAMPLE_CATEGORIES,
    SAMPLE_DISHES,
    SAMPLE_TABLES,
    seed_all_core,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]


def test_seed_core_ba_us16_full_dataset_is_idempotent(tmp_path: Path) -> None:
    db_file = tmp_path / "seed_core_mc74.db"
    db_url = f"sqlite+pysqlite:///{db_file.as_posix()}"

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "heads")

    engine = build_engine(db_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    try:
        with session_factory() as db:
            first = seed_all_core(db)
            second = seed_all_core(db)

            assert first.menu.categories_created == len(SAMPLE_CATEGORIES) == 6
            assert first.menu.dishes_created == len(SAMPLE_DISHES) == 36
            assert first.tables.areas_created == len(SAMPLE_AREAS) == 3
            assert first.tables.tables_created == len(SAMPLE_TABLES) == 20
            assert first.configs.configs_created == len(SAMPLE_BUSINESS_CONFIGS) == 15

            assert second.menu.categories_created == 0
            assert second.menu.dishes_created == 0
            assert second.tables.areas_created == 0
            assert second.tables.tables_created == 0
            assert second.configs.configs_created == 0

            assert db.scalar(select(func.count(Category.id))) == 6
            assert db.scalar(select(func.count(Dish.id))) == 36
            assert (
                db.scalar(
                    select(func.count(Dish.id)).where(Dish.status == "available")
                )
                == 32
            )
            assert (
                db.scalar(
                    select(func.count(Dish.id)).where(Dish.status == "out_of_stock")
                )
                == 3
            )
            assert (
                db.scalar(
                    select(func.count(Dish.id)).where(Dish.status == "discontinued")
                )
                == 1
            )
            assert db.scalar(select(func.count(Area.id))) == 3
            assert db.scalar(select(func.count(DiningTable.id))) == 20
            assert db.scalar(select(func.sum(DiningTable.capacity))) == 110
            assert (
                db.scalar(
                    select(func.count(DiningTable.id)).where(
                        DiningTable.status == "inactive"
                    )
                )
                == 1
            )
            assert db.scalar(select(func.count(BusinessConfig.key))) == 15
    finally:
        engine.dispose()
