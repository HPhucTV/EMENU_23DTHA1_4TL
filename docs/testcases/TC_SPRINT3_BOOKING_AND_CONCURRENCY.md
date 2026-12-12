# BỘ TEST CASE ĐẶT BÀN, ĐỒNG THỜI (CONCURRENT TEST) & ĐẶT MÓN TRƯỚC — SPRINT 3

| Thông tin tài liệu | Chi tiết |
| :--- | :--- |
| **Dự án / Mã đề tài** | Website đặt bàn và đặt món trước cho nhà hàng tích hợp Chatbot AI — E-menu (`QL09-W`) |
| **Đơn vị áp dụng** | Nhà hàng Ẩm thực Vườn Phố (TP. Hồ Chí Minh · Tiền tệ `VNĐ` · Múi giờ `GMT+7`) |
| **Mã Jira / Epic / WBS** | `MC-77` · `EP-03` & `EP-04` · WBS `1.7.2.1`, `1.7.2.2` |
| **Phạm vi User Story** | `US-17`, `US-18`, `US-19`, `US-20`, `US-21`, `US-22` (`FR-05`, `FR-06`, `US-20`) |
| **Phân loại / Mốc / Sprint** | **MVP** · Mốc `M3` (`Tag v0.1`) · **Sprint 3** (`07/12 – 13/12/2026`) |
| **Vai trò phụ trách** | **PO/BA** (Võ Đăng Khoa) |
| **Cơ sở kỹ thuật đối chiếu** | `availability_router.py`, `availability_service.py`, `core_models.py` (`ex_reservations_no_overlapping_table_slot`), `BookingPage.tsx`, `US20_BUSINESS_CONFIG_CONFIRMATION.md` |

---

## 1. Môi trường & Dữ liệu tiền điều kiện (Preconditions)

1. **CSDL PostgreSQL 16** (bắt buộc cho kiểm thử đồng thời để kích hoạt tiện ích `btree_gist` và constraint `ex_reservations_no_overlapping_table_slot`), đã chạy sạch `alembic upgrade heads`.
2. **Dữ liệu mẫu chuẩn hóa (`seed_core.py`)**:
   - 3 khu vực (`KV-SV`, `KV-TT`, `KV-VIP`), 20 bàn (19 `active`, riêng `SV-08` đang `inactive`), 36 món (32 `available`, 3 `out_of_stock`: `VP-HS02`, `VP-HS06`, `VP-LC02`; 1 `discontinued`: `VP-OLD01`), 15 tham số `business_configs` mặc định (`10:00–22:00`, bước `30p`, lượt `90p`, đặt trước `2h–30 ngày`, giữ chỗ `10p`, cọc `30%`, tối thiểu `50.000đ/khách`).
3. **Tài khoản kiểm thử 3 vai trò**:
   - `customer_1@vuonpho.vn` / `customer_2@vuonpho.vn` (role `customer`, đã xác thực email).
   - `staff@vuonpho.vn` (role `staff`).
   - `manager@vuonpho.vn` (role `manager`).
4. **Quy ước thời gian tham chiếu khi test (`GMT+7`)**: Ngày `D = today_gmt7() + 2 ngày` (đảm bảo luôn nằm gọn trong cửa sổ `2h–30 ngày` và không bị trùng đơn mẫu cũ).

---

## 2. Bộ Test Case chi tiết (`TC-S3-01` → `TC-S3-32`)

### Nhóm 1: Kiểm tra bàn trống & Gợi ý thay thế (`US-17` / `FR-05`)

