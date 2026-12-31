# NHẬT KÝ PHIÊN LÀM VIỆC & BÀN GIAO NGỮ CẢNH (SESSION LOG)

> AI Agent và thành viên nhóm **BẮT BUỘC** đọc mục **Current Snapshot** trước khi bắt đầu phiên mới, và thêm một Entry mới lên **trên cùng** danh sách nhật ký sau khi kết thúc phiên. Không xóa các Entry cũ.

---

## Current Snapshot (Cập nhật: 30/12/2026 — `GMT+7`)

| Hạng mục | Trạng thái hiện tại |
| :--- | :--- |
| **Sprint hiện tại** | **Sprint 6 (`28/12/2026 – 03/01/2027`: Guardrails AI, Đặt bàn qua Chat, Báo cáo & Nhắc lịch — Feature Freeze)** *(đã hoàn tất **`US-34` / `MC-44`**, **`US-35` / `MC-45`** & **`US-36` / `MC-46`**; kế tiếp `US-37`, `US-38`)* |
| **Mốc kế tiếp** | **Mốc `M5` (`Tag v1.0-rc`, `03/01/2027` — Feature Freeze)** — hoàn thiện `US-37` (Tổng hợp món bếp), `US-38` (Nhắc lịch 24h/2h) |
| **Tiến độ mã nguồn** | Hoàn tất Sprint 1–5 (`US-01..US-33`, `MC-86`) cùng **`US-34` (`MC-44`, `FR-13`)**, **`US-35` (`MC-45`, `FR-14`)** (nâng cấp [booking_assistant.py](../backend/app/ai/booking_assistant.py), [guardrails.py](../backend/app/ai/guardrails.py), nối giữ thông tin đặt bàn [ChatWidget.tsx](../frontend/src/components/chat/ChatWidget.tsx) → [LoginPage.tsx](../frontend/src/pages/LoginPage.tsx) ↔ [RegisterPage.tsx](../frontend/src/pages/RegisterPage.tsx) → [BookingPage.tsx](../frontend/src/pages/BookingPage.tsx)) và **`US-36` (`MC-46`, `FR-12`)** (API `GET /api/v1/reports/overview` & [ReportsPage.tsx](../frontend/src/pages/ReportsPage.tsx) chỉ dành cho Quản lý) |
| **Hồ sơ & Tài liệu** | Đã cập nhật [ROADMAP.md](ROADMAP.md) (tick `[x]` `US-34` `MC-44`, `US-35` `MC-45` + task `1.13.2.2.2`, `US-36` `MC-46`), [US34_GUARDRAILS_QA_CHECKLIST.md](testcases/US34_GUARDRAILS_QA_CHECKLIST.md) và [SESSION_LOG.md](SESSION_LOG.md) |
| **Quy ước đã chốt** | Jira key **`MC`** (`MC-xx`); nhóm **4 thành viên**; kiến trúc Zero File-Overlap; quy trình CR/CCB 2 cấp (`MC-80`); bắt buộc CI xanh trước khi merge vào `main`/`develop` |

### Cảnh báo kỹ thuật & Blocker cần xử lý ngay
1. **Đầu việc kế tiếp**:
   - `[AI]` Merge PR `MC-45` (`US-35`) vào `develop` sau khi đồng bộ `MC-46`.
   - `[FS]` Đã merge PR `MC-46` (`US-36`) vào `develop`; triển khai tiếp **`US-37`** (Tổng hợp món chuẩn bị cho bếp `FR-11`) và **`US-38`** (Nhắc lịch tự động `24h`/`2h` `FR-10`).
   - `[PM]` Theo dõi tiến độ Sprint 6 hướng tới Feature Freeze `M5` (`Tag v1.0-rc`).
   - `[BA]` Chạy `verify_guardrails_us34.py` & ký duyệt checklist [US34_GUARDRAILS_QA_CHECKLIST.md](testcases/US34_GUARDRAILS_QA_CHECKLIST.md) (`1.13.2.1.2`), đồng thời nghiệm thu `US-35` và báo cáo `US-36`.

---

## Quy tắc & Template ghi nhật ký

- Ghi theo thứ tự **mới nhất lên trên (reverse chronological)** ngay dưới dòng phân cách Nhật ký bên dưới.
- Luôn ghi rõ **Ngày/Giờ (`GMT+7`)**, **Nhánh & Mã `MC-xx`**, **Đã làm**, **Quyết định chốt**, **Blocker**, và **Việc tiếp theo**.

```markdown
### [YYYY-MM-DD HH:mm GMT+7] — <Tên / AI Agent> | Nhánh: `<branch>` | Jira: `MC-<số>`
- **Mục tiêu phiên:** ...
- **Đã hoàn thành:**
  - ...
- **Quyết định chốt:** ...
- **Vấn đề / Blocker:** ...
- **Kiểm thử đã chạy:** ...
- **Bước tiếp theo:** ...
```

---

## Nhật ký các phiên làm việc

### [2026-12-30 10:20 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | Nhánh: `MC-45-us-35-dặt-ban-qua-chat` | Jira: `MC-45` (`US-35`)
- **Mục tiêu phiên:** Đồng bộ `origin/develop` (`5003ec6`, PR #78 `MC-44`) và hoàn thiện **`[US-35]` Đặt bàn qua chat** (`FR-14`, `WBS 1.13.2.2.1–2`, Sprint 6, `8 SP`) đáp ứng đầy đủ cả 3 tiêu chí chấp nhận.
- **Đã hoàn thành:**
  - **AC 1 — Hỏi lần lượt & tra cứu read-only `FR-05` đề xuất khung giờ:** Nâng cấp [booking_assistant.py](../backend/app/ai/booking_assistant.py) thêm `_propose_available_time_slots()` gọi chỉ đọc `check_table_availability(time_slot=None)` để đề xuất tối đa `4` khung giờ thực tế còn bàn ngay khi khách vừa cung cấp `guests` và `date`; hỗ trợ chip `"Chọn khung giờ khác"` / `"Đặt bàn ngày khác"` và hiển thị tới `3` khung giờ lân cận khi giờ yêu cầu kín bàn.
  - **AC 2 — Liên kết điền sẵn & giữ thông tin qua Đăng nhập / Đăng ký:** Nâng cấp [ChatWidget.tsx](../frontend/src/components/chat/ChatWidget.tsx) (nút `Đăng nhập & giữ thông tin đặt bàn` trỏ `/login?next=<encoded /booking?...>` khi chưa đăng nhập, định tuyến đúng nút `Xác nhận đặt bàn ngay`), [LoginPage.tsx](../frontend/src/pages/LoginPage.tsx) (banner thông báo giữ thông tin & chuyển tiếp `?next=...` sang `/register`), [RegisterPage.tsx](../frontend/src/pages/RegisterPage.tsx) (giữ `?next=...` quay lại `/login`), và [BookingPage.tsx](../frontend/src/pages/BookingPage.tsx) (đồng bộ live khi mở liên kết pre-fill mới ngay trong lúc đang đứng tại `/booking`).
  - **AC 3 — Không báo “đã đặt” & chuẩn hóa `GMT+7`:** Bổ sung `GMT+7` và `login_note` đồng nhất trên mọi nhánh trả kết quả của [booking_assistant.py](../backend/app/ai/booking_assistant.py); mở rộng danh sách `_FORBIDDEN_OUTPUT_BOOKING_PHRASES` trong [guardrails.py](../backend/app/ai/guardrails.py) (`bàn đã được đặt`, `đã xác nhận đặt bàn`, `em đã đặt bàn cho`, `đã đặt chỗ thành công`, `đã chốt bàn`...).
  - **Kiểm thử & Tài liệu:** Tạo [test_us35_chat_booking_flow.py](../backend/tests/ai/test_us35_chat_booking_flow.py) (`3` test Back-end) và [US35ChatBookingFlow.test.tsx](../frontend/src/test/US35ChatBookingFlow.test.tsx) (`2` test Front-end); cập nhật [ROADMAP.md](ROADMAP.md) (tick `[x]` `US-35` `MC-45` và `1.13.2.2.2`) và [SESSION_LOG.md](SESSION_LOG.md).
- **Quyết định chốt:** Chỉ sửa phạm vi tối thiểu để giữ nguyên tương thích ngược với toàn bộ bài test cũ (`DLG-04`, `DLG-06`, `ChatWidget.test.tsx`, `LoginPage.test.tsx`, `RegisterPage.test.tsx`, `BookingPage.test.tsx`).
- **Vấn đề / Blocker:** Không có.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`224 passed, 1 skipped`** ở lượt đầu (sửa tên cột `guest_count` trong mock test mới); chạy lại `test_us35_chat_booking_flow.py` + `test_datetime_parser_and_booking_assistant.py` đạt **`30 passed in 3.26s`** (tổng hợp: **`225 passed, 1 skipped`**; `1` bài `btree_gist` chỉ chạy trên PostgreSQL CI).
  - Front-end `npm.cmd test` (`vitest run`): **`17/17 files, 67/67 tests passed in 7.21s`** (gồm `2/2` bài tích hợp trong [US35ChatBookingFlow.test.tsx](../frontend/src/test/US35ChatBookingFlow.test.tsx) và `7/7` [ChatWidget.test.tsx](../frontend/src/test/ChatWidget.test.tsx)).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **đạt (`0` lỗi, `4.74s`)**.
- **Bước tiếp theo:** AI Dev tự push nhánh `MC-45-us-35-dặt-ban-qua-chat` và mở PR vào `develop`.

### [2026-12-30 10:15 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-46-us-36-bao-cao-dơn-tỷ-lệ-hủy-khong-dến-doanh-thu-cọc` | Jira: `MC-46`
- **Mục tiêu phiên:** Triển khai trọn vẹn **`[US-36]` Báo cáo đơn, tỷ lệ hủy/không đến, doanh thu cọc** (`FR-12`, `WBS 1.13.3.1`, Sprint 6, `8 SP`: số đơn theo 7 trạng thái, tỷ lệ hủy, tỷ lệ không đến, doanh thu cọc/hoàn cọc, số đơn đặt ngoài giờ làm việc, hiển thị bảng & biểu đồ, chỉ Quản lý truy cập).
- **Đã hoàn thành:**
  - **Back-end (`FR-12` — Chỉ Quản lý `require_manager`):**
    - Tạo [report_schemas.py](../backend/app/schemas/report_schemas.py): định nghĩa `ReportStatusBreakdownItem`, `ReportSourceBreakdownItem`, `ReportPeriodSeriesItem`, `ReportSummaryMetrics`, `OperationalReportResponse`.
    - Tạo [report_service.py](../backend/app/services/report_service.py):
      - Tự động quét `expire_overdue_holds` trước khi tổng hợp; chuẩn hóa toàn bộ lọc ngày & khung giờ theo `GMT+7` (`VN_TZ`).
      - Kiểm tra khoảng thời gian hợp lệ (`date_from <= date_to` và tối đa `365 ngày / 1 năm` theo ngoại lệ `FR-12`, trả `400 DATE_RANGE_TOO_WIDE` nếu vượt quá); trả `has_data=False` + `empty_message` rõ ràng khi không có dữ liệu.
      - Tính chính xác số đơn & tỷ trọng 7 trạng thái; tỷ lệ hủy (`cancelled / total`); tỷ lệ không đến theo đúng công thức SRS (`số đơn Không đến / số đơn Đã xác nhận đã qua giờ hẹn` — loại bỏ đơn `confirmed` tương lai khỏi mẫu số); doanh thu cọc thu được, hoàn cọc (tách đã hoàn & chờ hoàn) và cọc ròng từ `deposit_transactions` kết hợp đối chiếu `reservations`; số đơn đặt ngoài giờ làm việc dựa trên `created_at` so với `opening_hour`/`closing_hour` động trong `business_configs`, kèm phân bổ theo kênh (`web`/`chat`/`phone`) và chuỗi kỳ tự động (`day`/`week`/`month`).
    - Tạo [reports_router.py](../backend/app/api/v1/reports_router.py) và gắn vào [router.py](../backend/app/api/v1/router.py): mở `GET /api/v1/reports/overview` bảo vệ bằng `require_manager` (`401` khi chưa đăng nhập, `403` + audit log `rbac_access_denied` cho `customer`/`staff`).
  - **Front-end (`/ops/reports` — Chỉ Quản lý):**
    - Tạo [reports.ts](../frontend/src/types/reports.ts) và [reportsApi.ts](../frontend/src/services/reportsApi.ts).
    - Tạo [ReportsPage.tsx](../frontend/src/pages/ReportsPage.tsx) và gắn route `/ops/reports` trong [App.tsx](../frontend/src/App.tsx): bộ lọc nhanh (`7 ngày qua`, `30 ngày qua`, `Tháng này`, `Quý này`), chọn `Từ ngày`/`Đến ngày` (chặn `> 1 năm`), nhóm biểu đồ (`ngày`/`tuần`/`tháng`), khu vực & nguồn đặt; 5 thẻ KPI; **3 biểu đồ SVG** (Donut 7 trạng thái, Cột kép Thu cọc vs Hoàn cọc, Cột chồng Xu hướng đơn theo kỳ); **3 bảng số liệu chi tiết** (7 trạng thái, Đặt ngoài giờ theo kênh, Chi tiết từng kỳ) và empty state.
  - **Kiểm thử & Tài liệu:** Tạo [test_operational_reports.py](../backend/tests/core/test_operational_reports.py) (`3` bộ test) và [ReportsPage.test.tsx](../frontend/src/test/ReportsPage.test.tsx) (`3` bộ test); tick `[x]` `US-36` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Giữ phạm vi đúng MVP `US-36` (`FR-12`); không kéo các hạng mục Backlog dự phòng `US-47` (xuất Excel/PDF, công suất bàn, thống kê chatbot) vào Sprint 6 để đảm bảo đúng scope.
  - Sử dụng biểu đồ vector SVG thuần trong React để nhẹ bundle, không phụ thuộc thư viện nặng, tương thích tuyệt đối mobile/desktop và kiểm thử jsdom ổn định.
- **Kiểm thử đã chạy:**
  - Back-end `.\.venv\Scripts\python.exe -m pytest tests/core/test_operational_reports.py -v`: **`3/3` passed**.
  - Front-end `npm.cmd run test` (`vitest run`): **`17/17` file, `69/69` passed** (gồm `3/3` `ReportsPage.test.tsx`).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-46-us-36-bao-cao-dơn-tỷ-lệ-hủy-khong-dến-doanh-thu-cọc` và mở PR `[MC-46] [US-36] Báo cáo đơn, tỷ lệ hủy/không đến, doanh thu cọc (FR-12)` vào `develop`.
  2. Triển khai **`US-37`** (Tổng hợp món chuẩn bị cho bếp `FR-11`).

### [2026-12-29 17:30 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | Nhánh: `feature/MC-44-us-34-guardrails-chong-bia-tin-bao-ve-du-lieu` | Jira: `MC-44` (`US-34`)
- **Mục tiêu phiên:** Hoàn thiện và gia cố **`[US-34]` Guardrails: chống bịa tin, bảo vệ dữ liệu** (`FR-13`, `WBS 1.13.2.1.1–2`, Sprint 6, `5 SP`) đáp ứng trọn vẹn cả 4 tiêu chí chấp nhận.
- **Đã hoàn thành:**
  - **AC 1 — Che PII toàn diện trước LLM & DB:** Nâng cấp [pii_masker.py](../backend/app/ai/pii_masker.py) hỗ trợ thêm họ tên **IN HOA** (`NGUYỄN MINH QUÂN`, `TRẦN THỊ KIM NGÂN`), cue tiếng Anh (`my name is`), bỏ qua đúng các từ viết tắt (`VIP`, `VAT`, `TP`, `HCM`, `VNPAYQR`, `SÂN VƯỜN`, `CHỦ NHẬT`, hotline `028-0000-1988`); kiểm chứng che sạch ở `/messages`, `/rag-preview` và `/feedback`.
  - **AC 2 — Từ chối ngoài phạm vi & cảnh báo dị ứng/y tế:** Mở rộng bộ từ khóa prompt injection, dị ứng/y tế và ngoài phạm vi trong [guardrails.py](../backend/app/ai/guardrails.py); gắn `needs_staff_contact=true` trên cả nhánh `block` và `warn` y tế ở [chat_router.py](../backend/app/api/v1/chat_router.py) để UI hiện nút gọi nhân viên `028-0000-1988`.
  - **AC 3 — Giới hạn tần suất & độ dài tin nhắn:** Bổ sung tham số cấu hình ở [config.py](../backend/app/ai/config.py); thêm `retry_after_seconds()` vào `SlidingWindowRateLimiter` và áp dụng đồng thời rate limit theo phiên (`20/60s`) + theo client/IP (`120/60s`, chặn spam không truyền `session_id`, trả HTTP `429 RATE_LIMITED` + header `Retry-After` + `db.rollback()` không để lại phiên rác). Bổ sung `@field_validator("message")` tiếng Việt trong [schemas.py](../backend/app/ai/schemas.py) (`<= 1000` ký tự, chặn rỗng/whitespace).
  - **AC 4 — Chống bịa tin & bộ kiểm thử QA `24` câu:** Mở rộng danh sách món không bán & tiện ích chưa xác thực trong [rag_retriever.py](../backend/app/ai/rag_retriever.py); thêm `build_verified_policy_reply()` ở [prompts.py](../backend/app/ai/prompts.py); tích hợp kiểm chứng `_has_hallucinated_unlisted_dish()` & `_validate_live_policy_facts()` (chặn bịa giờ `24/7`/`08:00–23:30`, sai `%` cọc/hoàn, sai cọc tối thiểu/khách, bịa bán `Tôm hùm Alaska`) trong [guardrails.py](../backend/app/ai/guardrails.py). Tạo [test_us34_guardrails_and_qa_24.py](../backend/tests/ai/test_us34_guardrails_and_qa_24.py), [verify_guardrails_us34.py](../ollama/scripts/verify_guardrails_us34.py) và [US34_GUARDRAILS_QA_CHECKLIST.md](testcases/US34_GUARDRAILS_QA_CHECKLIST.md).
  - **Tài liệu:** Cập nhật [ROADMAP.md](ROADMAP.md) (chuyển Sprint 6 `Đang thực hiện`, tick `[x]` `US-34` `MC-44`) và [SESSION_LOG.md](SESSION_LOG.md).
- **Quyết định chốt:** Không chỉnh sửa `backend/app/main.py` hay `frontend/` (Zero File-Overlap tuyệt đối). Giữ nguyên nhánh con tạo từ `4483006` để PR vào `develop` bao gồm đầy đủ cả bản sửa ẩn mã món/chặn kê khống giá.
- **Vấn đề / Blocker:** Không có.
- **Kiểm thử đã chạy:**
  - Biên dịch script live QA: `python -m py_compile ollama/scripts/verify_guardrails_us34.py` (**đạt**).
  - Back-end `pytest -v`: **`221 passed, 1 skipped`** ở lượt đầu (bắt thêm bug thật ở `QA-G18`: `"buffet hải sản"` khớp nhầm 2 từ `"hai san"` trong `"Mì xào hải sản sốt cay"` → đã sửa `rag_retriever.py` đối chiếu đúng cụm món không bán); chạy lại `test_us34_guardrails_and_qa_24.py` + `test_us30_menu_and_policy_advisor.py` + `test_rag_retriever_and_chat.py` đạt **`15 passed in 11.88s`** (tổng hợp: **`222 passed, 1 skipped`**; `1` bài `btree_gist` chỉ chạy trên PostgreSQL CI).
  - Kết quả bộ QA: **`24/24 PASS`**, `0` thông tin bịa, `0` rò rỉ PII, `0` lộ mã món.
- **Bước tiếp theo:** AI Dev tự push nhánh & mở PR vào `develop` (đổi tên nhánh nếu mã Jira khác `MC-44`).

### [2026-12-27 12:20 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-86-fs-hoan-thiện-react-js-chat-widget-thẻ-mon-them-vao-dơn-feedback-fallback-ui` | Jira: `MC-34` / `MC-86`
- **Mục tiêu phiên:** Tạm khóa bước chuyển khoản / cổng VNPay Sandbox (do `vnp_TmnCode` đang chờ VNPay phê duyệt `code=71`) bằng cờ môi trường bật/tắt linh hoạt `PAYMENT_AUTO_CONFIRM_BYPASS=true` để đặt bàn chuyển thẳng sang trạng thái **Đã xác nhận** ngay khi khách đồng ý chính sách, đồng thời giữ nguyên 100% luồng VNPay Sandbox + QR & HMAC-SHA512 để mở lại chỉ bằng 1 dòng cấu hình.
- **Đã hoàn thành:**
  - **Back-end:** Bổ sung `payment_auto_confirm_bypass: bool = False` trong [config.py](../backend/app/core/config.py); mở `GET /api/v1/payments/mode` tại [payments_router.py](../backend/app/api/v1/payments_router.py) và `auto_confirmed` trong [payment_schemas.py](../backend/app/schemas/payment_schemas.py); cập nhật `create_deposit_payment()` trong [payment_service.py](../backend/app/services/payment_service.py) khi bật cờ sẽ vẫn kiểm tra đủ RBAC, chính sách hủy, còn hạn giữ chỗ, khóa giá món, sau đó ghi `DepositTransaction(status='success')`, chuyển `Reservation.status='confirmed'`, lưu `ReservationAuditLog(action='deposit_payment_confirmed')` và gửi Email xác nhận đặt chỗ. Bật `PAYMENT_AUTO_CONFIRM_BYPASS=true` tại [render.yaml](../render.yaml), [docker-compose.yml](../docker-compose.yml), [docker-compose.staging.yml](../docker-compose.staging.yml), [backend/.env.example](../backend/.env.example) và `backend/.env` local (gitignored).
  - **Front-end:** Nâng cấp [BookingConfirmPage.tsx](../frontend/src/pages/BookingConfirmPage.tsx), [paymentsApi.ts](../frontend/src/services/paymentsApi.ts), [payments.ts](../frontend/src/types/payments.ts) và [PaymentReturnPage.tsx](../frontend/src/pages/PaymentReturnPage.tsx): khi `payment_transfer_locked=true` hiển thị trạng thái **Tạm khóa chuyển khoản**, nút **`Xác nhận đặt bàn ngay →`**, và điều hướng thẳng sang màn hình **Đặt bàn đã được xác nhận** (`/payment/vnpay-return?vnp_TxnRef=...`) kèm mã đặt chỗ `VP-...`.
  - **Kiểm thử:** Bổ sung test bypass mode trong [test_deposit_payment_create.py](../backend/tests/core/test_deposit_payment_create.py) và [BookingConfirmPage.test.tsx](../frontend/src/test/BookingConfirmPage.test.tsx); cô lập `PAYMENT_AUTO_CONFIRM_BYPASS=false` trong các test VNPay Sandbox chuẩn (`US-24`/`US-25`).

### [2026-12-27 11:25 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-86-fs-hoan-thiện-react-js-chat-widget-thẻ-mon-them-vao-dơn-feedback-fallback-ui` | Jira: `MC-34` / `MC-86`
- **Mục tiêu phiên:** Bổ sung trải nghiệm **Quét mã QR thanh toán VNPay Sandbox (`VNPAYQR`)** trên trang xác nhận đặt cọc (`BookingConfirmPage`) và cấu hình tệp môi trường local `backend/.env` (bị `.gitignore` chặn, không commit secret lên Git).
- **Đã hoàn thành:**
  - Tạo [VnpayQrPanel.tsx](../frontend/src/components/VnpayQrPanel.tsx): sinh mã QR vector SVG cục bộ bằng `qrcode` từ `payment_url` đã ký `HMAC-SHA512` của VNPay Sandbox (không gửi URL ra dịch vụ QR bên thứ ba, không dùng `dangerouslySetInnerHTML`), hiển thị đếm ngược giữ bàn `MM:SS`, mã đơn, mã giao dịch `txn_ref`, số tiền `VNĐ`, nút **Mở cổng VNPay Sandbox ngay →** và nút **Kiểm tra trạng thái**.
  - Nâng cấp [BookingConfirmPage.tsx](../frontend/src/pages/BookingConfirmPage.tsx): bổ sung bộ chọn 3 phương thức (`Cổng VNPay Sandbox`, `Quét mã QR · VNPAY-QR Sandbox`, `Thẻ ATM / Ngân hàng nội địa NCB Test`), tự động polling `5s` khi đang mở QR để nhận diện đơn chuyển `Đã xác nhận` và giữ nguyên nguyên tắc không thu thập/lưu số thẻ.
  - Cấu hình `backend/.env` cục bộ (gitignored) với tài khoản VNPay Sandbox của nhóm; xác minh `get_payment_gateway('vnpay')` ký thành công `vnp_BankCode=VNPAYQR` và `git diff` không chứa bất kỳ secret nào.
  - Mở rộng [BookingConfirmPage.test.tsx](../frontend/src/test/BookingConfirmPage.test.tsx) (`5/5` passed).
- **Kiểm thử đã chạy:**
  - Front-end `npm.cmd run test`: **`16/16` file, `65/65` passed**; `npm.cmd run build`: **0 lỗi (`2.24s`)**.
  - Back-end smoke check ký URL `VNPAYQR` HMAC-SHA512 với `backend/.env`: **đạt**; kiểm tra không rò rỉ secret trong Git: **đạt**.

### [2026-12-27 11:12 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-86-fs-hoan-thiện-react-js-chat-widget-thẻ-mon-them-vao-dơn-feedback-fallback-ui` | Jira: `MC-86`
- **Mục tiêu phiên:** Thực hiện task song song Sprint 5 **`[FS]` Hoàn thiện ReactJS ChatWidget (thẻ món "Thêm vào đơn", feedback, fallback UI)** (`EP-07 / US-29,30 (FE)`, `WBS 1.11.2.3.1`, phạm vi `frontend/src/components/chat/`).
- **Đã hoàn thành:**
  - **Chuẩn hóa & tách module trong [frontend/src/components/chat/](../frontend/src/components/chat/):**
    - [chatStorage.ts](../frontend/src/components/chat/chatStorage.ts): gom toàn bộ hằng số storage (`emenu_chat_session_id_v1`, `emenu_draft_dishes_v1`), sự kiện đồng bộ (`emenu:draft-dishes-updated`, `emenu:reservation-cart-updated`), nhận diện `reservation_id` từ URL (`/menu?reservation_id=...`, `/booking/:id/confirm`) và kiểm tra hiệu lực giữ chỗ `10 phút`.
    - [ChatDishCardItem.tsx](../frontend/src/components/chat/ChatDishCardItem.tsx): thẻ món bám Figma `09_tro_ly_ai_dien_thoai.png` (ảnh món kèm fallback `VP`, tên món, giá `VNĐ`, nhãn `• Đang bán`, tag), nút **`+ Thêm vào đơn`** / `Đã thêm (N)` kèm trạng thái đang thêm, link trực tiếp tới giỏ đơn `/menu?reservation_id=...` (hoặc `/menu`), và hiển thị lỗi nghiệp vụ ngay trên thẻ khi món hết hàng/vượt giới hạn 20 phần/quá hạn 2 giờ.
    - [ChatFeedbackBar.tsx](../frontend/src/components/chat/ChatFeedbackBar.tsx): nút **`Hữu ích`** / **`Không hữu ích`** (`aria-pressed`), hiển thị ô nhập góp ý ngắn tùy chọn (`note`) khi khách chọn `Không hữu ích`, xác nhận `Đã ghi nhận đánh giá` / `Đã gửi góp ý`, và hiện thông báo lỗi thử lại nếu gửi feedback thất bại.
    - [ChatFallbackBanner.tsx](../frontend/src/components/chat/ChatFallbackBanner.tsx): banner chế độ dự phòng (phân biệt `MODEL_TIMEOUT` vs lỗi kết nối) kèm liên kết `/menu`, `/booking`, hotline `028-0000-1988` và nút **`Thử lại`**, cùng khối chuyển nhân viên khi thiếu dữ liệu (`needsStaffContact` / `!hasSufficientData`).
    - [ChatWidget.tsx](../frontend/src/components/chat/ChatWidget.tsx) & [index.ts](../frontend/src/components/chat/index.ts): nêu rõ **Trợ lý AI** xuyên suốt nút nổi, header, lời chào, từng bong bóng phản hồi và dòng khuyến cáo cuối khung chat (*"Trợ lý AI có thể nhầm • Dị ứng thực phẩm vui lòng gọi 028-0000-1988"*); **tích hợp trực tiếp giỏ món đặt trước `US-21`**: khi khách đã đăng nhập có đơn `pending_deposit` đang giữ chỗ hoặc đang ở URL gắn `reservation_id`, hiện thanh ngữ cảnh `Giỏ đơn <CODE>` và bấm **`+ Thêm vào đơn`** sẽ gọi thẳng `POST /api/v1/reservations/{id}/items` (hoặc `PATCH` tăng số lượng nếu món đã có), cập nhật ngay cache React Query `['reservation-cart', id]` & đồng bộ 2 chiều với [MenuPage.tsx](../frontend/src/pages/MenuPage.tsx); khi chưa có đơn giữ chỗ vẫn lưu khay chọn nháp `localStorage` dùng chung với `MenuPage`.
  - **Tương thích & kết nối:** Giữ [ChatWidget.tsx](../frontend/src/components/ChatWidget.tsx) làm re-export tương thích ngược; cập nhật [CustomerLayout.tsx](../frontend/src/layouts/CustomerLayout.tsx) import từ `../components/chat`; bổ sung `useOptionalAuth()` trong [AuthContext.tsx](../frontend/src/context/AuthContext.tsx) và phát sự kiện `emenu:reservation-cart-updated` từ [MenuPage.tsx](../frontend/src/pages/MenuPage.tsx).
  - **Kiểm thử & Tài liệu:** Mở rộng [ChatWidget.test.tsx](../frontend/src/test/ChatWidget.test.tsx) (`7` bộ test gồm thêm trực tiếp vào giỏ `US-21` + tăng số lượng + lỗi hết hàng + feedback `Không hữu ích` kèm ghi chú) và giữ nguyên toàn bộ [US29ChatIntegration.test.tsx](../frontend/src/test/US29ChatIntegration.test.tsx); tick `[x]` task `[FS]` `1.11.2.3.1` (`MC-86`) trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dùng `useOptionalAuth()` và `QueryClientContext` để `ChatWidget` tích hợp trọn vẹn với `AuthProvider` & `React Query` trong ứng dụng thật mà vẫn giữ tương thích tuyệt đối khi render độc lập trong các bài unit test hiện hữu.
  - Giữ file `frontend/src/components/ChatWidget.tsx` re-export `./chat` để không làm vỡ bất kỳ import nào từ các nhánh song song của AI Dev.
- **Vấn đề / Blocker:** Không có blocker; tuân thủ Zero File-Overlap (chỉ thay đổi `frontend/` và `docs/`).
- **Kiểm thử đã chạy:**
  - Front-end `npm.cmd run test` (`vitest run`): **`16/16` file, `64/64` passed** (gồm `7/7` `ChatWidget.test.tsx` và `2/2` `US29ChatIntegration.test.tsx`).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-86-fs-hoan-thiện-react-js-chat-widget-thẻ-mon-them-vao-dơn-feedback-fallback-ui` và mở PR `[MC-86] [FS] Hoàn thiện ReactJS ChatWidget (thẻ món Thêm vào đơn US-21, feedback, fallback UI)` vào `develop`.
  2. Phối hợp PM/BA nghiệm thu Sprint 5 & gắn tag `v0.2` (`M4`).

### [2026-12-27 11:02 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-43-us-33-dổi-ban-giờ-hủy-bởi-nhan-vien-nhật-ky` | Jira: `MC-43`
- **Mục tiêu phiên:** Triển khai trọn vẹn **`[US-33]` Đổi bàn/giờ, hủy bởi nhân viên, nhật ký** (`FR-08`, `WBS 1.11.3.3`, Sprint 5, `5 SP`: chặn đổi sang bàn hoặc giờ trùng; hủy đơn đã cọc theo chính sách, ngoại lệ chỉ Quản lý kèm lý do; ghi nhật ký người thực hiện, thời điểm `GMT+7`, giá trị cũ và mới; thông báo khách qua Email khi thay đổi/hủy).
- **Đã hoàn thành:**
  - **Email & Hàng đợi Thông báo (`FR-10` — `reservation_updated`):**
    - Bổ sung mẫu Email HTML + văn bản `build_reservation_updated_email()` tại [email_service.py](../backend/app/services/email_service.py) hiển thị nổi bật thông tin cũ vs thông tin mới (ngày, khung giờ `GMT+7`, khu vực, bàn), mã đặt chỗ và lý do cập nhật.
    - Mở rộng `DISPATCHABLE_EMAIL_EVENTS` và `_compose_email_for_notification()` tại [notification_service.py](../backend/app/services/notification_service.py) để tự động gửi & hỗ trợ gửi lại sự kiện `reservation_updated` từ dữ liệu `old_value`/`new_value` của `ReservationAuditLog`.
  - **Back-end Vận hành (`FR-08` — RBAC `require_staff_or_manager` + Quản lý cho ngoại lệ):**
    - Mở rộng [ops_reservation_schemas.py](../backend/app/schemas/ops_reservation_schemas.py): thêm `can_reassign`, `can_cancel_by_ops` vào `OpsReservationListItem`; thêm nhãn `reservation_cancelled_exception` trong `AUDIT_ACTION_LABELS`; bổ sung `OpsReassignTableOption`, `OpsReassignOptionsResponse`, `OpsReassignReservationRequest`, `OpsReassignReservationResponse`, `OpsCancelReservationRequest`, `OpsCancelReservationResponse`.
    - Mở rộng [ops_reservation_service.py](../backend/app/services/ops_reservation_service.py):
      - `get_ops_reassign_options()`: trả danh sách khung giờ hợp lệ và bàn hoạt động (`is_deleted=False`, `status='active'`) kèm trạng thái `is_available`, `capacity_ok`, `conflict_reason` (loại trừ chính đơn đang đổi để không tự báo trùng).
      - `reassign_ops_reservation()`: khóa bảng `DiningTable` theo thứ tự chuẩn **`id ASC → Reservation`** chống deadlock; chặn tuyệt đối trạng thái cuối (`409`), bàn ngưng hoạt động/đã xóa, thiếu sức chứa (`400`), đổi giờ sau khi `checked_in` (`409`, nhưng vẫn cho phép chuyển sang bàn khác cùng khung giờ) và trùng bàn/giờ (`409 TABLE_SLOT_CONFLICT` kèm gợi ý + bắt `IntegrityError` `23P01`/trigger); tự điều chỉnh lại lịch nhắc `reminder_24h`/`reminder_2h`; ghi `ReservationAuditLog(action="reservation_reassigned")` đầy đủ `actor_id`, `created_at` (`GMT+7`), `old_value`, `new_value`, `reason`; xếp hàng và gửi email `reservation_updated` ngoài khóa DB.
      - `cancel_ops_reservation()`: khóa `DiningTable → Reservation`; kiểm soát quyền hủy ngoại lệ (`is_exception=True` hoặc `override_refund_percent != None`) ngay tầng dịch vụ — **chặn Nhân viên `403 FORBIDDEN` kèm `ReservationAuditLog(action="rbac_access_denied")`**; bắt buộc `reason` tối thiểu `3` ký tự (`400 REASON_REQUIRED`); chặn `4` trạng thái cuối và `checked_in` (`409`); Nhân viên hủy áp dụng đúng 3 mốc chính sách `100%/50%/0%` từ `business_configs`, Quản lý hủy ngoại lệ có thể tùy chỉnh `0–100%` hoàn cọc và hủy cả đơn `confirmed` đã qua giờ hẹn khi có sự cố; tự tạo `DepositTransaction(txn_type="refund", status="need_refund")` nếu `refund_amount > 0`, bỏ qua nhắc lịch đang chờ, ghi `ReservationAuditLog` (`reservation_cancelled` / `reservation_cancelled_exception`) và gửi Email `reservation_cancelled` (+ `refund_notice`) ngoài khóa DB.
    - Mở 3 endpoint mới tại [reservations_router.py](../backend/app/api/v1/reservations_router.py): `GET /api/v1/reservations/ops/{reservation_id}/reassign-options`, `POST /api/v1/reservations/ops/{reservation_id}/reassign`, `POST /api/v1/reservations/ops/{reservation_id}/cancel`.
  - **Front-end (bám sát Figma `06_quan_ly_dat_cho.png`):**
    - Mở rộng [reservations.ts](../frontend/src/types/reservations.ts) & [reservationsApi.ts](../frontend/src/services/reservationsApi.ts) với `fetchOpsReassignOptions`, `reassignOpsReservation`, `cancelOpsReservation`.
    - Nâng cấp [OperationsReservationsPage.tsx](../frontend/src/pages/OperationsReservationsPage.tsx): bổ sung nút **`Đổi bàn / giờ`** và **`Hủy đơn`** trên panel chi tiết cho các đơn chưa ở trạng thái cuối; dựng modal **Đổi bàn / giờ** (tải bàn khả dụng realtime dùng `keepPreviousData`, vô hiệu hóa bàn bận/thiếu chỗ kèm lý do, khóa chọn ngày/giờ khi `checked_in`); dựng modal **Hủy đơn** (bắt buộc nhập lý do tối thiểu 3 ký tự, chỉ hiển thị tùy chọn **"Hủy ngoại lệ đơn đã cọc (Quyền Quản lý)"** & tỷ lệ hoàn `0–100%` kèm số tiền dự kiến khi `user.role === 'manager'`); Việt hóa nhãn hiển thị giá trị cũ/mới trong tab Nhật ký và đồng bộ lại `ops-reservations`, `ops-overdue-checkins`, `ops-table-status-map`.
  - **Kiểm thử & Tài liệu:** Tạo [test_ops_reassign_and_cancel.py](../backend/tests/core/test_ops_reassign_and_cancel.py) (`6` bộ test toàn diện phủ đổi bàn/giờ, dời giờ cùng bàn không tự xung đột, chặn trùng `409` + gợi ý, sức chứa/ngưng dùng/`checked_in`, hủy 3 mốc chính sách, chặn Nhân viên hủy ngoại lệ `403` + `rbac_access_denied`, Quản lý hủy ngoại lệ kèm lý do, trạng thái cuối, RBAC & OpenAPI); mở rộng [OperationsReservationsPage.test.tsx](../frontend/src/test/OperationsReservationsPage.test.tsx) (`8` bộ test); tick `[x]` `US-33` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Khi Nhân viên đổi giờ (`reassign`), không áp dụng ràng buộc `min_advance_hours = 2h` của khách tự đặt online mà chỉ chặn khung giờ đã kết thúc trong quá khứ (`slot_end <= now_vn`) và ngoài giờ phục vụ/`max_advance_days`, giúp lễ tân linh hoạt hỗ trợ khách đến sớm/trễ trong ngày.
  - Bắt buộc nhập `reason` (`>= 3` ký tự) cho mọi thao tác hủy đơn từ màn hình vận hành (cả hủy chuẩn của Nhân viên lẫn hủy ngoại lệ của Quản lý) để bảo đảm đầy đủ dấu vết kiểm toán.
- **Vấn đề / Blocker:** Không có blocker. Lưu ý nhánh `MC-43` đang tách nối tiếp trên commit `MC-42` (`807cf70`).
- **Kiểm thử đã chạy:**
  - Back-end `.\.venv\Scripts\python.exe -m pytest tests/core/test_ops_reassign_and_cancel.py tests/core/test_ops_status_transitions.py tests/core/test_ops_reservations.py tests/core/test_email_notifications.py -v`: **`20/20` passed** (kết hợp lượt chạy toàn bộ `tests/core` trước đó: **`95 passed, 1 skipped`**; `1` test PG16 bỏ qua trên SQLite). *(Không chạm phân vùng AI.)*
  - Front-end `npm.cmd run test` (`vitest run`): **`16/16` file, `62/62` passed** (gồm `8/8` test `OperationsReservationsPage.test.tsx`).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi, `4.49s`)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-43-us-33-dổi-ban-giờ-hủy-bởi-nhan-vien-nhật-ky` và mở PR `[MC-43] [US-33] Đổi bàn/giờ, hủy bởi nhân viên, ngoại lệ quản lý & nhật ký (FR-08)` vào `develop` (sau khi PR `MC-42` được duyệt & merge).
  2. Chuyển sang các User Story Sprint 6 (`US-36`, `US-37`, `US-38`).

### [2026-12-27 10:21 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-42-us-32-check-in-hoan-thanh-danh-dấu-khong-dến` | Jira: `MC-42`
- **Mục tiêu phiên:** Triển khai trọn vẹn **`[US-32]` Check-in, hoàn thành, đánh dấu không đến** (`FR-08`, `WBS 1.11.3.2`, Sprint 5, `5 SP`: Check-in chuyển `Đã đến`, hoàn thành chuyển `Hoàn thành`; nhắc khi quá giờ hẹn `15 phút` chưa check-in; đánh dấu `Không đến`; chặn thao tác trên đơn ở trạng thái cuối).
- **Đã hoàn thành:**
  - **Back-end (`FR-08` — RBAC `require_staff_or_manager`):**
    - Mở rộng [ops_reservation_schemas.py](../backend/app/schemas/ops_reservation_schemas.py): thêm `OpsStatusActionType`, `TERMINAL_RESERVATION_STATUSES` (`completed`, `cancelled`, `no_show`, `expired`), `OpsStatusActionRequest`, `OpsReservationActionResponse`, `OpsOverdueCheckinListResponse`; bổ sung `noshow_grace_minutes` vào `OpsReservationSummary`, `overdue_only` vào `OpsReservationListResponse`, và cờ khả năng thao tác (`is_terminal`, `can_check_in`, `can_complete`, `can_mark_no_show`) vào `OpsReservationListItem`.
    - Mở rộng [ops_reservation_service.py](../backend/app/services/ops_reservation_service.py):
      - `check_in_ops_reservation()`, `complete_ops_reservation()`, `mark_ops_reservation_no_show()` chạy trong khóa hàng theo thứ tự chuẩn **`DiningTable → Reservation`** (`FOR UPDATE` trên PG / `_sqlite_transaction_guard` trên SQLite), tự quét `expire_overdue_holds` nếu là `pending_deposit` quá hạn.
      - Ép máy trạng thái chặt: `check-in` (`confirmed → checked_in`, lưu `checked_in_at` `GMT+7`, bỏ qua nhắc lịch đang chờ, đồng bộ sơ đồ bàn `US-23` sang `occupied`); `complete` (`checked_in → completed`, lưu `completed_at` `GMT+7`, giải phóng bàn); `no-show` (`confirmed → no_show`, hoàn cọc `0%`, giải phóng bàn, bỏ qua nhắc lịch, ghi nhận `is_overdue_at_mark` / `overdue_minutes` / `deposit_forfeited` vào `ReservationAuditLog` — không ghi đè `cancel_reason`).
      - Chặn tuyệt đối cả `4` trạng thái cuối (`completed`, `cancelled`, `no_show`, `expired`) bằng `409 RESERVATION_TERMINAL_STATUS` và các chuyển trạng thái sai luồng bằng `409 INVALID_STATUS_TRANSITION`.
      - `list_ops_overdue_checkins()` & bộ lọc `overdue_only=true` trên `list_ops_reservations()` đọc động `noshow_grace_minutes` (mặc định `15 phút`) từ `business_configs`, sắp xếp đơn trễ lâu nhất lên đầu.
    - Mở 4 endpoint mới tại [reservations_router.py](../backend/app/api/v1/reservations_router.py) (đều bảo vệ bằng `require_staff_or_manager`): `GET /api/v1/reservations/ops/overdue-checkins`, `POST /api/v1/reservations/ops/{reservation_id}/check-in`, `POST /api/v1/reservations/ops/{reservation_id}/complete`, `POST /api/v1/reservations/ops/{reservation_id}/no-show`, và thêm query `overdue_only` cho `GET /api/v1/reservations/ops`.
  - **Front-end (bám sát Figma `06_quan_ly_dat_cho.png`):**
    - Mở rộng [reservations.ts](../frontend/src/types/reservations.ts) & [reservationsApi.ts](../frontend/src/services/reservationsApi.ts) thêm `fetchOpsOverdueCheckins`, `checkInOpsReservation`, `completeOpsReservation`, `markOpsReservationNoShow` và tham số `overdue_only`.
    - Nâng cấp [OperationsReservationsPage.tsx](../frontend/src/pages/OperationsReservationsPage.tsx):
      - Banner nhắc nổi bật (`overdue-checkin-alert`, tự làm mới `30s`) khi có đơn `Đã xác nhận` quá `noshow_grace_minutes` (`15 phút`) chưa check-in, kèm nút lọc nhanh `Chỉ xem đơn quá hạn` và chip bấm chọn ngay từng đơn trễ.
      - Cột `Thao tác` trên bảng hiển thị nút nhanh `Check-in` (cho `Đã xác nhận`) và `Hoàn thành` (cho `Đã đến`) đúng Figma `06_quan_ly_dat_cho.png`.
      - Panel chi tiết hiển thị mốc giờ `Đã check-in` / `Hoàn thành`, nút `Check-in khách`, `Hoàn thành phục vụ`, `Đánh dấu Không đến (No-show)` (mở hộp thoại xác nhận có ghi chú tùy chọn & cảnh báo nếu đánh dấu sớm trước ngưỡng 15p), và hộp khóa chỉ đọc (`terminal-status-lock-notice`, ẩn toàn bộ nút thao tác) cho `4` trạng thái cuối.
      - Invalidate đồng bộ `['ops-reservations']`, `['ops-overdue-checkins']` và `['ops-table-status-map']` (`US-23`) ngay sau mỗi thao tác.
  - **Kiểm thử & Tài liệu:** Tạo [test_ops_status_transitions.py](../backend/tests/core/test_ops_status_transitions.py) (`5` bộ test phủ trọn vòng đời + đồng bộ sơ đồ bàn + nhắc `15p` động + `no_show` + chặn `4` trạng thái cuối/sai luồng + RBAC + OpenAPI) và mở rộng [OperationsReservationsPage.test.tsx](../frontend/src/test/OperationsReservationsPage.test.tsx) (`5` bộ test); tick `[x]` `US-32` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Theo đặc tả `FR-08`, ngưỡng `noshow_grace_minutes` (`15 phút`) đóng vai trò **nhắc nhở vận hành** (không chặn cứng thao tác `no-show` nếu khách báo không đến sớm hoặc trong buổi UAT/demo), đồng thời hiển thị cảnh báo xác nhận trong hộp thoại UI và ghi rõ `is_overdue_at_mark` vào `ReservationAuditLog`.
  - Lưu lý do `no-show` vào `ReservationAuditLog.reason` (không ghi vào `reservations.cancel_reason`) để tránh hiển thị nhầm nhãn `"Lý do hủy"` cho đơn `Không đến`.
