# SỔ ĐĂNG KÝ VÀ QUẢN LÝ RỦI RO DỰ ÁN — RISK REGISTER (v1.1)

**Dự án:** Website đặt bàn và đặt món trước cho nhà hàng tích hợp chatbot AI (`QL09-W`)  
**Đơn vị áp dụng:** Nhà hàng Ẩm thực Vườn Phố | **Task Jira:** `MC-70` (khởi tạo), `MC-76` (rà soát M3) | **Mã WBS:** `1.3.1.1`, `1.7.1.3`  
**Phiên bản:** `v1.1` (`13/12/2026` — Rà soát cuối Sprint 3 / Mốc `M3`) | **Chủ sở hữu Sổ rủi ro:** **Trần Hoàng Phúc** (`PM/SM`)  
**Quỹ dự phòng rủi ro (`10% × BAC`):** **`6.200.000 VNĐ`** *(chỉ giải ngân khi có CR hoặc sự cố được duyệt; đã tối ưu từ `6.362.500 VNĐ` tại `M2` sau khi chuyển 100% hạ tầng sang gói Free Tier `0đ`)*

---

## 1. Thang đo & Ma trận Đánh giá Rủi ro (`5 × 5`)

- **Xác suất xảy ra (`P` — Probability):** `1` Rất thấp (`< 10%`) · `2` Thấp (`10–30%`) · `3` Trung bình (`30–50%`) · `4` Cao (`50–70%`) · `5` Rất cao (`> 70%`).
- **Mức độ tác động (`I` — Impact):** `1` Không đáng kể · `2` Nhẹ · `3` Trung bình *(trễ 1–2 ngày / tăng công nhẹ)* · `4` Nghiêm trọng *(ảnh hưởng mốc M2–M6 / tính năng cốt lõi)* · `5` Thảm họa *(sai đề tài / mất dữ liệu / rò rỉ bảo mật / trễ Go-live `10/01`)*.
- **Điểm rủi ro (`R = P × I`):**
  - **`15 – 25` (Đỏ — Rất cao):** Hành động phòng ngừa bắt buộc ngay, theo dõi hằng ngày tại Daily Scrum.
  - **`8 – 14` (Cam — Cao):** Có kế hoạch giảm thiểu cụ thể và kiểm tra hằng tuần trong Sprint Review.
  - **`4 – 7` (Vàng — Trung bình):** Theo dõi định kỳ cuối mỗi Sprint.
  - **`1 – 3` (Xanh — Thấp):** Chấp nhận và ghi nhận giám sát.

---

## 2. Danh mục Rủi ro Dự án v1.0 (`R01` – `R12`)