| Mã TC | Tên Test Case | Điều kiện trước & Đầu vào | Các bước thực hiện | Kết quả mong đợi | Mức ưu tiên | Kết quả |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| **TC-S3-01** | Tra cứu bàn trống hợp lệ theo ngày, giờ, số khách, khu vực | Chưa có đơn đặt bàn ngày `D`. Tham số: `date=D`, `time=19:00`, `guests=4`, `area_id=1` (Sân vườn). | Gọi `GET /api/v1/availability?date=D&time=19:00&guests=4&area_id=1` (không cần đăng nhập). | HTTP `200 OK`; `requested_slot_available=true`; `requested_end_time="20:30"`; danh sách `available_tables` chỉ gồm bàn Sân vườn `active` có `capacity >= 4` (`SV-03, SV-04, SV-05, SV-06, SV-07`); `recommended_table` chọn best-fit sức chứa `4` chỗ; **không** trả về `SV-08` (`inactive`). | Cao | |
| **TC-S3-02** | Không truyền `time` để lấy toàn bộ khung giờ bước 30p trong ngày | Ngày `D`, `guests=2`, cấu hình `10:00–22:00`, bước `30p`, lượt `90p`. | Gọi `GET /api/v1/availability?date=D&guests=2`. | HTTP `200 OK`; trả về danh sách `slots` từ `10:00` (`end_time=11:30`) đến slot cuối `20:30` (`end_time=22:00`); tổng 22 khung giờ cách nhau đúng `30 phút`; `total_available_slots = 22`. | Cao | |
| **TC-S3-03** | Bỏ qua đơn giữ chỗ `pending_deposit` đã quá hạn 10 phút | Bàn `SV-04` có 1 đơn `pending_deposit` lúc `19:00–20:30` ngày `D` với `hold_expires_at < now_gmt7()`. | Gọi `GET /api/v1/availability?date=D&time=19:00&guests=4&area_id=1`. | HTTP `200 OK`; bàn `SV-04` vẫn xuất hiện trong `available_tables` (không bị kẹt giữ chỗ ảo bởi đơn đã hết hạn). | Cao | |
| **TC-S3-04** | Validate khung giờ sai bước 30 phút | Ngày `D`, `guests=4`, `time=19:15`. | Gọi `GET /api/v1/availability?date=D&time=19:15&guests=4`. | HTTP `400 Bad Request`; mã lỗi `INVALID_TIME_SLOT_STEP`; thông báo rõ bước chuẩn `30 phút`. | Trung bình | |
| **TC-S3-05** | Validate ngoài giờ phục vụ hoặc không đủ lượt 90p | (a) `time=09:30`; (b) `time=21:00` (kết thúc `22:30 > 22:00`). | Lần lượt gọi `GET /api/v1/availability` với `time=09:30` và `time=21:00`. | Cả 2 trả HTTP `400 Bad Request`; mã lỗi `OUTSIDE_OPERATING_HOURS`; thông báo phục vụ `10:00–22:00`, nhận đặt cuối `20:30`. | Cao | |
| **TC-S3-06** | Validate cửa sổ đặt trước (`< 2 giờ`, quá khứ, `> 30 ngày`) | Thời điểm hiện tại `now_gmt7()`. | Thử `date=today` với giờ cách hiện tại `1 giờ`; `date=yesterday`; `date=today + 31 ngày`. | Tất cả trả HTTP `400 Bad Request`; mã lỗi `BOOKING_WINDOW_OUT_OF_RANGE`; nêu rõ quy tắc `2 giờ đến 30 ngày (GMT+7)`. | Cao | |
| **TC-S3-07** | Hết bàn khu vực chọn → Gợi ý khu vực khác & khung giờ gần nhất | Đặt kín toàn bộ bàn `>= 4` chỗ tại `KV-SV` lúc `19:00–20:30` ngày `D`; `KV-TT` vẫn trống. | Gọi `GET /api/v1/availability?date=D&time=19:00&guests=4&area_id=1`. | HTTP `200 OK`; `requested_slot_available=false`; `suggestions.alternative_areas` chứa `Tầng trệt`; `suggestions.nearby_time_slots` gợi ý các khung giờ gần `19:00` nhất (sắp xếp theo `minutes_diff ASC`). | Cao | |
| **TC-S3-08** | Đoàn vượt sức chứa bàn đơn (`guests=16`) → Gợi ý ghép bàn & Validate số khách biên | `guests=16` (vượt max 12 chỗ/bàn đơn) và biên `guests=0` / `guests=51`, `area_id=999`. | Gọi API với `guests=16`, sau đó thử `guests=0`, `guests=51`, `area_id=999`. | `guests=16` trả `200` với `suggestions.combinable_table_hint` liệt kê các bàn `can_combine=true` cùng khu vực đủ `>= 16` chỗ; `guests=0` / `51` trả `422`/`400`; `area_id=999` trả `404 AREA_NOT_FOUND`. | Trung bình | |

---

### Nhóm 2: Giữ chỗ tạm thời 10 phút & Kiểm thử đồng thời (`US-18` / `FR-05`)