- **Vấn đề / Blocker:** Không có blocker. Lưu ý nhánh `MC-42` đang tách nối tiếp trên commit `MC-41` (`061653a`).
- **Kiểm thử đã chạy:**
  - Back-end `.\.venv\Scripts\python.exe -m pytest tests/core -v` (`88 passed, 1 skipped` + `1` lỗi key `tables` → `items` trong test mới), sau khi sửa key `items`/`operational_status` chạy lại `tests/core/test_ops_status_transitions.py tests/core/test_ops_reservations.py -v`: **`9 passed`** (tổng bộ Core tương ứng **`89 passed, 1 skipped`**; `1` test PG16 bỏ qua trên SQLite). *(Không chạm phân vùng AI nên không chạy `tests/ai`.)*
  - Front-end `npm.cmd run test` (`vitest run`): **`15/15` file, `56/56` passed** (gồm `5/5` test `OperationsReservationsPage.test.tsx`).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi, `5.88s`)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-42-us-32-check-in-hoan-thanh-danh-dấu-khong-dến` và mở PR `[MC-42] [US-32] Check-in, hoàn thành, cảnh báo quá 15p & đánh dấu Không đến (FR-08)` vào `develop`.
  2. Triển khai **`US-33` (Đổi bàn/giờ chống trùng, hủy ngoại lệ bởi Quản lý có lý do, nhật ký & thông báo khách)**.

### [2026-12-26 18:35 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | Nhánh: `feature/MC-39-us-29-tich-hop-llm-va-khung-chat` | Jira: `MC-39` (`US-29`)
- **Mục tiêu phiên:** Đồng bộ `origin/develop` (`b022b9b`, PR #71 `MC-40`), rà soát và hoàn thiện **`[US-29]` Tích hợp LLM và khung chat** (`FR-13`, `WBS 1.11.2.2–3`, Sprint 5, `8 SP`) đáp ứng đầy đủ 4 tiêu chí chấp nhận.
- **Đã hoàn thành:**
  - **Back-end Fallback Timeout vs Lỗi kết nối (`AC 4`):** Nâng cấp `build_fallback_reply(..., fallback_reason=...)` trong [prompts.py](../backend/app/ai/prompts.py) và nối `fallback_reason` tại [chat_router.py](../backend/app/api/v1/chat_router.py) để `MODEL_TIMEOUT` trả thông báo tiếng Việt rõ ràng (*"quá thời gian chờ"*) kèm hướng dẫn `/menu`, `/booking` và hotline; lỗi kết nối giữ thông báo gián đoạn an toàn.
  - **Front-end `ChatWidget` UX & Trạng thái Live (`AC 1`, `AC 3`, `AC 4`):** Cập nhật [ChatWidget.tsx](../frontend/src/components/ChatWidget.tsx) — hiển thị nhãn `Trợ lý AI` trên từng bong bóng phản hồi (kể cả khi khôi phục lịch sử), đồng bộ badge `AI trực tuyến` / `Chế độ dự phòng` theo trạng thái thực tế của từng lượt gửi, hỗ trợ đóng khung chat bằng phím `Escape`, hiển thị thông báo phân biệt timeout vs lỗi kèm nút **`Thử lại`** và link `/menu` + `/booking`, bổ sung bộ đếm ký tự khi đạt `>= 800/1000`. Giữ nguyên Zero File-Overlap với `CustomerLayout.tsx` và `HomePage.tsx`.
  - **Bộ kiểm thử nghiệm thu `US-29`:**
    - Back-end: [test_us29_llm_integration_and_chat_persistence.py](../backend/tests/ai/test_us29_llm_integration_and_chat_persistence.py) (`4` test xác nhận payload `US-15` `gemma3:4b`/`temperature=0.2`/`keep_alive=10m`/`num_predict=220`, chuyển tự động sang `llama3.1:8b` khi 404, lưu đa lượt & khôi phục lịch sử đã che PII kèm JWT `user_id`, fallback cho `ReadTimeout`/`ConnectError`/HTTP `500`).
    - Front-end: [US29ChatIntegration.test.tsx](../frontend/src/test/US29ChatIntegration.test.tsx) (`2` test tích hợp `CustomerLayout` xuyên suốt `/`, `/menu`, `/booking`, công bố trợ lý AI, đóng bằng `Escape`, fallback `MODEL_TIMEOUT`, nút `Thử lại` & lỗi Axios `ECONNABORTED`).
  - **Tài liệu:** Cập nhật [ROADMAP.md](ROADMAP.md) (tick `[x]` `US-29` `MC-39`) và [SESSION_LOG.md](SESSION_LOG.md).
- **Quyết định chốt:**
  - Tham số `fallback_reason` ở `build_fallback_reply` có giá trị mặc định `None` để tương thích ngược hoàn toàn.
- **Vấn đề / Blocker:** Không có; nhánh sẵn sàng để AI Dev push & mở PR vào `develop`.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: toàn bộ `205 passed, 1 skipped` (`201` bài hiện hữu + `4/4` bài mới trong [test_us29_llm_integration_and_chat_persistence.py](../backend/tests/ai/test_us29_llm_integration_and_chat_persistence.py) đạt ở lượt chạy kiểm tra lại sau khi sửa mock; `1` test `btree_gist` chỉ chạy trên PostgreSQL CI).
  - Front-end `npm.cmd test` (`vitest run`): **`16/16 files, 57/57 tests passed`** (gồm `5/5` bài trong [ChatWidget.test.tsx](../frontend/src/test/ChatWidget.test.tsx) và `2/2` bài trong [US29ChatIntegration.test.tsx](../frontend/src/test/US29ChatIntegration.test.tsx)).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **đạt (`0` lỗi)**.
- **Bước tiếp theo:**
  - AI Dev kiểm tra lại mã Jira `MC-39`, push nhánh và mở PR vào `develop`.

### [2026-12-25 17:28 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | Nhánh: `feature/MC-40-us-30-chatbot-tu-van-mon-va-chinh-sach` | Jira: `MC-40` (`US-30`)
- **Mục tiêu phiên:** Đồng bộ `origin/develop` (`2887399` gồm `US-31`) và hoàn thiện **`[US-30]` Chatbot tư vấn món và chính sách** (`FR-13`, `WBS 1.11.2.2.2`, Sprint 5, `8 SP`).
- **Đã hoàn thành:**
  - **Đồng bộ & bảo toàn cải tiến AI:** Tách nhánh mới từ `develop` (`2887399`) và cherry-pick sạch 3 commit cục bộ (`a164662` lọc món cay, `e0b461b` hướng dẫn Chatbox, `92ac089` tối ưu prompt CPU & sửa che nhầm `Chủ Nhật`).
  - **AC 1 — Dữ liệu hệ thống realtime tại thời điểm hỏi:** Nâng cấp [rag_retriever.py](../backend/app/ai/rag_retriever.py) đọc trực tiếp `get_public_business_configs(db)` (`opening_hour`, `closing_hour`, tỷ lệ cọc `%`, cọc tối thiểu/khách, mốc hoàn `100%/50%/0%`, giữ bàn `10p`, sửa món, tối đa phần/món) & bảng `areas` đang hoạt động; cập nhật [prompts.py](../backend/app/ai/prompts.py) (`build_live_policy_text` & `build_fallback_reply`) để cả chế độ AI online lẫn fallback đều phản ánh tức thì thay đổi từ `/ops/settings`. Nhận diện món `out_of_stock` khách hỏi đích danh (cảnh báo *Tạm hết*, không đưa vào `dish_cards[]`) và ẩn tuyệt đối món `discontinued`.
  - **AC 2 — Gợi ý theo ngân sách, số người, nhãn món & thẻ món:** Bổ sung `extract_guest_count_for_menu`, `extract_budget_info` (hỗ trợ cả ngân sách nhóm `500k` và ngân sách mỗi người `150k/người`), chọn tổ hợp món cân đối đa danh mục trong ngân sách, ánh xạ đồng nghĩa đầy đủ các nhãn tiếng Việt (`Đặc sản`, `Bán chạy`, `Thanh đạm`, `Ít dầu mỡ`, `Trẻ em thích`, `Gia đình`, `Nhóm 4 người`, `Chay`, `Không cay`...). Cập nhật [booking_assistant.py](../backend/app/ai/booking_assistant.py) tránh định tuyến nhầm câu hỏi ngân sách/chính sách sang đặt bàn. Nâng cấp [ChatWidget.tsx](../frontend/src/components/ChatWidget.tsx) (ảnh món có placeholder fallback `VP` khi lỗi ảnh, tên món `line-clamp-2`, giá VNĐ, nhãn, phát sự kiện `emenu:draft-dishes-updated`) và [MenuPage.tsx](../frontend/src/pages/MenuPage.tsx) (lắng nghe cập nhật giỏ nháp live).
  - **AC 3 — Thiếu dữ liệu nói rõ chưa có thông tin & hướng dẫn liên hệ NV:** Mở rộng phát hiện tiện ích chưa xác thực (`karaoke`, `thú cưng`, `đậu xe`, `wifi`...), món không có trong thực đơn (`sushi`, `pizza`, `phở bò`...) và bộ lọc quá chặt (0 món khớp). Khi thiếu dữ liệu, [chat_router.py](../backend/app/api/v1/chat_router.py) trả trực tiếp `build_missing_data_reply` (`has_sufficient_data=false`, `needs_staff_contact=true`, `dish_cards=[]`, không gọi LLM để tránh bịa tin) và [ChatWidget.tsx](../frontend/src/components/ChatWidget.tsx) hiển thị nút gọi hotline **`028-0000-1988`**.
  - **Kiểm thử & Tài liệu:** Thêm [test_us30_menu_and_policy_advisor.py](../backend/tests/ai/test_us30_menu_and_policy_advisor.py) và mở rộng [ChatWidget.test.tsx](../frontend/src/test/ChatWidget.test.tsx); cập nhật [ROADMAP.md](ROADMAP.md) & [SESSION_LOG.md](SESSION_LOG.md).
- **Quyết định chốt:**
  - Các trường mới (`has_sufficient_data`, `needs_staff_contact`, thông tin ngân sách/số người trong `/rag-preview`) đều có giá trị mặc định tương thích ngược hoàn toàn với Chat API Contract cũ.
- **Vấn đề / Blocker:** Không có; nhánh sẵn sàng để AI Dev push & mở PR vào `develop`.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`201 passed, 1 skipped`** (gồm `4/4` test mới trong [test_us30_menu_and_policy_advisor.py](../backend/tests/ai/test_us30_menu_and_policy_advisor.py); `1` test `btree_gist` chỉ chạy trên PostgreSQL CI).
  - Front-end `npm.cmd test` (`vitest run`): **`15/15 files, 55/55 tests passed`** (gồm `5/5` test trong [ChatWidget.test.tsx](../frontend/src/test/ChatWidget.test.tsx)).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **đạt (`0` lỗi)**.
- **Bước tiếp theo:**
  1. AI Dev push nhánh (hoặc đổi tên nhánh nếu mã Jira khác `MC-40`) và mở PR vào `develop`.
  2. BA test nghiệm thu 3 AC của `US-30` trên web / Staging.

### [2026-12-23 09:20 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-41-us-31-danh-sach-lọc-va-chi-tiết-dơn-dặt-chỗ` | Jira: `MC-41`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-41` lên `origin/develop` (`1d9fa1c`) và triển khai **`[US-31]` Danh sách, lọc và chi tiết đơn đặt chỗ** (`FR-08`, `WBS 1.11.3.1`, Sprint 5, `5 SP`: lọc theo ngày, trạng thái, khu vực, mã đơn, số điện thoại; xem chi tiết gồm khách, bàn, món, khoản cọc, lịch sử thay đổi; chỉ Nhân viên và Quản lý truy cập).
- **Đã hoàn thành:**
  - **Back-end (`FR-08` — RBAC `staff` / `manager`):**
    - Tạo [ops_reservation_schemas.py](../backend/app/schemas/ops_reservation_schemas.py) (`OpsReservationSummary`, `OpsReservationListItem`, `OpsReservationListResponse`, `OpsCustomerSummary`, `OpsTableSummary`, `OpsDepositSummary`, `ReservationAuditLogItem`, `OpsReservationFullDetailResponse`, bảng nhãn hành động audit log tiếng Việt).
    - Tạo [ops_reservation_service.py](../backend/app/services/ops_reservation_service.py) triển khai `list_ops_reservations()` (tự quét đơn giữ chỗ quá `10 phút`, lọc theo ngày chuẩn `GMT+7`, trạng thái, khu vực, mã đơn, SĐT, từ khóa nhanh, phân trang, tổng hợp `4` chỉ số KPI & cảnh báo quá `15 phút` chưa check-in, tải hàng loạt tránh N+1) và `get_ops_reservation_detail()` (trả đủ thông tin khách, bàn, món đặt trước giá chốt, khoản cọc/giao dịch, lịch sử thay đổi kèm người thao tác/vai trò và lịch sử thông báo Email).
    - Mở 2 endpoint trong [reservations_router.py](../backend/app/api/v1/reservations_router.py): `GET /api/v1/reservations/ops` và `GET /api/v1/reservations/ops/{reservation_id}` bảo vệ bằng `require_staff_or_manager` (`401` khi chưa đăng nhập, `403` + ghi `rbac_access_denied` khi vai trò `customer` truy cập).
  - **Front-end (bám sát Figma `06_quan_ly_dat_cho.png`):**
    - Mở rộng [reservations.ts](../frontend/src/types/reservations.ts) & [reservationsApi.ts](../frontend/src/services/reservationsApi.ts) thêm `fetchOpsReservations` và `fetchOpsReservationDetail`.
    - Xây dựng [OperationsReservationsPage.tsx](../frontend/src/pages/OperationsReservationsPage.tsx) và gắn vào route `/ops/reservations` tại [App.tsx](../frontend/src/App.tsx) (bọc `RoleProtectedRoute` chỉ cho `['staff', 'manager']`): 4 thẻ KPI (`Tổng đặt chỗ`, `Đã xác nhận`, `Đang phục vụ`, `Tiền cọc đã nhận`), bộ lọc 5 tiêu chí (Ngày hẹn + Hôm nay/Tất cả ngày, Khu vực, Mã đơn, Số điện thoại, nhóm tab 8 trạng thái), bảng phân trang chọn dòng và panel chi tiết 2 tab (`Thông tin đơn`: khách/bàn/ghi chú/món giá chốt/khoản cọc & giao dịch; `Xem nhật ký`: lịch sử thay đổi & thông báo Email).
  - **Kiểm thử & Tài liệu:** Tạo [test_ops_reservations.py](../backend/tests/core/test_ops_reservations.py) (`4` bộ test RBAC + lọc 5 tiêu chí + chuẩn hóa SĐT VN `spaces/dashes/dots/+84/84` + chi tiết đầy đủ) và [OperationsReservationsPage.test.tsx](../frontend/src/test/OperationsReservationsPage.test.tsx) (`3` bộ test KPI/chi tiết/audit log, lọc API và chặn `403` với `customer`); tick `[x]` `US-31` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Tách riêng `ops_reservation_schemas.py` và `ops_reservation_service.py` cho phân hệ vận hành `FR-08` để tránh phình `reservation_service.py` và sẵn sàng mở rộng `US-32`/`US-33`.
  - Tính KPI tổng quan theo phạm vi `ngày + khu vực` (không bị reset về 0 khi nhân viên bấm chuyển tab trạng thái) khớp bố cục và trải nghiệm trên Figma `06_quan_ly_dat_cho.png`.
- **Vấn đề / Blocker:** Không có blocker; sẵn sàng mở PR vào `develop`.
- **Kiểm thử đã chạy:**
  - Back-end `.\.venv\Scripts\python.exe -m pytest tests/core -v`: **`84 passed, 1 skipped`** (`1` test PG16 bỏ qua trên SQLite; gồm `4/4` test `test_ops_reservations.py`, đã phủ chuẩn hóa SĐT VN). *(Không chạm phân vùng AI nên không chạy `tests/ai`.)*
  - Front-end `npm.cmd run test` (`vitest run`): **`15/15` file, `54/54` passed** (gồm `3/3` test `OperationsReservationsPage.test.tsx`).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi, `2.25s`)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-41-us-31-danh-sach-lọc-va-chi-tiết-dơn-dặt-chỗ` và mở PR vào `develop`.
  2. Triển khai **`US-32`** (Check-in, hoàn thành, cảnh báo quá 15p & đánh dấu không đến) và **`US-33`** (Đổi bàn/giờ, hủy ngoại lệ bởi Quản lý & nhật ký).

