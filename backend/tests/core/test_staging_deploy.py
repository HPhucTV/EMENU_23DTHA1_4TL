"""Kiểm thử tự động cho US-28 (MC-38): Cấu hình triển khai Staging Free Tier, auto-deploy từ develop & bootstrap dữ liệu mẫu."""

import json
from pathlib import Path
import secrets

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
import yaml

from app.core.database import build_engine
from app.models.core_models import (
    Area,
    BusinessConfig,
    Category,
    DiningTable,
    Dish,
    User,
)
from scripts.bootstrap_staging import DEMO_USERS_SPEC, bootstrap_staging

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


def test_staging_deployment_artifacts_and_develop_autodeploy_are_valid() -> None:
    """Xác minh render.yaml, vercel.json, docker-compose.staging.yml, Dockerfile.prod, start_staging.sh & deploy-staging.yml."""
    # 1. render.yaml tự động deploy từ nhánh develop, plan free, healthcheck /health
    render_path = REPO_ROOT / "render.yaml"
    assert render_path.is_file()
    render_cfg = yaml.safe_load(render_path.read_text(encoding="utf-8"))
    services = render_cfg["services"]
    assert len(services) == 1
    api_svc = services[0]
    assert api_svc["branch"] == "develop"
    assert api_svc["autoDeploy"] is True
    assert api_svc["plan"] == "free"
    assert api_svc["healthCheckPath"] == "/health"
    assert api_svc["dockerfilePath"] == "./backend/Dockerfile.prod"
    env_keys = {item["key"] for item in api_svc["envVars"]}
    assert {
        "DATABASE_URL",
        "JWT_SECRET_KEY",
        "CORS_ORIGINS",
        "FRONTEND_BASE_URL",
        "STAGING_AUTO_SEED",
        "VNPAY_TMN_CODE",
        "VNPAY_HASH_SECRET",
        "EMAIL_PROVIDER",
        "BREVO_API_KEY",
    }.issubset(env_keys)

    # 2. frontend/vercel.json có SPA rewrite về /index.html
    vercel_path = REPO_ROOT / "frontend" / "vercel.json"
    assert vercel_path.is_file()
    vercel_cfg = json.loads(vercel_path.read_text(encoding="utf-8"))
    rewrites = vercel_cfg["rewrites"]
    assert any(r.get("destination") == "/index.html" for r in rewrites)

    # 3. backend/Dockerfile.prod & start_staging.sh (LF-safe, chạy alembic + bootstrap + uvicorn)
    prod_dockerfile = BACKEND_DIR / "Dockerfile.prod"
    assert prod_dockerfile.is_file()
    df_text = prod_dockerfile.read_text(encoding="utf-8")
    assert "start_staging.sh" in df_text
    assert "/health" in df_text

    start_script = BACKEND_DIR / "scripts" / "start_staging.sh"
    assert start_script.is_file()
    script_text = start_script.read_text(encoding="utf-8")
    assert "alembic upgrade heads" in script_text
    assert "scripts.bootstrap_staging" in script_text
    assert "uvicorn app.main:app" in script_text

    # 4. docker-compose.staging.yml & nginx SPA/reverse proxy config
    staging_compose = REPO_ROOT / "docker-compose.staging.yml"
    assert staging_compose.is_file()
    compose_cfg = yaml.safe_load(staging_compose.read_text(encoding="utf-8"))
    assert {"postgres", "backend", "frontend"}.issubset(compose_cfg["services"].keys())

    nginx_conf = REPO_ROOT / "docker" / "nginx" / "staging.conf"
    assert nginx_conf.is_file()
    nginx_text = nginx_conf.read_text(encoding="utf-8")
    assert "try_files $uri $uri/ /index.html;" in nginx_text
    assert "proxy_pass http://backend:8000" in nginx_text

    # 5. GitHub Actions workflow deploy-staging.yml lắng nghe push nhánh develop
    deploy_wf = REPO_ROOT / ".github" / "workflows" / "deploy-staging.yml"
    assert deploy_wf.is_file()
    wf_cfg = yaml.safe_load(deploy_wf.read_text(encoding="utf-8"))
    triggers = wf_cfg.get("on") or wf_cfg.get(True)
    assert "develop" in triggers["push"]["branches"]
    steps_run = "\n".join(
        step.get("run", "") for step in wf_cfg["jobs"]["deploy-staging"]["steps"]
    )
    assert "scripts.verify_staging" in steps_run


def test_bootstrap_staging_seeds_core_ai_and_demo_users_idempotently(
    tmp_path: Path,
) -> None:
    """Chạy bootstrap_staging 2 lần liên tiếp trên CSDL trống: đủ dữ liệu mẫu & 3 tài khoản demo, không nhân đôi."""
    db_file = tmp_path / "us28_staging.db"
    db_url = f"sqlite+pysqlite:///{db_file.as_posix()}"

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "heads")

    engine = build_engine(db_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    ephemeral_demo_secret = f"VuonPho{secrets.token_hex(4)}9"

    with session_factory() as db:
        # Lần 1 chưa truyền mật khẩu demo -> vẫn nạp Core + AI, bỏ qua tạo user an toàn
        s_no_pwd = bootstrap_staging(db, demo_password="")
        assert s_no_pwd.core.menu.dishes_created == 36
        assert s_no_pwd.core.tables.tables_created == 20
        assert s_no_pwd.ai_docs_total is not None and s_no_pwd.ai_docs_total >= 10
        assert s_no_pwd.demo_users.created == 0
        assert s_no_pwd.demo_users.skipped_reason is not None

        # Lần 2 có STAGING_DEMO_PASSWORD -> tạo đủ 3 tài khoản demo (manager, staff, customer)
        s_with_pwd = bootstrap_staging(db, demo_password=ephemeral_demo_secret)
        assert s_with_pwd.demo_users.created == len(DEMO_USERS_SPEC)
        assert s_with_pwd.demo_users.existing == 0

        # Lần 3 idempotent -> không tạo trùng món, bàn hay tài khoản demo
        s_again = bootstrap_staging(db, demo_password=ephemeral_demo_secret)
        assert s_again.core.menu.dishes_created == 0
        assert s_again.core.tables.tables_created == 0
        assert s_again.demo_users.created == 0
        assert s_again.demo_users.existing == len(DEMO_USERS_SPEC)

        assert db.scalar(select(func.count(Category.id))) == 6
        assert db.scalar(select(func.count(Dish.id))) == 36
        assert db.scalar(select(func.count(Area.id))) == 3
        assert db.scalar(select(func.count(DiningTable.id))) == 20
        assert db.scalar(select(func.count(BusinessConfig.key))) == 15
        demo_users = list(db.scalars(select(User)).all())
        assert {u.role for u in demo_users} == {"manager", "staff", "customer"}
        assert all(u.email_verified and u.is_active for u in demo_users)