| Mã TC | Tên Test Case | Điều kiện trước & Đầu vào | Các bước thực hiện | Kết quả mong đợi | Mức ưu tiên | Kết quả |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| **TC-S3-09** | Tạo đơn giữ chỗ tạm thời `10 phút` thành công | `customer_1` đã đăng nhập; bàn `SV-04` trống lúc `19:00` ngày `D`. | `POST` tạo đơn đặt bàn (`table_id=SV-04`, `date=D`, `time=19:00`, `guests=4`). | HTTP `201 Created`; sinh mã đơn duy nhất; `status = "pending_deposit"`; `start_at = D 19:00+07:00`, `end_at = D 20:30+07:00`; `hold_expires_at = created_at + 10 phút`. | Nghiêm trọng | |
| **TC-S3-10** | **[CONCURRENT TEST 1]** 2 khách cùng đặt 1 bàn ở cùng khung giờ tại đúng 1 thời điểm | `customer_1` và `customer_2` đều đăng nhập; bàn `SV-04` đang trống ngày `D` lúc `19:00` trên **PostgreSQL 16**. | Dùng `asyncio.gather` / 2 thread bắn **đồng thời** 2 request `POST` giữ cùng bàn `SV-04`, ngày `D`, `19:00–20:30`. | **Đúng 01 request thành công (`201 Created`)**, **01 request bị từ chối (`409 Conflict` / gợi ý bàn/giờ khác)**; truy vấn DB chỉ tồn tại duy nhất **01** bản ghi hợp lệ (`0%` trùng bàn); constraint `ex_reservations_no_overlapping_table_slot` phát huy tác dụng ở tầng DB. | Nghiêm trọng | |
| **TC-S3-11** | **[CONCURRENT TEST 2]** Stress test 10 request song song tranh 1 bàn duy nhất | Chỉ còn đúng 1 bàn `SV-04` trống cho nhóm 4 người lúc `19:00` ngày `D`. | Bắn đồng thời **10 request** giữ chỗ cùng lúc bằng ThreadPool/Runner vào `SV-04` (`19:00`). | Chỉ có **duy nhất 01 request** nhận `201 Created`; **09 request còn lại** nhận `409 Conflict`; không xảy ra HTTP `500 Internal Server Error` hay deadlock treo kết nối DB. | Nghiêm trọng | |
| **TC-S3-12** | **[CONCURRENT TEST 3]** Kiểm tra chồng lấn khung giờ giao một phần (`19:00–20:30` vs `19:30–21:00`) | Bàn `SV-04` đã có đơn `pending_deposit`/`confirmed` khung `19:00–20:30` ngày `D`. | `customer_2` gửi yêu cầu đặt cùng bàn `SV-04` ở các khung giờ giao nhau: `18:00` (`18:00–19:30`), `19:30` (`19:30–21:00`), `20:00` (`20:00–21:30`). | Tất cả các khung giờ có giao nhau với `[19:00, 20:30)` đều bị chặn (`409 Conflict`), bảo đảm `0%` trùng lặp trên cùng bàn. | Nghiêm trọng | |
| **TC-S3-13** | Kiểm tra ranh giới half-open `[start_at, end_at)` — 2 đơn nối tiếp sát giờ | Bàn `SV-04` đã có đơn `confirmed` khung `17:30–19:00` ngày `D`. | `customer_2` đặt cùng bàn `SV-04` khung `19:00` (`19:00–20:30`). | HTTP `201 Created`; hệ thống cho phép đặt sát giờ (`end_at == next_start_at`) đúng thiết kế `tstzrange(start_at, end_at, '[)')`. | Cao | |
| **TC-S3-14** | Tự động hết hạn giữ chỗ sau `10 phút` & giải phóng bàn | Tạo đơn `pending_deposit` trên `SV-04` lúc `19:00`; đẩy/chờ quá `hold_expires_at` (`> 10 phút`). | Chạy job hết hạn (hoặc kích hoạt cơ chế expire) rồi kiểm tra DB và gọi `GET /api/v1/availability`. | Đơn cũ tự chuyển `status = "expired"`; ghi audit log; bàn `SV-04` khung `19:00` được giải phóng cho khách khác đặt mới thành công. | Cao | |
| **TC-S3-15** | Khách vãng lai chưa đăng nhập bấm giữ chỗ tạm thời | Chưa có JWT token. | Gửi `POST` tạo đơn giữ chỗ tạm thời. | HTTP `401 Unauthorized`; trên UI chuyển hướng sang `/login` và giữ lại thông tin ngày/giờ/số khách/khu vực đã chọn. | Cao | |

---

### Nhóm 3: Giao diện Đặt bàn & Responsive (`US-19` / `FR-05`)

