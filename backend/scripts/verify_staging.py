"""Script kiểm chứng khói (smoke-test) môi trường Staging sau khi deploy từ nhánh `develop` (US-28).

Cách chạy:
    python -m scripts.verify_staging \
      --api-url https://emenu-vuonpho-api-staging.onrender.com \
      --frontend-url https://emenu-vuonpho-staging.vercel.app
"""

from __future__ import annotations

import argparse
import sys

import httpx


def _check_api(api_url: str, timeout: float) -> list[str]:
    base = api_url.rstrip("/")
    errors: list[str] = []

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        # 1. /health (200 OK, DB connected, GMT+7, VND)
        try:
            health_resp = client.get(f"{base}/health")
            if health_resp.status_code != 200:
                errors.append(f"/health trả HTTP {health_resp.status_code} (kỳ vọng 200).")
            else:
                health = health_resp.json()
                if health.get("status") != "ok":
                    errors.append(f"/health status={health.get('status')} (kỳ vọng 'ok').")
                db_status = (health.get("database") or {}).get("status")
                if db_status != "connected":
                    errors.append(f"/health database.status={db_status} (kỳ vọng 'connected').")
                if health.get("utc_offset") != "GMT+7":
                    errors.append(f"/health utc_offset={health.get('utc_offset')} (kỳ vọng 'GMT+7').")
                print(f"[OK] GET /health -> 200 OK (db={db_status}, tz={health.get('timezone')})")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Không gọi được /health: {exc}")

        # 2. /docs (Swagger UI)
        try:
            docs_resp = client.get(f"{base}/docs")
            if docs_resp.status_code != 200:
                errors.append(f"/docs trả HTTP {docs_resp.status_code} (kỳ vọng 200).")
            else:
                print("[OK] GET /docs -> 200 OK (Swagger UI sẵn sàng)")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Không mở được /docs: {exc}")

        # 3. /api/v1/menu/dishes (xác nhận có dữ liệu mẫu >= 30 món)
        try:
            menu_resp = client.get(f"{base}/api/v1/menu/dishes")
            if menu_resp.status_code != 200:
                errors.append(f"/api/v1/menu/dishes trả HTTP {menu_resp.status_code}.")
            else:
                menu_data = menu_resp.json()
                total_dishes = int(menu_data.get("total_dishes", 0))
                if total_dishes < 30:
                    errors.append(
                        f"Dữ liệu mẫu thực đơn chưa đủ: chỉ có {total_dishes} món (kỳ vọng >= 30)."
                    )
                else:
                    print(f"[OK] GET /api/v1/menu/dishes -> {total_dishes} món mẫu đang hiển thị")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Lỗi kiểm tra thực đơn mẫu: {exc}")

        # 4. /api/v1/tables/public/areas (xác nhận đủ 3 khu vực)
        try:
            areas_resp = client.get(f"{base}/api/v1/tables/public/areas")
            if areas_resp.status_code != 200:
                errors.append(
                    f"/api/v1/tables/public/areas trả HTTP {areas_resp.status_code}."
                )
            else:
                areas_data = areas_resp.json()
                total_areas = len(areas_data.get("items", []))
                if total_areas < 3:
                    errors.append(
                        f"Thiếu dữ liệu khu vực mẫu: chỉ có {total_areas} (kỳ vọng >= 3)."
                    )
                else:
                    print(
                        f"[OK] GET /api/v1/tables/public/areas -> {total_areas} khu vực hoạt động"
                    )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Lỗi kiểm tra khu vực bàn: {exc}")

        # 5. /api/v1/chat/health (không sập 500 dù Ollama tắt -> fallback an toàn)
        try:
            chat_resp = client.get(f"{base}/api/v1/chat/health")
            if chat_resp.status_code >= 500:
                errors.append(f"/api/v1/chat/health trả lỗi máy chủ {chat_resp.status_code}.")
            else:
                print(f"[OK] GET /api/v1/chat/health -> HTTP {chat_resp.status_code} (fallback an toàn)")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Lỗi kiểm tra /api/v1/chat/health: {exc}")

    return errors


def _check_frontend(frontend_url: str, timeout: float) -> list[str]:
    base = frontend_url.rstrip("/")
    errors: list[str] = []

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for path in ("/", "/booking", "/menu"):
            try:
                resp = client.get(f"{base}{path}")
                if resp.status_code != 200:
                    errors.append(
                        f"Frontend {path} trả HTTP {resp.status_code} (kiểm tra SPA rewrite trong vercel.json)."
                    )
                else:
                    print(f"[OK] Frontend GET {path} -> 200 OK")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Không truy cập được Frontend {path}: {exc}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kiểm chứng sức khỏe & dữ liệu mẫu môi trường Staging (US-28)."
    )
    parser.add_argument("--api-url", required=True, help="URL gốc Back-end Staging (VD: https://...onrender.com)")
    parser.add_argument("--frontend-url", default="", help="URL gốc Front-end Staging (VD: https://...vercel.app)")
    parser.add_argument("--timeout", type=float, default=20.0, help="Timeout mỗi request (giây)")
    args = parser.parse_args()

    errors = _check_api(args.api_url, timeout=args.timeout)
    if args.frontend_url.strip():
        errors.extend(_check_frontend(args.frontend_url.strip(), timeout=args.timeout))

    if errors:
        print("\n[FAIL] Staging smoke-test phát hiện lỗi:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print("\n[PASS] Môi trường Staging đã sẵn sàng cho GVHD và PO nghiệm thu!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
