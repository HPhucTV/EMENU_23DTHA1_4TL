# QUY TRÌNH KIỂM SOÁT THAY ĐỔI (`CR`) & HỘI ĐỒNG `CCB`

| Thông tin tài liệu | Chi tiết |
| :--- | :--- |
| **Dự án / Mã đề tài** | Website đặt bàn và đặt món trước cho nhà hàng tích hợp Chatbot AI — E-menu (`QL09-W`) |
| **Đơn vị áp dụng** | Nhà hàng Ẩm thực Vườn Phố *(TP. Hồ Chí Minh • Tiền tệ `VNĐ` • Múi giờ `GMT+7`)* |
| **Task Jira** | **`MC-80`** (`EP-09`, WBS `1.9.1.1 – 1.9.1.3`) • Sprint 4 (`14/12 – 20/12/2026`) |
| **Người ban hành** | **Trần Hoàng Phúc** (`PM/SM` — MSSV: `2380601756`) |
| **Tham chiếu chuẩn** | [BASELINE_M2_REPORT.md](./BASELINE_M2_REPORT.md), [DOR_DOD_QUALITY.md](./DOR_DOD_QUALITY.md), [RISK_REGISTER.md](./RISK_REGISTER.md) |
| **Ngày hiệu lực** | `16/12/2026` *(áp dụng cho mọi thay đổi sau Baseline `M2` và trước/sau Feature Freeze `M5`)* |

---

## 1. Mục tiêu & Phạm vi Áp dụng

Tài liệu này thiết lập quy trình chính thức để tiếp nhận, đánh giá tác động, phê duyệt và theo dõi mọi **Yêu cầu Thay đổi (`Change Request — CR`)** phát sinh sau khi đã khóa Đường cơ sở `M2` (`29/11/2026`), nhằm:
1. **Chống phình phạm vi (*Scope Creep — `R08`*):** Bảo vệ tiến độ `56 ngày` (`8 Sprint`), khối lượng `640 giờ công`, trần ngân sách **`I₀ = 68.200.000 VNĐ`** (`BAC = 62.000.000 VNĐ`, dự phòng `6.200.000 VNĐ`) và các mốc `M4 – M6`.
2. **Bảo đảm tính minh bạch & truy vết:** Mọi thay đổi về chức năng (`FR`), giao diện, mốc thời gian, chi phí hoặc kiến trúc hạ tầng đều có mã **`CR-xx`** liên kết Jira **`MC`** và GitHub.
3. **Giữ cứng danh mục ngoài phạm vi (*Out-of-Scope*):** Từ chối thẳng mọi yêu cầu thuộc phạm vi cấm: POS/VAT, quản lý kho/nguyên liệu, nhân sự/chấm công, giao hàng/mang về, app native iOS/Android, thanh toán tiền thật hoặc fine-tune LLM.

---

## 2. Cơ cấu Hội đồng Kiểm soát Thay đổi (`CCB — Change Control Board`)

| Cấp độ | Thành phần Hội đồng | Quyền hạn phê duyệt | Kênh họp & SLA phản hồi |
| :--- | :--- | :--- | :--- |
| **Cấp 1 — `CCB Nội bộ`** *(Thay đổi Nhỏ / Trung bình)* | • **PM/SM** (Trần Hoàng Phúc — Chủ trì)<br>• **PO/BA** (Võ Đăng Khoa)<br>• **Dev Fullstack** (Nguyễn Văn Tiến)<br>• **AI Dev** (Nguyễn Đoàn Trường Vũ) | • Điều chỉnh chi tiết UI/UX, validation, copywriting không đổi `FR`.<br>• Hoán đổi US cùng SP trong cùng Sprint.<br>• Kéo Backlog dự phòng (`US-46..54`) khi velocity thực tế vượt chuẩn & **trước `M5`**. | Họp nhanh trong `Daily Scrum` hoặc nhóm chat dự án • SLA **`≤ 24 giờ`** |
| **Cấp 2 — `CCB Mở rộng`** *(Thay đổi Lớn / Trọng yếu)* | Toàn bộ `CCB Nội bộ` **+** **Nhà tài trợ / GVHD** (ThS. Nguyễn Hữu Trung) **+** **Đại diện Nhà hàng Vườn Phố** *(nếu liên quan nghiệp vụ)* | • Thêm/bớt `FR` thuộc MVP (`FR-01..FR-14`).<br>• Dời ngày mốc kiểm soát **`M4`, `M5`, `M6`**.<br>• Giải ngân **Quỹ dự phòng `6.200.000 VNĐ`** hoặc phát sinh chi phí hạ tầng trả phí.<br>• Bất kỳ ngoại lệ nào sau mốc **Feature Freeze `M5` (`03/01/2027`)**. | Trao đổi trực tiếp / email / Jira `MC` • SLA **`≤ 48 giờ`** |

