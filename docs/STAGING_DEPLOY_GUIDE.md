# HƯỚNG DẪN TRIỂN KHAI MÔI TRƯỜNG STAGING (`FREE TIER 0Đ` — `US-28`)

Tài liệu này hướng dẫn triển khai nhanh môi trường **Staging** tự động deploy từ nhánh **`develop`**, có sẵn dữ liệu mẫu (`36` món, `20` bàn, `15` tham số, `10` tri thức AI và `3` tài khoản demo cho GVHD & PO/BA), tuân thủ 100% phương án **`Free Tier 0 VNĐ` (`CR-01`)** tại [STAGING_AND_UAT_PLAN.md](STAGING_AND_UAT_PLAN.md).

---

## 1. Kiến trúc triển khai (`0 VNĐ`)

| Thành phần | Dịch vụ Free Tier | Tệp cấu hình trong repo | Tự động deploy |
| :--- | :--- | :--- | :--- |
| **Database** | **Neon** hoặc **Supabase** (PostgreSQL 16 + `btree_gist`) | `backend/alembic/versions/*` | Migration tự chạy khi khởi động |
| **Back-end API** | **Render Free Web Service** (Docker) | [render.yaml](../render.yaml), [backend/Dockerfile.prod](../backend/Dockerfile.prod), [start_staging.sh](../backend/scripts/start_staging.sh) | Tự động khi merge vào **`develop`** |
| **Front-end Web** | **Vercel Free** (Vite SPA + HTTPS) | [frontend/vercel.json](../frontend/vercel.json) | Tự động khi merge vào **`develop`** |
| **GitHub Actions** | Smoke-test & Deploy Hook tự động | [deploy-staging.yml](../.github/workflows/deploy-staging.yml), [verify_staging.py](../backend/scripts/verify_staging.py) | Tự động khi push vào **`develop`** |
| **Docker Staging (Local/VPS)** | Nginx + FastAPI Prod + PG16 + Mailpit | [docker-compose.staging.yml](../docker-compose.staging.yml), [staging.conf](../docker/nginx/staging.conf) | Chạy bằng `docker compose` |

---

## 2. Các bước kích hoạt Staging trên Cloud (~10 phút)

### Bước 1 — Tạo PostgreSQL 16 miễn phí (Neon hoặc Supabase)
1. Tạo project PostgreSQL 16 trên **Neon.tech** (region `Singapore`) hoặc **Supabase** (region `Singapore`).
2. Sao chép chuỗi kết nối `DATABASE_URL` (dạng `postgresql://user:pass@host/dbname?sslmode=require`). Back-end tự chuẩn hóa sang driver `postgresql+psycopg://` và migration `20261126_0001_core_initial_schema.py` tự bật extension `btree_gist`.

### Bước 2 — Deploy Back-end FastAPI lên Render (`render.yaml`)
1. Vào **Render Dashboard → New → Blueprint**, kết nối repo `HPhucTV/EMENU_23DTHA1_4TL` và chọn nhánh **`develop`**.
2. Render tự đọc [render.yaml](../render.yaml) (dịch vụ `emenu-vuonpho-api-staging`, chạy `alembic upgrade heads` → `python -m scripts.bootstrap_staging` → `uvicorn`).
3. Điền các biến bí mật trên Render Dashboard (**tuyệt đối không commit vào Git**):
   - `DATABASE_URL`: chuỗi Neon/Supabase ở Bước 1.
   - `CORS_ORIGINS`: URL Vercel ở Bước 3 (VD: `https://emenu-vuonpho-staging.vercel.app`).
   - `FRONTEND_BASE_URL`: URL Vercel ở Bước 3.
   - `STAGING_AUTO_SEED`: `true` (đã đặt sẵn — tự nạp `36` món, `20` bàn, `15` cấu hình, `10` tri thức AI).
   - `STAGING_DEMO_PASSWORD`: mật khẩu chung (`>= 8` ký tự) để hệ thống tự tạo 3 tài khoản demo cho GV & PO (xem mục 3).
   - `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_RETURN_URL` (`<FRONTEND_URL>/payment/vnpay-return`), `VNPAY_IPN_URL` (`<API_URL>/api/v1/payments/vnpay/ipn`).
   - `EMAIL_PROVIDER`: `brevo` (nhập `BREVO_API_KEY`) hoặc `console` nếu chỉ demo nội bộ.
   - `OLLAMA_BASE_URL`: URL tunnel tới máy chủ Ollama (bỏ trống thì Chatbot tự chạy chế độ dự phòng `is_fallback: true` không gây lỗi web).

