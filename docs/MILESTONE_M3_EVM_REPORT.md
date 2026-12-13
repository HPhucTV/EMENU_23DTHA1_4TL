# BÁO CÁO TIẾN ĐỘ SPRINT 3 (BURNDOWN / EVM) & HỒ SƠ NGHIỆM THU MỐC M3 (`v0.1`)

| Thông tin tài liệu | Chi tiết |
| :--- | :--- |
| **Dự án / Mã đề tài** | Website đặt bàn và đặt món trước cho nhà hàng tích hợp Chatbot AI — E-menu (`QL09-W`) |
| **Đơn vị áp dụng** | Nhà hàng Ẩm thực Vườn Phố *(TP. Hồ Chí Minh • Tiền tệ `VNĐ` • Múi giờ `GMT+7`)* |
| **Task Jira** | **`MC-76`** *(`[PM] Cập nhật Burndown/EVM, kiểm tra mốc M3 & gắn tag GitHub v0.1`)* • Epic: `EP-03` |
| **Mã WBS** | `1.7.1.1 – 1.7.1.3` *(Mốc kiểm soát `M3`: WBS `1.8`)* |
| **Thời điểm báo cáo** | **Ngày 28 / 56 — Chủ Nhật, `13/12/2026` (`18:50 GMT+7`)** *(Kết thúc Sprint 3)* |
| **Người lập** | **Trần Hoàng Phúc** (`PM/SM` — MSSV: `2380601756`) |
| **Nhà tài trợ (GVHD)** | **ThS. Nguyễn Hữu Trung** *(Khoa CNTT, HUTECH)* |
| **Tệp MS Project đi kèm** | [MS_PROJECT_PROGRESS_M3.xml](./MS_PROJECT_PROGRESS_M3.xml) *(so sánh với [MS_PROJECT_BASELINE_M2.xml](./MS_PROJECT_BASELINE_M2.xml))* |

---

## 1. Theo dõi Sprint 3: Velocity, Burndown & Truy vết Hạng mục (`07/12 – 13/12/2026`)

### 1.1 Tổng hợp Velocity & Tiến độ Tích lũy (Sprint 0 → Sprint 3)
| Sprint | Thời gian | Khối lượng Kế hoạch | Kết quả Hoàn thành (`SP` / `Task`) | Tích lũy MVP (`SP` / `202 SP`) | Giờ công Kế hoạch / Thực tế | Ghi chú PM |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| **Sprint 0** *(M1)* | `16/11 – 22/11/2026` | `0 SP` (`5 Task`) | `5/5 Task` (`100%`) | `0 / 202` (`0,00%`) | `80h / 80h` | Chốt Tôn chỉ `D01`, SRS v1.1, Jira `MC`, GitFlow |
| **Sprint 1** *(M2)* | `23/11 – 29/11/2026` | `28 SP` (`8 US + 3 Task`) | `28/28 SP` (`100%`) | `28 / 202` (`13,86%`) | `80h / 82h` | `+2h` debug CI & Alembic SQLite/PG16; lưu Baseline `M2` |
| **Sprint 2** *(Demo S2)* | `30/11 – 06/12/2026` | `29 SP` (`8 US + 3 Task`) | `29/29 SP` (`100%`) | `57 / 202` (`28,22%`) | `80h / 84h` | `+4h` sửa 2 bug review `[PR Declined]` & chuẩn hóa `seed_core` |
| **Sprint 3** *(M3)* | `07/12 – 13/12/2026` | `29 SP` (`6 US + 4 Task`) | **`29/29 SP` (`100%`)*** | **`86 / 202` (`42,57%`)** | `80h / 90h` | `+10h` debug lock SQLite/PG16 Concurrent Test `US-18`, hoàn tất **`MC-30`** (`US-20`) cuối Sprint |
| **Lũy kế S0–S3** | **`28 / 56 ngày`** | **`86 SP` (`22 US + 15 Task`)** | **`86/86 SP` (`100%`)*** | **`42,57%` SP** *(công việc WBS `50%`)* | **`320h / 336h`** | *Trước khi merge PR `#52` (`MC-30` — `3 SP`): `26/29 SP` (`89,66%` S3)* |