---

## 3. Quy trình Xử lý `CR` (5 Bước chuẩn)

```mermaid
flowchart LR
    B1["1. Tạo phiếu CR<br/>(Jira MC + GitHub Issue)"] --> B2["2. Sàng lọc Scope<br/>(PM/SM & PO/BA)"]
    B2 -->|Out-of-Scope| REJ["Từ chối & lưu vết"]
    B2 -->|Hợp lệ| B3["3. Đánh giá tác động<br/>(SP / Đường găng / EVM / Rủi ro)"]
    B3 --> B4{"4. CCB Phê duyệt<br/>(Cấp 1 / Cấp 2)"}
    B4 -->|Từ chối / Hoãn| DEF["Đưa vào Backlog v2.0"]
    B4 -->|Duyệt| B5["5. Thực thi & Cập nhật<br/>(ROADMAP, Risk, MS Project)"]
```

1. **Bước 1 — Khởi tạo `CR`:** Người đề xuất mở ticket trên Jira **`MC`** (nhãn `CR`) hoặc dùng mẫu GitHub Issue [change_request.md](../.github/ISSUE_TEMPLATE/change_request.md), nêu rõ: lý do kinh doanh, phạm vi thay đổi, mức độ khẩn cấp (`High / Medium / Low`).
2. **Bước 2 — Sàng lọc phạm vi (`PM/SM` + `PO/BA`):** Đối chiếu với `SCOPE_STATEMENT.md` và danh mục `Out-of-Scope`. Nếu thuộc phần cấm → từ chối ngay kèm lý do trong vòng `24h`.
3. **Bước 3 — Đánh giá tác động (`Impact Analysis`):**
   - **Phạm vi & `SP`:** Có ảnh hưởng `FR-01..FR-14` hay phá vỡ phân vùng **Zero File-Overlap** không? Ước lượng `SP` & giờ công phát sinh.
   - **Tiến độ & Đường găng:** Có làm trễ mốc `M4 (27/12)`, `M5 (03/01)`, `M6 (10/01)` hoặc lịch **UAT Tuần 8 (`05–08/01/2027`)** không?
   - **Chi phí & `EVM`:** Tác động lên `BAC` (`62.000.000 VNĐ`), `CPI` (giữ `>= 0,90`) và Quỹ dự phòng (`6.200.000 VNĐ`).
   - **Rủi ro & Kiểm thử:** Có làm tăng điểm rủi ro trong [RISK_REGISTER.md](./RISK_REGISTER.md) hoặc cần thêm test case hồi quy không?
4. **Bước 4 — Quyết định của Hội đồng `CCB`:**
   - Chọn 1 trong 3 kết luận: **`Approved`** (duyệt triển khai), **`Deferred`** (hoãn sang Backlog sau `v1.0`), hoặc **`Rejected`** (từ chối).
   - **Nguyên tắc đóng băng (`M5 — 03/01/2027`):** Sau Feature Freeze chỉ duyệt CR sửa lỗi mức **Cao / Nghiêm trọng** hoặc chặn UAT/Go-live; mọi yêu cầu tính năng mới mặc định `Deferred`.