### [2026-12-20 11:46 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-38-us-28-triển-khai-staging` | Jira: `MC-38`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-38` lên `origin/develop` (`117abb6`), triển khai hạ tầng **`[US-28]` Triển khai Staging** (`WBS 1.9.4.2, 1.9.5.1`, Free Tier `0đ` auto-deploy từ nhánh `develop`, có sẵn dữ liệu mẫu & tài khoản demo cho GV/PO), đồng thời khắc phục font chữ tiếng Việt, chuẩn hóa giao diện giống Figma và ẩn bảng trạng thái Docker/kỹ thuật trên Trang chủ.
- **Đã hoàn thành:**
  - **Hạ tầng Staging & Auto-deploy (`develop`):**
    - Tạo [render.yaml](../render.yaml) (Render Blueprint Free, auto-deploy từ nhánh `develop`, `healthCheckPath: /health`, `Dockerfile.prod`), [backend/Dockerfile.prod](../backend/Dockerfile.prod), [start_staging.sh](../backend/scripts/start_staging.sh) (tự chạy `alembic upgrade heads` → `bootstrap_staging` → `uvicorn`), [bootstrap_staging.py](../backend/scripts/bootstrap_staging.py) (nạp idempotent `seed_core`, `seed_ai` và `3` tài khoản demo `manager`/`staff`/`customer` qua biến môi trường `STAGING_DEMO_PASSWORD`, tuyệt đối không hardcode mật khẩu) và [verify_staging.py](../backend/scripts/verify_staging.py) (smoke-test `/health`, `/docs`, `/api/v1/menu/dishes`, `/api/v1/tables/public/areas`, `/api/v1/chat/health`, Frontend SPA routes).
    - Tạo [frontend/vercel.json](../frontend/vercel.json) (SPA rewrite `/index.html` + security headers), [frontend/Dockerfile.prod](../frontend/Dockerfile.prod), [docker/nginx/staging.conf](../docker/nginx/staging.conf), [docker-compose.staging.yml](../docker-compose.staging.yml) và workflow GitHub Actions [deploy-staging.yml](../.github/workflows/deploy-staging.yml) kích hoạt tự động khi push lên `develop`.
    - Bổ sung `CORS_ORIGIN_REGEX` trong [config.py](../backend/app/core/config.py), [main.py](../backend/app/main.py) & [backend/.env.example](../backend/.env.example) để hỗ trợ domain preview Vercel Staging.
  - **Chuẩn hóa Font chữ, Giao diện Figma & Ẩn bảng Docker:**
    - Đổi font serif từ `Cormorant Garamond` (lỗi ghép glyph dấu tiếng Việt ở weight 600/700) sang **`Lora`** (`400..700` hỗ trợ tiếng Việt đầy đủ) kết hợp **`Be Vietnam Pro`** (`300..700`) tại [index.html](../frontend/index.html), [tailwind.config.js](../frontend/tailwind.config.js) & [index.css](../frontend/src/index.css).
    - Dựng lại trọn vẹn [HomePage.tsx](../frontend/src/pages/HomePage.tsx) bám sát Figma `01_trang_chu.png`: **ẩn hoàn toàn bảng trạng thái Docker/FastAPI/PostgreSQL (`US-01`)**, bổ sung Hero ảnh sân vườn toàn chiều rộng (`01 / 03`), thanh tìm bàn nhanh điều hướng `/booking?...`, khối `Chạm vào sự an yên`, `3` thẻ món nổi bật có ảnh lớn, khối không gian tương tác `01–03`, `3` bước đặt bàn và banner Trợ lý AI bấm mở trực tiếp `ChatWidget`.
    - Tinh chỉnh [CustomerLayout.tsx](../frontend/src/layouts/CustomerLayout.tsx) (wordmark + footer đúng Figma) và bổ sung nền ảnh sân vườn + chuẩn weight chữ serif trên [LoginPage.tsx](../frontend/src/pages/LoginPage.tsx) & [RegisterPage.tsx](../frontend/src/pages/RegisterPage.tsx) theo `figma/10_dang_nhap.png` & `11_dang_ky.png`.
  - **Kiểm thử & Tài liệu:** Tạo [test_staging_deploy.py](../backend/tests/core/test_staging_deploy.py) (`2` bộ test kiểm tra toàn bộ artifact Staging + idempotent `bootstrap_staging`), cập nhật [HomePage.test.tsx](../frontend/src/test/HomePage.test.tsx), tạo [STAGING_DEPLOY_GUIDE.md](STAGING_DEPLOY_GUIDE.md), cập nhật [STAGING_AND_UAT_PLAN.md](STAGING_AND_UAT_PLAN.md) & tick `[x]` `US-28` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dùng `STAGING_DEMO_PASSWORD` từ biến môi trường dashboard cloud thay vì hardcode mật khẩu mẫu trong Git để tuân thủ tuyệt đối kiểm tra bảo mật GitGuardian và `NFR-02`.
  - Chạy `alembic upgrade heads` và `bootstrap_staging` ngay trong `start_staging.sh` (kèm `STAGING_AUTO_SEED=true`) để mọi lần redeploy hoặc khởi tạo DB trống trên Render/Neon/Docker đều có ngay dữ liệu mẫu cho GVHD & PO.
- **Vấn đề / Blocker:** Không có blocker mã nguồn; cần gắn repo lên Render + Vercel + Neon theo [STAGING_DEPLOY_GUIDE.md](STAGING_DEPLOY_GUIDE.md) để lấy URL live chính thức cho `Demo S4`.
- **Kiểm thử đã chạy:**
  - Back-end `.\.venv\Scripts\python.exe -m pytest tests/core -v`: **`80 passed, 1 skipped`** (`1` test PG16 bỏ qua trên SQLite; gồm `2/2` test `test_staging_deploy.py`). *(Không chạm phân vùng AI nên không chạy `tests/ai`.)*
  - Front-end `npm.cmd run test` (`vitest run`): **`14/14` file, `51/51` passed** (gồm `HomePage.test.tsx` xác nhận đã ẩn bảng Docker/API).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-38-us-28-triển-khai-staging` và mở PR vào `develop`.
  2. Gắn Render (`render.yaml`) + Vercel (`frontend/`) + Neon PG16 theo [STAGING_DEPLOY_GUIDE.md](STAGING_DEPLOY_GUIDE.md) và gửi URL Staging cho GVHD & PO nghiệm thu.

### [2026-12-19 13:29 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-37-us-27-email-xac-nhận-va-hủy-dặt-chỗ` | Jira: `MC-37`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-37` lên `origin/develop` (`37480b7`) và triển khai **`[US-27]` Email xác nhận và hủy đặt chỗ** (`FR-10`, `WBS 1.9.4.2`, Sprint 4, `3 SP`: gửi email khi cọc thành công và khi hủy; nội dung đủ mã đặt chỗ, giờ, bàn, chính sách hủy; gửi lỗi tự động thử lại tối đa `3 lần` và ghi trạng thái gửi).
- **Đã hoàn thành:**
  - **Dịch vụ Email & Mẫu nội dung ([email_service.py](../backend/app/services/email_service.py)):**
    - Bổ sung `EmailSendResult`, `ReservationEmailItem`, `send_email_with_result()` (hỗ trợ `console`, `smtp`/Mailpit có `Message-ID`, `brevo` trả `messageId`; retry tối đa `3` lần kèm ghi nhận số lần thử và thông điệp lỗi chi tiết).
    - Xây dựng 3 mẫu HTML/Text (có `html.escape` chống chèn mã HTML) mang nhận diện Vườn Phố: `build_reservation_confirmed_email`, `build_reservation_cancelled_email`, và `build_refund_notice_email` — đủ mã đặt chỗ, ngày/giờ (`GMT+7`), khu vực/bàn/số khách, món đặt trước (giá chốt), tiền cọc/hoàn cọc và chính sách hủy đọc động từ `business_configs` (`refund_full_hours` / `refund_half_hours` — `US-20`).
  - **Xử lý hàng đợi, API & Tác vụ nền:**
    - Tạo [notification_schemas.py](../backend/app/schemas/notification_schemas.py), [notification_service.py](../backend/app/services/notification_service.py) (`dispatch_single_notification`, `dispatch_pending_email_notifications`, `resend_notification`, `list_reservation_notifications`) và [notifications_router.py](../backend/app/api/v1/notifications_router.py) gắn vào [router.py](../backend/app/api/v1/router.py): `GET /api/v1/reservations/{id}/notifications` (chủ đơn / NV / QL; `403` + audit `rbac_access_denied` nếu trái quyền), `POST /api/v1/notifications/dispatch` & `POST /api/v1/notifications/{id}/resend` (`require_staff_or_manager`).
    - Nối tự động gửi email (ngoài khóa giao dịch, sau `db.commit()`) vào `process_vnpay_callback()` ([payment_service.py](../backend/app/services/payment_service.py)), `cancel_reservation()` ([reservation_service.py](../backend/app/services/reservation_service.py)), và thêm job nền `run_notification_dispatch_job` trong [scheduler.py](../backend/app/core/scheduler.py).
  - **Front-end & Kiểm thử:**
    - Mở rộng [reservations.ts](../frontend/src/types/reservations.ts), [reservationsApi.ts](../frontend/src/services/reservationsApi.ts) và [MyBookingsPage.tsx](../frontend/src/pages/MyBookingsPage.tsx) hiển thị mục **Lịch sử thông báo Email** (loại email, người nhận, thời điểm `GMT+7`, trạng thái `Đã gửi`/`Đang chờ gửi`/`Gửi thất bại`/`Đã bỏ qua`, số lần thử lại và lỗi nếu có).
    - Tạo [test_email_notifications.py](../backend/tests/core/test_email_notifications.py) (`5` bộ test, gồm kiểm chứng đọc động `refund_full_hours=48` / `refund_half_hours=6` từ `business_configs`), cập nhật assertion trạng thái `sent` trong [test_payment_callback_vnpay.py](../backend/tests/core/test_payment_callback_vnpay.py), [test_my_bookings_and_cancel.py](../backend/tests/core/test_my_bookings_and_cancel.py) và [MyBookingsPage.test.tsx](../frontend/src/test/MyBookingsPage.test.tsx); tick `[x]` `US-27` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Tách bước gửi email ra **ngoài khóa giao dịch** (`_sqlite_transaction_guard` / `FOR UPDATE`) sau `db.commit()` để độ trễ hoặc lỗi SMTP/Brevo không bao giờ làm chậm hay rollback kết quả VNPay IPN (`RspCode=00`) hoặc thao tác giải phóng bàn khi hủy đơn.
  - Lưu đầy đủ `status` (`sent`/`failed`), `retry_count` (`<= 3`), `sent_at`, `provider_message_id`, `error_message` vào bảng `notifications` kèm `ReservationAuditLog` (`notification_email_sent` / `notification_email_failed`) mà không cần migration mới.
- **Vấn đề / Blocker:** Không có blocker; sẵn sàng mở PR vào `develop`.
- **Kiểm thử đã chạy:**
  - Back-end `.\.venv\Scripts\python.exe -m pytest tests/core -v`: **`78 passed, 1 skipped`** (`1` test PG16 bỏ qua trên SQLite; gồm `5/5` test `US-27` đã phủ đồng bộ chính sách hủy động từ `business_configs`). *(Không chạm phân vùng AI nên không chạy `tests/ai`.)*
  - Front-end `npm.cmd run test` (`vitest run`): **`14/14` file, `51/51` passed** (gồm `MyBookingsPage.test.tsx` kiểm tra log Email).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi, `2.44s`)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-37-us-27-email-xac-nhận-va-hủy-dặt-chỗ` và mở PR vào `develop`.
  2. Triển khai **`US-28` (Triển khai Staging Free Tier `0đ`)**.

### [2026-12-19 12:56 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-36-us-26-dặt-chỗ-của-toi-hủy-va-yeu-cầu-hoan-cọc` | Jira: `MC-36`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-36` lên `origin/develop` (`443dac1`) và triển khai **`[US-26]` Đặt chỗ của tôi, hủy và yêu cầu hoàn cọc** (`FR-09`, `WBS 1.9.4.1`, Sprint 4, `5 SP`: xem danh sách & chi tiết đơn của mình, hiển thị mức hoàn cọc theo chính sách trước khi xác nhận hủy, đơn chuyển `Đã hủy` & giải phóng bàn, tạo yêu cầu hoàn cọc để Quản lý xử lý).
- **Đã hoàn thành:**
  - **Back-end (`FR-09`):**
    - Mở rộng `ReservationDetail` (tương thích ngược) và thêm `ReservationCancelRequest`, `ReservationCancelPreviewResponse`, `RefundRequestBrief`, `ReservationCancelResponse`, `RefundRequestListResponse` trong [reservation_schemas.py](../backend/app/schemas/reservation_schemas.py).
    - Nâng cấp [reservation_service.py](../backend/app/services/reservation_service.py): tải hàng loạt số món/giao dịch cọc/hoàn cọc tránh N+1 cho `GET /api/v1/reservations/me` & `GET /api/v1/reservations/{id}`; bổ sung `get_reservation_cancel_preview()` tính mức hoàn cọc theo chính xác `timedelta` (không làm tròn giờ) từ `deposit_paid` theo `refund_full_hours`/`refund_half_hours` (`business_configs`), `cancel_reservation()` khóa hàng đúng thứ tự `DiningTable → Reservation` (chống deadlock), ép quyền chủ đơn (`403` + audit log `rbac_access_denied`), chuyển trạng thái `cancelled`, xóa `hold_expires_at` để giải phóng bàn ngay, tạo bản ghi `DepositTransaction(txn_type='refund', status='need_refund')` khi `refund_amount > 0` (giữ nguyên giao dịch cọc gốc `success`), chuyển `reminder_24h`/`reminder_2h` đang chờ sang `skipped` (`FR-10`), xếp hàng email `reservation_cancelled` & `refund_notice` (chờ `US-27`), và `list_refund_requests()` cho Quản lý.
    - Mở 3 endpoint mới trong [reservations_router.py](../backend/app/api/v1/reservations_router.py): `GET /api/v1/reservations/refund-requests` (`require_manager`), `GET /api/v1/reservations/{reservation_id}/cancel-preview`, và `POST /api/v1/reservations/{reservation_id}/cancel`.
  - **Front-end (bám sát Figma `05_dat_cho_cua_toi.png`):**
    - Cập nhật [reservations.ts](../frontend/src/types/reservations.ts) & [reservationsApi.ts](../frontend/src/services/reservationsApi.ts) bổ sung `fetchReservationCancelPreview` và `cancelReservation`.
    - Tạo [MyBookingsPage.tsx](../frontend/src/pages/MyBookingsPage.tsx) và gắn vào route `/my-bookings` tại [App.tsx](../frontend/src/App.tsx): 3 tab `Sắp tới` / `Đã hoàn thành` / `Đã hủy`, banner trạng thái (kèm đồng hồ đếm ngược cho đơn `Chờ cọc`), danh sách chọn đơn + thẻ chi tiết món đặt trước (giá chốt) & lịch sử giao dịch cọc/hoàn cọc, thẻ bên phải `An tâm trước giờ hẹn` (chính sách hoàn cọc & thông tin liên hệ nhân viên), và modal xác nhận hủy hiển thị thời gian còn lại, số tiền hoàn dự kiến, cảnh báo mất cọc khi hủy sát giờ và ô nhập lý do tùy chọn.
  - **Kiểm thử & Tài liệu:** Thêm [test_my_bookings_and_cancel.py](../backend/tests/core/test_my_bookings_and_cancel.py) (`5` bộ test, gồm kiểm thử biên chính xác tại `24h00m` / `23h59m59s` / `23h35m` / `2h00m` / `1h59m59s` / `1h45m`) & [MyBookingsPage.test.tsx](../frontend/src/test/MyBookingsPage.test.tsx) (`3` bộ test); tick `[x]` `US-26` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Tái sử dụng bảng `deposit_transactions` (`txn_type='refund'`, `status='need_refund'`, `provider_txn_id=None`, metadata hoàn cọc trong `raw_callback_meta`) nên không cần thêm Alembic migration mới và tương thích trực tiếp với `US-48` sau này.
  - Giữ nguyên bản ghi `DepositTransaction(txn_type='deposit', status='success')` gốc khi tạo yêu cầu hoàn để bảo toàn đối soát khi hoàn `50%`.
