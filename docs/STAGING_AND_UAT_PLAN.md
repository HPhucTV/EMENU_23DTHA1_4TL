# KẾ HOẠCH KIỂM SOÁT STAGING (`FREE TIER 0Đ`) & LỊCH UAT TUẦN 8

| Thông tin tài liệu | Chi tiết |
| :--- | :--- |
| **Dự án / Mã đề tài** | Website đặt bàn và đặt món trước cho nhà hàng tích hợp Chatbot AI — E-menu (`QL09-W`) |
| **Đơn vị áp dụng** | Nhà hàng Ẩm thực Vườn Phố *(TP. Hồ Chí Minh • Tiền tệ `VNĐ` • Múi giờ `GMT+7`)* |
| **Task Jira** | **`MC-80`** (`EP-09`, WBS `1.9.3.3`, `1.9.4.3`) • Sprint 4 (`14/12 – 20/12/2026`) |
| **Người lập** | **Trần Hoàng Phúc** (`PM/SM` — MSSV: `2380601756`) |
| **Phối hợp** | **Võ Đăng Khoa** (`PO/BA`), **Nguyễn Văn Tiến** (`Dev Fullstack` — `US-28`), **Nguyễn Đoàn Trường Vũ** (`AI Dev` — `1.9.5.1`) |
| **Tham chiếu** | [PAYMENT_EMAIL_SMS_RESEARCH.md](./PAYMENT_EMAIL_SMS_RESEARCH.md), [MILESTONE_M3_EVM_REPORT.md](./MILESTONE_M3_EVM_REPORT.md), [CHANGE_CONTROL_CR_CCB.md](./CHANGE_CONTROL_CR_CCB.md) |

---

## 1. Kiến trúc & Hiện trạng Hạ tầng Staging (`Free Tier 0đ` — `16/12/2026`)

Theo **`CR-01`**, nhóm áp dụng 100% gói **Free Tier & Sandbox (`0 VNĐ`)** thay vì thuê VPS/Domain trả phí (`1.625.000 VNĐ` tại Baseline `M2` cũ). Tính đến ngày **`16/12/2026`**, môi trường **Staging chưa được deploy** — tài liệu này khóa danh mục tài nguyên, biến môi trường và tiêu chí nghiệm thu để sẵn sàng kiểm tra ngay khi `US-28` (`Dev Fullstack`) và `1.9.5.1` (`AI Dev`) hoàn tất.

### 1.1 Bảng Hạ tầng & Dịch vụ Staging (`0 VNĐ`)
| Thành phần | Dịch vụ dự kiến (`Free Tier`) | Chi phí | Vai trò trên Staging | Trạng thái (`16/12/2026`) | URL / Đầu mối |
| :--- | :--- | :---: | :--- | :---: | :--- |
| **Front-end (Web)** | **Vercel** *(Auto-deploy nhánh `develop`)* | `0 VNĐ` | Giao diện khách & vận hành responsive (`HTTPS` sẵn, [vercel.json](../frontend/vercel.json)) | **Đã đóng gói (`US-28`)** *(xem [STAGING_DEPLOY_GUIDE.md](STAGING_DEPLOY_GUIDE.md))* | `Dev Fullstack` *(điền URL live sau khi gắn Vercel)* |
| **Back-end (API)** | **Render / Railway Free** *(Auto-deploy nhánh `develop`)* | `0 VNĐ` | FastAPI + Swagger `/docs` + `/health` ([render.yaml](../render.yaml), [Dockerfile.prod](../backend/Dockerfile.prod)) | **Đã đóng gói (`US-28`)** *(tự chạy migration + `bootstrap_staging`)* | `Dev Fullstack` *(điền URL live sau khi gắn Render)* |
| **Database** | **Supabase / Neon PostgreSQL 16** *(bật `btree_gist`)* | `0 VNĐ` | Lưu `16` bảng (13 Core + 3 AI), dữ liệu mẫu `US-16` + `3` tài khoản demo GV/PO | **Sẵn sàng bootstrap tự động (`US-28`)** | `Dev Fullstack` & `AI Dev` |
| **Chatbot AI (LLM)** | **Ollama self-host (`gemma3:4b`)** | `0 VNĐ` | `docker-compose.ollama.yml` / endpoint fallback an toàn `is_fallback: true` | **Đã đóng gói (`MC-82`, `MC-83`)** | `AI Dev` |
| **Cổng thanh toán** | **VNPay Sandbox** *(Dự phòng: MoMo Sandbox)* | `0 VNĐ` | Đặt cọc thử nghiệm, `HMAC-SHA512`, `IPN URL` | **Đã đăng ký tài khoản** *(lưu secret nội bộ)* | `PM/SM` & `Dev Fullstack` |
| **Email thông báo** | **Brevo Free** (`300 email/ngày`) + Mailpit local | `0 VNĐ` | Xác thực tài khoản, xác nhận/hủy & nhắc lịch `24h`/`2h` | *Cần tạo API key trước `US-27`* | `Dev Fullstack` |
| **SMS nhắc lịch `2h`** | **MockSMSProvider** *(mặc định `SMS_ENABLED=false`)* | `0 VNĐ` | Tránh phát sinh phí; ghi log & fallback Email | **Đã khóa cờ mặc định tắt** | `PM/SM` & `Dev Fullstack` |
| **Tổng chi phí** | **100% Free Tier & Sandbox** | **`0 VNĐ`** | **Khớp `BAC = 62.000.000 VNĐ` (`CR-01`)** | — | — |

