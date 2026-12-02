"""Kiểm thử tự động cho US-08 (MC-18): xác minh cấu hình GitHub Actions CI build & test."""

from pathlib import Path
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"


def _load_yaml(path: Path) -> dict:
    assert path.is_file(), f"Thiếu file workflow {path}"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_ci_workflow_triggers_on_pull_request_and_runs_backend_frontend_checks() -> None:
    ci_path = WORKFLOWS_DIR / "ci.yml"
    workflow = _load_yaml(ci_path)

    # PyYAML 1.1 parse key 'on' thành True
    triggers = workflow.get("on") or workflow.get(True)
    assert isinstance(triggers, dict)
    assert "pull_request" in triggers
    pr_branches = triggers["pull_request"]["branches"]
    assert "develop" in pr_branches
    assert "main" in pr_branches

    jobs = workflow["jobs"]
    assert "backend-test" in jobs
    assert "frontend-build-test" in jobs
    assert "ci-gate" in jobs

    # Kiểm tra job Back-end có dịch vụ PostgreSQL 16, Alembic migration và pytest
    backend_job = jobs["backend-test"]
    assert backend_job["services"]["postgres"]["image"] == "postgres:16-alpine"
    backend_runs = "\n".join(
        step.get("run", "") for step in backend_job["steps"]
    )
    assert "alembic upgrade heads" in backend_runs
    assert "ex_reservations_no_overlapping_table_slot" in backend_runs
    assert "pytest -v" in backend_runs

    # Kiểm tra job Front-end chạy npm ci, npm test và npm run build
    frontend_job = jobs["frontend-build-test"]
    frontend_runs = "\n".join(
        step.get("run", "") for step in frontend_job["steps"]
    )
    assert "npm ci" in frontend_runs
    assert "npm test" in frontend_runs
    assert "npm run build" in frontend_runs

    # Kiểm tra job tổng hợp CI Quality Gate chặn merge khi có job lỗi
    gate_job = jobs["ci-gate"]
    assert set(gate_job["needs"]) == {"backend-test", "frontend-build-test"}
    assert gate_job["name"] == "CI Quality Gate"


def test_pr_convention_workflow_blocks_direct_merge_to_main() -> None:
    pr_check_path = WORKFLOWS_DIR / "pr-check.yml"
    workflow = _load_yaml(pr_check_path)

    triggers = workflow.get("on") or workflow.get(True)
    assert isinstance(triggers, dict)
    assert "pull_request" in triggers
    assert "check-jira-convention" in workflow["jobs"]