- **Vấn đề / Blocker:** Không có blocker; sẵn sàng mở PR vào `develop`.
- **Kiểm thử đã chạy:**
  - Back-end `.\.venv\Scripts\python.exe -m pytest tests/core -v`: **`73 passed, 1 skipped`** (`1` test PG16 bỏ qua trên SQLite; gồm `5/5` test `US-26` đã phủ kiểm thử biên `24h`/`2h`). *(Không chạm phân vùng AI nên không chạy `tests/ai`.)*
  - Front-end `npm.cmd run test` (`vitest run`): **`14/14` file, `51/51` passed** (gồm `3/3` test `MyBookingsPage.test.tsx`).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi, `2.03s`)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-36-us-26-dặt-chỗ-của-toi-hủy-va-yeu-cầu-hoan-cọc` và mở PR vào `develop`.
  2. Triển khai **`US-27` (Email xác nhận & hủy đặt chỗ retry `3` lần)** và **`US-28` (Triển khai Staging Free Tier `0đ`)**.

### [2026-12-19 12:32 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-35-us-25-xử-ly-kết-quả-thanh-toan-callback` | Jira: `MC-35`
- **Mục tiêu phiên:** Triển khai trọn vẹn **`[US-25]` Xử lý kết quả thanh toán (callback)** (`FR-07`, `WBS 1.9.3.2`, Sprint 4, `8 SP`: xác thực chữ ký HMAC-SHA512 → đơn thành `Đã xác nhận` + mã đặt chỗ; idempotent không ghi cọc 2 lần; callback đến muộn sau khi hết hạn → còn bàn thì xác nhận, hết bàn thì đánh dấu hoàn cọc; thanh toán thất bại giữ `Chờ cọc` để khách thử lại).
- **Đã hoàn thành:**
  - **Cổng VNPay & Schema Back-end:**
    - Nâng cấp `VNPayGateway.verify_callback()` tại [vnpay_gateway.py](../backend/app/services/payment/vnpay_gateway.py): bổ sung đối chiếu `vnp_TmnCode`, chuẩn hóa `vnp_TransactionNo="0"` / rỗng về `None` (tránh đụng `UNIQUE` constraint khi có từ `2` giao dịch thất bại/hủy trở lên), chuẩn hóa `vnp_ResponseCode`/`vnp_TransactionStatus` và kiểm tra chia hết cho `100` của `vnp_Amount`.
    - Bổ sung `VNPayIpnRspCode`, `PaymentCallbackOutcome`, `VNPayIpnResponse` (`RspCode`, `Message`) và `PaymentReturnResponse` (không chứa PII khách hàng) trong [payment_schemas.py](../backend/app/schemas/payment_schemas.py).
  - **Bộ xử lý callback idempotent & API:**
    - Cài đặt `process_vnpay_callback()` trong [payment_service.py](../backend/app/services/payment_service.py):
      - Xác thực `HMAC-SHA512` & `vnp_TmnCode` trước mọi truy vấn ghi DB; sai chữ ký trả `97` (`Invalid signature`) và ghi audit log `payment_callback_invalid_signature` (nếu `txn_ref` tồn tại).
      - Khóa hàng theo thứ tự chuẩn **`DiningTable → Reservation → DepositTransaction`** (`FOR UPDATE` trên PostgreSQL / `_sqlite_transaction_guard` trên SQLite) khớp `create_reservation_hold` & `create_deposit_payment` để chống deadlock và race condition.
      - Đối chiếu tồn tại (`01 Order not found`), đơn vị `VND` & số tiền cọc (`04 Invalid amount` + audit `payment_callback_amount_mismatch`), thiếu cấu hình cổng (`99`).
      - **Idempotent:** nếu `txn.status != 'pending'` hoặc trùng `vnp_TransactionNo` trên giao dịch khác → trả `02 Order already confirmed`, không cộng `deposit_paid` lần 2 và không nhân đôi `Notification`. Nếu khách thanh toán trùng qua **2 `txn_ref` khác nhau** trên cùng 1 đơn → giữ nguyên `confirmed` & `deposit_paid` của giao dịch đầu, đánh dấu giao dịch thứ 2 `need_refund`, cộng `refund_amount`, ghi audit `deposit_duplicate_need_refund` và xếp hàng `Notification(event_type='refund_notice')`.
      - **Thành công trong hạn:** chuyển đơn `confirmed`, xóa `hold_expires_at`, đảm bảo mã đặt chỗ `VP-YYMMDD-XXXXXX`, cộng `deposit_paid`, cập nhật `txn.status='success'`, `hmac_verified=True`, `processed_at` (`GMT+7`), lọc `raw_callback_meta` theo allow-list (loại bỏ số thẻ & `vnp_SecureHash`), ghi audit `deposit_confirmed` và xếp hàng `Notification(event_type='deposit_confirmed')`.
      - **Callback đến muộn sau khi hết hạn (`expired` hoặc `pending_deposit` quá `10p`):** quét hết hạn các đơn giữ chỗ quá hạn trên cùng bàn; nếu bàn còn hoạt động, `end_at > now` và không chồng lấn khung giờ (kèm savepoint `begin_nested()` bắt `IntegrityError` `btree_gist` `23P01` phòng race cuối) → xác nhận lại (`confirmed_late`, audit `deposit_confirmed_late`); ngược lại (bàn đã mất / ngưng sử dụng / đơn đã hủy) → giữ trạng thái đơn, đánh dấu `txn.status='need_refund'`, cộng `refund_amount`, ghi audit `deposit_late_need_refund` / `deposit_cancelled_need_refund` và xếp hàng `refund_notice`.
      - **Thất bại / khách hủy:** cập nhật `txn.status='failed'`, giữ nguyên `pending_deposit` (nếu còn hạn giữ chỗ) để khách tạo giao dịch mới thử lại; trả `00 Confirm Success`.
    - Mở 2 endpoint trong [payments_router.py](../backend/app/api/v1/payments_router.py):
      - `GET /api/v1/payments/vnpay/ipn`: webhook server-to-server luôn trả HTTP `200` + `{"RspCode", "Message"}` chuẩn VNPay v2.1.0.
      - `GET /api/v1/payments/vnpay/return`: xác thực HMAC-SHA512 cho `ReturnURL` từ trình duyệt (dùng chung `process_vnpay_callback`, hỗ trợ chạy mượt trên cả `localhost` khi VNPay chưa gọi được IPN và khi F5/IPN chạy song song).
  - **Front-end:**
    - Bổ sung type & `verifyVnpayReturnCallback()` trong [payments.ts](../frontend/src/types/payments.ts) & [paymentsApi.ts](../frontend/src/services/paymentsApi.ts) (truyền nguyên `location.search` để giữ nguyên mã hóa `+` cho HMAC).
    - Nâng cấp [PaymentReturnPage.tsx](../frontend/src/pages/PaymentReturnPage.tsx): gọi `/api/v1/payments/vnpay/return` khi có `vnp_SecureHash`, invalidate cache đơn/giao dịch, hiển thị hộp **Mã đặt chỗ** khi `confirmed`/`confirmed_late`, thông báo `Cần hoàn cọc` + nút `Đặt bàn mới` khi `need_refund`, nút `Thử thanh toán lại →` (`/booking/:id/confirm`) khi `failed` & `can_retry`, và cảnh báo `Sai chữ ký` (không lộ mã đơn) khi HMAC sai hoặc thiếu chữ ký.
    - Bổ sung màu badge `amber` cho trạng thái `need_refund`/`manual_refund` trên [BookingConfirmPage.tsx](../frontend/src/pages/BookingConfirmPage.tsx).
  - **Kiểm thử & Tài liệu:** Tạo [test_payment_callback_vnpay.py](../backend/tests/core/test_payment_callback_vnpay.py) (`6` bộ test, gồm test đồng thời `6` luồng `threading.Barrier` gửi trùng IPN) và [PaymentReturnPage.test.tsx](../frontend/src/test/PaymentReturnPage.test.tsx) (`4` bộ test); tick `[x]` `US-25` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dùng chung một hàm `process_vnpay_callback()` idempotent cho cả `/vnpay/ipn` và `/vnpay/return` (đều bắt buộc verify `HMAC-SHA512` phía server) để vừa tuân thủ chuẩn VNPay IPN trên Staging/Prod vừa cho phép demo/test E2E trên `localhost` mà không cần tunnel và không tin `vnp_ResponseCode` thô từ trình duyệt.
  - Khi nhận callback trùng (`RspCode=02`), endpoint `/vnpay/return` vẫn trả `outcome` cuối cùng đã lưu (`confirmed`/`need_refund`/`failed`) kèm `is_duplicate=true` để khách F5 trang kết quả (hoặc IPN chạy trước) vẫn thấy đúng mã đặt chỗ của mình.
  - Xếp hàng sẵn `Notification(channel='email', status='pending')` (`deposit_confirmed` / `refund_notice`) trong cùng transaction để `US-27` đảm nhiệm gửi email & retry `3` lần mà không trộn phạm vi giữa 2 story.
- **Vấn đề / Blocker:** Không có blocker. Lưu ý trong working tree có sẵn thay đổi ngoài phạm vi `M README.md` của người dùng (giữ nguyên, không đụng tới); nhánh `MC-35` đang tách nối tiếp trên commit `MC-34` (`d3b5d65`).
- **Kiểm thử đã chạy:**
  - Back-end `.\.venv\Scripts\python.exe -m pytest tests/core -v`: **`68 passed, 1 skipped`** (`1` test PG16 bỏ qua trên SQLite; gồm `6/6` test mới `US-25` và `5/5` test `US-24`). *(Không chạm phân vùng AI nên không chạy `tests/ai`.)*
  - Front-end `npm.cmd run test` (`vitest run`): **`48/48 passed`** (`13/13` file gồm `4/4` test `PaymentReturnPage.test.tsx` và `4/4` test `BookingConfirmPage.test.tsx`).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-35-us-25-xử-ly-kết-quả-thanh-toan-callback` và mở PR `[MC-35] [US-25] Xử lý kết quả thanh toán callback/IPN VNPay HMAC-SHA512 (FR-07)` vào `develop`.
  2. Triển khai **`US-26` (Đặt chỗ của tôi, hủy & yêu cầu hoàn cọc `100%/50%/0%`)** và **`US-27` (Email xác nhận & hủy đặt chỗ retry `3` lần)**.

### [2026-12-18 11:56 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-34-us-24-dặt-cọc-tạo-giao-dịch-chuyển-cổng-thanh-toan` | Jira: `MC-34`
- **Mục tiêu phiên:** Triển khai trọn vẹn **`[US-24]` Đặt cọc: tạo giao dịch, chuyển cổng thanh toán** (`FR-07`, `WBS 1.9.3.1`, Sprint 4, `5 SP`: hiển thị tóm tắt đơn & chính sách hủy, bắt buộc khách đồng ý điều khoản; lưu giao dịch gồm mã, số tiền, thời điểm, trạng thái; không lưu số thẻ; chuyển sang cổng VNPay Sandbox).
- **Đã hoàn thành:**
  - **Cấu hình & Schema Back-end:**
    - Bổ sung biến `PAYMENT_PROVIDER`, `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_PAYMENT_URL`, `VNPAY_API_URL`, `VNPAY_RETURN_URL`, `VNPAY_IPN_URL`, `VNPAY_VERSION`, `VNPAY_ORDER_TYPE` và thuộc tính `effective_vnpay_return_url` trong [config.py](../backend/app/core/config.py) & [backend/.env.example](../backend/.env.example) (để trống secret, không đụng `docker-compose.yml` để tránh biến rỗng ghi đè `backend/.env`).
    - Tạo [payment_schemas.py](../backend/app/schemas/payment_schemas.py) với `ConfigDict(extra="forbid")` và validator từ chối mọi trường thẻ thanh toán (`card_number`, `cvv`, `expiry_date`, `pan`, `otp`...) cũng như `amount` từ client (không phản hồi lại giá trị thẻ trong JSON lỗi).
  - **Cổng VNPay Sandbox (Strategy Pattern) & Dịch vụ nghiệp vụ:**
    - Tạo [base.py](../backend/app/services/payment/base.py) (`PaymentGatewayBase` với `create_payment_url()`, `verify_callback()`, `refund_transaction()`, kèm `normalize_client_ip()` và `sanitize_ascii_order_info()`), [vnpay_gateway.py](../backend/app/services/payment/vnpay_gateway.py) (`VNPayGateway` v2.1.0 ký & kiểm chứng `HMAC-SHA512` chuẩn `quote_plus`, nhân `vnp_Amount × 100`, `GMT+7` cho `vnp_CreateDate`/`vnp_ExpireDate`, khóa chặt chỉ cho phép HTTPS `sandbox.vnpayment.vn` và chặn URL tiền thật `pay.vnpay.vn`) và factory [__init__.py](../backend/app/services/payment/__init__.py).
    - Tạo [payment_service.py](../backend/app/services/payment_service.py) và gắn [payments_router.py](../backend/app/api/v1/payments_router.py) vào [router.py](../backend/app/api/v1/router.py):
      - `POST /api/v1/payments/create` (`201 Created`): kiểm tra đồng ý chính sách (`400 POLICY_NOT_ACCEPTED`), kiểm tra cấu hình cổng trước khi ghi DB (`503`), ép quyền chủ đơn (`403` + audit log `rbac_access_denied`), tự hết hạn đơn quá `10p` (`409 RESERVATION_HOLD_EXPIRED`), chặn đơn đã xác nhận/hủy/đã có giao dịch `success` (`409`), tự chốt món & khóa giá `unit_price_locked` nếu chưa gọi `/confirm-preorder` (và giữ nguyên giá/tiền cọc đã chốt khi quản lý đổi giá hoặc `%` cọc sau đó), kiểm tra món còn bán (`409 DISH_UNAVAILABLE_FOR_ORDER`), khóa hàng `Reservation` (`FOR UPDATE` trên PG / `RLock` trên SQLite), lưu `deposit_transactions` (`txn_ref` duy nhất, `amount`, `created_at` `GMT+7`, `status='pending'`, `hmac_verified=False`, không có cột thẻ) và ghi audit log `deposit_transaction_created` (không chứa `vnp_HashSecret` hay `vnp_SecureHash`). Giữ nguyên `reservations.status = 'pending_deposit'` chờ `US-25`.
      - `GET /api/v1/payments/reservations/{reservation_id}/transactions` & `GET /api/v1/payments/transactions/{txn_ref}`: tra cứu giao dịch cho chủ đơn / `staff` / `manager` (`403` + audit log nếu khách khác truy cập).
  - **Front-end:**
    - Tạo [payments.ts](../frontend/src/types/payments.ts) & [paymentsApi.ts](../frontend/src/services/paymentsApi.ts) (gồm `isSafeSandboxRedirectUrl` chỉ cho phép HTTPS `sandbox.vnpayment.vn` và `redirectToPaymentGateway`).
    - Nâng cấp [BookingConfirmPage.tsx](../frontend/src/pages/BookingConfirmPage.tsx) bám sát Figma `04_xac_nhan_va_dat_coc.png`: cập nhật mô tả `VNPay Sandbox`, không có bất kỳ ô nhập thẻ nào, khóa CTA cho mọi trạng thái khác `pending_deposit` và trong lúc đang xử lý/chuyển hướng (tự mở lại khi `pageshow` `persisted` / nút Back), nối nút `Đặt cọc ... →` (chốt món nếu chưa chốt → tạo giao dịch → hiển thị banner mã/số tiền/thời điểm/trạng thái + link dự phòng → chuyển hướng sang `VNPay Sandbox`), hiển thị mục `Giao dịch đặt cọc gần nhất` khi đơn đã có giao dịch trước đó.
    - Tạo [PaymentReturnPage.tsx](../frontend/src/pages/PaymentReturnPage.tsx) và gắn route `/payment/vnpay-return` trong [App.tsx](../frontend/src/App.tsx): đọc trạng thái giao dịch từ server theo `vnp_TxnRef` khi đã đăng nhập, **không bao giờ** tự báo "đặt bàn thành công" chỉ từ `vnp_ResponseCode=00` trên URL (chờ xác thực HMAC-SHA512 ở `US-25`).
  - **Kiểm thử & Tài liệu:** Thêm [test_deposit_payment_create.py](../backend/tests/core/test_deposit_payment_create.py) (`5` bộ test) & mở rộng [BookingConfirmPage.test.tsx](../frontend/src/test/BookingConfirmPage.test.tsx) (`4` bộ test); tick `[x]` `US-24` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dùng `POST /api/v1/payments/create` khớp 100% sơ đồ tuần tự trong [PAYMENT_EMAIL_SMS_RESEARCH.md](PAYMENT_EMAIL_SMS_RESEARCH.md), không tạo Alembic migration mới vì bảng `deposit_transactions` trong `20261126_0001_core_initial_schema.py` đã đủ cột & ràng buộc.
  - Mỗi lần khách bấm thanh toán lại trong thời hạn giữ chỗ `10 phút` sinh một `txn_ref` mới duy nhất (`DEP<id><YYYYMMDDHHMMSS><6hex>`) để tránh lỗi trùng mã giao dịch của VNPay Sandbox; việc xử lý callback/IPN & chống ghi cọc 2 lần idempotent thuộc `US-25`.
  - Tách gọn `US-24` khỏi `US-25`: chỉ cài sẵn `VNPayGateway.verify_callback()` làm helper thuần kiểm tra HMAC, chưa mở endpoint `/api/v1/payments/vnpay/ipn` và chưa chuyển trạng thái đơn sang `confirmed`.
- **Vấn đề / Blocker:** Không có blocker; cần nạp `VNPAY_TMN_CODE` và `VNPAY_HASH_SECRET` thật của nhóm vào `backend/.env` (local) hoặc biến môi trường cloud (Staging) để mở trang thanh toán `sandbox.vnpayment.vn` trực tiếp (thiếu biến API trả `503 PAYMENT_GATEWAY_NOT_CONFIGURED` an toàn, không ghi giao dịch rác). Lưu ý nhánh `MC-34` đang tách nối tiếp trên commit `MC-33` (`7199da8`).
- **Kiểm thử đã chạy:**
  - Back-end `.\.venv\Scripts\python.exe -m pytest tests/core -v`: **`62 passed, 1 skipped`** (`1` test PG16 skipped trên SQLite); sau khi đổi hằng `status.HTTP_422_UNPROCESSABLE_ENTITY` → `422` (loại bỏ cảnh báo deprecation) và bổ sung assertion `DEPOSIT_ALREADY_PAID` + `/openapi.json`, chạy lại `tests/core/test_deposit_payment_create.py -v`: **`5 passed`**. *(Không chạm phân vùng AI nên không chạy `tests/ai`.)*
  - Front-end `npm.cmd run test` (`vitest run`): **`44/44 passed`** (`12/12` file gồm `4/4` test `BookingConfirmPage.test.tsx`).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-34-us-24-dặt-cọc-tạo-giao-dịch-chuyển-cổng-thanh-toan` và mở PR `[MC-34] [US-24] Đặt cọc: tạo giao dịch & chuyển cổng VNPay Sandbox (FR-07)` vào `develop`.
  2. Triển khai **`US-25` (Xử lý callback/IPN VNPay `HMAC-SHA512` idempotent, xử lý trễ & thất bại)** tái sử dụng `VNPayGateway.verify_callback()`.

### [2026-12-17 19:45 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-33-us-23-xem-trạng-thai-ban-theo-ngay-giờ` | Jira: `MC-33`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-33` lên `origin/develop` (`c7d4765` gồm `US-20`, `MC-80`, `MC-82`, `MC-83`) và triển khai trọn vẹn **`[US-23]` Xem trạng thái bàn theo ngày, giờ** (`FR-04`, `WBS 1.9.4.1`, Sprint 4, `3 SP`: hiển thị 5 trạng thái `Trống`, `Đang giữ`, `Đã đặt`, `Đang phục vụ`, `Ngưng sử dụng`, cập nhật theo đơn đặt chỗ, Nhân viên và Quản lý xem được).
- **Đã hoàn thành:**
  - Mở rộng Back-end [table_schemas.py](../backend/app/schemas/table_schemas.py), [table_service.py](../backend/app/services/table_service.py) và [tables_router.py](../backend/app/api/v1/tables_router.py):
    - Bổ sung endpoint **`GET /api/v1/tables/status-map?date=YYYY-MM-DD&time=HH:MM&area_id=`** bảo vệ bằng `require_staff_or_manager` (`401` nếu chưa đăng nhập, `403` + audit log `rbac_access_denied` nếu là `customer`).
    - Tính trạng thái 5 mức theo khung giờ `[start_at, end_at)` (`GMT+7`, đọc động `serving_duration_minutes`, `slot_step_minutes`, `opening_hour`, `closing_hour` từ `business_configs`), ưu tiên `inactive` → `occupied` (`checked_in`) → `booked` (`confirmed`) → `holding` (`pending_deposit` còn hạn) → `available`; tự bỏ qua đơn `pending_deposit` đã quá hạn giữ chỗ và đơn `cancelled`/`completed`/`no_show`/`expired`.
    - Trả kèm bộ đếm 5 trạng thái (`counts`), danh sách 22 khung giờ trong ngày (`time_slots`), số đơn trong ngày của từng bàn (`day_reservation_count`) và tóm tắt đơn hiện tại (`current_reservation`: mã đơn, khách, SĐT, số người, khung giờ, trạng thái/số tiền cọc, thời gian giữ chỗ còn lại, ghi chú).
  - Nâng cấp Front-end [tables.ts](../frontend/src/types/tables.ts), [tablesApi.ts](../frontend/src/services/tablesApi.ts) và [TableFloorMap.tsx](../frontend/src/components/TableFloorMap.tsx) bám sát Figma `07_so_do_ban.png`:
    - Bổ sung bộ lọc **Ngày**, **Khung giờ**, **Khu vực**, nút **`Làm mới`** (kèm `keepPreviousData` chống nháy dropdown và `refetchInterval: 30_000` khi không kéo thả).
    - Tô màu phân biệt 5 trạng thái cho từng bàn & ghế, hiển thị thanh chú giải + bộ đếm bấm để lọc nhanh (`Trống · N`, `Đang giữ · N`, `Đã đặt · N`, `Đang phục vụ · N`, `Ngưng sử dụng · N`).
    - Nâng cấp panel chi tiết bên phải hiển thị mã đơn, tên khách, SĐT, khung giờ, tiền cọc (`Đã nhận ...` / `Chờ cọc ...` + `MM:SS`), ghi chú và liên kết nhanh sang `/ops/reservations` hoặc `/booking?...`; giữ nguyên toàn bộ chức năng kéo thả bố trí cho Quản lý và chế độ chỉ xem cho Nhân viên (`US-14`).
  - Viết kiểm thử tự động tại [test_table_status_map.py](../backend/tests/core/test_table_status_map.py) (`3` bộ test: 5 trạng thái + cập nhật realtime, chồng lấn half-open/validation, RBAC NV/QL/KH) và mở rộng [TableManagementPage.test.tsx](../frontend/src/test/TableManagementPage.test.tsx); tick `[x]` `US-23` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Không áp dụng giới hạn cửa sổ đặt trước `2h–30 ngày` cho `GET /api/v1/tables/status-map` để Nhân viên/Quản lý có thể tra cứu linh hoạt cả bàn đang phục vụ ngay lúc này lẫn lịch sử quá khứ / lịch đặt xa.
  - Giữ nguyên màu trạng thái 5 mức khi chọn bàn (chỉ nhấn mạnh viền + `ring`) thay vì đổi nền sang xanh đậm để tránh nhầm lẫn bàn `Trống` đang chọn với bàn `Đang phục vụ`.
- **Vấn đề / Blocker:**
  - Không có blocker trong phân vùng Core; khi chạy `pytest` trên Windows local có `1` test AI có sẵn (`tests/ai/test_staging_ollama_and_fallback.py`) báo CRLF trên `ollama/scripts/init_ollama.sh` do `git core.autocrlf` Windows (không sửa vì thuộc phân vùng AI Dev; trên Ubuntu CI file giữ LF).
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`167 passed, 1 skipped, 1 failed (Windows CRLF ở file AI)`** — toàn bộ **`57/57` test Core** (gồm `3/3` test mới `US-23`) đạt 100%; `1` test PG16 skipped trên SQLite.
  - Front-end `npm.cmd run test` (`vitest run`): **`42/42 passed`** (`12/12` file test gồm `4/4` test `TableManagementPage.test.tsx`).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-33-us-23-xem-trạng-thai-ban-theo-ngay-giờ` và mở PR `[MC-33] [US-23] Xem trạng thái bàn 5 mức theo ngày, giờ trên sơ đồ trực quan (FR-04)` vào `develop`.
  2. Triển khai **`US-24` & `US-25` (Đặt cọc VNPay Sandbox & xử lý callback HMAC-SHA512 idempotent)**.

### [2026-12-17 14:06 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | Nhánh: `feature/MC-83-chat-api-staging-and-web-chatbox` | Jira: `MC-83` (`WBS 1.9.5.2`)
- **Mục tiêu phiên:** Hoàn tất **`WBS 1.9.5.2`: Hoàn thiện REST API `/api/v1/chat/*` (`sessions`, `messages`, `feedback`) & nối với Staging**, đồng thời xây dựng **Web Chatbox (`ChatWidget`)** gắn lên giao diện khách để PO/BA test trực tiếp.
- **Đã hoàn thành:**
  - **Back-end (`/api/v1/chat/*`):** Cập nhật [schemas.py](../backend/app/ai/schemas.py) & [chat_router.py](../backend/app/api/v1/chat_router.py) bổ sung `GET /api/v1/chat/sessions/{session_id}`, `GET /api/v1/chat/sessions/{session_id}/messages` (khôi phục lịch sử đã che PII kèm `dish_cards[]`, `booking_prefill_url`, `feedback`), `POST /api/v1/chat/messages/{message_id}/feedback` (`helpful`/`unhelpful` + `note` tự che PII, kiểm tra hợp lệ `404`/`400`), kiểm tra hết hạn phiên `410 SESSION_EXPIRED`, xác thực Bearer JWT tùy chọn (không bao giờ trả `401` làm văng khách vãng lai), và giới hạn tần suất `SlidingWindowRateLimiter` (`429 RATE_LIMITED`).
  - **Kiểm chứng Staging:** Tạo [verify_chat_api_staging.py](../ollama/scripts/verify_chat_api_staging.py) kiểm tra E2E 7 bước (`/health` -> `POST /sessions` -> `GET /sessions/{id}` -> menu `dish_cards[]` -> booking `/booking?...` -> `POST /feedback` -> `GET /sessions/{id}/messages`).
  - **Front-end Web Chatbox (`ChatWidget`):** Tạo [chat.ts](../frontend/src/types/chat.ts), [chatApi.ts](../frontend/src/services/chatApi.ts) (`timeout: 60000ms` cho Ollama CPU), [ChatWidget.tsx](../frontend/src/components/ChatWidget.tsx) gắn vào [CustomerLayout.tsx](../frontend/src/layouts/CustomerLayout.tsx). Hỗ trợ gợi ý câu hỏi nhanh cho BA, lưu `session_id` qua chuyển trang/reload, hiển thị thẻ món (`+ Thêm vào đơn` đồng bộ `localStorage` `emenu_draft_dishes_v1` với `MenuPage`), link `/booking?...`, nút đánh giá `Hữu ích` / `Không hữu ích`, và banner chế độ dự phòng khi `is_fallback: true`.
  - **Kiểm thử & Tài liệu:** Thêm [test_chat_api_full_lifecycle.py](../backend/tests/ai/test_chat_api_full_lifecycle.py) (`5` test) & [ChatWidget.test.tsx](../frontend/src/test/ChatWidget.test.tsx) (`4` test); cập nhật [ROADMAP.md](ROADMAP.md), [SESSION_LOG.md](SESSION_LOG.md) và [HUONG_DAN_CHAY_OLLAMA.txt](../ollama/HUONG_DAN_CHAY_OLLAMA.txt).
- **Quyết định chốt:**
  - Dùng xác thực Bearer JWT **tùy chọn** trên `/api/v1/chat/*` để không kích hoạt interceptor `401` logout của Front-end, đồng thời tự gắn `user_id` nếu khách đã đăng nhập (hỗ trợ che tên tài khoản trong `PIIMasker` và nhận diện `is_authenticated` khi đặt bàn qua chat).
  - Gắn `ChatWidget` ở [CustomerLayout.tsx](../frontend/src/layouts/CustomerLayout.tsx) và nạp lười (`lazy`) khi bấm mở để bảo toàn Zero File-Overlap với `Dev Fullstack` và không ảnh hưởng các trang/test hiện có.
- **Vấn đề / Blocker:** Không có; nhánh sẵn sàng để AI Dev push & mở PR vào `develop`.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`165 passed, 1 skipped`** (`111` test AI + `54` test Core passed; `1` test PG-only skipped trên SQLite).
  - Front-end `npm.cmd test` (`vitest run`): **`12/12 files, 41/41 tests passed`** (gồm `4/4` test mới trong [ChatWidget.test.tsx](../frontend/src/test/ChatWidget.test.tsx)).
  - Front-end `npm.cmd run build` (`tsc -b && vite build`): **đạt (`0` lỗi)**.
- **Bước tiếp theo:**
  1. AI Dev push nhánh (hoặc đổi tên nhánh nếu mã Jira khác `MC-83`) & mở PR vào `develop`.
  2. BA test trực tiếp Web Chatbox trên trình duyệt (`http://localhost:5173` hoặc URL Staging sau khi `US-28` deploy) và chạy `verify_chat_api_staging.py`.

### [2026-12-17 13:42 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | Nhánh: `feature/MC-82-docker-compose-ollama-staging-fallback` | Jira: `MC-82` (`WBS 1.9.5.1`)
- **Mục tiêu phiên:** Đồng bộ toàn bộ code web mới từ `main`/`develop` (Sprint 3 Dev Fullstack & `MC-80` PM) không đụng code AI cũ, và hoàn tất **`WBS 1.9.5.1`: Đóng gói `docker-compose.ollama.yml` lên Staging & Fallback `is_fallback: true` khi Ollama lỗi**.
- **Đã hoàn thành:**
  - Đồng bộ `main` (`2a1fd33`) & `develop` (`526461d`) sạch sẽ (`0` thay đổi ngoài ý muốn ở phân vùng `ollama/`, `backend/app/ai/`, `chat_router.py`).
  - Tạo [docker-compose.ollama.yml](../docker-compose.ollama.yml) (dịch vụ `ollama` dùng `ollama/ollama`, `TZ=Asia/Ho_Chi_Minh`, volume `emenu_ollama_models`, `mem_limit`, `healthcheck`, nối mạng `emenu_network` chung với `docker-compose.yml`, kèm `ollama-init` chạy script CRLF-safe tự pull `gemma3:4b` & warm-up).
  - Bổ sung [init_ollama.sh](../ollama/scripts/init_ollama.sh), [.env.ollama.example](../ollama/.env.ollama.example), [verify_staging_fallback.py](../ollama/scripts/verify_staging_fallback.py) và mục Staging + test ngắt Ollama trong [HUONG_DAN_CHAY_OLLAMA.txt](../ollama/HUONG_DAN_CHAY_OLLAMA.txt).
  - Nâng cấp [config.py](../backend/app/ai/config.py) (`OLLAMA_ENABLED`, `OLLAMA_CONNECT_TIMEOUT_SECONDS`, `OLLAMA_MAX_RETRIES`, `OLLAMA_CIRCUIT_BREAKER_*`), [ollama_client.py](../backend/app/ai/ollama_client.py) (`OllamaCircuitBreaker`, `OllamaSafeChatResult`, retry lỗi mạng/`502`–`504`, `warmup()`, `chat_with_fallback()`), [schemas.py](../backend/app/ai/schemas.py) (`fallback_reason`), [__init__.py](../backend/app/ai/__init__.py) và [chat_router.py](../backend/app/api/v1/chat_router.py).
  - Viết bộ test [test_staging_ollama_and_fallback.py](../backend/tests/ai/test_staging_ollama_and_fallback.py) kiểm chứng YAML Compose, `OllamaClient` offline/timeout/retry/empty/`OLLAMA_ENABLED=false`/circuit breaker, và E2E `/api/v1/chat/*` khi ngắt Ollama; tick `[x]` `1.9.5.1` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Giữ `docker-compose.ollama.yml` không khai báo đè service `backend` để chạy độc lập (`-f docker-compose.ollama.yml`) lẫn ghép cùng `docker-compose.yml` (`-f docker-compose.yml -f docker-compose.ollama.yml`) đều hợp lệ, bảo toàn Zero File-Overlap với `Dev Fullstack`.
  - Kích hoạt Circuit Breaker + Connect Timeout ngắn (`3.0s`) + cờ `OLLAMA_ENABLED` để Staging Free Tier (`0đ`) không bị treo request khi chưa bật hoặc khi ngắt container Ollama, luôn trả `HTTP 200` + `is_fallback: true` + `fallback_reason` rõ ràng.