| Mã TC | Tên Test Case | Điều kiện trước & Đầu vào | Các bước thực hiện | Kết quả mong đợi | Mức ưu tiên | Kết quả |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| **TC-S3-16** | Thao tác trọn luồng chọn ngày, số khách, khu vực, giờ đến & ghi chú trên `/booking` | Mở trang `/booking`, chọn ngày `D`, `4 khách`, `Sân vườn`, giờ `19:00`, ghi chú `"Sinh nhật bé, cần ghế trẻ em"`. | Nhấp lần lượt các bước trên giao diện và xem hộp tóm tắt bên phải. | Khung giờ hết bàn hiển thị nhãn `Hết bàn` bị khóa; khung trống hiển thị bàn gợi ý (`SV-04 • Bàn 4 khách`), tóm tắt ngày/giờ/lượt `90 phút` và ghi chú chính xác. | Cao | |
| **TC-S3-17** | Đồng hồ đếm ngược `10 phút` khi giữ chỗ tạm | Sau khi bấm giữ chỗ thành công (`US-18`). | Quan sát bộ đếm ngược trên màn hình đặt bàn / chọn món và mô phỏng khi đồng hồ về `00:00`. | Hiển thị đếm ngược chính xác theo thời gian thực (`09:59`, `09:58`...); khi về `00:00` hiển thị thông báo hết thời gian giữ chỗ và nút đặt lại bàn mới. | Cao | |
| **TC-S3-18** | Pre-fill tham số từ Chatbot AI qua URL `/booking?...` | Truy cập URL `/booking?date=D&time=19:00&guests=4&area_id=1`. | Mở trang ở cả trạng thái đã đăng nhập và chưa đăng nhập. | Form tự động điền đúng ngày `D`, `4 khách`, `Sân vườn`, chọn sẵn khung giờ `19:00` và tự động gọi API kiểm tra bàn trống ngay. | Cao | |
| **TC-S3-19** | Kiểm tra hiển thị Responsive trên Mobile & Desktop | Mở `/booking` trên Chrome DevTools viewport `375×812` (Mobile) và `1440×900` (Desktop). | Kiểm tra bố cục dải ngày, lưới khung giờ, thẻ tóm tắt bàn và nút CTA. | Không bị tràn ngang (`horizontal overflow = 0`), nút bấm dễ chạm trên màn hình điện thoại, chữ và giá hiển thị đúng chuẩn `GMT+7`. | Trung bình | |

---

### Nhóm 4: Cấu hình tham số nghiệp vụ (`US-20`)

| Mã TC | Tên Test Case | Điều kiện trước & Đầu vào | Các bước thực hiện | Kết quả mong đợi | Mức ưu tiên | Kết quả |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| **TC-S3-20** | Quản lý cập nhật tham số nghiệp vụ thành công & ghi audit log | Đăng nhập bằng `manager@vuonpho.vn`. | Sửa `deposit_percent_with_food` từ `30` → `35` và `temp_hold_minutes` từ `10` → `15` rồi lưu. | HTTP `200 OK`; giá trị mới lưu trong `business_configs`; tạo bản ghi `reservation_audit_logs` (ai sửa, lúc nào, cũ/mới). | Cao | |
| **TC-S3-21** | Phân quyền RBAC: Nhân viên và Khách hàng bị chặn sửa cấu hình | Đăng nhập bằng `staff@vuonpho.vn` và `customer_1@vuonpho.vn`. | Thử truy cập `/ops/settings` hoặc gọi API `PUT/PATCH` cấu hình tham số. | API trả HTTP `403 Forbidden` + ghi log `rbac_access_denied`; UI chặn truy cập bằng `RoleProtectedRoute`. | Cao | |
| **TC-S3-22** | Validate miền giá trị & ràng buộc chéo tham số | Đăng nhập `manager`. | Nhập `deposit_percent_with_food = 150`, `serving_duration_minutes = 0`, `opening_hour = "22:00" > closing_hour = "10:00"`, hoặc `refund_half_hours >= refund_full_hours`. | API từ chối (`400`/`422`) kèm thông báo lỗi cụ thể, không ghi dữ liệu lỗi vào `business_configs`. | Trung bình | |
| **TC-S3-23** | **Nguyên tắc không hồi tố**: thay đổi cấu hình chỉ áp dụng cho đơn mới | Đã có đơn `R_OLD` giữ chỗ `10p` (lượt `90p`, cọc `30%`). Sau đó Quản lý đổi `temp_hold_minutes = 20`, `serving_duration_minutes = 120`, `deposit_percent_with_food = 40`. | Kiểm tra lại thông số của `R_OLD` và tạo đơn mới `R_NEW`. | `R_OLD` giữ nguyên lượt `90p`, `hold_expires_at` cũ và mức cọc `30%`; `R_NEW` áp dụng giữ `20p`, lượt `120p` và cọc `40%`. | Cao | |