| Mã | Nhóm | Mô tả rủi ro & Nguyên nhân | P | I | Điểm (`R`) | Mức độ | Biện pháp phòng ngừa (`Mitigation`) | Kế hoạch ứng phó (`Contingency`) & Trigger | Chủ sở hữu (`Owner`) | Trạng thái |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- | :--- | :---: |
| **`R01`** | Kỹ thuật & DB | **Trùng bàn khi đặt đồng thời (*Double Booking*):** Hai khách cùng chọn 1 bàn và 1 khung giờ trong tích tắc gây xung đột dữ liệu. | 2 | 5 | **`10`** | **Cao** | Khóa giữ chỗ `10p` trong cùng DB transaction (`FOR UPDATE`) + constraint PostgreSQL `btree_gist`; đã hoàn tất Concurrent Test 2/5/10 luồng ở `US-18` (`MC-28`). | Khi PostgreSQL ném `ExclusionViolation` → API trả `HTTP 409 Conflict` kèm gợi ý khung giờ/bàn trống gần nhất để khách chọn lại. | `Dev Fullstack` | **Đã kiểm soát tốt** *(chờ test PG16 Staging ở S4 trước khi đóng hẳn)* |
| **`R02`** | AI & Bảo mật | **Chatbot AI ảo giác (*Hallucination*) hoặc rò rỉ PII:** Bot bịa giá/món không có thật, cam kết sai về dị ứng y tế, tự báo "đã đặt bàn thành công", hoặc gửi họ tên/SĐT/email khách lên LLM. | 2 | 5 | **`10`** | **Cao** | RAG thuần từ PostgreSQL thật; đã triển khai `pii_masker.py` v1 & `guardrails.py` (`MC-79`, `56` tests pass); QA test `>= 20` câu adversarial (`US-34`). | Phát hiện câu sai trên log/feedback `unhelpful` → siết system prompt, cập nhật bộ lọc keyword/regex từ chối và vá bổ sung test case hồi quy AI. | `AI Dev` & `PO/BA` | Đang kiểm soát *(`MC-79` merged; tiếp tục kiểm thử S5–S6)* |
| **`R03`** | Hiệu năng AI | **LLM trên Ollama lẫn ngôn ngữ hoặc phản hồi `> 5s`:** Thử nghiệm Tuần 0 cho thấy `qwen2.5:7b` bị lẫn tiếng Trung và máy test chạy `100% CPU` dễ chậm khi prompt dài. | 3 | 4 | **`12`** | **Cao** | Đã chốt `gemma3:4b` tại Spike `US-15` (`13.54 tok/s`, `2.69 GiB` RAM) + dự phòng `llama3.1:8b`; `keep_alive` trên Staging/Prod. | Nếu `gemma3:4b` kém ổn định khi chạy thực tế → chuyển sang `llama3.1:8b`; đặt timeout chặt và trả `is_fallback: true` điều hướng sang thực đơn/form đặt bàn. | `AI Dev` | Đang theo dõi *(chuẩn bị đóng gói `docker-compose.ollama.yml` ở S4)* |
| **`R04`** | Nghiệp vụ | **Khách đặt bàn nhưng không đến (*No-show*):** Hiện trạng nhà hàng mất `10–15%` đơn do khách đặt rồi bỏ, gây trống bàn và chuẩn bị bếp thừa. | 3 | 4 | **`12`** | **Cao** | Bắt buộc cọc `30%` (hoặc `50.000đ/khách` theo `US-20`/`US-22`) qua VNPay Sandbox; gửi nhắc lịch tự động `24h` (Email) & `2h` (Email/SMS); áp dụng chính sách hoàn cọc `100%/50%/0%`; cảnh báo NV khi trễ `> 15p`. | Nhân viên đánh dấu `Không đến` sau `15p` để giải phóng bàn và ghi nhận tỷ lệ `no-show` vào báo cáo `FR-12` để Quản lý điều chỉnh tham số (`US-20`). | `PO/BA` & `Dev Fullstack` | Đang theo dõi |
| **`R05`** | Nghiệp vụ & Dữ liệu | **Thực đơn đổi giá hoặc hết món sau khi khách đã đặt trước:** Khách đặt món xong thì bếp báo hết hoặc Quản lý đổi giá dẫn đến khiếu nại. | 2 | 3 | **`6`** | **Trung bình** | Đã triển khai khóa bất biến `unit_price_locked` & `deposit_required` tại `US-22` (`MC-32`) + non-retroactive ở `US-20` (`MC-30`); khóa món hết ở `US-21`. | Khi món chuyển `Hết`/`Ngừng bán`, hệ thống chặn chốt đơn (`409 DISH_UNAVAILABLE_FOR_ORDER`) hoặc nhắc NV đổi món trên danh sách bếp `FR-11`. | `Dev Fullstack` | **Đã kiểm soát tốt** *(`US-21`, `US-22` merged)* |
| **`R06`** | Tích hợp ngoài | **Sự cố Callback/IPN cổng thanh toán VNPay Sandbox:** IPN gọi trùng, đến trễ sau `10p` giữ chỗ, sai chữ ký HMAC, hoặc VNPay không gọi được `localhost` khi dev. | 3 | 4 | **`12`** | **Cao** | Đã đăng ký hoàn tất tài khoản **VNPay Sandbox** (`TMN_CODE`/`HASH_SECRET`) và chốt 4 kịch bản kiểm thử IPN tại mốc `M3` (`MC-76`); dùng HTTPS Staging/Ngrok khi dev `US-25`. | Callback đến trễ sau `10p`: bàn trống → xác nhận, bàn mất → chuyển `need_refund`; nếu `sandbox.vnpayment.vn` gián đoạn kéo dài → kích hoạt adapter dự phòng **MoMo Sandbox**. | `Dev Fullstack` & `PM/SM` | Đang theo dõi *(rủi ro trọng tâm Sprint 4 `US-24/25`)* |
| **`R07`** | Bên liên quan | **Chậm dữ liệu thực tế hoặc trễ lịch UAT từ Nhà hàng Ẩm thực Vườn Phố:** Nhà hàng bận kinh doanh, chậm gửi menu `>= 30–50` món, sơ đồ bàn hoặc lùi lịch nghiệm thu Sprint 7. | 2 | 4 | **`8`** | **Cao** | Đã hoàn tất bộ dữ liệu mẫu chuẩn hóa ẩn danh `US-16` (`36` món, `20` bàn, `10` tri thức AI); `PM/SM` sẽ chốt lịch chạy UAT với nhà hàng ngay trong Sprint 4 (`WBS 1.9.3.3`). | Dùng dữ liệu chuẩn hóa `US-16` cho toàn bộ quá trình dev/Staging; cập nhật bổ sung trước `M5` nếu nhà hàng đổi thực đơn. | `PO/BA` & `PM/SM` | Đã giảm nhẹ *(đủ dữ liệu `US-16`)* |
| **`R08`** | Phạm vi | **Phình phạm vi (*Scope Creep*):** Phát sinh thêm yêu cầu ngoài MVP (`FR-16..18` hoặc POS/VAT/Delivery) làm vỡ tiến độ `8 tuần` và giờ công `640h`. | 3 | 4 | **`12`** | **Cao** | Khóa phạm vi bằng `SCOPE_STATEMENT.md` + `BASELINE_M2_REPORT.md`; cách ly `9 US dự phòng (50 SP)` khỏi MVP; đóng băng tính năng tại **`M5 (03/01/2027)`**. | Mọi đề xuất thay đổi sau `M2` phải lập CR qua Hội đồng **CCB**; từ chối thẳng các tính năng thuộc danh mục `Out-of-Scope`. | `PM/SM` & `PO/BA` | Đang kiểm soát |
| **`R09`** | Quy trình & Code | **Xung đột code hoặc đứt gãy nhánh migration Alembic giữa `FS` và `AI Dev`:** Hai Dev sửa đè model hoặc xung đột file trong Sprint 2–6. | 2 | 4 | **`8`** | **Cao** | Áp dụng cứng quy tắc **Zero File-Overlap**; tách `core_models.py` (13 bảng) và `ai_models.py` (3 bảng); tách 2 nhánh Alembic `core` & `ai` (`alembic upgrade heads`); CI kiểm tra PR. | Nếu phát sinh nhu cầu chỉnh giao điểm → tạo PR riêng thống nhất trước giữa `FS` & `AI`, có `PM/SM` hoặc thành viên còn lại review bắt buộc. | `Dev Fullstack` & `AI Dev` | Đã kiểm soát *(đã tách ở `MC-13`)* |
| **`R10`** | Môi trường | **Sai khác môi trường Local vs Staging:** Máy thành viên Windows chưa cài Docker Desktop / PostgreSQL 16 (như ghi nhận ở `SESSION_LOG.md`), dễ bỏ sót lỗi SQL/GIST hoặc gửi mail khi chạy local. | 3 | 3 | **`9`** | **Cao** | Đóng gói chuẩn `docker-compose.yml` (PG16 + Mailpit) và `docker-compose.ollama.yml`; cấu hình GitHub Actions CI (`US-08`) tự chạy migration & pytest trên dịch vụ PostgreSQL 16 thật trên mọi PR. | Hướng dẫn cài Docker Desktop hoặc kiểm thử chéo qua nhánh Staging chung từ Sprint 4; dùng `Mailpit` / `console` email service cho local. | `Dev Fullstack` | Đang theo dõi |
| **`R11`** | Chi phí & Hạ tầng | **Giới hạn Free Tier (cold-start, RAM/SMS) hoặc tăng công debug làm giảm `CPI`:** Dùng 100% Free Tier (`0đ`) giảm chi phí tiền mặt nhưng có thể gặp cold-start/thiếu RAM container Ollama, đồng thời `+16h` debug S1–S3 đã kéo `CPI` xuống `0,951`. | 3 | 3 | **`9`** | **Cao** | Tắt mặc định `SMS_ENABLED=false` (`MockSMSProvider`) khi local/CI (bật qua `US-20` khi cần); tối ưu kích thước `gemma3:4b`; cấu hình `keep_alive`/healthcheck và giữ chuẩn review PR để hạn chế phát sinh debug. | Nếu Free Tier không đủ tải cho demo `M4`/`M6` hoặc giờ debug tiếp tục tăng → `PM/SM` đề xuất giải ngân từ Quỹ dự phòng `6.200.000 VNĐ` và báo cáo GVHD nếu `CPI < 0,90`. | `PM/SM` & `DevOps` | Đang theo dõi *(EVM S3: `CPI = 0,951`)* |
| **`R12`** | Nhân sự & Lịch | **Giảm năng suất dịp thi học kỳ / Nghỉ Tết Dương lịch `01/01/2027`:** Thời gian thực tế cuối Sprint 6 bị nén do nghỉ lễ, dễ ảnh hưởng mốc Feature Freeze `M5`. | 3 | 3 | **`9`** | **Cao** | Lịch làm bù đã chốt vào thứ Bảy `02/01/2027` và tổ chức Sprint Review Sprint 6 sớm vào `31/12/2026`; duy trì Daily Scrum `15p` phát hiện sớm trễ hạn. | Nếu `Velocity` Sprint 5–6 giảm → ưu tiên hoàn thành luồng cốt lõi (`FR-01..09`, `FR-12..14`) và cân nhắc chuyển `US-37`, `US-38` linh hoạt theo `WBS 1.11.4.2` (có phê duyệt `PO/BA` & GVHD). | `PM/SM` | Đang theo dõi |