### Bước 3 — Deploy Front-end ReactJS lên Vercel
1. Vào **Vercel Dashboard → Add New Project → Import** repo `HPhucTV/EMENU_23DTHA1_4TL`.
2. Cấu hình:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite` (Vercel tự đọc [frontend/vercel.json](../frontend/vercel.json) để SPA routing `/booking`, `/my-bookings`, `/ops/*` không bị `404`).
   - **Production / Staging Branch:** chọn nhánh **`develop`** để tự động deploy mỗi lần merge PR.
   - **Environment Variable:** `VITE_API_BASE_URL` = URL Render ở Bước 2 (VD: `https://emenu-vuonpho-api-staging.onrender.com`).
3. Bấm **Deploy**, sau đó quay lại Render cập nhật `CORS_ORIGINS` và `FRONTEND_BASE_URL` bằng URL Vercel vừa cấp.

### Bước 4 — Gắn biến kiểm chứng tự động vào GitHub Actions
Trong GitHub Repo **Settings → Secrets and variables → Actions**:
- **Variables:** `STAGING_API_URL`, `STAGING_FRONTEND_URL`.
- **Secrets (tùy chọn):** `RENDER_DEPLOY_HOOK_URL`, `VERCEL_DEPLOY_HOOK_URL`.

Mỗi khi merge PR vào `develop`, workflow [deploy-staging.yml](../.github/workflows/deploy-staging.yml) sẽ tự build kiểm chứng, kích hoạt deploy và chạy `python -m scripts.verify_staging` xác nhận `/health`, `/docs`, thực đơn mẫu, khu vực bàn và SPA route đều `200 OK`.

---

## 3. Tài khoản Demo cho GVHD & PO/BA (tạo tự động bởi `bootstrap_staging.py`)

Khi `STAGING_AUTO_SEED=true` và `STAGING_DEMO_PASSWORD` được đặt trên Render Dashboard, hệ thống tự tạo idempotent 3 tài khoản đã xác thực email:

| Vai trò | Email đăng nhập | SĐT | Quyền kiểm thử |
| :--- | :--- | :--- | :--- |
| **Quản lý (`manager`)** | `quanly.demo@vuonpho.vn` | `0909000101` | Toàn quyền `/ops/*`, cấu hình tham số, quản lý món/bàn/sơ đồ/nhân viên, xem yêu cầu hoàn cọc |
| **Nhân viên (`staff`)** | `nhanvien.demo@vuonpho.vn` | `0909000102` | Xem sơ đồ trạng thái bàn 5 màu (`/ops/tables`), cập nhật tình trạng món, gửi lại email |
| **Khách hàng (`customer`)** | `khachhang.demo@vuonpho.vn` | `0909000103` | Đặt bàn giữ chỗ `10p`, đặt món giá chốt, đặt cọc VNPay Sandbox, hủy/hoàn cọc tại `/my-bookings` |

*(Mật khẩu dùng giá trị `STAGING_DEMO_PASSWORD` cấu hình riêng trên Render và gửi qua kênh nội bộ cho GVHD/PO — không lưu trong mã nguồn Git.)*

---

## 4. Chạy thử bản Staging đóng gói bằng Docker trên máy local / VPS

```powershell
# 1. Tạo tệp .env.staging (đặt POSTGRES_PASSWORD, JWT_SECRET_KEY, STAGING_DEMO_PASSWORD)
# 2. Khởi chạy bản Staging hoàn chỉnh (Nginx cổng 8080 + FastAPI Prod + PG16 + Mailpit 8025)
docker compose -f docker-compose.staging.yml --env-file .env.staging --profile mailpit up -d --build

# 3. Kiểm chứng tự động bằng script smoke-test
cd backend
.\.venv\Scripts\python.exe -m scripts.verify_staging --api-url http://localhost:8080 --frontend-url http://localhost:8080
```