---

### Nhóm 5: Giỏ món đặt trước (`US-21` / `FR-06`)

| Mã TC | Tên Test Case | Điều kiện trước & Đầu vào | Các bước thực hiện | Kết quả mong đợi | Mức ưu tiên | Kết quả |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| **TC-S3-24** | Thêm, tăng/giảm số lượng (`1–20`), ghi chú từng món & xóa món | `customer_1` có đơn `pending_deposit` khung `19:00` ngày `D` (còn `>= 2h`). | Thêm `1× VP-MC01` (`185.000đ`, ghi chú `"Ít cay"`), tăng lên `2`, thêm `1× VP-KV01` (`145.000đ`), rồi xóa `VP-KV01`. | Tạm tính cập nhật tức thì: `185.000đ → 370.000đ → 515.000đ → 370.000đ`; ghi chú lưu chính xác cho từng món. | Cao | |
| **TC-S3-25** | Kiểm tra giới hạn số lượng mỗi món `1..20` | Đơn đặt chỗ hợp lệ ở trạng thái `pending_deposit`. | Thử thêm món với `quantity = 0`, `quantity = -1`, `quantity = 21`, và `quantity = 20`. | `quantity = 20` thành công; `0`, `-1`, `21` bị chặn (`400`/`422`), khớp check constraint `item_quantity_1_to_20`. | Trung bình | |
| **TC-S3-26** | Chặn thêm món `Tạm hết` (`out_of_stock`) và `Ngừng bán` (`discontinued`) | Trong DB có `VP-HS02` (`out_of_stock`) và `VP-OLD01` (`discontinued`). | Gửi request thêm `VP-HS02` hoặc `VP-OLD01` vào giỏ món của đơn. | HTTP `409 Conflict` (`DISH_UNAVAILABLE_FOR_ORDER`); UI khóa nút thêm và hiển thị thông báo rõ. | Cao | |
| **TC-S3-27** | Khóa chỉnh sửa/hủy món khi còn `< 2 giờ` trước giờ hẹn | Đơn `confirmed` có giờ hẹn `start_at = now_gmt7() + 1 giờ 30 phút` (`< preorder_edit_cutoff_hours=2`). | `customer_1` thử thêm/sửa số lượng/xóa món trong đơn. | API từ chối (`400`/`409` thông báo quá hạn chót sửa món trước `2 giờ`); UI ẩn/khóa nút `Chỉnh sửa món`. | Cao | |
| **TC-S3-28** | Cho phép chỉnh sửa món khi đơn `confirmed` còn `>= 2 giờ` trước giờ hẹn | Đơn `confirmed` có giờ hẹn `start_at = now_gmt7() + 5 giờ`. | `customer_1` cập nhật lại giỏ món trước hạn chót `2 giờ`. | Cập nhật danh sách món thành công, tính lại tổng tiền món và chênh lệch cọc theo quy tắc. | Trung bình | |

---

### Nhóm 6: Chốt món, Giá chốt & Tính tiền cọc (`US-22` / `FR-06`)

