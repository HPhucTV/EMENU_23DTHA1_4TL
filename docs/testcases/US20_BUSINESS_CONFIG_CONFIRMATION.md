# XÁC NHẬN THAM SỐ NGHIỆP VỤ MẶC ĐỊNH — `US-20` (SPRINT 3)

| Thông tin tài liệu | Chi tiết |
| :--- | :--- |
| **Dự án / Mã đề tài** | Website đặt bàn và đặt món trước cho nhà hàng tích hợp Chatbot AI — E-menu (`QL09-W`) |
| **Đơn vị áp dụng** | Nhà hàng Ẩm thực Vườn Phố (01 cơ sở tại TP. Hồ Chí Minh · Tiền tệ `VNĐ` · Múi giờ `GMT+7`) |
| **Mã Jira liên quan** | `MC-77` *(Task BA Sprint 3)* · `MC-30` *(`[US-20] Cấu hình tham số nghiệp vụ`)* |
| **Epic / FR / Mốc** | `EP-03` · `FR-05`, `FR-06`, `FR-07`, `FR-09`, `FR-10` · Mốc `M3` (`Tag v0.1` — `13/12/2026`) |
| **Mã WBS / Phân loại** | `1.7.2.1` *(và tham chiếu cấu hình cho `1.7.3.4`)* · **MVP** |
| **Sprint mục tiêu** | **Sprint 3** (`07/12 – 13/12/2026`) |
| **Vai trò phụ trách** | **PO/BA** (Võ Đăng Khoa) |
| **Bên tiếp nhận & áp dụng** | PM/SM (Trần Hoàng Phúc), Dev Fullstack (Nguyễn Văn Tiến), AI Dev (Nguyễn Đoàn Trường Vũ) |
| **Nguồn đối chiếu mã nguồn** | `backend/scripts/seed_core.py`, `backend/app/models/core_models.py`, `backend/app/services/availability_service.py` |

---

## 1. Mục đích tài liệu

Tài liệu này chốt chính thức **bộ tham số nghiệp vụ mặc định (`business_configs`)** cho **Nhà hàng Ẩm thực Vườn Phố** nhằm:
1. Làm căn cứ thống nhất cho `PM/SM` và `Dev Fullstack` triển khai **`[US-20]` Cấu hình tham số nghiệp vụ** và **`[US-18]` / `[US-21]` / `[US-22]`** trong Sprint 3 (và các luồng đặt cọc/hoàn cọc/nhắc lịch ở Sprint 4–6).
2. Làm dữ liệu chuẩn cho `PO/BA` chạy bộ kiểm thử đặt bàn, kiểm thử đồng thời (`Concurrent Test`), giỏ món & tính cọc.
3. Làm ràng buộc đầu vào cho `AI Dev` khi triển khai `datetime_parser.py` (`GMT+7`, `2h–30 ngày`), `booking_assistant.py` (đọc `FR-05`), và `guardrails.py` (không suy đoán sai chính sách cọc/hủy).

---

## 2. Bảng chốt 15 tham số mặc định đã khởi tạo trong `business_configs`

Toàn bộ 15 khóa dưới đây đã khớp 100% với `SAMPLE_BUSINESS_CONFIGS` trong `backend/scripts/seed_core.py`:

| STT | Khóa (`key`) | Giá trị mặc định chốt | Kiểu & Miền hợp lệ (Validation) | FR / US áp dụng | Mô tả nghiệp vụ |
| :---: | :--- | :---: | :--- | :--- | :--- |
| 1 | `timezone` | `"Asia/Ho_Chi_Minh"` | Chuỗi IANA TZ (`Asia/Ho_Chi_Minh`) | Toàn hệ thống (`NFR-03`) | Múi giờ chuẩn hệ thống (`GMT+7`). Mọi hiển thị và so sánh khung giờ dùng múi giờ này. |
| 2 | `currency` | `"VND"` | Chuỗi mã tiền tệ (`VND`) | `FR-02..FR-13` | Đơn vị tiền tệ chuẩn (`VNĐ` / `₫`), lưu số nguyên `Integer`. |
| 3 | `opening_hour` | `"10:00"` | Chuỗi `HH:MM` (24h), `< closing_hour` | `FR-05`, `FR-13`, `FR-14` | Giờ mở cửa phục vụ hằng ngày (`GMT+7`). |
| 4 | `closing_hour` | `"22:00"` | Chuỗi `HH:MM` (24h), `closing - opening >= serving_duration_minutes` | `FR-05`, `FR-13`, `FR-14` | Giờ đóng cửa phục vụ hằng ngày (`GMT+7`). Lượt cuối hợp lệ với mặc định `90p` là `20:30` (`20:30–22:00`). |
| 5 | `slot_step_minutes` | `30` | Số nguyên (`15`, `30` hoặc `60` phút) | `FR-05` (`US-17`, `US-19`) | Bước chia khung giờ bắt đầu đặt bàn (`10:00`, `10:30`, ..., `20:30`). |
| 6 | `serving_duration_minutes` | `90` | Số nguyên (`30` – `240` phút) | `FR-05` (`US-17`, `US-18`, `US-20`) | Thời lượng mặc định mỗi lượt dùng bữa (`90 phút`). Dùng tính khoảng `[start_at, end_at)` chống trùng bàn. |
| 7 | `min_advance_hours` | `2` | Số nguyên (`>= 1` giờ) | `FR-05` (`US-17`, `US-18`) | Thời gian đặt bàn trước tối thiểu so với thời điểm hiện tại (`2 giờ`). |
| 8 | `max_advance_days` | `30` | Số nguyên (`1` – `90` ngày) | `FR-05` (`US-17`, `US-18`) | Thời gian đặt bàn trước tối đa tính từ ngày hiện tại (`30 ngày`). |
| 9 | `temp_hold_minutes` | `10` | Số nguyên (`5` – `30` phút) | `FR-05` (`US-18`, `US-19`, `US-20`) | Thời gian giữ bàn tạm thời ở trạng thái `pending_deposit` trước khi tự chuyển `expired`. |
| 10 | `preorder_edit_cutoff_hours` | `2` | Số nguyên (`>= 1` giờ) | `FR-06` (`US-20`, `US-21`) | Hạn chót cho phép khách chỉnh sửa/hủy món đặt trước (`2 giờ` trước `start_at`). |
| 11 | `deposit_percent_with_food` | `30` | Số nguyên (`1` – `100` %) | `FR-06`, `FR-07` (`US-20`, `US-22`, `US-24`) | Tỷ lệ tiền cọc mặc định khi đơn có đặt món trước (`30%` tổng tiền món `total_food_amount`). |
| 12 | `deposit_min_per_guest_vnd` | `50000` | Số nguyên (`>= 0` VNĐ) | `FR-06`, `FR-07` (`US-20`, `US-22`) | Mức tiền cọc tối thiểu theo đầu khách khi đơn **không đặt món trước** (`50.000 VNĐ × guest_count`). |
| 13 | `refund_full_hours` | `24` | Số nguyên (`> refund_half_hours`) | `FR-09` (`US-20`, `US-26`) | Hủy đơn trước giờ hẹn `>= 24 giờ`: hoàn **100%** tiền cọc đã thanh toán. |
| 14 | `refund_half_hours` | `2` | Số nguyên (`>= 0` và `< refund_full_hours`) | `FR-09` (`US-20`, `US-26`) | Hủy đơn trước giờ hẹn từ `2 giờ` đến `< 24 giờ`: hoàn **50%**; dưới `2 giờ` hoặc `no_show`: **0%**. |
| 15 | `noshow_grace_minutes` | `15` | Số nguyên (`5` – `60` phút) | `FR-08` (`US-32`) | Quá `15 phút` sau `start_at` mà chưa `check_in`: hệ thống nhắc nhân viên xử lý hoặc đánh dấu `no_show`. |

---

## 3. Tham số đề xuất bổ sung cho `US-20` (Mốc nhắc lịch & Giới hạn giỏ món)