> **Minh bạch hiện trạng chuyển giao `MC-30` & `MC-76`:** Tại thời điểm rà soát `18:45` ngày `13/12/2026` trước khi triển khai bổ sung `MC-30`, nhánh `origin/develop` (`ef1c1ab`) đã hoàn tất `26/29 SP` (`89,66%` S3) gồm `US-17, 18, 19, 21, 22` và `MC-77, 78, 79`. Ngay trong phiên tối `13/12/2026`, `PM/SM` đã phối hợp hoàn thiện trọn vẹn API/UI/kiểm thử **`US-20` (`MC-30`, `3 SP`)** qua PR `#52` và bộ hồ sơ **`MC-76`** để đạt **`29/29 SP` (`100%`)** cho cột mốc **`M3` (`v0.1`)**.

### 1.2 Biểu đồ Burndown Sprint 3 (`29 SP` — `07/12/2026 → 13/12/2026`)

| Ngày | Mốc Sprint 3 | SP Còn lại (Lý tưởng) | SP Còn lại (Thực tế) | Sự kiện & Sản phẩm hoàn thành trong ngày |
| :---: | :--- | :---: | :---: | :--- |
| `07/12/2026` | Ngày 1 (Thứ Hai) | `24,9` | `24,0` | Sprint Planning; merge `MC-27` (`US-17`, `-5 SP`, PR `#43`) |
| `08/12/2026` | Ngày 2 (Thứ Ba) | `20,7` | `24,0` | BA chốt 15+4 tham số `US-20`, test case đồng thời & 19 hội thoại AI (`MC-77`, PR `#44`) |
| `09/12/2026` | Ngày 3 (Thứ Tư) | `16,6` | `24,0` | Dev FS phát triển khóa transaction `10p` `US-18`; AI phát triển `datetime_parser` |
| `10/12/2026` | Ngày 4 (Thứ Năm) | `12,4` | `24,0` | Backlog Refinement; hoàn thiện Concurrent Test `US-18` (2/5/10 luồng) & `PII Masker` |
| `11/12/2026` | Ngày 5 (Thứ Sáu) | `8,3` | `16,0` | Merge `MC-28` (`US-18`, `-8 SP`, PR `#48`) |
| `12/12/2026` | Ngày 6 (Thứ Bảy) | `4,1` | `11,0` | Merge `MC-29` (`US-19`, `-5 SP`, PR `#49`); merge `MC-78` & `MC-79` AI Dev (PR `#46`, `#47`) |
| `13/12/2026` | Ngày 7 (Chủ Nhật — **M3**) | `0,0` | **`0,0`** *(khi merge PR `#52`)* | Merge `MC-31` (`US-21`, `-5 SP`, PR `#50`), `MC-32` (`US-22`, `-3 SP`, PR `#51`); mở PR `#52` (`MC-30`, `-3 SP`) & PR `MC-76` |

```mermaid
xychart-beta
    title "Burndown Sprint 3 (Story Points còn lại — 07/12 đến 13/12/2026)"
    x-axis ["07/12", "08/12", "09/12", "10/12", "11/12", "12/12", "13/12"]
    y-axis "Story Points (SP)" 0 --> 30
    line "Kế hoạch lý tưởng (SP)" [24.9, 20.7, 16.6, 12.4, 8.3, 4.1, 0]
    line "Thực tế Sprint 3 (SP)" [24, 24, 24, 24, 16, 11, 0]
```