| Mã TC | Tên Test Case | Điều kiện trước & Đầu vào | Các bước thực hiện | Kết quả mong đợi | Mức ưu tiên | Kết quả |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| **TC-S3-29** | Lưu giá chốt `unit_price_locked` không bị ảnh hưởng khi thực đơn đổi giá | Đơn đặt `1× VP-MC01` (`185.000đ`). Khách xác nhận danh sách món (`US-22`). | Sau khi chốt món, Quản lý sửa giá `VP-MC01` thành `215.000đ` (`FR-03`). Xem lại chi tiết đơn. | `reservation_items.unit_price_locked` vẫn là **`185.000`**, `total_food_amount` của đơn giữ nguyên giá cũ tại thời điểm chốt. | Nghiêm trọng | |
| **TC-S3-30** | Tính tổng tiền món & tiền cọc `30%` khi có đặt món trước | Đơn đặt 4 món: `VP-MC01` (`185.000đ`), `VP-KV01` (`145.000đ`), `VP-MC02` (`125.000đ`), `VP-CH01` (`95.000đ`). | Bấm xác nhận chốt món để chuyển sang bước thanh toán. | `total_food_amount = 550.000 VNĐ`; `deposit_required = 550.000 × 30% = 165.000 VNĐ` (khớp đúng màn hình Figma `04_xac_nhan_va_dat_coc`). | Cao | |
| **TC-S3-31** | Đặt bàn **không chọn món trước** vẫn tạo đơn hợp lệ & tính cọc theo đầu khách | Khách chọn `4 người`, bỏ qua bước chọn món (`items = []`). Tham số `deposit_min_per_guest_vnd = 50.000`. | Xác nhận đặt bàn không có món đặt trước. | Hệ thống cho phép chốt đơn thành công; `total_food_amount = 0`; `deposit_required = 4 × 50.000 = 200.000 VNĐ`. | Cao | |
| **TC-S3-32** | Hiển thị đầy đủ chính sách hủy & hoàn cọc trước khi đặt cọc | Trước bước thanh toán cọc của đơn `4 khách`, cọc `165.000đ`. | Quan sát màn hình tóm tắt xác nhận & đặt cọc. | Hiển thị rõ 3 mốc hoàn cọc theo `business_configs`: trước `>= 24h` hoàn `100%`, từ `2h–<24h` hoàn `50%`, dưới `2h` hoặc không đến `0%` kèm checkbox đồng ý điều khoản. | Trung bình | |

---

## 3. Hướng dẫn thực thi Kiểm thử đồng thời (`Concurrent Test` cho `US-18`)

Để chứng minh tiêu chí **`0%` trùng bàn trên cùng khung giờ** tại Mốc `M3`:

1. **Tự động hóa trong `pytest` (trên PostgreSQL 16 thật)**:
   - Không chạy Concurrent Test trên SQLite (vì SQLite bỏ qua `ExcludeConstraint`).
   - Thiết lập biến môi trường `DATABASE_URL=postgresql+psycopg://emenu_user:...@127.0.0.1:5432/emenu_db`.
   - Sử dụng `concurrent.futures.ThreadPoolExecutor(max_workers=10)` hoặc `asyncio.gather` gọi đồng thời `POST /api/v1/reservations` (chờ `Barrier(N)` để tất cả thread cùng xuất phát tại 1 millisecond) vào cùng `table_id`, `date=D`, `time="19:00"`.
   - Kiểm chứng: `statuses.count(201) == 1` và `statuses.count(409) == N - 1`, đồng thời truy vấn `SELECT COUNT(*) FROM reservations WHERE table_id=... AND status IN ('pending_deposit','confirmed','checked_in')` đúng bằng `1`.
2. **Kiểm thử thủ công trên 2 trình duyệt / Postman**:
   - Đăng nhập 2 tài khoản (`customer_1`, `customer_2`) trên 2 cửa sổ ẩn danh khác nhau, cùng chọn bàn `SV-04`, ngày `D`, khung `19:00`, bấm nút giữ bàn đồng thời → chỉ 1 tài khoản giữ bàn thành công với bộ đếm `10:00`, tài khoản còn lại nhận thông báo bàn vừa có người giữ và gợi ý bàn/khung giờ thay thế.

---

## 4. Nhật ký tổng hợp kết quả thực thi *(PO/BA điền khi chạy test `M3`)*

| Nhóm Test Case | Số lượng TC | Đạt (Pass) | Lỗi (Fail) | Chưa chạy | Mã Bug Jira (nếu có) |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Nhóm 1: Kiểm tra bàn trống (`US-17`) | 8 | — | — | 8 | |
| Nhóm 2: Giữ chỗ 10p & Concurrent Test (`US-18`) | 7 | — | — | 7 | |
| Nhóm 3: Giao diện đặt bàn & Responsive (`US-19`) | 4 | — | — | 4 | |
| Nhóm 4: Cấu hình tham số (`US-20`) | 4 | — | — | 4 | |
| Nhóm 5: Giỏ món đặt trước (`US-21`) | 5 | — | — | 5 | |
| Nhóm 6: Giá chốt & Tính tiền cọc (`US-22`) | 4 | — | — | 4 | |
| **TỔNG CỘNG SPRINT 3** | **32** | — | — | **32** | **Tiêu chí đạt M3: 100% Pass nhóm Concurrent & 0 Bug Cao/Nghiêm trọng** |