Theo tiêu chí chấp nhận của `US-20` (*"Cấu hình thời lượng lượt, thời gian giữ chỗ, mức cọc, mốc hoàn cọc, **mốc nhắc lịch**, hạn chót sửa món"*), PO/BA chốt bổ sung thêm **03 khóa nhắc lịch** (phục vụ `FR-10` / `US-38`) và **01 khóa giới hạn số lượng món** (`FR-06` / `US-21`) vào `business_configs` để PM/Dev thống nhất lưu trữ:

| STT | Khóa đề xuất (`key`) | Giá trị mặc định chốt | Kiểu & Miền hợp lệ | FR / US áp dụng | Mô tả nghiệp vụ |
| :---: | :--- | :---: | :--- | :--- | :--- |
| 16 | `reminder_first_hours` | `24` | Số nguyên (`> reminder_second_hours`) | `FR-10` (`US-20`, `US-38`) | Mốc tự động gửi email nhắc lịch lần 1 trước giờ hẹn (`24 giờ`). |
| 17 | `reminder_second_hours` | `2` | Số nguyên (`>= 1` và `< reminder_first_hours`) | `FR-10` (`US-20`, `US-38`) | Mốc tự động gửi nhắc lịch lần 2 trước giờ hẹn qua Email (và SMS nếu bật, `2 giờ`). |
| 18 | `sms_reminder_2h_enabled` | `false` | Boolean (`true` / `false`) | `FR-10` (`US-38`) | Bật/tắt kênh SMS cho mốc nhắc trước `2 giờ` nhằm kiểm soát chi phí vận hành. |
| 19 | `max_quantity_per_dish` | `20` | Số nguyên (`1` – `50`) | `FR-06` (`US-21`) | Số lượng tối đa cho mỗi món trong 1 đơn đặt trước (khớp check constraint `quantity <= 20` trong `reservation_items`). |

---

## 4. Quy tắc nghiệp vụ bắt buộc khi cấu hình tham số (`US-20`)

1. **Phân quyền RBAC chặt chẽ (`FR-01`, `US-20`)**:
   - Chỉ vai trò **`manager`** (Quản lý) được phép gọi API cập nhật và truy cập giao diện `/ops/settings`.
   - Vai trò `staff` (Nhân viên), `customer` (Khách hàng) hoặc chưa đăng nhập khi gọi endpoint cập nhật phải bị từ chối với mã `403 Forbidden` (hoặc `401 Unauthorized`) và ghi nhận sự kiện `rbac_access_denied` vào `reservation_audit_logs`.
   - Có thể mở endpoint read-only công khai (hoặc nhúng trong `GET /api/v1/availability`) để hiển thị quy tắc đặt bàn (`opening_hour`, `closing_hour`, `slot_step_minutes`, `serving_duration_minutes`, `min_advance_hours`, `max_advance_days`, `temp_hold_minutes`) cho khách hàng và Chatbot AI.
2. **Nguyên tắc không hồi tố (*Non-retroactive*)**:
   - Mọi thay đổi tham số trong `business_configs` **chỉ áp dụng cho các đơn đặt chỗ được tạo mới sau thời điểm lưu cấu hình**.
   - Các đơn đã tạo trước đó (`pending_deposit`, `confirmed`, `checked_in`) **bắt buộc giữ nguyên**: khung giờ `[start_at, end_at)` đã khóa, `hold_expires_at`, `deposit_required`, `unit_price_locked` của từng món và chính sách hoàn cọc tại thời điểm đặt.
3. **Kiểm tra ràng buộc toàn vẹn chéo trước khi lưu**:
   - `opening_hour < closing_hour` và khoảng cách tối thiểu đủ 1 lượt phục vụ (`>= serving_duration_minutes`).
   - `refund_half_hours < refund_full_hours` và `reminder_second_hours < reminder_first_hours`.
   - Từ chối lưu (`400 Bad Request` / `422 Unprocessable Entity`) nếu giá trị âm, sai định dạng giờ `HH:MM` hoặc ngoài miền hợp lệ.