### 1.3 Bảng Truy vết Đầy đủ 10 Hạng mục Sprint 3 (`MC`)
| Jira | Loại | Tên hạng mục | Người phụ trách | SP | Nhánh / Pull Request (`develop`) | Trạng thái (`13/12/2026`) |
| :--- | :---: | :--- | :---: | :---: | :--- | :--- |
| **`MC-27`** | Story (`US-17`) | Kiểm tra bàn trống theo khung giờ `30p`/`90p` (`FR-05`) | Dev Fullstack | `5` | `MC-27-us-17-...` → PR `#43` (`#45` main) | **Done** (`Merged`) |
| **`MC-28`** | Story (`US-18`) | Giữ chỗ tạm `10p`, chống trùng bàn & Concurrent Test (`FR-05`) | Dev Fullstack | `8` | `MC-28-us-18-...` → PR `#48` | **Done** (`Merged`) |
| **`MC-29`** | Story (`US-19`) | Giao diện đặt bàn & đồng hồ đếm ngược 10p (`FR-05`) | Dev Fullstack | `5` | `MC-29-us-19-...` → PR `#49` | **Done** (`Merged`) |
| **`MC-30`** | Story (`US-20`) | Cấu hình tham số nghiệp vụ động API + UI `/ops/settings` (`FR-05,07,09`) | PM/SM + FS | `3` | `feature/MC-30-us-20-...` → PR `#52` | **In Review** (`Chờ merge #52`) |
| **`MC-31`** | Story (`US-21`) | Giỏ món đặt trước SL `1–20`, chặn hết món & khóa `< 2h` (`FR-06`) | Dev Fullstack | `5` | `MC-31-us-21-...` → PR `#50` | **Done** (`Merged`) |
| **`MC-32`** | Story (`US-22`) | Chốt món, lưu `unit_price_locked`, tính cọc & chính sách hủy (`FR-06`) | Dev Fullstack | `3` | `MC-32-us-22-...` → PR `#51` | **Done** (`Merged`) |
| **`MC-76`** | Task (`PM`) | Cập nhật Burndown/EVM, kiểm tra mốc `M3`, Sandbox & chuẩn bị `v0.1` | PM/SM | — | `docs/MC-76-cap-nhat-...` → PR `MC-76` | **In Review** (`Hồ sơ này`) |
| **`MC-77`** | Task (`BA`) | Test case đặt bàn/đồng thời, chốt `US-20` & `19` hội thoại AI | PO/BA | — | `MC-77-ba-...` → PR `#44` (`#45` main) | **Done** (`Merged`) |
| **`MC-78`** | Task (`AI`) | Parser thời gian `GMT+7` & Slot-filling `booking_assistant.py` | AI Dev | — | `feature/MC-78-...` → PR `#46` | **Done** (`Merged`) |
| **`MC-79`** | Task (`AI`) | `PII Masker v1` & `Guardrails` lọc ngoài phạm vi/y tế | AI Dev | — | `MC-79-ai-...` → PR `#47` | **Done** (`Merged`) |

---

## 2. Phân tích Giá trị Thu được (`EVM`) cuối Sprint 3 (`Ngày 28 — 13/12/2026`)

### 2.1 Tham số Đường cơ sở Chi phí (`Cost Baseline` đồng bộ Báo cáo QLDA 40 trang)
- **Định hướng tối ưu hạ tầng (`Free Tier 0đ`):** Sau giai đoạn khảo sát & chốt giải pháp (`S1–S3`), nhóm tận dụng 100% gói miễn phí (`Render/Railway/Supabase-Neon`, `Vercel/GitHub Actions`, `VNPay Sandbox`, `Brevo Free`, `Ollama self-host`), cắt bỏ khoản chi phí cố định hạ tầng `1.625.000 VNĐ` dự kiến ban đầu tại Baseline `M2` cũ (`63.625.000 / 69.987.500 VNĐ`).
- **Đường cơ sở Chi phí (`BAC — Budget at Completion`):** **`62.000.000 VNĐ`** (`640 giờ công` = `8 Sprint × 80h × 7.750.000 VNĐ/Sprint`).
- **Quỹ Dự phòng Rủi ro (`10% × BAC`):** **`6.200.000 VNĐ`** *(nằm ngoài `BAC`, chỉ giải ngân khi có CR/sự cố được phê duyệt)*.
- **Tổng Ngân sách Dự án (`I₀`):** **`68.200.000 VNĐ`**.
- **Đơn giá giờ công thực tế phát sinh:** `62.000.000 / 640h` = trung bình `96.875 VNĐ/giờ`; giờ debug phát sinh của Dev Fullstack & AI Dev tính theo đơn giá `100.000 VNĐ/giờ` (`+2h` ở S1 = `+200.000đ`, `+4h` ở S2 = `+400.000đ`, `+10h` ở S3 = `+1.000.000đ`, lũy kế `+16h = +1.600.000 VNĐ`).

### 2.2 Bảng Theo dõi EVM Lũy kế theo Sprint (`S0 → S3`)

