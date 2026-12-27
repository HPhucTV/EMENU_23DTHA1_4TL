"""Script kiểm chứng nhanh Staging Ollama & chế độ Fallback `is_fallback: true` (WBS 1.9.5.1).

Cách chạy:
  1) Khi Ollama đang bật:
     python ollama/scripts/verify_staging_fallback.py --backend-url http://localhost:8000 --expect-mode online
  2) Khi ngắt thử Ollama (`docker compose -f docker-compose.ollama.yml stop ollama`):
     python ollama/scripts/verify_staging_fallback.py --backend-url http://localhost:8000 --expect-mode fallback
"""

from __future__ import annotations

import argparse
import sys

import httpx


def verify_endpoint(
    *,
    backend_url: str,
    expect_mode: str,
    timeout_seconds: float,
) -> int:
    base = backend_url.strip().rstrip("/")
    print(f"[verify_staging_fallback] Đang kiểm tra {base} (chế độ kỳ vọng: {expect_mode})...")

    try:
        with httpx.Client(base_url=base, timeout=timeout_seconds) as client:
            health_res = client.get("/api/v1/chat/health")
            msg_res = client.post(
                "/api/v1/chat/messages",
                json={"message": "Gợi ý giúp mình món chay dưới 100 nghìn?"},
            )
    except httpx.HTTPError as exc:
        print(f"❌ Lỗi kết nối tới Back-end tại {base}: {exc}")
        return 1

    health_data = health_res.json()
    if msg_res.status_code != 200:
        print(f"❌ POST /api/v1/chat/messages trả mã HTTP {msg_res.status_code}: {msg_res.text}")
        return 1
    msg_data = msg_res.json()

    if expect_mode == "online":
        health_ok = (
            health_res.status_code == 200
            and health_data.get("status") == "ok"
            and health_data.get("is_fallback") is False
        )
        msg_ok = (
            msg_data.get("is_fallback") is False
            and bool((msg_data.get("reply") or "").strip())
        )
        if health_ok and msg_ok:
            print(
                f"✅ ONLINE ĐẠT: /health=200 (active_model={health_data.get('active_model')}), "
                f"/messages trả is_fallback=false, dish_cards={len(msg_data.get('dish_cards') or [])}."
            )
            return 0
        print(
            f"❌ ONLINE KHÔNG ĐẠT: /health={health_res.status_code} ({health_data.get('status')}, "
            f"is_fallback={health_data.get('is_fallback')}); /messages is_fallback={msg_data.get('is_fallback')}"
        )
        return 1

    # expect_mode == "fallback"
    health_ok = (
        health_res.status_code == 503
        and health_data.get("status") in {"unavailable", "degraded"}
        and health_data.get("is_fallback") is True
    )
    reply_text = str(msg_data.get("reply") or "")
    msg_ok = (
        msg_data.get("is_fallback") is True
        and bool(msg_data.get("fallback_reason"))
        and ("/menu" in reply_text or "/booking" in reply_text)
    )
    if health_ok and msg_ok:
        print(
            f"✅ FALLBACK SẠCH SẼ: /health=503 ({health_data.get('status')}, is_fallback=true), "
            f"/messages trả HTTP 200 với is_fallback=true, fallback_reason={msg_data.get('fallback_reason')}, "
            f"dish_cards={len(msg_data.get('dish_cards') or [])}."
        )
        return 0

    print(
        f"❌ FALLBACK KHÔNG ĐẠT: /health={health_res.status_code} ({health_data}); "
        f"/messages={msg_res.status_code} ({msg_data})"
    )
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kiểm chứng Staging Ollama và cơ chế is_fallback: true khi Ollama lỗi."
    )
    parser.add_argument(
        "--backend-url",
        default="http://localhost:8000",
        help="URL gốc của Back-end FastAPI (mặc định http://localhost:8000)",
    )
    parser.add_argument(
        "--expect-mode",
        choices=("online", "fallback"),
        default="fallback",
        help="Trạng thái kỳ vọng: online (Ollama chạy) hoặc fallback (Ollama ngắt)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="Timeout HTTP tính bằng giây (mặc định 15.0)",
    )
    args = parser.parse_args()
    return verify_endpoint(
        backend_url=args.backend_url,
        expect_mode=args.expect_mode,
        timeout_seconds=args.timeout,
    )


if __name__ == "__main__":
    sys.exit(main())