### 1.2 Checklist Kiểm tra Sẵn sàng Staging (Cổng nghiệm thu `US-28` — Cuối Sprint 4 `20/12/2026`)
- [ ] **URL Frontend (`HTTPS`):** Truy cập ổn định trên cả Desktop và Mobile; không có lỗi CORS khi gọi API Backend.
- [ ] **URL Backend (`HTTPS`):** `/health` trả `200 OK`, mở được Swagger `/docs`, timezone trả đúng `Asia/Ho_Chi_Minh (GMT+7)`.
- [ ] **Database PostgreSQL 16:** Chạy thông suốt `alembic upgrade heads` (`>= 16` bảng), tồn tại constraint `ex_reservations_no_overlapping_table_slot` (`btree_gist`), đã chạy idempotent `seed_core.py` (`36` món, `20` bàn, `15` config) và `seed_ai.py` (`10` `knowledge_docs`).
- [ ] **Biến môi trường bảo mật (chỉ đặt trên dashboard cloud, không commit Git):** `DATABASE_URL`, `JWT_SECRET_KEY`, `CORS_ORIGINS`, `FRONTEND_BASE_URL`, `PAYMENT_PROVIDER=vnpay`, `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_PAYMENT_URL`, `VNPAY_RETURN_URL`, `VNPAY_IPN_URL`, `EMAIL_PROVIDER=brevo`, `BREVO_API_KEY`, `SMS_ENABLED=false`.
- [ ] **Kiểm thử luồng `VNPay Sandbox`:** Test đủ 4 kịch bản (`US-25`): sai chữ ký (`97`), IPN trùng idempotent (`02`), thanh toán lỗi (giữ `pending_deposit`), callback trễ sau `10p` (bàn trống → xác nhận / bàn mất → `need_refund`).
- [ ] **Ollama & Fallback:** Khi container/endpoint Ollama tắt hoặc timeout, `/api/v1/chat/messages` bắt buộc trả `is_fallback: true` không làm sập web.
- [ ] **Quyền truy cập nghiệm thu:** GVHD (`ThS. Nguyễn Hữu Trung`) và `PO/BA` (`Võ Đăng Khoa`) truy cập được URL Staging để theo dõi `Demo S4 (20/12/2026)` và `M4 (27/12/2026)`.

---

## 2. Lịch Kiểm thử Chấp nhận Người dùng (`UAT`) — Tuần 8 (`04/01 – 10/01/2027`)

Sau mốc **Feature Freeze `M5` (`03/01/2027`, Tag `v1.0-rc`)**, nhóm **không nhận thêm tính năng mới** và triển khai lịch **UAT Tuần 8** với **Nhà hàng Ẩm thực Vườn Phố** như sau:

| Ngày (Thứ) | Giai đoạn UAT | Thời gian (`GMT+7`) | Nội dung & Kịch bản chính | Thành phần tham gia | Đầu ra bắt buộc |
| :---: | :--- | :---: | :--- | :--- | :--- |
| **`04/01/2027`** *(Thứ Hai)* | Chuẩn bị & Hồi quy (`US-39`, `US-40`) | `08:00 – 17:00` | Chạy `>= 40` test case MVP/Postman + `>= 30` câu test Chatbot AI (`>= 80%`); backup DB sạch trước UAT; gửi link Staging + kịch bản UAT cho nhà hàng. | `PO/BA`, `Dev FS`, `AI Dev`, `PM/SM` | Báo cáo hồi quy đạt `0` Bug Cao/Nghiêm trọng; DB sạch sẵn sàng |
| **`05/01/2027`** *(Thứ Ba)* | **UAT Ngày 1** (`US-41`) — *Luồng Khách hàng & AI* | `09:00 – 16:30` *(tại Vườn Phố)* | Khách & đại diện nhà hàng thử: Đăng ký/Đăng nhập, xem & lọc thực đơn, đặt bàn chống trùng `10p`, giỏ món giá chốt, cọc **VNPay Sandbox**, hủy & hoàn cọc (`100%/50%/0%`), hỏi đáp **Chatbot AI** & đặt bàn qua chat `GMT+7`. | Đại diện Nhà hàng Vườn Phố, `PO/BA` *(điều phối)*, `PM/SM` | Nhật ký kết quả test & danh sách lỗi log lên Jira `MC` |
| **`06/01/2027`** *(Thứ Tư)* | **UAT Ngày 2** (`US-41`) — *Luồng Vận hành NV/QL* | `09:00 – 16:30` *(tại Vườn Phố)* | Nhân viên & Quản lý thử: Quản lý thực đơn/hết món/đổi giá, kéo thả sơ đồ bàn, check-in, no-show (`> 15p`), đổi bàn/giờ có audit log, tổng hợp món cho **bếp**, báo cáo thống kê, cài đặt tham số (`US-20`), kiểm tra Email nhắc lịch. | Đại diện Nhà hàng Vườn Phố, `PO/BA`, `PM/SM` | Đủ phiếu khảo sát hài lòng (`mục tiêu >= 4/5`) & chốt danh sách Bug UAT |
| **`07/01/2027`** *(Thứ Năm)* | Sửa lỗi UAT & Nghiệm thu lại (`US-42`) | `08:00 – 17:00` | Sửa dứt điểm toàn bộ lỗi **Cao / Nghiêm trọng** (và lỗi nhỏ nếu kịp); rà soát HTTPS, RBAC, không lưu thẻ, test backup & restore DB; re-test hồi quy các mục lỗi. | `Dev FS`, `AI Dev`, `PO/BA` *(re-test)* | `0` Bug Cao/Nghiêm trọng; PR hardening merge sạch |
| **`08/01/2027`** *(Thứ Sáu)* | **Ký Biên bản UAT & Bàn giao `v1.0`** (`US-43`, `US-44`) | `09:00 – 16:00` | Đại diện Nhà hàng ký **Biên bản nghiệm thu UAT**; phát hành Production + gắn **`tag v1.0`** trên GitHub; bàn giao HDSD 3 vai trò & Chatbot. | `PM/SM`, `PO/BA`, Đại diện Nhà hàng | Biên bản UAT có chữ ký; `Release v1.0` & đủ tài liệu HDSD |
| **`09/01/2027`** *(Thứ Bảy)* | Tổng duyệt Bảo vệ (`US-45`) | `08:00 – 17:00` | Quay video demo `5–7 phút`, hoàn thiện slide bảo vệ & báo cáo tổng kết EVM/Lessons Learned, đóng sổ rủi ro. | Cả nhóm `4TL` | Slide, video demo & báo cáo tổng kết hoàn chỉnh |
| **`10/01/2027`** *(Chủ Nhật)* | **Mốc `M6` — Bảo vệ & Go-live `v1.0`** | Theo lịch Khoa CNTT | Báo cáo bảo vệ đồ án `QL09-W`, trình diễn live hệ thống `v1.0` trước Hội đồng / GVHD. | Cả nhóm `4TL`, GVHD | Nghiệm thu đóng dự án (`M6`) |

---

## 3. Tiêu chí Đạt UAT & Đầu mối Phối hợp

- **Điều kiện ký biên bản UAT (`08/01/2027`):**
  1. `100%` kịch bản cốt lõi (`FR-01` – `FR-14`) chạy đạt trên dữ liệu thực tế chuẩn hóa của nhà hàng.
  2. **`0` lỗi mức Cao / Nghiêm trọng** còn mở; tỷ lệ trả lời đúng của Chatbot AI **`>= 80%`** trên bộ `>= 30` câu hỏi kiểm thử.
  3. Điểm đánh giá mức độ hài lòng / dễ sử dụng từ đại diện Nhà hàng Ẩm thực Vườn Phố đạt **`>= 4/5`**.
  4. Không lưu số thẻ ngân hàng, PII đã che trước khi gọi Ollama, và đã kiểm chứng khôi phục DB (`backup & restore`).
- **Xử lý nếu thay đổi lịch UAT:** Mọi đề xuất dời ngày UAT hoặc đổi tiêu chí nghiệm thu phải thông qua **Hội đồng `CCB` Cấp 2** theo [CHANGE_CONTROL_CR_CCB.md](./CHANGE_CONTROL_CR_CCB.md).

| Vai trò | Họ và tên | Trách nhiệm UAT | Xác nhận |
| :--- | :--- | :--- | :---: |
| **PM/SM** | Trần Hoàng Phúc | Điều phối lịch UAT, kiểm soát CR/CCB, theo dõi chi phí & hạ tầng Staging | **Đã chốt kế hoạch (`MC-80`)** |
| **PO/BA** | Võ Đăng Khoa | Soạn kịch bản UAT chi tiết, dẫn dắt nghiệm thu cùng nhà hàng, ghi nhận Bug | *Chuẩn bị tại Sprint 6* |
| **Dev Fullstack** | Nguyễn Văn Tiến | Triển khai Staging (`US-28`), sửa lỗi UAT & hardening `v1.0` | *Đang triển khai Sprint 4* |
| **AI Dev** | Nguyễn Đoàn Trường Vũ | Tích hợp Ollama/fallback Staging, kiểm thử bộ `30+` câu & sửa lỗi Chatbot | *Đang triển khai Sprint 4* |
| **Đơn vị áp dụng** | Đại diện Nhà hàng Ẩm thực Vườn Phố | Chạy kịch bản UAT (`05–06/01/2027`) và ký biên bản nghiệm thu (`08/01/2027`) | *Dự kiến xác nhận qua `PM/SM`* |