4. **Truy vết kiểm toán (`Audit Log`)**:
   - Mỗi lần cập nhật cấu hình thành công phải lưu lịch sử gồm: người thực hiện (`actor_id`), thời điểm `GMT+7`, khóa cấu hình, `old_value` và `new_value`.

---

## 5. Dữ liệu nền mẫu (Khu vực, Bàn & Món) dùng chung cho Test Case & AI Sprint 3

Khớp 100% với `backend/scripts/seed_core.py` (`US-16`):

- **3 Khu vực (`areas`) & 20 Bàn (`tables` — 19 `active`, 1 `inactive`)**:
  - **`KV-SV` — Sân vườn (8 bàn, 32 chỗ)**: `SV-01` (2 chỗ, không ghép), `SV-02` (2 chỗ, ghép), `SV-03` (4 chỗ, ghép), `SV-04` (4 chỗ, ghép), `SV-05` (4 chỗ, không ghép), `SV-06` (6 chỗ, ghép), `SV-07` (6 chỗ, ghép), **`SV-08` (4 chỗ, `status = inactive`)**.
  - **`KV-TT` — Tầng trệt (8 bàn, 36 chỗ)**: `TT-01` (2 chỗ, không ghép), `TT-02` (2 chỗ, ghép), `TT-03` (4 chỗ, ghép), `TT-04` (4 chỗ, ghép), `TT-05` (4 chỗ, không ghép), `TT-06` (6 chỗ, ghép), `TT-07` (6 chỗ, ghép), `TT-08` (8 chỗ, không ghép).
  - **`KV-VIP` — Phòng riêng VIP (4 phòng, 42 chỗ, đều không ghép)**: `VIP-01` (8 chỗ), `VIP-02` (10 chỗ), `VIP-03` (12 chỗ), `VIP-04` (12 chỗ).
- **Thực đơn mẫu kiểm thử `US-21` / `US-22` (36 món)**:
  - **Đang bán (`available` — 32 món)**, ví dụ bộ 4 món chuẩn trong kịch bản mẫu:
    - `VP-KV01` *Gỏi ngó sen tôm thịt*: `145.000 VNĐ`
    - `VP-MC01` *Bò cuốn lá lốt nướng than*: `185.000 VNĐ`
    - `VP-MC02` *Cơm chiên trái thơm hạt điều*: `125.000 VNĐ`
    - `VP-CH01` *Nấm kho tiêu xanh niêu đất*: `95.000 VNĐ`
    - *(Tổng 4 món = `550.000 VNĐ` → Tiền cọc 30% = `165.000 VNĐ`)*
  - **Tạm hết (`out_of_stock` — 3 món)**: `VP-HS02` (*Tôm càng xanh nướng muối ớt*), `VP-HS06` (*Cua Cà Mau rang me*), `VP-LC02` (*Canh chua cá bông lau Nam Bộ*).
  - **Ngừng bán (`discontinued` — 1 món)**: `VP-OLD01` (*Lẩu cua đồng mùa cũ*).

---

## 6. Xác nhận chốt áp dụng Sprint 3

| Vai trò | Họ và tên | Nội dung xác nhận | Trạng thái |
| :--- | :--- | :--- | :---: |
| **PO/BA** | Võ Đăng Khoa | Soạn thảo, đối chiếu SRS & dữ liệu Nhà hàng Ẩm thực Vườn Phố | Đã chốt (`MC-77`) |
| **PM/SM** | Trần Hoàng Phúc | Đã triển khai API/UI `/ops/settings`, RBAC, audit log & kiểm thử tự động `US-20` (`PR #52`) | Đã hoàn tất (`MC-30`) |
| **Dev Fullstack** | Nguyễn Văn Tiến | Áp dụng quy tắc giữ chỗ, giỏ món, giá chốt, tính cọc (`US-18..22`) | Đã đồng bộ `seed_core.py` |
| **AI Dev** | Nguyễn Đoàn Trường Vũ | Áp dụng `opening_hour/closing_hour`, `2h–30d`, `GMT+7` trong Parser & Slot-filling | Tiếp nhận (`MC-78`) |