| Mốc đo | Ngày | `PV` Lũy kế (VNĐ) | `EV` Lũy kế (VNĐ) | `AC` Lũy kế (VNĐ) | `SV = EV − PV` | `CV = EV − AC` | **`SPI`** | **`CPI`** | Ghi chú phát sinh thực tế |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S0 (Ngày 7)** | `22/11/2026` | `7.750.000` | `7.750.000` | `7.750.000` | `0` | `0` | **`1,000`** | **`1,000`** | Đúng kế hoạch `80h` |
| **S1 (Ngày 14)** | `29/11/2026` | `15.500.000` | `15.500.000` | `15.700.000` | `0` | `−200.000` | **`1,000`** | **`0,987`** | `+2h` xử lý Alembic & CI SQLite/PG16 |
| **S2 (Ngày 21)** | `06/12/2026` | `23.250.000` | `23.250.000` | `23.850.000` | `0` | `−600.000` | **`1,000`** | **`0,975`** | `+4h` sửa 2 bug `[PR Declined]` & RAG `dish_cards` |
| **S3 *(trước PR #52)*** | `13/12/2026` *(18:45)* | `31.000.000` | `30.198.276` | `32.300.000` | `−801.724` | `−2.101.724` | **`0,974`** | **`0,935`** | Snapshot `26/29 SP` (`97,41%` WBS S0–S3) trước khi ghép `MC-30` |
| **S3 (Ngày 28 — Cuối kỳ)** | **`13/12/2026`** *(sau PR #52)* | **`31.000.000`** | **`31.000.000`** | **`32.600.000`** | **`0`** | **`−1.600.000`** | **`1,000`** | **`0,951`** | Đủ `29/29 SP`; `+10h` debug Concurrent Test `US-18` (tổng S1–S3 `+16h`) |

### 2.3 Bộ Chỉ số Dự báo EVM tại Ngày 28 (`13/12/2026` — Sau nghiệm thu PR `#52` & `MC-76`)
| Chỉ số | Công thức | Giá trị (VNĐ / Hệ số) | Đánh giá theo Ngưỡng Kiểm soát (`>= 0,90`) |
| :--- | :--- | :---: | :--- |
| **`% Hoàn thành Kế hoạch / Thực tế`** | `PV / BAC` & `EV / BAC` | **`50,00%` / `50,00%`** | Đạt tròn nửa chặng đường (`4/8` Sprint), không trễ đường găng |
| **`SPI` (Schedule Performance Index)** | `EV / PV` | **`1,000`** | **Đạt chuẩn (`>= 0,90`)** — Bám sát lịch trình `M3` (`13/12/2026`) |
| **`CPI` (Cost Performance Index)** | `EV / AC` | **`0,951`** | **Trong vùng an toàn (`>= 0,90`)** — Chưa chạm ngưỡng cảnh báo GVHD (`< 0,90`) |
| **`CV` (Cost Variance)** | `EV − AC` | **`−1.600.000 VNĐ`** | Vượt nhẹ `5,16%` do `+16h` debug kỹ thuật tích lũy (`S1–S3`) |
| **`EAC` (Ước tính khi Hoàn thành — Lặp lại)** | `BAC / CPI` | **`65.200.000 VNĐ`** | Vẫn nằm gọn trong tổng ngân sách **`68.200.000 VNĐ`** *(dùng ~`51,6%` quỹ dự phòng `6,2 Tr`)* |
| **`EAC` (Kịch bản Khắc phục 1 lần)** | `AC + (BAC − EV)` | **`63.600.000 VNĐ`** | Chênh lệch chỉ `+1.600.000 VNĐ` nếu các Sprint 4–7 giữ hiệu suất `1,00` |
| **`ETC` (Ước tính chi phí Còn lại)** | `EAC (lặp lại) − AC` | **`32.600.000 VNĐ`** | Ngân sách công cần phân bổ cho `4` Sprint còn lại (`S4–S7`) |
| **`VAC` (Variance at Completion)** | `BAC − EAC (lặp lại)` | **`−3.200.000 VNĐ`** | Nằm an toàn dưới trần quỹ dự phòng `6.200.000 VNĐ` |
| **`TCPI` (To-Complete Performance Index)** | `(BAC − EV) / (BAC − AC)` | **`1,054`** | Cần tối ưu debug/rework lên `~1,05` từ S4 để kéo về sát `BAC = 62 Tr` |

> **Cảnh báo sớm cho Sprint 4 (`14/12 – 20/12/2026`):** `CPI` đã giảm nhẹ từ `1,000 → 0,987 → 0,975 → 0,951` do chi phí debug ở các bài toán đồng thời & tích hợp. Bước sang Sprint 4 (`US-25` Callback **VNPay Sandbox HMAC-SHA512** + triển khai **Staging**), rủi ro phát sinh thêm giờ debug tích hợp rất cao nếu không chuẩn bị tunnel HTTPS & mock test kỹ từ đầu tuần — cần siết review trước khi chạy tích hợp để giữ vững `CPI >= 0,90`.

---

## 3. Kiểm tra Điều kiện Nghiệm thu Mốc `M3` (`Tag v0.1` — `13/12/2026`)

| STT | Điều kiện đạt (`Exit Criteria` — `BASELINE_M2_REPORT` & `DOR_DOD_QUALITY`) | Minh chứng kiểm chứng thực tế trên `develop` | Kết quả |
| :---: | :--- | :--- | :---: |
| 1 | **Hệ thống Tài khoản & RBAC 3 vai trò (`FR-01`)** | `US-04..07` merged; `test_auth_*.py` & `test_rbac_and_staff.py` xanh 100% | **Đạt** |
| 2 | **Quản lý & Hiển thị Thực đơn (`FR-02`, `FR-03`)** | `US-09..12` merged; xóa mềm, khóa món hết, lưu lịch sử giá (`MenuPage.test.tsx`) | **Đạt** |
| 3 | **Khu vực, Sơ đồ bàn kéo thả (`FR-04`)** | `US-13..14` merged; `TableFloorMap.tsx`, `test_areas_and_tables.py` xanh | **Đạt** |
| 4 | **Dữ liệu mẫu `US-16`, Spike Ollama `US-15` & Lõi RAG** | `seed_core.py` (`36` món, `20` bàn, `15` config), `seed_ai.py`, `LLM_SPIKE_US15.md` | **Đạt** |
| 5 | **Kiểm tra bàn trống & Giữ chỗ `10p` chống trùng (`FR-05`)** | `US-17`, `US-18`, `US-19` merged (`PR #43, #48, #49`); Concurrent Test `2/5/10` luồng pass (`test_reservation_hold.py`), `btree_gist` verified trên PG16 CI | **Đạt** |
| 6 | **Giỏ món đặt trước, `unit_price_locked` & Tính cọc (`FR-06`)** | `US-21`, `US-22` merged (`PR #50, #51`); `test_reservation_cart.py`, `test_reservation_preorder_confirm.py`, `BookingConfirmPage.test.tsx` xanh | **Đạt** |
| 7 | **Cấu hình tham số nghiệp vụ động (`US-20` — `MC-30`)** | `configs_router.py`, `config_service.py` (19 tham số, validate chéo, audit log, non-retroactive), `BusinessConfigPage.tsx`, `5/5` pytest + `2/2` vitest | **Chờ merge PR `#52`** |
| 8 | **Nền tảng AI Sprint 3 (`GMT+7` Parser, PII Masker, Guardrails)** | `MC-78` (`PR #46`) & `MC-79` (`PR #47`) merged; `27` test Parser/Booking + `56` test PII/Guardrails pass | **Đạt** |
| 9 | **Bộ Test Case & Tham số BA (`MC-77`)** | `TC_SPRINT3_BOOKING_AND_CONCURRENCY.md`, `US20_BUSINESS_CONFIG_CONFIRMATION.md`, `BOOKING_AI_DIALOGUES_SPRINT3.md` (`PR #44`) | **Đạt** |
| 10 | **Kiểm thử tự động toàn dự án & CI (`MC-18`)** | Backend `pytest -v`: **`155 passed, 1 skipped`** (PG16 test chạy trên GitHub Actions); Frontend `vitest`: **`37/37 passed`** (`11/11` file) + `vite build` `0` lỗi | **Đạt** *(xác nhận CI trên PR `#52` & PR `MC-76`)* |

---

## 4. Biên bản Kiểm tra Sẵn sàng Payment Sandbox (`VNPay Sandbox`) — Trước Sprint 4

Căn cứ quyết định chốt tại `MC-70` ([PAYMENT_EMAIL_SMS_RESEARCH.md](./PAYMENT_EMAIL_SMS_RESEARCH.md)), PM/SM đã hoàn tất kiểm tra điều kiện sẵn sàng tích hợp cổng thanh toán trực tuyến (`US-24`, `US-25`) cho Sprint 4:

| Hạng mục kiểm tra | Trạng thái | Thông số & Quy chuẩn kiểm chứng |
| :--- | :---: | :--- |
| **Cổng thanh toán Chính** | **Đã đăng ký & Sẵn sàng** | **VNPay Sandbox (`sandbox.vnpayment.vn`)** — đã có cặp **`VNPAY_TMN_CODE`** và **`VNPAY_HASH_SECRET`** (lưu an toàn trong kênh bảo mật nội bộ nhóm, **không commit** vào `.env.example` hoặc Git). |
| **Chi phí môi trường Sandbox** | **Đạt (`0 VNĐ`)** | Hoàn toàn miễn phí theo ràng buộc `Scope §2.4`; sử dụng thẻ test NCB (`9704198526191432193`, `NGUYEN VAN A`, phát hành `07/15`, OTP `123456`). |
| **Chữ ký & Giao thức bảo mật** | **Chuẩn bị sẵn sàng** | Endpoint thanh toán `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html`; API truy vấn/hoàn `querydr`/`refund`; thuật toán **`HMAC-SHA512`** theo bảng chữ cái (`sorted`), tỷ giá `vnp_Amount = deposit_vnd × 100`, múi giờ `GMT+7`. |
| **Kịch bản IPN / Idempotency (`US-25`)** | **Đã sẵn sàng test case** | Đủ 4 kịch bản: (1) Chữ ký sai (`RspCode=97`), (2) IPN gọi trùng (`RspCode=02` idempotent qua `provider_txn_id` unique), (3) Thanh toán lỗi (`ResponseCode != 00` → giữ `pending_deposit`), (4) Callback trễ sau 10p (bàn trống → xác nhận; bàn mất → `need_refund`). |
| **Cổng Dự phòng** | **Sẵn sàng phương án** | **MoMo Sandbox (`test-payment.momo.vn`, HMAC-SHA256)** chỉ kích hoạt qua adapter `PaymentGatewayBase` nếu VNPay Sandbox bảo trì kéo dài. |
| **Checklist đầu Sprint 4 (cho `Dev FS`)** | **Bàn giao** | (1) Bổ sung khóa `PAYMENT_PROVIDER`, `VNPAY_*`, `EMAIL_*` vào `backend/.env.example` & `config.py`; (2) Nạp secret thật lên Staging/Render Env Vars; (3) Mở HTTPS public URL (`Staging` / Ngrok / Cloudflare Tunnel) để VNPay gọi được `VNPAY_IPN_URL`. |

---

## 5. Hướng dẫn Gắn Tag GitHub `v0.1` & Ghi chú Phát hành (`Release Notes v0.1`)

Theo quy trình GitFlow (`CONTRIBUTING.md`), chỉ gắn **`tag v0.1`** sau khi **`PR #52` (`MC-30`)** và **`PR MC-76`** đã qua CI xanh, được review Approve và merge vào `develop` (và Release PR `develop → main` đã merge vào `main`):

```bash
# 1. Cập nhật nhánh main mới nhất sau khi merge Release PR develop -> main
git checkout main
git -c http.sslBackend=openssl pull origin main

# 2. Tạo annotated tag v0.1 cho Mốc M3 và đẩy lên GitHub
git tag -a v0.1 -m "Release v0.1 (Mốc M3 - Kết thúc Sprint 3: Đặt bàn chống trùng 10p, Giỏ món giá chốt & Cấu hình tham số động)"
git -c http.sslBackend=openssl push origin v0.1
```

---

## 6. Xác nhận Nghiệm thu Mốc `M3`

| Vai trò | Họ và tên | Nội dung xác nhận | Trạng thái |
| :--- | :--- | :--- | :---: |
| **PM/SM** | Trần Hoàng Phúc | Lập báo cáo Burndown/EVM (`SPI=1,000`, `CPI=0,951`), kiểm tra VNPay Sandbox, triển khai `US-20` (`MC-30` / PR `#52`) & hồ sơ `M3` (`MC-76`) | **Đã hoàn tất (Chờ merge PR & gắn `v0.1`)** |
| **PO/BA** | Võ Đăng Khoa | Nghiệm thu `US-17..22` theo test case `MC-77`, xác nhận tham số `US-20` | *Review & Approve PR* |
| **Dev Fullstack** | Nguyễn Văn Tiến | Phối hợp đối soát mã nguồn `US-17..22`, tiếp nhận thông số VNPay Sandbox đầu Sprint 4 | *Review PR #52* |
| **AI Dev** | Nguyễn Đoàn Trường Vũ | Đã hoàn tất `MC-78` (`datetime_parser` + `booking_assistant`) & `MC-79` (`pii_masker` + `guardrails`) | **Đã hoàn tất Sprint 3** |