5. **Bước 5 — Cập nhật hồ sơ & Thực thi:**
   - Ghi nhận vào **Bảng Sổ theo dõi CR** (mục 5 bên dưới).
   - Cập nhật [ROADMAP.md](./ROADMAP.md), [RISK_REGISTER.md](./RISK_REGISTER.md), [SESSION_LOG.md](./SESSION_LOG.md) và file tiến độ MS Project tương ứng.
   - Thực hiện theo đúng GitFlow (`feature/MC-xx-...` hoặc `fix/MC-xx-...` → `develop`).

---

## 4. Mẫu Phiếu Yêu cầu Thay đổi (`CR` — dùng trên Jira `MC`)

```markdown
### [CR-xx] <Tiêu đề ngắn gọn thay đổi>
- **Jira Key / Issue:** MC-___
- **Người đề xuất & Ngày:** <Tên> — DD/MM/YYYY (GMT+7)
- **Phân loại:** [ ] Phạm vi (FR)  [ ] Tiến độ  [ ] Chi phí/Hạ tầng  [ ] Kiến trúc/Kỹ thuật  [ ] UI/UX
- **Mức độ ưu tiên:** High / Medium / Low
- **Mô tả thay đổi & Lý do:** ...
- **Đánh giá tác động:**
  - Story Points / Giờ công: +___ SP (+___ giờ)
  - Mốc bị ảnh hưởng (M4/M5/M6): ...
  - Chi phí / Quỹ dự phòng: ___ VNĐ
  - Rủi ro liên quan (R01–R12): ...
- **Cấp CCB phê duyệt:** [ ] Cấp 1 (Nội bộ)  [ ] Cấp 2 (GVHD / Nhà hàng)
- **Quyết định:** [ ] Approved  [ ] Deferred  [ ] Rejected — Ngày: __/__/____
```

---

## 5. Sổ Theo dõi Yêu cầu Thay đổi (`CR Log`)

| Mã CR | Ngày | Jira | Nội dung thay đổi | Tác động (Phạm vi / Tiến độ / Chi phí) | Cấp CCB | Trạng thái | Ghi chú |
| :---: | :---: | :---: | :--- | :--- | :---: | :---: | :--- |
| **`CR-01`** | `13/12/2026` | `MC-76` | Chuyển 100% hạ tầng Staging/Production từ VPS/Domain/SMS trả phí (`1.625.000 VNĐ`) sang **Free Tier `0đ`** (Vercel FE + Render/Railway BE + Supabase/Neon PG16 + Brevo Free + VNPay Sandbox + MockSMS). | Phạm vi: Giữ nguyên MVP • Tiến độ: `0` ngày • Chi phí: **Giảm `−1.625.000 VNĐ`** (`BAC: 63,625 → 62,00 Tr`, `I₀: 69,9875 → 68,20 Tr`, dự phòng `6,20 Tr`). | Cấp 1 *(báo cáo trong `M3` & báo cáo 40 trang)* | **Approved** | Theo dõi giới hạn cold-start/RAM tại rủi ro `R11`. |
| **`CR-02`** | `16/12/2026` | `MC-80` | Cố định khung lịch **UAT Tuần 8** với Nhà hàng Ẩm thực Vườn Phố: chạy UAT **`05/01 – 06/01/2027`**, sửa lỗi & re-test **`07/01`**, ký biên bản & bàn giao `v1.0` **`08/01`**, Go-live/bảo vệ **`10/01/2027`**. | Phạm vi: `0` • Tiến độ: Khớp sát mốc `M6 (10/01/2027)` • Chi phí: `0 VNĐ`. | Cấp 1 | **Approved** | Chi tiết tại [STAGING_AND_UAT_PLAN.md](./STAGING_AND_UAT_PLAN.md). |