- **Vấn đề / Blocker:**
  - Không có blocker; cần AI Dev push nhánh & gán đúng mã Jira task `1.9.5.1` trước khi mở PR vào `develop`.
- **Kiểm thử đã chạy:**
  - `docker compose -f docker-compose.ollama.yml config --quiet` & `docker compose -f docker-compose.yml -f docker-compose.ollama.yml config --quiet`: **đạt (`exit 0`)**.
  - Back-end `pytest -v`: **`160 passed, 1 skipped`** (`106` test AI + `54` test Core passed, `1` test PG-only skipped trên SQLite).
- **Bước tiếp theo:**
  1. AI Dev kiểm tra mã Jira của task `1.9.5.1`, push nhánh lên GitHub & mở PR vào `develop`.
  2. Triển khai `1.9.5.2`: Hoàn thiện REST API `/api/v1/chat/*` (`sessions`, `messages`, `feedback`) nối Staging.

### [2026-12-16 08:46 GMT+7] — Antigravity AI + PM/SM (Trần Hoàng Phúc) | Nhánh: `docs/MC-80-quy-trinh-cr-ccb-staging-va-lich-uat` | Jira: `MC-80`
- **Mục tiêu phiên:** Hoàn thiện task PM Sprint 4 **`MC-80`** (`WBS 1.9.1.1–3, 1.9.3.3, 1.9.4.3`, `EP-09`): Thiết lập quy trình `CR/CCB`, chuẩn bị mẫu phiếu CR trên GitHub, lập checklist kiểm soát Staging (`Free Tier 0đ`) và chốt lịch **UAT Tuần 8** với Nhà hàng Ẩm thực Vườn Phố.
- **Đã hoàn thành:**
  - Tạo [CHANGE_CONTROL_CR_CCB.md](CHANGE_CONTROL_CR_CCB.md): cơ cấu CCB 2 cấp (Nội bộ SLA `≤ 24h`, Mở rộng GVHD/Nhà hàng SLA `≤ 48h`), quy trình 5 bước, mẫu phiếu CR và Sổ theo dõi CR (`CR-01` chuyển Free Tier `0đ`, `CR-02` chốt lịch UAT Tuần 8).
  - Tạo mẫu GitHub Issue Template [.github/ISSUE_TEMPLATE/change_request.md](../.github/ISSUE_TEMPLATE/change_request.md) gắn mã Jira `MC`.
  - Tạo [STAGING_AND_UAT_PLAN.md](STAGING_AND_UAT_PLAN.md): bảng kiến trúc Staging **Free Tier `0đ`** (chờ `US-28` deploy), checklist 7 hạng mục sẵn sàng Staging (`HTTPS`, PG16 `btree_gist`, env vars VNPay Sandbox/Brevo, fallback Ollama) và lịch **UAT Tuần 8** chi tiết (`04/01` hồi quy, `05–06/01` chạy UAT tại Vườn Phố, `07/01` sửa lỗi & re-test, `08/01` ký biên bản & bàn giao `v1.0`, `10/01` bảo vệ/Go-live).
  - Cập nhật [RISK_REGISTER.md](RISK_REGISTER.md) (`v1.2`), [ROADMAP.md](ROADMAP.md) (mở Sprint 4 `Đang thực hiện`, tick `[x]` `MC-80`) và [SESSION_LOG.md](SESSION_LOG.md).
- **Quyết định chốt:** Duy trì 100% **Free Tier `0đ`** (`CR-01`), chưa thuê VPS trả phí; cố định lịch UAT Tuần 8 **`05–08/01/2027`** (`CR-02`).
- **Vấn đề / Blocker:** Môi trường Staging chưa được deploy (chờ `US-28` & `1.9.5.1` của Sprint 4); `origin/main` chưa gắn tag `v0.1`.
- **Kiểm thử đã chạy:** Rà soát đối chiếu đồng bộ nội dung giữa `CHANGE_CONTROL_CR_CCB.md`, `STAGING_AND_UAT_PLAN.md`, `RISK_REGISTER.md`, `ROADMAP.md` và `SESSION_LOG.md` (chỉ chỉnh tài liệu & `.github/ISSUE_TEMPLATE/`, không đụng codebase).
- **Bước tiếp theo:** Review & merge PR `MC-80` vào `develop`; theo dõi triển khai `US-23..US-28` và kiểm tra trực tiếp URL Staging ngay khi `US-28` deploy.

### [2026-12-13 19:05 GMT+7] — Antigravity AI + PM/SM (Trần Hoàng Phúc) | Nhánh: `feature/MC-30-...` & `docs/MC-76-...` | Jira: `MC-30`, `MC-76`
- **Mục tiêu phiên:** Hoàn thiện 2 hạng mục PM chốt Sprint 3 & Mốc `M3` (`Tag v0.1`) tách biệt hoàn toàn theo nguyên tắc Zero File-Overlap: (1) Triển khai trọn vẹn **`[US-20]` Cấu hình tham số nghiệp vụ động (`MC-30`)** trên `backend/` & `frontend/`; (2) Lập hồ sơ **`MC-76` (`WBS 1.7.1.1–1.7.1.3`)** gồm Burndown Sprint 3, EVM Ngày 28, tệp tiến độ MS Project `M3`, kiểm tra điều kiện `M3`, rà soát Sổ rủi ro `v1.1` và biên bản sẵn sàng **VNPay Sandbox**.
- **Đã hoàn thành:**
  - **PR #52 (`MC-30` — `[US-20]` Cấu hình tham số nghiệp vụ động):**
    - Back-end: thêm [config_schemas.py](../backend/app/schemas/config_schemas.py), [config_service.py](../backend/app/services/config_service.py), [configs_router.py](../backend/app/api/v1/configs_router.py), gắn vào [router.py](../backend/app/api/v1/router.py) (19 tham số chuẩn `US20_BUSINESS_CONFIG_CONFIRMATION.md`, giữ nguyên `seed_core.py` 15 khóa). Hỗ trợ `GET /api/v1/configs/public`, `GET/PUT /api/v1/configs`, `POST /api/v1/configs/reset-defaults`, `GET /api/v1/configs/audit-logs`; ép `require_manager` (`403` + log `rbac_access_denied`), validate miền & chéo, ghi audit log `old_value`/`new_value`, chứng minh bất biến không hồi tố (*non-retroactive*) cho đơn đặt cũ.
    - Front-end: thêm [configs.ts](../frontend/src/types/configs.ts), [configsApi.ts](../frontend/src/services/configsApi.ts), [BusinessConfigPage.tsx](../frontend/src/pages/BusinessConfigPage.tsx) gắn `/ops/settings` trong [App.tsx](../frontend/src/App.tsx) (cảnh báo không hồi tố, 4 nhóm cấu hình, validate chéo, khôi phục mặc định SRS 2 bước & bảng lịch sử `GMT+7`).
  - **PR `MC-76` (Hồ sơ QLDA Mốc `M3` — `docs/`):**
    - Tạo [MILESTONE_M3_EVM_REPORT.md](MILESTONE_M3_EVM_REPORT.md): tổng hợp Velocity/Burndown Sprint 3 (`29/29 SP` sau PR `#52`, lũy kế `86/202 SP = 42,57%`), EVM Ngày 28 theo bộ số Free Tier `0đ` (`BAC = 62,00 Tr`, `I₀ = 68,20 Tr`, `PV = EV = 31,00 Tr`, `AC = 32,60 Tr`, **`SPI = 1,000`**, **`CPI = 0,951`**, `EAC = 65,20 Tr ≤ 68,20 Tr`), checklist 10 tiêu chí `M3`, biên bản **VNPay Sandbox** đã đăng ký sẵn sàng S4 và hướng dẫn gắn `tag v0.1`.
    - Sinh [MS_PROJECT_PROGRESS_M3.xml](MS_PROJECT_PROGRESS_M3.xml) từ `MS_PROJECT_BASELINE_M2.xml` (`CurrentDate`/`StatusDate = 13/12/2026`, `UID 2..77` = `100%`, tổng dự án = `50%`).
    - Cập nhật [RISK_REGISTER.md](RISK_REGISTER.md) (`v1.1`), [PAYMENT_EMAIL_SMS_RESEARCH.md](PAYMENT_EMAIL_SMS_RESEARCH.md), [US20_BUSINESS_CONFIG_CONFIRMATION.md](testcases/US20_BUSINESS_CONFIG_CONFIRMATION.md), [ROADMAP.md](ROADMAP.md) và [SESSION_LOG.md](SESSION_LOG.md).
- **Quyết định chốt:**
  - Tách riêng 2 PR (`MC-30` chạm `backend/`+`frontend/` và `MC-76` chạm `docs/`) từ `origin/develop` (`ef1c1ab`) để merge độc lập không xung đột và giữ nguyên `seed_core.py` (`15` khóa) tương thích `test_seed_core_us16.py`.
  - Đồng bộ EVM cuối Sprint 3 theo bộ số Free Tier `0đ` (`BAC = 62,00 Tr`, dự phòng `6,20 Tr`, `I₀ = 68,20 Tr`) khớp Báo cáo QLDA 40 trang.
- **Vấn đề / Blocker:** Không có; chờ merge 2 PR vào `develop` → Release PR `develop → main` → gắn `tag v0.1`.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v` (`MC-30`): **`155 passed, 1 skipped`** (gồm `5/5` test mới trong [test_business_configs.py](../backend/tests/core/test_business_configs.py); `1` test PG16 chạy trên CI).
  - Front-end (`MC-30`): `npm.cmd test` (`vitest run`) **`37/37 passed`** (`11/11` file gồm [BusinessConfigPage.test.tsx](../frontend/src/test/BusinessConfigPage.test.tsx)); `npm.cmd run build` (`tsc -b && vite build`) **thành công (`0` lỗi)**.
  - XML `MC-76`: `ET.parse("docs/MS_PROJECT_PROGRESS_M3.xml")` → **PASS** (`76` task `UID 2..77` đạt `100%`, gốc `50%`, `UID 78..164` = `0%`, sạch namespace).
- **Bước tiếp theo:**
  1. Review & Approve **PR `#52` (`MC-30`)** + **PR `MC-76`** khi CI xanh, merge vào `develop`.
  2. Mở & merge Release PR `develop → main`, sau đó chạy `git tag -a v0.1 ...` & `git push origin v0.1` để chính thức đóng Mốc `M3` và mở **Sprint 4 (`14/12 – 20/12/2026`)**.

### [2026-12-13 14:52 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-32-us-22-chốt-mon-gia-chốt-tinh-tiền-cọc` | Jira: `MC-32`
- **Mục tiêu phiên:** Triển khai **`[US-22]` Chốt món, giá chốt, tính tiền cọc** (`FR-06`, `WBS 1.7.4.1, 1.7.4.2`, Sprint 3, `3 SP`: lưu giá chốt `unit_price_locked` tại thời điểm xác nhận, tính tổng & tiền cọc theo cấu hình, cho phép không đặt món vẫn tạo đơn cọc theo quy tắc đầu khách, và hiển thị đầy đủ chính sách hủy trước khi cọc) — hoàn tất **100% khối lượng Dev Fullstack Sprint 3 (`26/26 SP`)**.
- **Đã hoàn thành:**
  - Mở rộng Back-end [reservation_schemas.py](../backend/app/schemas/reservation_schemas.py), [reservation_service.py](../backend/app/services/reservation_service.py) và [reservations_router.py](../backend/app/api/v1/reservations_router.py):
    - `GET /api/v1/reservations/{id}/summary`: trả về `ReservationPreDepositSummaryResponse` gồm thông tin bàn/giờ/khách, danh sách món với giá chốt `unit_price_locked`, `total_food_amount`, `deposit_rule_type` (`percentage_of_food` hoặc `min_per_guest`), `deposit_required` theo cấu hình `business_configs` và `cancellation_policy` 3 mốc hoàn cọc (`>= 24h` 100%, `2h–<24h` 50%, `< 2h`/no-show 0%).
    - `POST /api/v1/reservations/{id}/confirm-preorder`: kiểm tra còn hạn giữ & hạn chót `2 giờ`, kiểm tra tình trạng từng món (chặn `409 DISH_UNAVAILABLE_FOR_ORDER` nếu có món vừa chuyển hết/ngừng bán), khóa bất biến `unit_price_locked` tại lần chốt đầu (đổi giá thực đơn sau đó không ảnh hưởng đơn đã chốt — `TC-S3-29`), tính cọc `30%` khi có món (`550.000 → 165.000 VNĐ`, `TC-S3-30`) hoặc `50.000 VNĐ × số khách` khi không đặt món (`4 khách → 200.000 VNĐ`, `TC-S3-31`) và ghi audit log `reservation_preorder_confirmed`.
  - Xây dựng Front-end trang bước 03 [BookingConfirmPage.tsx](../frontend/src/pages/BookingConfirmPage.tsx) bám sát Figma `04_xac_nhan_va_dat_coc.png` và gắn route `/booking/:reservationId/confirm` trong [App.tsx](../frontend/src/App.tsx):
    - Hiển thị đồng hồ đếm ngược giữ bàn, thông tin liên hệ (che một phần SĐT), phương thức Sandbox, bảng 3 mốc chính sách hủy & hoàn cọc, danh sách món giá chốt (hoặc thông báo hợp lệ khi không đặt món), ô nổi bật **`Đặt cọc hôm nay`**, checkbox bắt buộc đồng ý chính sách và nút **`Đặt cọc ... →`**.
    - Nối luồng trực tiếp từ [MenuPage.tsx](../frontend/src/pages/MenuPage.tsx) (**`Xác nhận món & tiếp tục →`**) và [HoldCountdownBanner.tsx](../frontend/src/components/HoldCountdownBanner.tsx) (**`Đặt cọc ngay`** cho khách bỏ qua bước chọn món).
  - Viết bộ kiểm thử tự động phủ `TC-S3-29`..`TC-S3-32` tại [test_reservation_preorder_confirm.py](../backend/tests/core/test_reservation_preorder_confirm.py) & [BookingConfirmPage.test.tsx](../frontend/src/test/BookingConfirmPage.test.tsx); tick `[x]` `US-22` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Khóa bất biến `unit_price_locked` & `deposit_required` qua dấu mốc audit log `reservation_preorder_confirmed` để đảm bảo nguyên tắc không hồi tố (*non-retroactive*) khi Quản lý đổi giá món (`FR-03`) hoặc đổi tham số (`US-20`) sau khi khách đã chốt đơn.