---

## 3. Cơ chế Theo dõi & Rà soát Rủi ro Hằng tuần
1. **Tần suất rà soát:** `PM/SM` rà soát trạng thái `R01–R12` tối thiểu **1 lần/tuần** trước buổi Sprint Review (`WBS 1.5.1.1`, `1.7.1.3`, `1.9.1.3`, `1.11.1.3`, `1.13.1.3`, `1.15.5.3`) và đưa rủi ro Đỏ/Cao (`R >= 8`) vào báo cáo tuần gửi GVHD.
2. **Tiêu chí đóng rủi ro:** Rủi ro chỉ được chuyển sang trạng thái `Đã đóng` khi tính năng/biện pháp kiểm soát đã qua kiểm thử xác nhận đạt trên Staging/UAT (VD: `R01` đóng sau khi `US-18` pass Concurrent Test; `R02`/`R03` đóng sau khi `US-34` & `US-40` đạt `>= 80%`).
3. **Báo cáo đóng sổ rủi ro:** Tại **Sprint 7 (`WBS 1.15.5.5`, mốc `M6`)**, `PM/SM` tổng kết toàn bộ rủi ro đã kích hoạt, bài học kinh nghiệm (*Lessons Learned*) và quyết toán quỹ dự phòng `6.200.000 VNĐ`.

---

## 4. Nhật ký Rà soát Sổ Rủi ro Định kỳ

| Phiên bản | Ngày rà soát | Mốc / Sprint | Nội dung cập nhật chính | Người rà soát |
| :---: | :---: | :---: | :--- | :--- |
| **`v1.0`** | `26/11/2026` | `M2` (Sprint 1) | Khởi tạo 12 rủi ro (`R01–R12`) và quỹ dự phòng ban đầu (`6.362.500 VNĐ`) tại `MC-70`. | Trần Hoàng Phúc |
| **`v1.1`** | `13/12/2026` | `M3` (Sprint 3) | Hạ mức rủi ro `R01`, `R02`, `R03`, `R05`, `R07` sau khi merge `US-15..22`, `MC-78`, `MC-79`; xác nhận tài khoản VNPay Sandbox (`R06`); cập nhật quỹ dự phòng `6.200.000 VNĐ` (Free Tier `0đ`) và cảnh báo `CPI = 0,951` (`R11`) tại `MC-76`. | Trần Hoàng Phúc |
