"""Kiểm thử tự động độc lập cho MC-25 (US-15): Báo cáo Spike chọn phương án LLM."""

from pathlib import Path

from app.ai.config import AISettings

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


def test_us15_llm_spike_report_and_default_model_config() -> None:
    spike_path = REPO_ROOT / "docs" / "LLM_SPIKE_US15.md"
    assert spike_path.is_file(), "Thiếu báo cáo docs/LLM_SPIKE_US15.md"
    content = spike_path.read_text(encoding="utf-8")

    for required in (
        "US-15",
        "gemma3:4b",
        "llama3.1:8b",
        "qwen2.5:7b",
        "RAM",
        "VRAM",
        "12",
        "PII",
        "Võ Đăng Khoa",
        "Trần Hoàng Phúc",
    ):
        assert required in content

    settings = AISettings(_env_file=None)
    assert settings.ollama_model == "gemma3:4b"
    assert settings.ollama_fallback_model == "llama3.1:8b"
    assert settings.ollama_timeout_seconds == 30.0
