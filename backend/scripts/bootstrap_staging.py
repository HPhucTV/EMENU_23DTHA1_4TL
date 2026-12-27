"""Bootstrap dữ liệu mẫu idempotent cho môi trường Staging (US-28 — WBS 1.9.4.2).

Chức năng:
1. Nạp toàn bộ dữ liệu Core từ `scripts.seed_core` (6 danh mục, 36 món, 3 khu vực, 20 bàn, 15 cấu hình).
2. Nạp kho tri thức Chatbot AI từ `scripts.seed_ai` (10 tài liệu RAG) nếu phân hệ AI có sẵn.
3. Tạo 3 tài khoản demo phục vụ GVHD & PO/BA nghiệm thu Staging (`manager`, `staff`, `customer`)
   CHỈ khi biến môi trường `STAGING_DEMO_PASSWORD` (>= 8 ký tự) được cấu hình trên cloud dashboard
   — tuyệt đối không hardcode mật khẩu trong mã nguồn.

Cách chạy:
    python -m scripts.bootstrap_staging
"""

from __future__ import annotations

from dataclasses import dataclass
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.core_models import User
from scripts.seed_core import CoreSeedSummary, seed_all_core

DEMO_USERS_SPEC: tuple[dict[str, str], ...] = (
    {
        "full_name": "Quản lý Demo Vườn Phố",
        "email": "quanly.demo@vuonpho.vn",
        "phone": "0909000101",
        "role": "manager",
    },
    {
        "full_name": "Nhân viên Demo Vườn Phố",
        "email": "nhanvien.demo@vuonpho.vn",
        "phone": "0909000102",
        "role": "staff",
    },
    {
        "full_name": "Khách hàng Demo (PO/GV)",
        "email": "khachhang.demo@vuonpho.vn",
        "phone": "0909000103",
        "role": "customer",
    },
)


@dataclass(frozen=True)
class DemoUserSeedResult:
    created: int
    existing: int
    skipped_reason: str | None = None


@dataclass(frozen=True)
class StagingBootstrapSummary:
    core: CoreSeedSummary
    ai_docs_total: int | None
    demo_users: DemoUserSeedResult


def seed_staging_demo_users(
    db: Session,
    *,
    demo_password: str | None = None,
) -> DemoUserSeedResult:
    """Tạo 3 tài khoản demo (Quản lý, Nhân viên, Khách hàng) một cách idempotent khi có mật khẩu env."""
    raw_password = (
        demo_password
        if demo_password is not None
        else os.getenv("STAGING_DEMO_PASSWORD", "")
    ).strip()

    if len(raw_password) < 8:
        return DemoUserSeedResult(
            created=0,
            existing=0,
            skipped_reason=(
                "Chưa thiết lập STAGING_DEMO_PASSWORD (>= 8 ký tự); "
                "bỏ qua tạo tài khoản demo tự động."
            ),
        )

    created = 0
    existing = 0
    for spec in DEMO_USERS_SPEC:
        found = db.scalar(select(User).where(User.email == spec["email"]))
        if found is not None:
            existing += 1
            continue
        db.add(
            User(
                full_name=spec["full_name"],
                email=spec["email"],
                phone=spec["phone"],
                password_hash=hash_password(raw_password),
                role=spec["role"],
                is_active=True,
                email_verified=True,
                failed_login_attempts=0,
            )
        )
        created += 1

    if created > 0:
        db.commit()
    return DemoUserSeedResult(created=created, existing=existing)


def bootstrap_staging(
    db: Session,
    *,
    demo_password: str | None = None,
) -> StagingBootstrapSummary:
    """Chạy đầy đủ quy trình nạp dữ liệu mẫu Staging (Core + AI + Demo Accounts)."""
    core_summary = seed_all_core(db)

    ai_docs_total: int | None = None
    try:
        from scripts.seed_ai import seed_knowledge_docs

        ai_res = seed_knowledge_docs(db)
        ai_docs_total = ai_res.total_active_docs
    except Exception:  # noqa: BLE001
        # Tương thích an toàn nếu bảng AI chưa có hoặc phân hệ AI thay đổi chữ ký hàm
        db.rollback()

    demo_summary = seed_staging_demo_users(db, demo_password=demo_password)
    return StagingBootstrapSummary(
        core=core_summary,
        ai_docs_total=ai_docs_total,
        demo_users=demo_summary,
    )


def main() -> None:
    with SessionLocal() as db:
        summary = bootstrap_staging(db)

    print(
        "[bootstrap_staging] Core seeded: "
        f"+{summary.core.menu.dishes_created} dishes, "
        f"+{summary.core.tables.tables_created} tables, "
        f"+{summary.core.configs.configs_created} configs."
    )
    if summary.ai_docs_total is not None:
        print(
            f"[bootstrap_staging] AI knowledge_docs active: {summary.ai_docs_total}."
        )
    if summary.demo_users.skipped_reason:
        print(f"[bootstrap_staging] Demo users: {summary.demo_users.skipped_reason}")
    else:
        print(
            f"[bootstrap_staging] Demo users: +{summary.demo_users.created} created, "
            f"{summary.demo_users.existing} already present."
        )


if __name__ == "__main__":
    main()