- **Vấn đề / Blocker:**
  - Không có blocker; nhánh `MC-32` tách nối tiếp trên `MC-31` (`cafc647`).
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`150 passed, 1 skipped`** (`101` test AI + `49` test Core gồm `3` bộ test `US-22`; `1` test PG16 chạy tự động trên CI).
  - Front-end `npm test` (`vitest run`): **`35/35 passed`** (`10/10` file test gồm `BookingConfirmPage.test.tsx`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-32-us-22-chốt-mon-gia-chốt-tinh-tiền-cọc` và mở PR `[MC-32] [US-22] Chốt món, lưu giá chốt unit_price_locked, tính tiền cọc & chính sách hủy (FR-06)` vào `develop`.
  2. Nghiệm thu Mốc `M3` (`Tag v0.1`) và triển khai Sprint 4 (`US-23`..`US-28`: Đặt cọc Sandbox HMAC, Hủy/Hoàn cọc & Staging).

### [2026-12-13 14:10 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-31-us-21-giỏ-mon-dặt-trước` | Jira: `MC-31`
- **Mục tiêu phiên:** Triển khai trọn vẹn **`[US-21]` Giỏ món đặt trước** (`FR-06`, `WBS 1.7.4.1`, Sprint 3, `5 SP`: thêm/sửa/xóa món SL `1–20` kèm ghi chú từng món gắn với đơn đặt bàn; chặn món `Tạm hết`/`Ngừng bán`; khóa sửa trước hạn chót `2 giờ` so với giờ hẹn; tạm tính cập nhật tức thì).
- **Đã hoàn thành:**
  - Mở rộng Back-end [reservation_schemas.py](../backend/app/schemas/reservation_schemas.py), [reservation_service.py](../backend/app/services/reservation_service.py) và [reservations_router.py](../backend/app/api/v1/reservations_router.py):
    - Cung cấp 4 endpoint `/api/v1/reservations/{reservation_id}/items` (`GET`, `POST`, `PATCH /{item_id}`, `DELETE /{item_id}`) yêu cầu JWT và kiểm soát quyền chủ đơn / `staff` / `manager` (`403` + log `rbac_access_denied` nếu truy cập đơn người khác).
    - Kiểm tra động từ `business_configs`: số lượng `1–20` (`max_quantity_per_dish`), chặn món `out_of_stock` / `discontinued` / đã xóa mềm với `409 DISH_UNAVAILABLE_FOR_ORDER`, khóa thêm/sửa/xóa khi còn `< 2 giờ` trước `start_at` (`preorder_edit_cutoff_hours`, trả `409 PREORDER_EDIT_CUTOFF_PASSED`) hoặc khi đơn hết hạn giữ chỗ (`409 RESERVATION_HOLD_EXPIRED`).
    - Tính lại tức thì `subtotal_vnd` (`total_food_amount`), `deposit_required` (`30%` khi có món hoặc `50.000 VNĐ × guests` khi chưa có món), `deposit_difference` và ghi audit log `reservation_items_updated`.
  - Tích hợp Front-end [reservations.ts](../frontend/src/types/reservations.ts), [reservationsApi.ts](../frontend/src/services/reservationsApi.ts), [DishCard.tsx](../frontend/src/components/DishCard.tsx), [HoldCountdownBanner.tsx](../frontend/src/components/HoldCountdownBanner.tsx), [BookingPage.tsx](../frontend/src/pages/BookingPage.tsx) và [MenuPage.tsx](../frontend/src/pages/MenuPage.tsx):
    - Nối trực tiếp luồng từ thẻ giữ bàn sang `/menu?reservation_id={id}` (và tự động gắn vào đơn `pending_deposit` đang giữ chỗ nếu khách đã đăng nhập vào `/menu`).
    - Bám sát Figma `02_thuc_don_va_dat_mon.png`: hiển thị pill đếm ngược **`GIỮ BÀN CÒN MM:SS`**, tóm tắt bàn/giờ/số khách/mã đơn, thao tác tăng/giảm SL `1–20`, xóa món, nhập/lưu ghi chú từng món ngay trong giỏ và modal chi tiết món, cập nhật `Tạm tính` & `Đặt cọc dự kiến` tức thì, và khóa UI kèm cảnh báo rõ khi quá hạn chót `2 giờ`.
    - Giữ nguyên hoàn toàn trải nghiệm xem thực đơn & khay nháp cho khách vãng lai (`US-09`/`US-10`).
  - Viết kiểm thử tự động phủ `TC-S3-24`..`TC-S3-28` tại [test_reservation_cart.py](../backend/tests/core/test_reservation_cart.py) & [MenuPage.test.tsx](../frontend/src/test/MenuPage.test.tsx); tick `[x]` `US-21` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Gắn `unit_price_locked = dish.price` ngay khi thêm món mới vào `reservation_items` (khớp ràng buộc `unit_price_locked > 0` của DB), đồng thời giữ nguyên giá đã chốt của món cũ khi khách sửa đơn `confirmed` trước `2 giờ` (`US-22` sẽ bổ sung bước xác nhận chốt đơn & hiển thị chính sách hủy/hoàn cọc).
- **Vấn đề / Blocker:**
  - Không có blocker; nhánh đã đồng bộ sạch theo `origin/develop` (`f7cc018`).
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`147 passed, 1 skipped`** (`101` test AI + `46` test Core gồm `4` bộ test `US-21` giỏ món đặt trước; `1` test PG16 chạy tự động trên CI).
  - Front-end `npm test` (`vitest run`): **`33/33 passed`** (`9/9` file test gồm `5` test `MenuPage.test.tsx`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-31-us-21-giỏ-mon-dặt-trước` và mở PR `[MC-31] [US-21] Giỏ món đặt trước gắn đơn đặt bàn (SL 1-20, ghi chú, chặn hết món, hạn 2h — FR-06)` vào `develop`.
  2. Triển khai **`US-22` (Chốt món, giá chốt `unit_price_locked`, tính tiền cọc & chính sách hủy)**.

### [2026-12-13 13:50 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-29-us-19-giao-diện-dặt-ban` | Jira: `MC-29`
- **Mục tiêu phiên:** Hoàn thiện **`[US-19]` Giao diện đặt bàn** (`FR-05`, `WBS 1.7.3.3`, Sprint 3, `5 SP`: form nhập ngày, giờ, số khách, khu vực, ghi chú dễ dùng; hiển thị khung giờ còn bàn & thông báo lỗi rõ ràng; hiển thị đếm ngược thời gian giữ chỗ và tối ưu trải nghiệm trên điện thoại theo Figma `03_dat_ban.png` & `08_dat_ban_dien_thoai.png`).
- **Đã hoàn thành:**
  - Tạo component tái sử dụng [HoldCountdownBanner.tsx](../frontend/src/components/HoldCountdownBanner.tsx) (`variant="banner"` nổi bật trên đầu trang + `variant="card"` trong cột tóm tắt): đồng hồ đếm ngược thời gian thực `MM:SS`, thanh tiến trình cạn dần theo thời gian giữ bàn `10 phút`, cảnh báo khẩn khi còn `<= 2 phút`, tự động chuyển trạng thái **`Hết hạn`** kèm nút **`Đặt lại bàn mới`** khi chạm `00:00`.
  - Nâng cấp toàn diện [BookingPage.tsx](../frontend/src/pages/BookingPage.tsx) bám sát Figma Desktop (`03_dat_ban.png`) & Mobile (`08_dat_ban_dien_thoai.png`) và bộ test BA `TC-S3-16`..`TC-S3-19`:
    - Tự động căn dải 7 ngày khớp ngày pre-fill từ URL (`/booking?date=&time=&guests=&area_id=&note=`) và bảo toàn đủ cả ghi chú khi chuyển qua `/login?next=...`.
    - Bổ sung chọn nhanh số khách (`2/4/6/8 người`), lọc khung giờ theo buổi (`Tất cả` / `Trưa` / `Chiều` / `Tối`), chú giải trạng thái (`Còn bàn`, `Đang chọn`, `Đã hết chỗ`), chip gợi ý ghi chú nhanh (`Sinh nhật`, `Cần ghế trẻ em`, `Vị trí yên tĩnh`...), bộ đếm ký tự `/500` và hiển thị tóm tắt lời nhắn + tiền cọc dự kiến (`VNĐ`) ngay trong hộp tóm tắt bên phải.
    - Bổ sung kiểm tra đầu vào rõ ràng bằng tiếng Việt (khi gửi ở khung giờ `Hết bàn`, ghi chú `> 500` ký tự, lỗi API có nút **`Thử tải lại`**) và tự động khôi phục đơn `pending_deposit` đang giữ chỗ qua `GET /api/v1/reservations/me?status=pending_deposit` khi người dùng tải lại trang.
    - Tối ưu Responsive Mobile (`375×812`, `0px` tràn ngang `overflow-x-clip`): thanh bước gọn `01 CHỌN BÀN / 02 CHỌN MÓN / 03 CỌC`, nút bấm đạt chuẩn cảm ứng (`>= 44px`), và thanh ghim đáy màn hình (`mobile-sticky-booking-bar`) hiển thị tóm tắt bàn/đồng hồ đếm ngược cùng nút CTA thao tác nhanh bằng 1 ngón tay.
  - Bổ sung kiểm thử UI cho `US-19` tại [BookingPage.test.tsx](../frontend/src/test/BookingPage.test.tsx) (`8` test phủ `US-17`, `US-18` và `US-19`: quick note, summary preview, period tabs, validation error, restore active hold & mobile bar) và tick `[x]` `US-19` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Tách [HoldCountdownBanner.tsx](../frontend/src/components/HoldCountdownBanner.tsx) thành component độc lập để tái sử dụng liền mạch ở bước chọn món (`US-21`) và bước xác nhận đặt cọc (`US-22`/`US-24`).
- **Vấn đề / Blocker:**
  - Không có blocker; nhánh đã đồng bộ sạch theo `origin/develop` (`17ff48b`).
- **Kiểm thử đã chạy:**
  - Front-end `npm test` (`vitest run`): **`31/31 passed`** (`9/9` file test gồm `8` test `BookingPage.test.tsx`).
  - Front-end `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-29-us-19-giao-diện-dặt-ban` và mở PR `[MC-29] [US-19] Hoàn thiện giao diện đặt bàn Desktop/Mobile, đếm ngược giữ chỗ và validation lỗi (FR-05)` vào `develop`.
  2. Triển khai **`US-21` (Giỏ món đặt trước)** và **`US-22` (Chốt món, giá chốt & tính tiền cọc)**.

### [2026-12-13 13:33 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-28-us-18-giữ-chỗ-tạm-thời-chống-trung-ban` | Jira: `MC-28`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-28` lên `origin/develop` (`84f88c2` gồm `MC-77` và `MC-78`) và triển khai trọn vẹn **`[US-18]` Giữ chỗ tạm thời, chống trùng bàn** (`FR-05`, `WBS 1.7.3.2`, Sprint 3, `8 SP`: tạo đơn `Chờ cọc` giữ bàn `10 phút`, hai/nhiều yêu cầu đồng thời chỉ `1` thành công có Concurrent Test, hết hạn tự chuyển `Hết hạn` & giải phóng bàn).
- **Đã hoàn thành:**
  - Xây dựng Back-end [reservation_schemas.py](../backend/app/schemas/reservation_schemas.py), [reservation_service.py](../backend/app/services/reservation_service.py), [reservations_router.py](../backend/app/api/v1/reservations_router.py) và gắn vào [router.py](../backend/app/api/v1/router.py):
    - `POST /api/v1/reservations` (`201 Created`, yêu cầu đăng nhập JWT): validate đầy đủ khung giờ bước `30p`, lượt `90p`, cửa sổ `2h–30 ngày` (`GMT+7`), sức chứa và trạng thái bàn; khóa bàn trong cùng transaction (`SELECT ... FOR UPDATE` trên PostgreSQL theo thứ tự `id ASC` chống deadlock, kèm `RLock` riêng cho dialect SQLite local), tự động chuyển các đơn giữ chỗ quá hạn trên bàn đó sang `expired` trước khi chèn; tạo đơn `pending_deposit` (`Chờ cọc`) có `hold_expires_at = created_at + temp_hold_minutes` (mặc định `10p`), tính `deposit_required = guests * deposit_min_per_guest_vnd` và ghi audit log `reservation_hold_created`.
    - Bắt `IntegrityError` (`ex_reservations_no_overlapping_table_slot` / SQLSTATE `23P01`) và xung đột overlap → trả `409 Conflict` (`TABLE_SLOT_CONFLICT`) kèm gợi ý bàn trống khác cùng giờ (`alternative_tables`), khu vực khác (`alternative_areas`) và khung giờ gần nhất (`nearby_time_slots`).
    - Cung cấp `GET /api/v1/reservations/{id}` (tự hết hạn nếu quá giờ; ép RBAC chủ đơn / `staff` / `manager`, vi phạm trả `403` + ghi `rbac_access_denied`), `GET /api/v1/reservations/me` và `POST /api/v1/reservations/expire-holds` (`require_staff_or_manager`).
  - Xây dựng tác vụ nền APScheduler [scheduler.py](../backend/app/core/scheduler.py) (`create_background_scheduler`, `run_hold_expiration_job` chạy định kỳ mỗi `30 giây`, dùng `SKIP LOCKED` trên PostgreSQL) và gắn vào FastAPI `lifespan` trong [main.py](../backend/app/main.py); bổ sung `PRAGMA busy_timeout=10000` cho SQLite trong [database.py](../backend/app/core/database.py).
  - Tích hợp Front-end [reservations.ts](../frontend/src/types/reservations.ts), [reservationsApi.ts](../frontend/src/services/reservationsApi.ts) và nâng cấp [BookingPage.tsx](../frontend/src/pages/BookingPage.tsx): bảo toàn tham số đặt bàn khi chuyển `/login?next=...` (`TC-S3-15`), nối nút **`Giữ bàn & chọn món →`** gọi `POST /api/v1/reservations`, hiển thị thẻ đơn `Chờ cọc` kèm đồng hồ đếm ngược thời gian thực `MM:SS` (chạm `00:00` tự đồng bộ `Hết hạn` & mở lại bàn trống), và hiển thị hộp cảnh báo `409` kèm nút 1-click chọn bàn/khu vực/giờ thay thế.
  - Viết bộ kiểm thử tự động [test_reservation_hold.py](../backend/tests/core/test_reservation_hold.py) (phủ `TC-S3-09`..`TC-S3-15`: Concurrent Test 2 luồng, 10 luồng Barrier, 5 luồng tự chọn bàn, giao khung giờ nửa mở `[start_at, end_at)`, APScheduler + giải phóng inline, kèm test đồng thời 10 luồng + xác minh trực tiếp `btree_gist` chạy tự động trên PostgreSQL 16 CI) và mở rộng [BookingPage.test.tsx](../frontend/src/test/BookingPage.test.tsx); tick `[x]` `US-18` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dùng chuẩn REST `POST /api/v1/reservations` khớp 100% tài liệu kiểm thử BA `TC_SPRINT3_BOOKING_AND_CONCURRENCY.md` và tạo sẵn nền cho `US-21`/`US-22`/`US-24`/`US-26`.
  - Kết hợp 2 cơ chế giải phóng giữ chỗ (APScheduler định kỳ `30s` + giải phóng inline trong transaction khi kiểm tra/giữ bàn hoặc xem đơn) để bàn quá hạn `10p` luôn được mở lại tức thì mà không phải chờ chu kỳ cron.
- **Vấn đề / Blocker:**
  - Không có blocker; test riêng PostgreSQL 16 tự động skip ở local khi chưa chạy Docker PG và sẽ tự kích hoạt trong GitHub Actions CI (`postgres:16-alpine`).
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`87 passed, 1 skipped`** (`45` test AI + `42` test Core gồm `5` bộ test `US-18` Concurrent & Expiration; `1` test PG16 chạy tự động trên CI).
  - Front-end `npm test` (`vitest run`): **`28/28 passed`** (`9/9` file test gồm `5` test `BookingPage.test.tsx`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-28-us-18-giữ-chỗ-tạm-thời-chống-trung-ban` và mở PR `[MC-28] [US-18] Giữ chỗ tạm thời 10p, chống trùng bàn & tự động hết hạn (FR-05)` vào `develop`.
  2. Triển khai **`US-19` (Hoàn thiện giao diện đặt bàn)** và **`US-21`/`US-22` (Giỏ món đặt trước, giá chốt & tính cọc)**.

### [2026-12-13 13:26 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | Nhánh: `MC-79-ai-xay-dựng-pii-masker-v-1-che-ten-sdt-email-bộ-lọc-ngoai-phạm-vi-y-tế` | Jira: `MC-79`
- **Mục tiêu phiên:** Hợp nhất trọn vẹn **`MC-79` (`WBS 1.7.5.2`: `PIIMasker` v1 & `ChatGuardrails`)** lên trên `origin/develop` (đã có `MC-78`) và bổ sung hướng dẫn chạy Ollama chi tiết để sẵn sàng push & mở PR không xung đột.
- **Đã hoàn thành:**
  - Tạo tài liệu hướng dẫn tiếng Việt [HUONG_DAN_CHAY_OLLAMA.txt](../ollama/HUONG_DAN_CHAY_OLLAMA.txt) (cài đặt, `ollama serve` / `OLLAMA_HOST=0.0.0.0:11434` cho Docker, tải `gemma3:4b` & `llama3.1:8b`, cấu hình `.env`, migrate/seed `seed_core` & `seed_ai`, test `/api/v1/chat/*` trên Swagger `/docs` và xử lý lỗi Windows/Docker).
  - Xây dựng [pii_masker.py](../backend/app/ai/pii_masker.py) (che Email, SĐT `0x`/`+84`/`84`, Họ tên tiếng Việt qua `known_names`, cụm dẫn tên và họ tên Title Case có loại trừ địa danh/món ăn, hỗ trợ `preserve_hotlines`) và [guardrails.py](../backend/app/ai/guardrails.py) (chặn prompt injection, phát hiện/cảnh báo y tế-dị ứng, chặn dịch vụ & chủ đề ngoài phạm vi, hậu kiểm đầu ra LLM `enforce_output`, `SlidingWindowRateLimiter`).
  - Hợp nhất sạch `PIIMasker` + `ChatGuardrails` + `BookingAssistant` (`MC-78`) trong [chat_router.py](../backend/app/api/v1/chat_router.py), [__init__.py](../backend/app/ai/__init__.py), [prompts.py](../backend/app/ai/prompts.py) và [schemas.py](../backend/app/ai/schemas.py) (thứ tự: `PIIMasker` → `evaluate_input` → `BookingAssistant` → RAG + Ollama → `enforce_output`).
  - Viết và chạy thông suốt `56` test cases trong [test_pii_masker_and_guardrails.py](../backend/tests/ai/test_pii_masker_and_guardrails.py) cùng toàn bộ suite; tick `[x]` `1.7.5.2` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Chạy `enforce_output` cho cả phản hồi từ `BookingAssistant` (`DLG-19` đặt bàn kèm dị ứng/bệnh lý tự động gắn disclaimer y tế trong khi vẫn giữ `booking_prefill_url` `/booking?...`).
- **Vấn đề / Blocker:**
  - Không có blocker; nhánh đã đồng bộ sạch theo `origin/develop` (`84f88c2`).
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v` (`tests/`): **`138/138 passed`** (`101` test AI gồm `MC-78` + `MC-79` + `37` test Core).
- **Bước tiếp theo:**
  1. AI Dev chạy `git push origin MC-79-ai-xay-dựng-pii-masker-v-1-che-ten-sdt-email-bộ-lọc-ngoai-phạm-vi-y-tế` và mở PR vào `develop`.
  2. Nghiệm thu Sprint 3 (`M3`) & bước sang Sprint 4 (`US-29`/`US-30`, `docker-compose.ollama.yml`).

### [2026-12-13 13:14 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | Nhánh: `feature/MC-78-datetime-parser-and-booking-assistant` | Jira: `MC-78`
- **Mục tiêu phiên:** Triển khai **`MC-78` (`WBS 1.7.5.1`)**: Xây dựng Parser thời gian tiếng Việt chuẩn hóa `GMT+7` và trợ lý Slot-filling đặt bàn qua chat gọi read-only `FR-05` (`check_table_availability`), sinh link `/booking?...` khớp `BookingPage.tsx`.
- **Đã hoàn thành:**
  - Tạo [datetime_parser.py](../backend/app/ai/datetime_parser.py) (`parse_vietnamese_datetime`, `validate_booking_datetime`, `format_vietnamese_date`, `ParsedDateTimeResult`): hỗ trợ `DD/MM(/YYYY)`, `YYYY-MM-DD`, `"ngày DD tháng MM"`, ngày tương đối (`hôm nay`, `ngày mai`, `tối mai`, `chiều mốt`, `ngày kia`, `hôm qua`), thứ trong tuần (`thứ Sáu`, `Chủ nhật tuần này`, `thu 6`), `cuối tuần này` mơ hồ (`DLG-07`), giờ `HH:MM`, `HhMM`, `H giờ rưỡi`, `H giờ kém` theo `GMT+7`; chống bắt nhầm `"chuyển sang"`, `"tối đa"`, `"đặt trước 2 giờ"`; kiểm tra đầy đủ bước `30p`, lượt `90p` trong `10:00–22:00` và cửa sổ `2h–30 ngày`.
  - Tạo [booking_assistant.py](../backend/app/ai/booking_assistant.py) (`BookingAssistant`, `BookingSlots`, `BookingAssistantResult`, `build_booking_prefill_url`, `extract_guest_count`, `extract_area_preference`, `is_booking_intent`): hỏi tối đa `1` slot/lượt (`guests` → `date` → `time`), gọi read-only `check_table_availability(...)` & `load_booking_rules(...)` (`FR-05`), trả `booking_prefill_url` (`/booking?date=...&time=...&guests=...[&area_id=...]`), xử lý đủ các tình huống `alternative_areas`, `nearby_time_slots`, `combinable_table_hint` (`guests=16` không tạo link sai), khách vãng lai chưa đăng nhập (`DLG-13`) và không bao giờ tự báo `"đã đặt bàn thành công"`.
  - Cập nhật [__init__.py](../backend/app/ai/__init__.py) và tích hợp vào `POST /api/v1/chat/messages` tại [chat_router.py](../backend/app/api/v1/chat_router.py) (lưu `booking_slots` vào `chat_sessions.context_json`, không chặn nhầm câu hỏi FAQ/thực đơn).
  - Viết bộ `27` kiểm thử tự động tại [test_datetime_parser_and_booking_assistant.py](../backend/tests/ai/test_datetime_parser_and_booking_assistant.py) (phủ `>= 20` mẫu BA `DLG-01`..`DLG-19`, chứng minh read-only không ghi `reservations`, E2E API multi-turn) và tick `[x]` task `1.7.5.1` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dùng read-only `check_table_availability(...)` làm nguồn sự thật duy nhất cho quy tắc `business_configs`, không nhân bản logic tra cứu bàn ở tầng AI (`Zero File-Overlap`).
  - Format `booking_prefill_url` giữ nguyên `time=HH:MM` khớp 100% `BOOKING_AI_DIALOGUES_SPRINT3.md`, `SYSTEM_SPEC.md` và `BookingPage.tsx`.
- **Vấn đề / Blocker:**
  - Không có blocker; nhánh tách độc lập từ `develop` (`6589127`).
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v` (`tests/`): **`82/82 passed`** (`45` test AI gồm `27` test `MC-78` mới + `37` test Core).
- **Bước tiếp theo:**
  1. AI Dev push `feature/MC-78-datetime-parser-and-booking-assistant` lên GitHub và mở PR vào `develop`.
  2. Chuẩn bị nghiệm thu mốc `M3` (`Tag v0.1`).

### [2026-12-07 12:38 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-27-us-17-kiểm-tra-ban-trống` | Jira: `MC-27`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-27` lên `origin/develop` (`04b0bfa`, gồm toàn bộ gói Sprint 2 của Dev Fullstack & AI Dev) và triển khai trọn vẹn **`[US-17]` Kiểm tra bàn trống** (`FR-05`, `WBS 1.7.3.1`, Sprint 3, `5 SP`: trả về bàn phù hợp sức chứa không trùng khung giờ, bước `30p`, lượt `90p`, đặt trước `2h–30 ngày` `GMT+7`, hết bàn gợi ý khung giờ hoặc khu vực gần nhất).
- **Đã hoàn thành:**
  - Xây dựng Back-end read-only [availability_schemas.py](../backend/app/schemas/availability_schemas.py), [availability_service.py](../backend/app/services/availability_service.py), [availability_router.py](../backend/app/api/v1/availability_router.py) và gắn vào [router.py](../backend/app/api/v1/router.py):
    - Đọc động cấu hình từ `business_configs` (`opening_hour`, `closing_hour`, `slot_step_minutes=30`, `serving_duration_minutes=90`, `min_advance_hours=2`, `max_advance_days=30`, `temp_hold_minutes=10`).
    - Cung cấp `GET /api/v1/availability?date=&guests=&time=&area_id=` và hàm read-only `check_table_availability(...)` sẵn sàng cho `US-18` & `AI Dev` (`booking_assistant.py`) tái sử dụng.
    - Kiểm tra chồng lấn half-open `[start_at, end_at)` theo `GMT+7`, tự bỏ qua đơn `pending_deposit` đã quá hạn giữ `hold_expires_at`, loại bàn `inactive`/xóa mềm và xếp bàn gợi ý best-fit (`capacity ASC`).
    - Khi hết bàn: tự động gợi ý **khu vực khác còn bàn cùng giờ (`alternative_areas`)**, **khung giờ gần nhất còn bàn (`nearby_time_slots` — cùng ngày & ngày kế tiếp)** và **gợi ý ghép bàn (`combinable_table_hint`)** khi đoàn vượt sức chứa 1 bàn đơn.
  - Xây dựng Front-end [availability.ts](../frontend/src/types/availability.ts), [availabilityApi.ts](../frontend/src/services/availabilityApi.ts), [BookingPage.tsx](../frontend/src/pages/BookingPage.tsx) (bám sát Figma `03_dat_ban.png` & `08_dat_ban_dien_thoai.png`, hỗ trợ pre-fill query params `?date=&time=&guests=&area_id=`, chọn ngày 7 ngày trượt tuần trong phạm vi `2h–30 ngày`, lưới khung giờ 30p kèm nhãn `Hết bàn`, hộp gợi ý 1-click khi hết bàn) và gắn công khai vào `/booking` trong [App.tsx](../frontend/src/App.tsx).
  - Viết kiểm thử tự động [test_availability.py](../backend/tests/core/test_availability.py) & [BookingPage.test.tsx](../frontend/src/test/BookingPage.test.tsx); tick `[x]` `US-17` và cập nhật Sprint 3 `Đang thực hiện` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Để `/booking` công khai cho phép cả khách vãng lai xem khung giờ trống và dùng link pre-fill từ Chatbot AI (`FR-14`), còn bước xác nhận giữ chỗ `10 phút` (`US-18`) mới yêu cầu đăng nhập `customer`/`staff`/`manager`.
- **Vấn đề / Blocker:**
  - Không có blocker.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`55/55 passed`** (`37` test Core gồm `US-01`..`US-17` + `18` test AI).
  - Front-end `npm test` (`vitest run`): **`25/25 passed`** (`9/9` file test gồm `BookingPage.test.tsx`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-27-us-17-kiểm-tra-ban-trống` và mở PR `[MC-27] [US-17] Kiểm tra bàn trống theo khung giờ 30p/90p và gợi ý thay thế (FR-05)` vào `develop`.
  2. Triển khai **`US-18` (Giữ chỗ tạm thời 10p, chống trùng bàn DB transaction + Concurrent Test + Job tự động hết hạn)** và **`US-19` (Hoàn thiện giao diện đặt bàn & đếm ngược)**.

### [2026-12-04 15:55 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | WBS: `1.5.5.1`, `1.5.5.2`, `1.5.3.3`
- **Mục tiêu phiên:** Hoàn thiện đồng bộ 3 hạng mục Sprint 2: (1) RAG Retriever realtime từ PostgreSQL + System Prompt + `seed_ai.py` + API trả JSON kèm `dish_cards[]` qua Swagger; (2) Nâng cấp `seed_core.py` theo đầy đủ bộ dữ liệu mẫu BA `US-16`; (3) Lập báo cáo Spike `US-15` chọn phương án LLM.
- **Đã hoàn thành:**
  - Nâng cấp [seed_core.py](../backend/scripts/seed_core.py) theo bộ dữ liệu mẫu chuẩn hóa BA `US-16`: giữ nguyên `6` danh mục và `18` mã món gốc (tương thích 100% test `US-09`..`US-14`), mở rộng lên **`36` món** (`32` đang bán, `3` tạm hết, `1` ngừng bán), **`3` khu vực** (`KV-SV`, `KV-TT`, `KV-VIP`), **`20` bàn / `110` chỗ** (`19` hoạt động + `SV-08` bảo trì) và **`15` tham số `business_configs`** (`US-20`), chạy lặp idempotent không trùng.
  - Tạo [seed_ai.py](../backend/scripts/seed_ai.py) nạp idempotent **`10` tài liệu `knowledge_docs`** (`hours`, `info`, `policy`, `faq`) từ bộ dữ liệu BA `US-16`.
  - Xây dựng [rag_retriever.py](../backend/app/ai/rag_retriever.py) (`RagRetriever`, lọc cứng món `status='available'` và `is_deleted=false`, lọc ngân sách `VNĐ`, loại trừ hải sản khi dị ứng, truy xuất `knowledge_docs` đang bật) và [prompts.py](../backend/app/ai/prompts.py) (`build_system_prompt`, `build_chat_messages`, `build_fallback_reply`).
  - Mở rộng [schemas.py](../backend/app/ai/schemas.py) & [chat_router.py](../backend/app/api/v1/chat_router.py) bổ sung `POST /api/v1/chat/sessions`, `GET /api/v1/chat/rag-preview` và `POST /api/v1/chat/messages` (che PII cơ bản trước khi gửi Ollama & lưu `chat_messages`, fallback an toàn khi Ollama lỗi, trả JSON kèm `dish_cards[]` trên Swagger `/docs`).
  - Hoàn thiện báo cáo Spike [LLM_SPIKE_US15.md](LLM_SPIKE_US15.md) đối chiếu Ollama Self-Host vs Cloud API và so sánh `gemma3:4b`, `llama3.1:8b`, `qwen2.5:7b` trên 12 câu tiếng Việt thực tế.
  - Viết bộ kiểm thử [test_rag_and_seed.py](../backend/tests/ai/test_rag_and_seed.py) và cập nhật [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Đề xuất chốt `OLLAMA_MODEL=gemma3:4b` (chính — `2.69 GiB` RAM, `13.54 tok/s`, phù hợp ngân sách VPS `1.125.000đ`) + `OLLAMA_FALLBACK_MODEL=llama3.1:8b` (dự phòng), đồng thời khóa yêu cầu bổ sung `guardrails.py` ở Sprint 3 để chặn prompt injection (`Q11`).
- **Vấn đề / Blocker:**
  - Không có blocker; `US-15` chờ BA (Võ Đăng Khoa) và PM (Trần Hoàng Phúc) ký duyệt quyết định tại Demo Increment S2 (`06/12/2026`).
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v` (`tests/core/` + `tests/ai/`): đạt 100%.
- **Bước tiếp theo:**
  1. AI Dev tạo nhánh từ `develop` gắn mã Jira `MC-<số>`, commit và push lên GitHub để mở PR vào `develop`.
  2. Trình bày Spike `US-15` & Demo RAG `dish_cards[]` qua Swagger tại Demo S2 (`06/12/2026`).

### [2026-12-03 14:45 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-24-us-14-sơ-dồ-ban-trực-quan` | Jira: `MC-24`
- **Mục tiêu phiên:** Triển khai trọn vẹn **`[US-14]` Sơ đồ bàn trực quan** (`FR-04`, `WBS 1.5.4.2`, Sprint 2, `5 SP`: Quản lý kéo thả bàn trên sơ đồ theo khu vực và lưu vị trí; Nhân viên chỉ xem, không sửa) — hoàn tất 100% khối lượng Dev Fullstack Sprint 2 (`24/24 SP`).
- **Đã hoàn thành:**
  - Mở rộng Back-end [table_schemas.py](../backend/app/schemas/table_schemas.py), [table_service.py](../backend/app/services/table_service.py) và [tables_router.py](../backend/app/api/v1/tables_router.py):
    - `GET /api/v1/tables/areas/{area_id}/layout` (`require_staff_or_manager`): lấy bố trí tọa độ `(pos_x, pos_y)` các bàn hoạt động/ngưng trong khu vực.
    - `PUT /api/v1/tables/areas/{area_id}/layout` (`require_manager`): lưu đồng loạt tọa độ bàn sau kéo thả trong cùng 1 transaction, kiểm tra chống trùng `table_id` và đảm bảo bàn thuộc đúng khu vực (`400 TABLE_NOT_IN_AREA`), ghi audit log `area_layout_updated`; Nhân viên/Khách hàng gọi nhận `403`.
  - Xây dựng Front-end [TableFloorMap.tsx](../frontend/src/components/TableFloorMap.tsx) bám sát Figma (`07_so_do_ban.png`), mở rộng [tables.ts](../frontend/src/types/tables.ts), [tablesApi.ts](../frontend/src/services/tablesApi.ts) và tích hợp làm tab mặc định **`Sơ đồ trực quan`** trên `/ops/tables` ([TableManagementPage.tsx](../frontend/src/pages/TableManagementPage.tsx)):
    - Hiển thị trực quan mặt bàn, ghế theo sức chứa, mã bàn, cờ ghép bàn, trạng thái hoạt động/ngưng và panel chi tiết bàn bên phải.
    - Chế độ Quản lý: nút **`Chỉnh sửa sơ đồ`**, kéo thả mượt bằng Pointer Events (snap lưới `10px`, kẹp biên canvas), hỗ trợ phím mũi tên, tinh chỉnh số `X/Y`, **`Xếp lưới gọn`**, **`Hủy thay đổi`**, **`Lưu vị trí`**.
    - Chế độ Nhân viên: hiển thị nhãn **`Chế độ chỉ xem (Nhân viên)`**, vô hiệu hóa hoàn toàn chỉnh sửa/kéo thả.
  - Bổ sung kiểm thử tự động trong [test_areas_and_tables.py](../backend/tests/core/test_areas_and_tables.py) & [TableManagementPage.test.tsx](../frontend/src/test/TableManagementPage.test.tsx); tick `[x]` `US-14` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dùng Pointer Events + snap lưới `10px` thay vì thư viện kéo thả nặng giúp bundle gọn, hoạt động mượt trên cả chuột lẫn màn hình cảm ứng và dễ kiểm thử tự động.
- **Vấn đề / Blocker:**
  - Không có blocker.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`46/46 passed`** (`34` test Core gồm `US-01`..`US-14` + `12` test AI).
  - Front-end `npm test` (`vitest run`): **`23/23 passed`** (`8/8` file test); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-24-us-14-sơ-dồ-ban-trực-quan` và mở PR `[MC-24] [US-14] Sơ đồ bàn trực quan kéo thả theo khu vực (FR-04)` vào `develop`.
  2. Chuẩn bị Demo Increment S2 (`06/12/2026`) và mở Sprint 3 (`US-17`..`US-22`).

### [2026-12-03 13:51 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-23-us-13-quản-ly-khu-vực-va-ban` | Jira: `MC-23`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-23` lên `origin/develop` (`925915a`) và triển khai trọn vẹn **`[US-13]` Quản lý khu vực và bàn** (`FR-04`, `WBS 1.5.4.1`, Sprint 2, `5 SP`: tạo khu vực, thêm/sửa bàn mã duy nhất, số chỗ `>= 1`, ghép bàn, bàn `Ngưng sử dụng` không nhận đơn mới, chặn xóa/ngưng bàn có đơn tương lai) cùng mở rộng `seed_core.py` (`1.5.3.3`).
- **Đã hoàn thành:**
  - Xây dựng Back-end [table_schemas.py](../backend/app/schemas/table_schemas.py), [table_service.py](../backend/app/services/table_service.py), [tables_router.py](../backend/app/api/v1/tables_router.py) và gắn vào [router.py](../backend/app/api/v1/router.py):
    - CRUD Khu vực (`/api/v1/tables/areas/*`, kèm `/api/v1/tables/public/areas`) & CRUD/xóa mềm/khôi phục Bàn (`/api/v1/tables/*`) với phân quyền `FR-04` (Quản lý toàn quyền, Nhân viên chỉ xem, Khách hàng bị chặn `403`).
    - Kiểm tra mã bàn duy nhất không phân biệt hoa/thường (`409 DUPLICATE_TABLE_CODE`), sức chứa `1–50`, đánh dấu `can_combine`, tự sinh tọa độ lưới sẵn sàng cho `US-14`.
    - Chặn chuyển `Ngưng sử dụng` hoặc xóa mềm bàn/khu vực có đơn đặt chỗ hiệu lực trong tương lai (`409 TABLE_HAS_FUTURE_RESERVATIONS` / `AREA_HAS_FUTURE_RESERVATIONS`), chặn xóa bàn đã có lịch sử đơn (`409 TABLE_HAS_RESERVATIONS`).
    - Cung cấp `GET /api/v1/tables/{id}/bookable-check` xác nhận bàn `Ngưng sử dụng` không nhận đơn mới (`bookable: false`, `TABLE_INACTIVE`).
  - Mở rộng [seed_core.py](../backend/scripts/seed_core.py) nạp idempotent 3 khu vực (`Sân vườn`, `Tầng trệt`, `Phòng riêng VIP`) và 12 bàn mẫu kèm tọa độ sơ đồ bàn (bao gồm bàn ghép và 1 bàn `Ngưng sử dụng`).
  - Xây dựng Front-end [tables.ts](../frontend/src/types/tables.ts), [tablesApi.ts](../frontend/src/services/tablesApi.ts), [TableManagementPage.tsx](../frontend/src/pages/TableManagementPage.tsx) và gắn route `/ops/tables` trong [App.tsx](../frontend/src/App.tsx) (Quản lý đầy đủ 2 tab Bàn/Khu vực; Nhân viên chế độ chỉ xem).
  - Viết kiểm thử tự động [test_areas_and_tables.py](../backend/tests/core/test_areas_and_tables.py) & [TableManagementPage.test.tsx](../frontend/src/test/TableManagementPage.test.tsx); tick `[x]` `US-13` và task `seed_core.py` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Chuẩn hóa so sánh mốc `end_at > now_gmt7()` theo `VN_TZ` trong tầng service để đảm bảo kiểm tra đơn tương lai hoạt động nhất quán trên cả PostgreSQL 16 (CI/Docker) lẫn SQLite (Pytest local).
- **Vấn đề / Blocker:**
  - Không có blocker.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`45/45 passed`** (`33` test Core gồm `US-01`..`US-13` + `12` test AI).
  - Front-end `npm test` (`vitest run`): **`22/22 passed`** (`8/8` file test gồm `TableManagementPage.test.tsx`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-23-us-13-quản-ly-khu-vực-va-ban` và mở PR `[MC-23] [US-13] Quản lý khu vực và bàn ăn (FR-04)` vào `develop`.
  2. Triển khai **`US-14` (Sơ đồ bàn trực quan kéo thả)** để hoàn tất 100% khối lượng Sprint 2 của Dev Fullstack (`24/24 SP`).

### [2026-12-03 13:37 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-22-us-12-tinh-trạng-mon-va-lịch-sử-gia` | Jira: `MC-22`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-22` lên `origin/develop` (`f38e1b0`) và triển khai trọn vẹn **`[US-12]` Tình trạng món và lịch sử giá** (`FR-03`, `WBS 1.5.3.2`, Sprint 2, `3 SP`: trạng thái Đang bán/Tạm hết/Ngừng bán theo đúng quyền Quản lý & Nhân viên, lưu và tra cứu lịch sử đổi giá, chặn món Tạm hết/Ngừng bán thêm vào đơn mới).
- **Đã hoàn thành:**
  - Mở rộng Back-end [menu_schemas.py](../backend/app/schemas/menu_schemas.py), [menu_service.py](../backend/app/services/menu_service.py) và [menu_router.py](../backend/app/api/v1/menu_router.py):
    - `PATCH /api/v1/menu/admin/dishes/{dish_id}/status` (`require_staff_or_manager`): Quản lý đổi cả 3 trạng thái (`available`, `out_of_stock`, `discontinued`); Nhân viên chỉ đổi `available ↔ out_of_stock`, chạm `discontinued` trả `403 STAFF_STATUS_FORBIDDEN` + ghi `rbac_access_denied`.
    - `PATCH /api/v1/menu/admin/dishes/{dish_id}/price` (`require_manager`), `GET /api/v1/menu/admin/dishes/{dish_id}/price-history` (`require_staff_or_manager`) và `GET /api/v1/menu/admin/price-history` (`require_manager`): lưu và hiển thị đầy đủ người sửa, thời điểm `GMT+7`, giá cũ, giá mới, chênh lệch `VNĐ`.
    - `POST /api/v1/menu/validate-selection`: kiểm chứng danh sách món cho đơn mới, chặn mọi món `out_of_stock` / `discontinued` / đã ẩn với `409 DISH_UNAVAILABLE_FOR_ORDER`.
  - Nâng cấp Front-end [MenuManagementPage.tsx](../frontend/src/pages/MenuManagementPage.tsx), [MenuPage.tsx](../frontend/src/pages/MenuPage.tsx), [menu.ts](../frontend/src/types/menu.ts), [menuApi.ts](../frontend/src/services/menuApi.ts) và mở route `/ops/menu` cho `['staff', 'manager']` trong [App.tsx](../frontend/src/App.tsx): thêm thanh đổi nhanh trạng thái ngay trên từng món, modal Lịch sử giá + đổi giá nhanh, tab Lịch sử đổi giá toàn thực đơn (Quản lý), chế độ gọn cho Nhân viên (`Đang bán ↔ Tạm hết`), và thông báo gỡ món tự động ở `/menu` nếu món vừa chuyển Tạm hết/Ngừng bán.
  - Mở rộng bộ kiểm thử tự động [test_menu_management.py](../backend/tests/core/test_menu_management.py) & [MenuManagementPage.test.tsx](../frontend/src/test/MenuManagementPage.test.tsx); tick `[x]` `US-12` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Áp dụng đúng ma trận phân quyền `FR-03`: Nhân viên chỉ thao tác `Đang bán ↔ Tạm hết`, không thể ngừng bán hoặc tự mở lại món Quản lý đã ngừng bán; đồng thời sửa `step={1}` + `noValidate` cho ô nhập giá `VNĐ` để tránh lỗi HTML5 step validation khi nhập mức giá tròn nghìn.
- **Vấn đề / Blocker:**
  - Không có blocker.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`42/42 passed`** (`30` test Core gồm `US-01`..`US-12` + `12` test AI).
  - Front-end `npm test` (`vitest run`): **`20/20 passed`** (`7/7` file test gồm cả chế độ Quản lý & Nhân viên); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-22-us-12-tinh-trạng-mon-va-lịch-sử-gia` và mở PR `[MC-22] [US-12] Cập nhật tình trạng món, lịch sử đổi giá và chặn món hết/ngừng bán` vào `develop`.
  2. Triển khai tiếp nhóm sơ đồ bàn `EP-03`: `US-13` (Quản lý khu vực và bàn) và `US-14` (Sơ đồ bàn trực quan kéo thả) kèm mở rộng `seed_core.py`.

### [2026-12-03 12:58 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-21-us-11-quản-ly-danh-mục-va-mon` | Jira: `MC-21`
- **Mục tiêu phiên:** Triển khai trọn vẹn **`[US-11]` Quản lý danh mục và món** (`FR-03`, `WBS 1.5.3.2`, Sprint 2, `5 SP`: Quản lý thêm, sửa, ẩn danh mục & món; kiểm tra tên không rỗng, giá `> 0`, hình ảnh đúng định dạng & dung lượng; xóa mềm, chặn xóa món đã phát sinh đơn; đồng bộ hiển thị ngay cho khách).
- **Đã hoàn thành:**
  - Bổ sung `python-multipart` trong [requirements.txt](../backend/requirements.txt), tạo thư mục `backend/uploads/dishes/.gitkeep` (ignore ảnh local trong `.gitignore`), và mount `StaticFiles` `/uploads` trong [main.py](../backend/app/main.py).
  - Mở rộng Back-end [menu_schemas.py](../backend/app/schemas/menu_schemas.py), [menu_service.py](../backend/app/services/menu_service.py) và [menu_router.py](../backend/app/api/v1/menu_router.py):
    - Toàn bộ API `/api/v1/menu/admin/*` ép phân quyền `require_manager` (`403` + audit log cho vai trò khác).
    - `POST /api/v1/menu/admin/upload-image`: kiểm tra định dạng thực qua magic bytes (`JPG/PNG/WebP`) và dung lượng `<= 2 MB`, trả đường dẫn `/uploads/dishes/...`.
    - CRUD + xóa mềm (`DELETE`) + khôi phục (`PATCH .../restore`) cho danh mục và món; chặn xóa món đã phát sinh `reservation_items` (`409 DISH_HAS_ORDERS`) và danh mục có món hoạt động/đã phát sinh đơn (`409`); tự ghi `dish_price_history` khi đổi giá món và ghi `reservation_audit_logs` cho mọi thao tác quản trị.
  - Xây dựng Front-end [MenuManagementPage.tsx](../frontend/src/pages/MenuManagementPage.tsx), mở rộng [menu.ts](../frontend/src/types/menu.ts), [menuApi.ts](../frontend/src/services/menuApi.ts) (`resolveMenuImageUrl`), [DishCard.tsx](../frontend/src/components/DishCard.tsx), [MenuPage.tsx](../frontend/src/pages/MenuPage.tsx) và gắn route `/ops/menu` trong [App.tsx](../frontend/src/App.tsx); invalidate đồng thời `['admin-menu-*']` và `['public-menu']` để thay đổi hiển thị ngay cho khách.
  - Viết bộ kiểm thử tự động [test_menu_management.py](../backend/tests/core/test_menu_management.py) & [MenuManagementPage.test.tsx](../frontend/src/test/MenuManagementPage.test.tsx); tick `[x]` `US-11` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Lưu ảnh tải lên vào `backend/uploads/dishes/` và phục vụ qua `/uploads/dishes/` với kiểm tra magic bytes thực tế (chống giả mạo đuôi file) và giới hạn `2 MB`; món đã phát sinh đơn bị chặn xóa mềm ở cả API (`409`) lẫn UI và hướng dẫn chuyển sang `Ngừng bán`.
- **Vấn đề / Blocker:**
  - Không có blocker. (Lưu ý Docker: cần `docker compose up --build -d` 1 lần để container Back-end cài thêm `python-multipart`.)
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`41/41 passed`** (`29` test Core gồm `US-01`..`US-11` + `12` test AI).
  - Front-end `npm test` (`vitest run`): **`18/18 passed`** (`7/7` file test gồm `MenuManagementPage.test.tsx`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-21-us-11-quản-ly-danh-mục-va-mon` và mở PR `[MC-21] [US-11] Quản lý danh mục và món (validate, upload ảnh, xóa mềm, chặn xóa món có đơn)` vào `develop`.
  2. Triển khai tiếp `US-12` (Tình trạng món & lịch sử giá, phân quyền Nhân viên đổi còn/hết), `US-13` (Quản lý khu vực & bàn) và `US-14` (Sơ đồ bàn trực quan kéo thả).

### [2026-12-02 11:15 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-20-us-10-tim-kiếm-va-lọc-mon` | Jira: `MC-20`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-20` lên `origin/develop` (`15351e3`) và triển khai **`[US-10]` Tìm kiếm và lọc món** (`FR-02`, `WBS 1.5.3.1`, Sprint 2, `3 SP`: tìm từ khóa, lọc danh mục/khoảng giá/nhãn món, thông báo và gợi ý bỏ bớt bộ lọc khi không có kết quả).
- **Đã hoàn thành:**
  - Mở rộng Back-end [menu_schemas.py](../backend/app/schemas/menu_schemas.py), [menu_service.py](../backend/app/services/menu_service.py) và [menu_router.py](../backend/app/api/v1/menu_router.py): bổ sung query params `q`, `min_price`, `max_price`, `tag` trên `GET /api/v1/menu/dishes`; chuẩn hóa tiếng Việt không dấu khi tìm kiếm; lọc khoảng giá bao gồm mốc biên (`>=` / `<=`) và kiểm tra `min_price <= max_price` (`400 INVALID_PRICE_RANGE`); trả kèm `available_tags` và `applied_filters`.
  - Cập nhật Front-end [menu.ts](../frontend/src/types/menu.ts), [menuApi.ts](../frontend/src/services/menuApi.ts) và [MenuPage.tsx](../frontend/src/pages/MenuPage.tsx): thêm ô tìm kiếm từ khóa (debounce `200ms`), dropdown `Khoảng giá` (`VNĐ`), bộ lọc nhãn món động, thanh tóm tắt bộ lọc đang bật và trạng thái rỗng `Không tìm thấy món phù hợp` kèm các nút gợi ý bỏ từng bộ lọc / `Xóa tất cả bộ lọc`.
  - Bổ sung kiểm thử tự động trong [test_public_menu.py](../backend/tests/core/test_public_menu.py) & [MenuPage.test.tsx](../frontend/src/test/MenuPage.test.tsx); tick `[x]` `US-10` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Chuẩn hóa tìm kiếm tiếng Việt không phân biệt dấu và hoa/thường để khách gõ nhanh trên điện thoại vẫn ra đúng món.
- **Vấn đề / Blocker:**
  - Chờ review PR `MC-20` vào `develop`.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`38/38 passed`** (`26` test Core + `12` test AI).
  - Front-end `npm test` (`vitest run`): **`16/16 passed`** (`6/6` file test); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-20-us-10-tim-kiếm-va-lọc-mon` và mở PR `[MC-20] [US-10] Tìm kiếm và lọc thực đơn theo từ khóa, danh mục, khoảng giá và nhãn món` vào `develop`.
  2. Tiếp nhận phản hồi review (nếu có) và triển khai tiếp `US-11` (Quản lý danh mục và món), `US-12` (Tình trạng món & lịch sử giá).

### [2026-12-02 09:24 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-19-us-09-xem-thực-dơn` | Jira: `MC-19`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-19` lên `origin/develop` (`72324d6`) và triển khai trọn vẹn **`[US-09]` Xem thực đơn** (`FR-02`, `WBS 1.5.3.1`, Sprint 2, `3 SP`: xem thực đơn theo danh mục kèm ảnh/mô tả/giá `VNĐ`, chỉ hiện món đang bán, món hết hiển thị `Tạm hết` và khóa thêm vào đơn, khách vãng lai xem tốt trên điện thoại).
- **Đã hoàn thành:**
  - Xây dựng Back-end API công khai (`FR-02`): [menu_schemas.py](../backend/app/schemas/menu_schemas.py), [menu_service.py](../backend/app/services/menu_service.py), [menu_router.py](../backend/app/api/v1/menu_router.py) và đăng ký vào [router.py](../backend/app/api/v1/router.py) với 3 endpoint không yêu cầu đăng nhập: `GET /api/v1/menu/categories`, `GET /api/v1/menu/dishes` (hỗ trợ `?category_id=`), `GET /api/v1/menu/dishes/{dish_id}`. Tự động ẩn món `discontinued`, món xóa mềm và danh mục xóa mềm; chuẩn hóa giá `VNĐ` (`185.000 ₫`) và cờ `can_add_to_order` (`false` khi `out_of_stock`).
  - Khởi tạo script nạp thực đơn mẫu idempotent [seed_core.py](../backend/scripts/seed_core.py) (`6` danh mục, `18` món Vườn Phố gồm `15` món Đang bán, `2` món Tạm hết và `1` món Ngừng bán để kiểm chứng nghiệp vụ) và bổ sung lệnh chạy vào [README.md](../README.md).
  - Xây dựng Front-end bám sát Figma (`02_thuc_don_va_dat_mon.png`): [menu.ts](../frontend/src/types/menu.ts), [menuApi.ts](../frontend/src/services/menuApi.ts), [DishCard.tsx](../frontend/src/components/DishCard.tsx), [MenuPage.tsx](../frontend/src/pages/MenuPage.tsx) và gắn route công khai `/menu` trong [App.tsx](../frontend/src/App.tsx) (tab danh mục cuộn ngang trên mobile, nhóm món theo danh mục, badge & khóa nút `Tạm hết`, modal chi tiết món, khay chọn món dự kiến "Bữa hẹn của bạn" sticky desktop + bottom bar drawer mobile).
  - Viết bộ kiểm thử tự động [test_public_menu.py](../backend/tests/core/test_public_menu.py) & [MenuPage.test.tsx](../frontend/src/test/MenuPage.test.tsx); tick `[x]` `US-09` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dữ liệu khay món dự kiến lưu tạm `localStorage` (`emenu_draft_dishes_v1`) và tự đồng bộ loại bỏ món vừa chuyển `out_of_stock` từ API, chuẩn bị sẵn cầu nối cho `US-21` (Giỏ món đặt trước) mà không làm phá vỡ ranh giới `US-09`.
- **Vấn đề / Blocker:**
  - Không có blocker.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`37/37 passed`** (`25` test Core gồm `US-01`..`US-09` + `12` test AI).
  - Front-end `npm test` (`vitest run`): **`15/15 passed`** (`6/6` file test gồm `MenuPage.test.tsx`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-19-us-09-xem-thực-dơn` và mở PR `[MC-19] [US-09] Xem thực đơn công khai theo danh mục, hiển thị giá VNĐ và khóa món Tạm hết` vào `develop`.
  2. Triển khai tiếp `US-10` (Tìm kiếm và lọc món), `US-11` (Quản lý danh mục và món), `US-12` (Tình trạng món & lịch sử giá).

### [2026-11-29 10:15 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-18-us-08-ci-bằng-git-hub-actions` | Jira: `MC-18`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-18` lên `origin/develop` (`ed98443`) và triển khai trọn vẹn **`[US-08]` CI bằng GitHub Actions** (`WBS 1.3.3.3`: PR tự động kích hoạt build & test, hiển thị kết quả trực tiếp trên PR và chặn merge vào `main` khi build/test lỗi).
- **Đã hoàn thành:**
  - Tạo workflow [.github/workflows/ci.yml](../.github/workflows/ci.yml) kích hoạt trên `pull_request` và `push` vào `develop`, `main` (cùng `workflow_dispatch`), gồm 3 job hiển thị trên PR:
    - `Backend Test & PostgreSQL 16 Migration`: chạy container `postgres:16-alpine` thật (`TZ=Asia/Ho_Chi_Minh`), chạy `alembic upgrade heads` → `downgrade base` → `upgrade heads`, kiểm chứng đủ `16` bảng và ràng buộc `btree_gist` (`ex_reservations_no_overlapping_table_slot`), gọi `/health` & `/api/v1/system/db-check`, sau đó chạy toàn bộ `pytest -v`.
    - `Frontend Test & Build`: cài đặt bằng `npm ci` (Node `20`), chạy `npm test` (`vitest run`) và `npm run build` (`tsc -b && vite build`).
    - `CI Quality Gate`: job chốt chất lượng phụ thuộc 2 job trên, trả lỗi (`exit 1`) để chặn merge nếu bất kỳ bước build hoặc test nào thất bại.
  - Viết bộ kiểm thử [test_ci_workflow.py](../backend/tests/core/test_ci_workflow.py) xác minh cú pháp YAML và đầy đủ cấu hình trigger/job/PostgreSQL/build/test của `ci.yml` và `pr-check.yml`.
  - Cập nhật [CONTRIBUTING.md](../CONTRIBUTING.md) và [README.md](../README.md) hướng dẫn chi tiết các bước bật Required Status Checks trên GitHub Branch Protection Rules cho `main` & `develop`; tick `[x]` `US-08` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dùng `POSTGRES_HOST_AUTH_METHOD: trust` cho container PostgreSQL 16 tạm thời trong GitHub Actions để không cần đặt mật khẩu cứng trong `ci.yml` (an toàn tuyệt đối trước GitGuardian).
  - Cung cấp 1 job chốt `CI Quality Gate` bên cạnh các job chi tiết giúp cấu hình Branch Protection trên GitHub gọn và chặt chẽ.
- **Vấn đề / Blocker:**
  - Cần repo owner (`HPhucTV`) bật thêm Required Status Checks (`CI Quality Gate`, `Backend Test & PostgreSQL 16 Migration`, `Frontend Test & Build`) trong `Settings → Branches` của GitHub sau khi PR `MC-18` chạy lần đầu để khóa nút Merge vào `main`/`develop` khi build lỗi.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`34/34 passed`** (`22` test Core gồm `US-01`..`US-08` + `12` test AI).
  - Front-end `npm test` (`vitest run`): **`13/13 passed`**; `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-18-us-08-ci-bằng-git-hub-actions` và mở PR `[MC-18] [US-08] Thiết lập CI GitHub Actions build & test tự động cho Back-end và Front-end` vào `develop`.
  2. Quan sát 3 job CI báo xanh trực tiếp trên PR #27, sau đó bật Required Status Checks cho `main` và `develop` và sẵn sàng mở Sprint 2 (`US-09`..`US-14`).

### [2026-11-28 20:16 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-17-us-07-phan-quyền-va-tai-khoản-nhan-vien` | Jira: `MC-17`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-17` lên `origin/develop` (`6a7d03f`) và triển khai trọn vẹn **`[US-07]` Phân quyền và tài khoản nhân viên** (`FR-01`: 3 vai trò Khách hàng/Nhân viên/Quản lý, truy cập ngoài quyền trả `403` + audit log, Quản lý tạo/khóa/mở khóa tài khoản Nhân viên).
- **Đã hoàn thành:**
  - Mở rộng [deps.py](../backend/app/core/deps.py): bổ sung dependency factory `require_roles(*allowed_roles)` (`require_customer`, `require_staff_or_manager`, `require_manager`); khi truy cập ngoài quyền tự động ghi `ReservationAuditLog` (`action="rbac_access_denied"`, kèm `method`, `path`, `user_role`, `allowed_roles`) và trả về `HTTP 403 FORBIDDEN`.
  - Xây dựng [user_schemas.py](../backend/app/schemas/user_schemas.py), [user_service.py](../backend/app/services/user_service.py), [users_router.py](../backend/app/api/v1/users_router.py) và gắn vào [router.py](../backend/app/api/v1/router.py): cung cấp `GET /api/v1/users/ops-overview` (`staff` & `manager`), `GET /api/v1/users/staff`, `POST /api/v1/users/staff`, `PATCH /api/v1/users/staff/{id}/lock`, `PATCH /api/v1/users/staff/{id}/unlock` và `GET /api/v1/users/audit-logs` (chỉ `manager`); khóa tài khoản chặn ngay cả token đang sống lẫn đăng nhập mới.
  - Xây dựng [RoleProtectedRoute.tsx](../frontend/src/components/RoleProtectedRoute.tsx), [ForbiddenPage.tsx](../frontend/src/pages/ForbiddenPage.tsx), [StaffManagementPage.tsx](../frontend/src/pages/StaffManagementPage.tsx), [users.ts](../frontend/src/types/users.ts), [usersApi.ts](../frontend/src/services/usersApi.ts); lọc sidebar theo vai trò tại [OperationsLayout.tsx](../frontend/src/layouts/OperationsLayout.tsx) và bọc phân quyền route tại [App.tsx](../frontend/src/App.tsx).
  - Viết bộ kiểm thử tự động [test_rbac_and_staff.py](../backend/tests/core/test_rbac_and_staff.py) & [StaffManagementAndRbac.test.tsx](../frontend/src/test/StaffManagementAndRbac.test.tsx); cập nhật [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Tài khoản nhân viên do Quản lý tạo được kích hoạt sẵn (`email_verified=True`, `is_active=True`); Quản lý không thể tự khóa tài khoản của chính mình; mọi hành động tạo/khóa/mở khóa và từ chối `403` đều ghi vào `reservation_audit_logs`.
- **Vấn đề / Blocker:**
  - Không có blocker.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`32/32 passed`** (`20` test Core gồm `US-01`, `US-02`, `US-04`, `US-05`, `US-06`, `US-07` + `12` test AI).
  - Front-end `npm test` (`vitest run`): **`13/13 passed`** (`HomePage`, `RegisterPage`, `LoginPage`, `ForgotResetPasswordPage`, `StaffManagementAndRbac`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-17-us-07-phan-quyền-va-tai-khoản-nhan-vien` và mở PR `[MC-17] [US-07] Phân quyền RBAC 3 vai trò và quản lý tài khoản nhân viên` vào `develop`.
  2. Triển khai **`US-08` (CI bằng GitHub Actions)** để hoàn tất Sprint 1.

### [2026-11-28 20:09 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-16-us-06-quen-mật-khẩu` | Jira: `MC-16`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-16` lên `origin/develop` (`92eafea`) và triển khai trọn vẹn **`[US-06]` Quên mật khẩu** (`FR-01`: gửi liên kết đặt lại có thời hạn, dùng `1` lần, mật khẩu mới lưu dạng băm `bcrypt`).
- **Đã hoàn thành:**
  - Mở rộng [email_service.py](../backend/app/services/email_service.py), [config.py](../backend/app/core/config.py) và [.env.example](../backend/.env.example): thêm cấu hình `PASSWORD_RESET_EXPIRE_MINUTES=15`, tách helper tạo mẫu HTML email chung `_build_action_email_html` và hàm `send_password_reset_email`.
  - Mở rộng [auth_schemas.py](../backend/app/schemas/auth_schemas.py), [auth_service.py](../backend/app/services/auth_service.py) và [auth_router.py](../backend/app/api/v1/auth_router.py): hợp nhất logic validate email/độ mạnh mật khẩu và kiểm tra token một lần dùng chung; cung cấp `POST /api/v1/auth/forgot-password` (vô hiệu token cũ, tạo token `SHA-256` hạn `15 phút`, trả thông báo trung lập tránh lộ email), `GET /api/v1/auth/reset-password/validate` và `POST /api/v1/auth/reset-password` (băm `bcrypt`, khóa token đã dùng, xóa trạng thái tạm khóa `failed_login_attempts`/`locked_until`, ghi audit log).
  - Xây dựng [ForgotPasswordPage.tsx](../frontend/src/pages/ForgotPasswordPage.tsx), [ResetPasswordPage.tsx](../frontend/src/pages/ResetPasswordPage.tsx), cập nhật [auth.ts](../frontend/src/types/auth.ts), [authApi.ts](../frontend/src/services/authApi.ts) và [App.tsx](../frontend/src/App.tsx).
  - Viết kiểm thử tự động [test_auth_reset_password.py](../backend/tests/core/test_auth_reset_password.py) & [ForgotResetPasswordPage.test.tsx](../frontend/src/test/ForgotResetPasswordPage.test.tsx); cập nhật [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Liên kết đặt lại mật khẩu có thời hạn `15 phút`, thu hồi mọi token `password_reset` chưa dùng trước đó khi cấp mới hoặc đặt lại xong, đồng thời xóa khóa tạm thời (`locked_until`) để người dùng đăng nhập lại ngay với mật khẩu mới.
- **Vấn đề / Blocker:**
  - Không có blocker.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`30/30 passed`** (`18` test Core gồm `US-01`, `US-02`, `US-04`, `US-05`, `US-06` + `12` test AI).
  - Front-end `npm test` (`vitest run`): **`11/11 passed`** (`HomePage`, `RegisterPage`, `LoginPage`, `ForgotResetPasswordPage`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-16-us-06-quen-mật-khẩu` và mở PR `[MC-16] [US-06] Quên mật khẩu và đặt lại mật khẩu qua email một lần` vào `develop`.
  2. Triển khai tiếp `US-07` (Phân quyền RBAC 3 vai trò & quản lý tài khoản nhân viên) và `US-08` (CI bằng GitHub Actions).

### [2026-11-28 19:38 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-15-us-05-dang-nhập-va-dang-xuất` | Jira: `MC-15`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-15` lên `origin/develop` (`a6c2b2d`) và triển khai trọn vẹn **`[US-05]` Đăng nhập và đăng xuất** (`FR-01`: đăng nhập Email/SĐT, điều hướng 3 vai trò, khóa tạm `15 phút` sau `5` lần sai mật khẩu, JWT có thời hạn, đăng xuất hủy phiên).
- **Đã hoàn thành:**
  - Bổ sung [.gitguardian.yaml](../.gitguardian.yaml) ở thư mục gốc và chuẩn hóa dữ liệu giả lập kiểm thử để không phát sinh cảnh báo nhầm của GitGuardian trên PR.
  - Mở rộng [security.py](../backend/app/core/security.py) và tạo [deps.py](../backend/app/core/deps.py): phát hành & xác thực JWT `HS256` (`PyJWT`, đảm bảo khóa ký `>= 32 bytes` chuẩn RFC 7518), gắn `exp` (`60 phút` mặc định hoặc `7 ngày` khi chọn `Ghi nhớ đăng nhập`) và thu hồi `jti` bền vững qua `reservation_audit_logs` khi đăng xuất.
  - Mở rộng [auth_schemas.py](../backend/app/schemas/auth_schemas.py), [auth_service.py](../backend/app/services/auth_service.py), [auth_router.py](../backend/app/api/v1/auth_router.py): cung cấp `POST /api/v1/auth/login` (nhận Email hoặc SĐT Việt Nam, trả `redirect_path` theo vai trò `customer -> /`, `staff -> /ops/reservations`, `manager -> /ops`; đếm lần sai và khóa `423 ACCOUNT_LOCKED` trong `15 phút` khi chạm `5` lần sai, tự mở khóa & reset bộ đếm sau `15 phút`), `GET /api/v1/auth/me` và `POST /api/v1/auth/logout`.
  - Xây dựng [AuthContext.tsx](../frontend/src/context/AuthContext.tsx), cập nhật [http.ts](../frontend/src/lib/http.ts), [CustomerLayout.tsx](../frontend/src/layouts/CustomerLayout.tsx), [OperationsLayout.tsx](../frontend/src/layouts/OperationsLayout.tsx) và màn hình [LoginPage.tsx](../frontend/src/pages/LoginPage.tsx) bám sát Figma (`10_dang_nhap.png` & `12_dang_nhap_dien_thoai.png`).
  - Viết bộ kiểm thử tự động [test_auth_login.py](../backend/tests/core/test_auth_login.py) & [LoginPage.test.tsx](../frontend/src/test/LoginPage.test.tsx); cập nhật [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Hủy phiên đăng xuất ở cả 2 lớp: xóa session + Bearer token phía trình duyệt và thu hồi `jti` phía server (bộ nhớ đệm + bản ghi `auth_logout` trong `reservation_audit_logs`) để token cũ không thể tái sử dụng kể cả khi server khởi động lại.
- **Vấn đề / Blocker:**
  - Không có blocker.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`28/28 passed`** (`16` test Core gồm `US-01`, `US-02`, `US-04`, `US-05` + `12` test AI).
  - Front-end `npm test` (`vitest run`): **`8/8 passed`** (`HomePage`, `RegisterPage`, `LoginPage`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-15-us-05-dang-nhập-va-dang-xuất` và mở PR `[MC-15] [US-05] Đăng nhập Email/SĐT, điều hướng vai trò, khóa 15p và đăng xuất hủy phiên` vào `develop`.
  2. Triển khai tiếp `US-06` (Quên mật khẩu), `US-07` (Phân quyền RBAC & tài khoản nhân viên) và `US-08` (CI GitHub Actions).

### [2026-11-27 21:42 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | WBS: `1.3.5.2`
- **Mục tiêu phiên:** Benchmark `>= 2` model Ollama trên `>= 10` câu tiếng Việt, xây dựng `OllamaClient` bất đồng bộ và mở endpoint `GET /api/v1/chat/health` theo phân vùng Zero File-Overlap.
- **Đã hoàn thành:**
  - Xây dựng module `backend/app/ai/`: [config.py](../backend/app/ai/config.py) (`AISettings`), [schemas.py](../backend/app/ai/schemas.py) (`ChatHealthResponse`, `LoadedModelMemory`), [ollama_client.py](../backend/app/ai/ollama_client.py) (`OllamaClient`, fallback model tự động khi HTTP 404, chuẩn hóa `OllamaTimeoutError`/`OllamaUnavailableError`), và [__init__.py](../backend/app/ai/__init__.py).
  - Xây dựng [chat_router.py](../backend/app/api/v1/chat_router.py) mở `GET /api/v1/chat/health` (tự động gắn vào `/api/v1` qua `router.py` không cần sửa file Core), trả `200 OK` khi Ollama sẵn sàng hoặc `503` kèm `is_fallback: true` khi gián đoạn/thiếu model.
  - Thiết lập bộ `12` câu tiếng Việt 7 nhóm tại [benchmark_prompts.json](../ollama/benchmark_prompts.json), viết script đo tự động [run_benchmark.py](../ollama/run_benchmark.py), chạy đo thực tế trên `Ollama 0.40.18` (100% CPU, 16 GB RAM) cho 3 model và tổng hợp kết quả tại [benchmark_results.json](../ollama/benchmark_results.json) & [BENCHMARK_REPORT.md](../ollama/BENCHMARK_REPORT.md):
    - `gemma3:4b`: `2754.96 MB` RAM, `13.54 tok/s`, trung bình `12.40 s`, thuần tiếng Việt `100%`, đạt `10/12` (`83.33%`; lộ prompt injection ở `Q11` nếu chưa có lớp Guardrails backend).
    - `llama3.1:8b`: `5325.81 MB` RAM, `7.09 tok/s`, trung bình `9.06 s`, thuần tiếng Việt `100%`, đạt `11/12` (`91.67%`).
    - `qwen2.5:7b`: `4835.05 MB` RAM, `8.01 tok/s`, trung bình `8.62 s`, thuần tiếng Việt `100%` (không lẫn CJK khi có system prompt chặt), đạt `12/12` (`100%`).
  - Viết bộ kiểm thử [test_ollama_client_and_health.py](../backend/tests/ai/test_ollama_client_and_health.py) và tick `[x]` task `1.3.5.2` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Giữ mặc định `OLLAMA_MODEL=gemma3:4b` (nhẹ `2.69 GiB` RAM, tốc độ sinh token cao nhất) + `OLLAMA_FALLBACK_MODEL=llama3.1:8b`, đồng thời cung cấp đầy đủ số liệu cả `qwen2.5:7b` để PO/PM duyệt chốt chính thức tại Spike `US-15` (Sprint 2).
  - Bắt buộc tách lớp `guardrails.py` ở Sprint 3 để chặn prompt injection/dị ứng/ngoài phạm vi bằng rule trước khi gọi LLM nhỏ.
- **Vấn đề / Blocker:**
  - Không có blocker; chạy thực tế trên CPU không có GPU rời nên lượt đầu chưa cache KV mất `15–26s`, cần giữ `keep_alive` và rút gọn system prompt khi vào Sprint 2–5 để đạt KPI `<= 5s`.
- **Kiểm thử đã chạy:**
  - Kiểm chứng trực tiếp `GET /api/v1/chat/health` với `ollama.exe serve` thật đang chạy → HTTP `200 OK` (`status="ok"`, `active_model="gemma3:4b"`, `is_fallback=false`).
  - Back-end `pytest -v` (`tests/core/` + `tests/ai/`): đạt 100%.
- **Bước tiếp theo:**
  1. AI Dev tạo nhánh từ `develop` gắn mã Jira `MC-<số>`, commit và push lên GitHub để mở PR vào `develop`.
  2. Sang Sprint 2: trình bày [BENCHMARK_REPORT.md](../ollama/BENCHMARK_REPORT.md) để PO & PM chốt model (`US-15`), sau đó dựng `rag_retriever.py`, `prompts.py` và `seed_ai.py`.

### [2026-11-27 17:45 GMT+7] — Antigravity AI + AI Dev (Nguyễn Đoàn Trường Vũ) | WBS: `1.3.5.1`
- **Mục tiêu phiên:** Tạo `backend/app/models/ai_models.py` (`knowledge_docs`, `chat_sessions`, `chat_messages`) và Alembic migration nhánh `ai`, tuân thủ tuyệt đối Zero File-Overlap (không sửa `core_models.py` hay `alembic/env.py`).
- **Đã hoàn thành:**
  - Thiết lập môi trường ảo `backend/.venv` và cài đặt đầy đủ phụ thuộc từ [requirements.txt](../backend/requirements.txt).
  - Tạo [ai_models.py](../backend/app/models/ai_models.py) định nghĩa 3 bảng ORM SQLAlchemy 2.0: `KnowledgeDoc` (`knowledge_docs`), `ChatSession` (`chat_sessions` dùng `Uuid(as_uuid=True)`, hạn mặc định `90 ngày` theo `GMT+7`) và `ChatMessage` (`chat_messages` với `masked_content`, `response_meta_json`, `feedback`, `is_fallback`, `latency_ms`), dùng quan hệ một chiều tới `User` để không chạm vào `core_models.py`.
  - Tạo [20261127_0001_ai_initial_tables.py](../backend/alembic/versions/20261127_0001_ai_initial_tables.py) (`branch_labels = ("ai",)`, `down_revision = None`, `depends_on = ("20261126_0001_core",)`) tách nhánh `ai` độc lập khỏi nhánh `core` nhưng đảm bảo thứ tự tạo/xóa phụ thuộc `users.id`.
  - Tạo bộ kiểm thử [test_ai_models_and_migration.py](../backend/tests/ai/test_ai_models_and_migration.py) kiểm chứng `alembic upgrade heads` / `downgrade base` đủ 16 bảng, DDL PostgreSQL (`UUID`, `TIMESTAMPTZ`, `ON DELETE SET NULL`/`CASCADE`, `CheckConstraint`), CRUD & toàn vẹn dữ liệu, và Zero File-Overlap.
  - Cập nhật trạng thái hoàn thành WBS `1.3.5.1` trong [ROADMAP.md](ROADMAP.md) và ghi nhật ký tại [SESSION_LOG.md](SESSION_LOG.md).
- **Quyết định chốt:**
  - Dùng `down_revision = None` + `depends_on = ("20261126_0001_core",)` kèm `branch_labels = ("ai",)` để `core@head` và `ai@head` hoàn toàn độc lập khi `Dev Fullstack` và `AI Dev` tạo migration song song, đồng thời `alembic upgrade heads` vẫn chạy đúng thứ tự `core` trước `ai`.
- **Vấn đề / Blocker:**
  - Không có blocker; Docker daemon chưa bật trên máy local nên kiểm thử SQLite online + xuất DDL PostgreSQL offline (`alembic upgrade heads --sql`).
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: toàn bộ test `tests/core/` và `tests/ai/` đạt.
  - `alembic heads` hiển thị 2 head độc lập (`20261126_0001_core (core)` và `20261127_0001_ai (ai)`).
- **Bước tiếp theo:**
  1. AI Dev tự tạo nhánh theo quy ước Jira `MC-<số>` từ `develop`, commit và push lên GitHub để mở PR vào `develop`.
  2. Triển khai tiếp task `1.3.5.2`: Benchmark `>= 2` model Ollama trên `>= 10` câu tiếng Việt & dựng `OllamaClient` + `/api/v1/chat/health`.

### [2026-11-26 18:25 GMT+7] — Antigravity AI + PM/SM (Trần Hoàng Phúc) | Nhánh: `MC-70-pm-lưu-baseline-ms-project-m-2-lập-do-r-do-d-sổ-rủi-ro-va-chốt-sandbox` | Jira: `MC-70`
- **Mục tiêu phiên:** Giải thích nhiệm vụ `MC-70` cho PM/SM và hoàn tất toàn bộ 4 đầu ra của `MC-70` (Baseline MS Project `M2`, bộ tiêu chí `DoR/DoD v1.0`, `Sổ rủi ro v1.0`, phê duyệt chốt cổng thanh toán Sandbox + Email/SMS theo đề xuất của Dev Fullstack ở `MC-69`).
- **Đã hoàn thành:**
  - Trích xuất 100% bảng WBS (`164` dòng, `640` giờ công, `BAC = 63.625.000 VNĐ`), `4` tài nguyên (`50%` Max Units) và `105` phân công từ [WBS 56 ngày](references/WBS_QL09-W_Website_Dat_Ban_Nha_Hang_Chatbot_AI_56Ngay.xlsx) sang tệp chuẩn Microsoft Project XML [MS_PROJECT_BASELINE_M2.xml](MS_PROJECT_BASELINE_M2.xml) đã nhúng sẵn `<Baseline><Number>0</Number>...</Baseline>` trên mọi Task, Resource và Assignment.
  - Tạo [BASELINE_M2_REPORT.md](BASELINE_M2_REPORT.md) tổng hợp 3 đường cơ sở Phạm vi – Tiến độ – Chi phí (`BAC = 63.625.000 VNĐ`, Dự phòng `6.362.500 VNĐ`, tổng `69.987.500 VNĐ`), bảng `PV` lũy kế EVM Sprint 0–7 và hướng dẫn mở `.xml` lưu `.mpp` trong MS Project.
  - Ban hành [DOR_DOD_QUALITY.md](DOR_DOD_QUALITY.md) (`DoR/DoD v1.0` ở 3 cấp Story/Sprint/Release, checklist Luật thép kỹ thuật, lịch Scrum `WBS 1.3.1.2` và quy trình `CR/CCB` sau mốc `M2`).
  - Lập [RISK_REGISTER.md](RISK_REGISTER.md) (`v1.0`) với ma trận đánh giá `5 × 5` và `12` rủi ro chi tiết (`R01`–`R12`), gắn người phụ trách và phương án ứng phó.
  - Cập nhật [PAYMENT_EMAIL_SMS_RESEARCH.md](PAYMENT_EMAIL_SMS_RESEARCH.md) ghi nhận quyết định phê duyệt chính thức ngày `26/11/2026` của PM/SM (`MC-70`) đối với đề xuất của Dev Fullstack (`VNPay Sandbox` chính, `MoMo Sandbox` dự phòng, `Brevo + Mailpit` Email, `SpeedSMS/eSMS <= 200.000 VNĐ` bật qua `SMS_ENABLED`).
  - Cập nhật đồng bộ trạng thái mốc `M2` và tick `[x]` task `MC-70` trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Chốt **VNPay Sandbox** (chính) + **MoMo Sandbox** (dự phòng); **Brevo Free + Mailpit** (Email); **SpeedSMS/eSMS gói `<= 200.000 VNĐ`** (`SMS_ENABLED`) cho nhắc lịch `2h`.
  - Khóa Baseline `M2` (`56 ngày`, `640h`, `45 US MVP = 202 SP`, `BAC = 63.625.000 VNĐ`); mọi thay đổi sau `29/11/2026` đi qua quy trình `CR/CCB`.
- **Vấn đề / Blocker:**
  - Máy hiện tại chưa cài đặt `Microsoft Project` (`WINPROJ.EXE`), vì vậy đã xuất sẵn định dạng chuẩn `.xml` MSPDI kèm Baseline `0` để PM mở bằng Microsoft Project trên máy cá nhân/trường và `Save As .mpp` đính kèm ảnh chụp lên Jira `MC-70`.
- **Kiểm thử đã chạy:**
  - Kiểm tra tự động parse XML `MS_PROJECT_BASELINE_M2.xml` (`164` Task, `640h`, `BAC = 63.625.000 VNĐ`, `4` Resource, `105` Assignment có đủ `Baseline 0`), kiểm tra liên kết Markdown nội bộ, quy chuẩn nhánh PR `MC` và `git status` chỉ trong `docs/`.
- **Bước tiếp theo:**
  1. PM push nhánh `MC-70-...` lên GitHub và mở Pull Request `[MC-70] [PM] Lưu Baseline MS Project (M2), lập DoR/DoD, Sổ rủi ro và chốt Sandbox` vào `develop`.
  2. Mở [MS_PROJECT_BASELINE_M2.xml](MS_PROJECT_BASELINE_M2.xml) bằng Microsoft Project → `Save As .mpp` và chụp ảnh Tracking Gantt / Resource Sheet đính kèm vào Jira `MC-70`.
  3. Theo dõi `Dev Fullstack` (`US-05`..`US-08`), `PO/BA` (`US-03`) và `AI Dev` (`ai_models.py`, benchmark Ollama) hoàn thành Sprint 1 trước mốc `M2 (29/11/2026)`.

### [2026-11-26 16:11 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-14-us-04-dang-ky-tai-khoản` | Jira: `MC-14`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-14` lên `origin/develop` (sau PR #13) và triển khai trọn vẹn **`[US-04]` Đăng ký tài khoản** (`FR-01`: chống trùng Email/SĐT, băm mật khẩu `bcrypt`, gửi & xác thực email một lần, báo lỗi rõ theo từng trường nhập).
- **Đã hoàn thành:**
  - Xây dựng [security.py](../backend/app/core/security.py): băm mật khẩu một chiều bằng `bcrypt` (`rounds=12`) và sinh/băm token một lần bằng `SHA-256`.
  - Xây dựng [email_service.py](../backend/app/services/email_service.py): hỗ trợ 3 chế độ gửi mail (`console` cho local/test, `smtp`/Mailpit và `brevo` REST API) kèm tự động retry tối đa `3 lần` theo `MC-69`.
  - Xây dựng [auth_schemas.py](../backend/app/schemas/auth_schemas.py), [auth_service.py](../backend/app/services/auth_service.py), [auth_router.py](../backend/app/api/v1/auth_router.py) và bộ chuẩn hóa lỗi tiếng Việt trong [main.py](../backend/app/main.py): mở `POST /api/v1/auth/register` (`201`/`409`/`422`), `POST /api/v1/auth/verify-email` và `POST /api/v1/auth/resend-verification`; tự động chuẩn hóa SĐT Việt Nam (`+84...` → `0...`) và email thường để ngăn đăng ký trùng.
  - Xây dựng giao diện [RegisterPage.tsx](../frontend/src/pages/RegisterPage.tsx) và [VerifyEmailPage.tsx](../frontend/src/pages/VerifyEmailPage.tsx) bám sát Figma (`11_dang_ky.png` Desktop & `13_dang_ky_dien_thoai.png` Mobile): nút `Hiện/Ẩn` mật khẩu, validate tức thì trên trình duyệt kết hợp tô đỏ đúng trường lỗi trả về từ API (`field_errors`), gợi ý chuyển sang Đăng nhập khi trùng email.
  - Viết bộ kiểm thử tự động [test_auth_register.py](../backend/tests/core/test_auth_register.py) & [RegisterPage.test.tsx](../frontend/src/test/RegisterPage.test.tsx); cập nhật [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dùng thư viện `bcrypt` trực tiếp (thay `passlib` không còn tương thích Python 3.13+) và chỉ lưu `SHA-256(token)` vào `password_reset_tokens` (`purpose='email_verify'`, hạn `24h`).
- **Vấn đề / Blocker:**
  - Không có blocker.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`13 passed`** (`4` test `US-01` + `5` test `US-02` + `4` test `US-04`).
  - Front-end `npm test` (`vitest run`): **`5 passed`** (`2` test `US-01` + `3` test `US-04`); `npm run build` (`tsc -b && vite build`): **thành công (`0` lỗi)**.
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-14-us-04-dang-ky-tai-khoản` và mở PR `[MC-14] [US-04] Triển khai đăng ký tài khoản khách hàng và xác thực email` vào `develop`.
  2. Triển khai tiếp `US-05` (Đăng nhập & đăng xuất bằng Email/SĐT, JWT có hạn, điều hướng 3 vai trò, khóa tạm 15 phút sau 5 lần sai).

### [2026-11-26 15:45 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-13-us-02-erd-va-migration-csdl` | Jira: `MC-13`
- **Mục tiêu phiên:** Đồng bộ nhánh `MC-13` với `origin/develop` và triển khai trọn vẹn **`[US-02]` ERD và migration CSDL** (ERD lưu trong repo, Alembic tạo đủ bảng trên CSDL trống, ràng buộc CSDL chống trùng bàn), đồng thời xử lý cảnh báo GitGuardian cho biến môi trường mẫu.
- **Đã hoàn thành:**
  - Đồng bộ fast-forward `MC-13` lên `origin/develop` (`1fdf3dd`) và khôi phục [README.md](../README.md) bị rỗng sau merge trước đó.
  - Tạo [docs/ERD.md](ERD.md) lưu sơ đồ Mermaid ERD 16 bảng (13 Core + 3 AI), từ điển ràng buộc toàn vẹn, cơ chế `btree_gist` chống trùng bàn và hướng dẫn vận hành Alembic đa nhánh.
  - Xây dựng đầy đủ **13 bảng ORM Core** tại [core_models.py](../backend/app/models/core_models.py) (`users`, `password_reset_tokens`, `categories`, `dishes`, `dish_price_history`, `areas`, `tables`, `reservations`, `reservation_items`, `deposit_transactions`, `reservation_audit_logs`, `notifications`, `business_configs`) với `TIMESTAMPTZ`, tiền nguyên `VNĐ`, `ON DELETE RESTRICT` chống xóa món/bàn đã có đơn, `unit_price_locked` và `provider_txn_id` unique chống trùng webhook.
  - Thiết lập [alembic.ini](../backend/alembic.ini), [alembic/env.py](../backend/alembic/env.py) (tự động nạp `ai_models.py` không cần sửa file Core) và tạo migration khởi tạo [20261126_0001_core_initial_schema.py](../backend/alembic/versions/20261126_0001_core_initial_schema.py) gắn `branch_labels = ("core",)` kèm `CREATE EXTENSION IF NOT EXISTS btree_gist` và `EXCLUDE USING gist` `ex_reservations_no_overlapping_table_slot`.
  - Thay chuỗi mẫu `emenu_secret` bằng placeholder chuẩn `changeme` trong `.env.example`, `backend/.env.example`, `docker-compose.yml` và loại bỏ mật khẩu mặc định trong `config.py` để không kích hoạt cảnh báo GitGuardian.
  - Viết bộ kiểm thử [test_migrations_and_models.py](../backend/tests/core/test_migrations_and_models.py) và cập nhật [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Dùng `branch_labels = ("core",)` cho chuỗi migration của Dev Fullstack và `alembic upgrade heads` để AI Dev có thể tạo nhánh migration `ai` độc lập 100% (Zero File-Overlap).
  - Bổ sung trạng thái `need_refund` và `refunded` vào `deposit_transactions.status` khớp báo cáo khảo sát VNPay Sandbox (`MC-69`).
- **Vấn đề / Blocker:**
  - Không có blocker về code/test; cần ít nhất `1` thành viên trong nhóm review PR `MC-13` trên GitHub để hoàn tất điều kiện DoD cuối cùng của `US-02`.
- **Kiểm thử đã chạy:**
  - Back-end `pytest -v`: **`9 passed`** (`4` test `US-01` + `5` test `US-02`: kiểm tra `docs/ERD.md`, `alembic upgrade heads` & `downgrade base` trên CSDL trống, xuất DDL PostgreSQL kiểm chứng `btree_gist` & `EXCLUDE USING gist`, kiểm chứng chặn trùng khung giờ & giải phóng khi `expired`, kiểm chứng `ON DELETE RESTRICT` & `provider_txn_id` idempotent).
- **Bước tiếp theo:**
  1. Commit, push nhánh `MC-13-us-02-erd-va-migration-csdl` và mở PR `[MC-13] [US-02] Thiết kế ERD và khởi tạo Alembic migration 13 bảng Core` vào `develop` (nhờ `>= 1` thành viên review).
  2. Triển khai tiếp `US-04` (Đăng ký tài khoản) và `US-05` (Đăng nhập/Đăng xuất + JWT + khóa 15p).

### [2026-11-26 14:55 GMT+7] — Antigravity AI + Dev Fullstack (Nguyễn Văn Tiến) | Nhánh: `MC-11-us-01-khung-dự-an-va-kiến-truc` | Jira: `MC-11`
- **Mục tiêu phiên:** Rà soát bộ 13 màn hình thiết kế Figma mới, tổng hợp lộ trình công việc của Dev Fullstack và triển khai trọn vẹn **`[US-01]` Khung dự án và kiến trúc** (`MC-11`, kiêm hoàn tất skeleton Sprint 0 `1.1.3.2`).
- **Đã hoàn thành:**
  - Cấu hình [.gitignore](../.gitignore) bỏ qua thư mục `figma/` (chỉ lưu local để xem khi code), `.env`, `.venv/`, `node_modules/`, `dist/`.
  - Thiết lập [docker-compose.yml](../docker-compose.yml), [.env.example](../.env.example) và [01_init_extensions.sql](../docker/postgres/init/01_init_extensions.sql) cho PostgreSQL 16 (tự động bật `btree_gist` và múi giờ `Asia/Ho_Chi_Minh`).
  - Khởi tạo `backend/` (FastAPI + SQLAlchemy 2.0 + Pydantic v2 + `psycopg[binary]`): chuẩn hóa `GMT+7` & `VNĐ`, kết nối DB qua `SELECT 1` (đồng bộ session timezone PostgreSQL), mở `GET /health` (`200 OK`), Swagger `/docs`, `GET /api/v1/system/overview`, `GET /api/v1/system/db-check`, và cơ chế tự động gắn `chat_router.py` của AI Dev đảm bảo Zero File-Overlap.
  - Khởi tạo `frontend/` (React 18 + Vite + TypeScript + Tailwind CSS + React Router v6 + TanStack Query + Axios + Vitest): cấu hình Design Tokens Vườn Phố (`#1E4332`, `#F8F7F3`, font Serif/Sans), dựng `CustomerLayout`, `OperationsLayout` và `HomePage` gọi trực tiếp `/health` & `/api/v1/system/overview`.
  - Cập nhật [README.md](../README.md) hướng dẫn đầy đủ cách chạy bằng Docker Compose và chạy trực tiếp trên máy local; tick hoàn thành `US-01` & task skeleton trong [ROADMAP.md](ROADMAP.md).
- **Quyết định chốt:**
  - Giữ thư mục `figma/` (13 file PNG) ở máy local trong `.gitignore` theo yêu cầu của Dev Fullstack.
  - Dùng driver `psycopg[binary]` v3 để tương thích đồng thời Python 3.12 (Docker/CI) và Python 3.14 trên Windows local mà không cần trình biên dịch C.
- **Vấn đề / Blocker:**
  - Máy Windows local hiện chưa cài Docker Desktop / PostgreSQL 16; cần cài Docker Desktop trước khi chạy migration thực tế ở `US-02`.
- **Kiểm thử đã chạy:**
  - Back-end: `pytest -v` → **`4 passed`** (`/health` 200, Swagger `/docs` & `/openapi.json`, `/api/v1/system/overview`, `/api/v1/system/db-check` 200/503).
  - Front-end: `npm test` (`vitest run`) → **`2 passed`**; `npm run build` (`tsc -b && vite build`) → **thành công (`0` lỗi TypeScript)**.
- **Bước tiếp theo:**
  1. Commit thay đổi trên nhánh `MC-11-us-01-khung-dự-an-va-kiến-truc`, push và mở PR `[MC-11] [US-01] Khởi tạo khung dự án và kiến trúc FE/BE/PostgreSQL` vào `develop`.
  2. Cài Docker Desktop (hoặc PostgreSQL 16) để chuẩn bị cho `US-02` (ERD 13 bảng Core + Alembic migration + constraint `btree_gist`).
  3. Triển khai tiếp chuỗi xác thực & phân quyền `US-04` → `US-07` và CI `US-08` trong Sprint 1.

### [2026-11-24 20:15 GMT+7] — Antigravity AI + PM | Nhánh: `MC-65-pm-khởi-tạo-...` | Jira: `MC-65`
- **Mục tiêu phiên:** Đọc toàn bộ 7 tài liệu Word/Excel hiện có và thiết lập bộ 4 tài liệu Markdown chuẩn hóa phục vụ AI Agent, Dev Fullstack, AI Dev và truy vết QLDA.
- **Đã hoàn thành:**
  - Đọc đầy đủ 7 tài liệu gốc (`PHAT_BIEU_BAI_TOAN`, `TON_CHI_DU_AN`, `PHAT_BIEU_PHAM_VI`, `SRS v1.1`, `Product Backlog`, `Tong_Hop_Jira_Backlog_v2.xlsx`, `WBS_56Ngay.xlsx`) và cấu hình repo (`README.md`, `CONTRIBUTING.md`, `.github/`).
  - Di chuyển 7 file `.docx`/`.xlsx` gốc vào `docs/references/` để lưu tạm trước khi PM loại bỏ.
  - Xóa file rỗng `sqlite_mcp_server.db` (`0 bytes`).
  - Tạo [AGENTS.md](../AGENTS.md) ở thư mục gốc (`<= 100` dòng) quy định Tech Stack, Zero File-Overlap, luật thép nghiệp vụ/bảo mật, GitFlow/Jira `MC` và quy trình cập nhật docs.
  - Tạo [docs/SYSTEM_SPEC.md](SYSTEM_SPEC.md) tự chứa 100%: bài toán, KPI, In/Out-of-Scope, Make-or-Buy, kiến trúc + Mermaid, Chatbot AI 5 lớp, phân quyền, vòng đời 7 trạng thái, đủ `18 FR` (`FR-01`–`FR-18`), `6 NFR` (`NFR-01`–`NFR-06`), `[Đề xuất kỹ thuật]` ERD 16 bảng + constraint `btree_gist` + Chat API Contract, ma trận truy vết & DoD.
  - Tạo [docs/ROADMAP.md](ROADMAP.md) tự chứa 100%: nhân sự 4 thành viên (`640h`), 10 Component Jira, ngân sách `69.987.500 VNĐ` + PV/EVM, 8 mốc `M1–M6`, 10 Epic, trọn bộ `45 US MVP` (`202 SP`) + `26 Task` chia theo Sprint 0–7, `9 US dự phòng` (`50 SP`), Scrum/DoR/DoD/CR-CCB & Sổ rủi ro.
  - Khởi tạo `docs/SESSION_LOG.md` và cập nhật mục liên kết tài liệu trong [README.md](../README.md).
- **Quyết định chốt:**
  - Chuẩn hóa mã Jira toàn repo theo **`MC`** (thay `SCRUM`/`QL` trong tài liệu gốc).
  - Chuẩn hóa nhân sự **4 thành viên** (`PM/SM`, `PO/BA`, `Dev Fullstack`, `AI Dev` — bỏ bản nháp 5 thành viên `TV1–TV5`).
  - Gắn nhãn rõ `[Đề xuất kỹ thuật]` cho các phần thiết kế chi tiết chưa có trong SRS (Vite/TS/Tailwind, SQLAlchemy 2.0, ERD 16 bảng, Chat Contract).
- **Vấn đề / Blocker:**
  - Nhánh Git hiện tại không khớp regex CI `.github/workflows/pr-check.yml` (cần tạo nhánh `docs/MC-65-init-project-docs` trước khi mở PR).
- **Kiểm thử đã chạy:**
  - Kiểm tra cấu trúc thư mục, độ dài `AGENTS.md` (`<= 100` dòng), quét đủ `18 FR`, `6 NFR`, `10 Epic`, `54 US` và kiểm tra không còn placeholder (`TBD`/`TODO`).
- **Bước tiếp theo:**
  1. Rà soát 4 file Markdown mới; sau khi hài lòng có thể xóa thư mục `docs/references/`.
  2. Chuyển sang nhánh chuẩn `docs/MC-65-init-project-docs`, commit và mở PR vào `develop`.
  3. Hoàn tất 3 task kỹ thuật còn lại của Sprint 0 (skeleton FE/BE/PG, khảo sát Sandbox, cài Ollama local + chốt Chat Contract) để bắt đầu **Sprint 1 (`US-01`..`US-08`)**.
