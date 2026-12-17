"""Script kiểm chứng E2E toàn bộ REST API `/api/v1/chat/*` trên Staging (WBS 1.9.5.2).

Kiểm tra lần lượt:
1. GET  /api/v1/chat/health
2. POST /api/v1/chat/sessions
3. GET  /api/v1/chat/sessions/{session_id}
4. POST /api/v1/chat/messages (tư vấn món chay -> dish_cards[])
5. POST /api/v1/chat/messages (đặt bàn GMT+7 -> booking_prefill_url)
6. POST /api/v1/chat/messages/{message_id}/feedback (helpful)
7. GET  /api/v1/chat/sessions/{session_id}/messages (kiểm chứng lưu DB đầy đủ)

Cách chạy:
  python ollama/scripts/verify_chat_api_staging.py --backend-url http://localhost:8000
  python ollama/scripts/verify_chat_api_staging.py --backend-url https://<staging-api> --require-online
"""

from __future__ import annotations

import argparse
import sys

import httpx


def verify_chat_api_e2e(
    *,
    backend_url: str,
    timeout_seconds: float,
    require_online: bool = False,
) -> int:
    base = backend_url.strip().rstrip("/")
    print(f"[verify_chat_api_staging] Kiểm tra E2E /api/v1/chat/* tại {base}...")

    try:
        with httpx.Client(base_url=base, timeout=timeout_seconds) as client:
            # 1. Health check
            health_res = client.get("/api/v1/chat/health")
            if health_res.status_code not in (200, 503):
                print(
                    f"❌ [1/7] GET /api/v1/chat/health trả HTTP {health_res.status_code}: {health_res.text}"
                )
                return 1
            health_data = health_res.json()
            if require_online and (
                health_res.status_code != 200 or health_data.get("is_fallback") is not False
            ):
                print(
                    f"❌ [1/7] Yêu cầu Ollama online nhưng /health trả status={health_data.get('status')} "
                    f"(is_fallback={health_data.get('is_fallback')})"
                )
                return 1
            print(
                f"✅ [1/7] /health={health_res.status_code} (status={health_data.get('status')}, "
                f"is_fallback={health_data.get('is_fallback')})"
            )

            # 2. Tạo session mới
            sess_res = client.post(
                "/api/v1/chat/sessions",
                json={"channel": "web", "locale": "vi-VN"},
            )
            if sess_res.status_code != 201:
                print(
                    f"❌ [2/7] POST /api/v1/chat/sessions trả HTTP {sess_res.status_code}: {sess_res.text}"
                )
                return 1
            session_id = sess_res.json()["session_id"]
            print(f"✅ [2/7] Tạo phiên thành công: session_id={session_id}")

            # 3. Xem chi tiết session
            detail_res = client.get(f"/api/v1/chat/sessions/{session_id}")
            if detail_res.status_code != 200:
                print(
                    f"❌ [3/7] GET /api/v1/chat/sessions/{{id}} trả HTTP {detail_res.status_code}: {detail_res.text}"
                )
                return 1
            print("✅ [3/7] GET /api/v1/chat/sessions/{id} trả HTTP 200")

            # 4. Gửi tin nhắn tư vấn món
            menu_res = client.post(
                "/api/v1/chat/messages",
                json={
                    "session_id": session_id,
                    "message": "Nhà hàng có món chay nào giá dưới 100 nghìn không?",
                },
            )
            if menu_res.status_code != 200:
                print(
                    f"❌ [4/7] POST /api/v1/chat/messages (menu) trả HTTP {menu_res.status_code}: {menu_res.text}"
                )
                return 1
            menu_data = menu_res.json()
            if require_online and menu_data.get("is_fallback") is True:
                print("❌ [4/7] Yêu cầu online nhưng câu hỏi menu trả is_fallback=true")
                return 1
            menu_msg_id = menu_data.get("message_id")
            if not menu_msg_id or not (menu_data.get("reply") or "").strip():
                print(f"❌ [4/7] Phản hồi menu thiếu message_id hoặc reply: {menu_data}")
                return 1
            print(
                f"✅ [4/7] Tư vấn món OK (message_id={menu_msg_id}, "
                f"dish_cards={len(menu_data.get('dish_cards') or [])}, "
                f"is_fallback={menu_data.get('is_fallback')})"
            )

            # 5. Gửi tin nhắn đặt bàn (slot-filling FR-05 read-only)
            booking_res = client.post(
                "/api/v1/chat/messages",
                json={
                    "session_id": session_id,
                    "message": "Đặt bàn 4 người tối mai lúc 19h",
                },
            )
            if booking_res.status_code != 200:
                print(
                    f"❌ [5/7] POST /api/v1/chat/messages (booking) trả HTTP {booking_res.status_code}: {booking_res.text}"
                )
                return 1
            booking_data = booking_res.json()
            prefill_url = booking_data.get("booking_prefill_url") or ""
            if not prefill_url.startswith("/booking?"):
                print(
                    f"❌ [5/7] Phản hồi đặt bàn không sinh booking_prefill_url hợp lệ: {booking_data}"
                )
                return 1
            print(f"✅ [5/7] Đặt bàn qua chat OK (booking_prefill_url={prefill_url})")

            # 6. Gửi đánh giá feedback helpful
            fb_res = client.post(
                f"/api/v1/chat/messages/{menu_msg_id}/feedback",
                json={
                    "feedback": "helpful",
                    "session_id": session_id,
                    "note": "Gợi ý món chay rõ ràng",
                },
            )
            if fb_res.status_code != 200 or fb_res.json().get("feedback") != "helpful":
                print(
                    f"❌ [6/7] POST /api/v1/chat/messages/{{id}}/feedback lỗi ({fb_res.status_code}): {fb_res.text}"
                )
                return 1
            print(f"✅ [6/7] Lưu feedback=helpful cho message_id={menu_msg_id} OK")

            # 7. Lấy lịch sử tin nhắn từ DB
            hist_res = client.get(f"/api/v1/chat/sessions/{session_id}/messages")
            if hist_res.status_code != 200:
                print(
                    f"❌ [7/7] GET /api/v1/chat/sessions/{{id}}/messages trả HTTP {hist_res.status_code}: {hist_res.text}"
                )
                return 1
            hist_data = hist_res.json()
            messages = hist_data.get("messages") or []
            total_messages = hist_data.get("total_messages", 0)
            rated_item = next(
                (m for m in messages if m.get("id") == menu_msg_id),
                None,
            )
            if total_messages < 4 or not rated_item or rated_item.get("feedback") != "helpful":
                print(
                    f"❌ [7/7] Lịch sử DB chưa khớp (total_messages={total_messages}, rated_item={rated_item})"
                )
                return 1
            print(
                f"✅ [7/7] Khôi phục lịch sử DB OK (total_messages={total_messages}, "
                f"feedback đã lưu='{rated_item.get('feedback')}')"
            )
            return 0
    except httpx.HTTPError as exc:
        print(f"❌ Lỗi kết nối tới Back-end tại {base}: {exc}")
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kiểm chứng E2E toàn bộ REST API /api/v1/chat/* trên Staging."
    )
    parser.add_argument(
        "--backend-url",
        default="http://localhost:8000",
        help="URL gốc của Back-end FastAPI (mặc định http://localhost:8000)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="Timeout HTTP tính bằng giây (mặc định 60.0)",
    )
    parser.add_argument(
        "--require-online",
        action="store_true",
        help="Bắt buộc Ollama đang online (không chấp nhận is_fallback=true)",
    )
    args = parser.parse_args()
    return verify_chat_api_e2e(
        backend_url=args.backend_url,
        timeout_seconds=args.timeout,
        require_online=args.require_online,
    )


if __name__ == "__main__":
    sys.exit(main())
