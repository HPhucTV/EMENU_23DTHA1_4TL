# BỘ DỮ LIỆU MẪU THỰC TẾ ĐÃ ẨN DANH & SCRIPT NẠP CSDL (`US-16`)

**Dự án:** Website đặt bàn và đặt món trước cho nhà hàng tích hợp chatbot AI (`QL09-W`)  
**Đơn vị áp dụng:** Nhà hàng Ẩm thực Vườn Phố *(TP. Hồ Chí Minh · Tiền tệ `VNĐ` · Múi giờ `GMT+7`)*  
**Hạng mục:** `[US-16]` Dữ liệu mẫu thực tế đã ẩn danh (`EP-02` · WBS `1.5.2.1` · Sprint 2 · `2 SP`)  
**Người lập (`PO/BA`):** **Võ Đăng Khoa** | **Phối hợp kỹ thuật:** **Nguyễn Văn Tiến** (`Dev Fullstack`), **Nguyễn Đoàn Trường Vũ** (`AI Dev`)  
**Ngày ban hành:** `03/12/2026` *(chuẩn bị nghiệm thu trước mốc Demo Increment S2 — `06/12/2026`)*

> Tài liệu này là **nguồn dữ liệu mẫu chuẩn hóa duy nhất** phục vụ kiểm thử sát thực tế cho Thực đơn (`FR-02`, `FR-03`), Sơ đồ bàn (`FR-04`, `FR-05`), Tham số nghiệp vụ (`US-20`), Tri thức RAG Chatbot AI (`FR-13`, `FR-14`) và UAT (`US-41`), tuân thủ tuyệt đối quy tắc **Zero PII** và **Zero File-Overlap** ([AGENTS.md](../AGENTS.md)).

---

## Tổng quan Định lượng Bộ dữ liệu

| Nhóm dữ liệu | Bảng CSDL liên quan | Số lượng chuẩn hóa | Ghi chú kiểm chứng |
| :--- | :--- | :---: | :--- |
| **Danh mục thực đơn** | `categories` | **`6` danh mục** | Giữ nguyên 100% 6 danh mục từ [seed_core.py](../backend/scripts/seed_core.py) |
| **Món ăn & Đồ uống** | `dishes` | **`36` món** (`>= 30–50` món) | `32` `available`, `3` `out_of_stock`, `1` `discontinued` (`18` mã gốc + `18` mã mở rộng) |
| **Khu vực phục vụ** | `areas` | **`3` khu vực** | `KV-SV` (Sân vườn), `KV-TT` (Tầng trệt), `KV-VIP` (Phòng riêng VIP) |
| **Bàn ăn & Tọa độ sơ đồ** | `tables` | **`20` bàn / `110` chỗ** | `19` bàn `active` (`106` chỗ) + `1` bàn `inactive` (`SV-08`, `4` chỗ) |
| **Tham số nghiệp vụ động** | `business_configs` | **`15` khóa cấu hình** | Khớp 100% mục 2.4 của [SYSTEM_SPEC.md](SYSTEM_SPEC.md) & `US-20` |
| **Tri thức RAG Chatbot AI** | `knowledge_docs` | **`10` tài liệu** | Phủ 4 nhóm `hours`, `info`, `policy`, `faq`; khớp bộ [benchmark_prompts.json](../ollama/benchmark_prompts.json) |
| **Tài khoản mẫu ẩn danh** | `users` | **`3` vai trò RBAC** | `customer`, `staff`, `manager` dùng miền `*.example.vn`, không lưu mật khẩu thật |

---

## 1. Quy chuẩn Ẩn danh hóa Dữ liệu (Zero PII) & Ánh xạ Schema CSDL

### 1.1 Quy tắc ẩn danh hóa (Zero PII)

Mọi thông tin định danh cá nhân hoặc dữ liệu nhạy cảm từ quá trình khảo sát thực tế tại Nhà hàng Ẩm thực Vườn Phố đã được thay thế hoàn toàn theo nguyên tắc sau:

| Loại dữ liệu | Dữ liệu gốc tại đơn vị | Quy chuẩn ẩn danh hóa trong tài liệu & CSDL mẫu |
| :--- | :--- | :--- |
| **Địa chỉ cơ sở** | Địa chỉ kinh doanh thực tế | Chuẩn hóa thành địa chỉ giả lập: `Số 128 Đường Vườn Phố (mẫu ẩn danh), Phường Võ Thị Sáu, Quận 3, TP. Hồ Chí Minh` |
| **Số điện thoại & Hotline** | SĐT đặt bàn, SĐT quản lý/khách | Thay bằng dãy số giả lập `028-0000-1988` (hotline mẫu) và `0900000001` – `0900000003` (tài khoản test) |
| **Email & Tên miền** | Email thật của nhân sự/khách | Dùng tên miền chuẩn kiểm thử RFC/nội bộ: `*.vuonpho.example.vn` |
| **Họ tên cá nhân** | Tên khách hàng, nhân viên thật | Thay bằng nhãn vai trò ẩn danh (`Khách hàng Mẫu A`, `Nhân viên Mẫu B`, `Quản lý Mẫu C`) |
| **Thanh toán & Mật khẩu** | Thông tin thẻ, mật khẩu thật | Không lưu số thẻ (`NFR-02`); mật khẩu tài khoản mẫu **không hardcode** trong repo/SQL, nạp qua biến môi trường và băm `bcrypt` |
| **Lịch sử đơn hàng thật** | Hóa đơn, ghi chú khách cũ | Tuyệt đối không đưa vào bộ seed; chỉ tạo đơn giả lập khi chạy test |

### 1.2 Đối chiếu Schema & Ràng buộc toàn vẹn ([ERD.md](ERD.md))

| Bảng ORM | Cột khóa tự nhiên / Duy nhất | Ràng buộc `CHECK` bắt buộc trong migration |
| :--- | :--- | :--- |
| `categories` | `name` *(không có `UNIQUE` constraint — upsert theo tên)* | `sort_order >= 0`, `is_deleted = false` |
| `dishes` | `code` (`UNIQUE`) | `price > 0` (`VNĐ` nguyên), `status IN ('available', 'out_of_stock', 'discontinued')`, `tags` kiểu `JSON` |
| `areas` | `code` (`UNIQUE`), `name` (`UNIQUE`) | `is_active = true` |
| `tables` | `code` (`UNIQUE`) | `capacity >= 1`, `status IN ('active', 'inactive')`, `pos_x`, `pos_y` (`Float` trên canvas `1000 × 600`) |
| `business_configs` | `key` (`PRIMARY KEY`) | `value` kiểu `JSON` |
| `knowledge_docs` | `(category, title)` *(không có `UNIQUE` constraint — upsert theo cặp)* | `category IN ('faq', 'policy', 'hours', 'info')`, `is_active = true` |

---

## 2. Bộ Dữ liệu Thực đơn Chuẩn hóa (`6` danh mục, `36` món)

### 2.1 Danh sách `6` danh mục (`categories`)

| `sort_order` | Tên danh mục (`name`) | Mô tả (`description`) | Số món |
| :---: | :--- | :--- | :---: |
| `1` | **Khai vị** | Món khai vị thanh mát, giòn thơm đánh thức vị giác đầu bữa. | `6` |
| `2` | **Món chính** | Tinh hoa ẩm thực Việt truyền thống chế biến đậm đà từ nguyên liệu tươi. | `9` *(gồm `1` ngừng bán)* |
| `3` | **Hải sản** | Hải sản tươi sống đánh bắt trong ngày, chế biến giữ trọn vị ngọt tự nhiên. | `6` *(gồm `2` tạm hết)* |
| `4` | **Món chay** | Thanh đạm từ nấm, rau củ hữu cơ và đậu hũ nhà làm. | `5` |
| `5` | **Lẩu & Canh** | Nồi lẩu ấm cúng và canh chua Nam Bộ dành cho gia đình, nhóm bạn. | `5` *(gồm `1` tạm hết)* |
| `6` | **Tráng miệng & Đồ uống** | Chè thanh nhiệt và trà ủ hoa quả tươi đặc trưng Vườn Phố. | `5` |

### 2.2 Danh sách `36` món ăn & đồ uống (`dishes`)

> **Quy ước tương thích:** Các mã đánh dấu `(*)` ở cột `Ghi chú` là `18` món gốc đã tồn tại trong [seed_core.py](../backend/scripts/seed_core.py) và được kiểm thử tự động trong [test_public_menu.py](../backend/tests/core/test_public_menu.py). `18` món còn lại mở rộng bộ thực đơn đạt **`36` món** theo AC của `US-16` (`>= 30–50` món).

| Mã (`code`) | Danh mục | Tên món (`name`) | Mô tả ngắn (`description`) | Giá (`VNĐ`) | Nhãn (`tags`) | Trạng thái (`status`) | Ghi chú |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: | :--- |
| `VP-KV01` | Khai vị | Gỏi ngó sen tôm thịt | Ngó sen giòn mát trộn tôm sú tươi, thịt ba rọi, rau răm và nước mắm chua ngọt. | `145.000` | `Đặc sản`, `Khai vị`, `Ít cay` | `available` | `(*)` Gốc |
| `VP-KV02` | Khai vị | Chả giò rế hải sản Vườn Phố | Vỏ bánh tráng rế chiên giòn rụm, nhân tôm mực tươi béo bùi dùng kèm rau sống. | `135.000` | `Hải sản`, `Trẻ em thích` | `available` | `(*)` Gốc |
| `VP-KV03` | Khai vị | Gỏi bưởi năm roi tôm khô | Tép bưởi mọng nước kết hợp tôm khô Cà Mau, đậu phộng rang và hành phi thơm lừng. | `128.000` | `Thanh mát`, `Ít cay` | `available` | `(*)` Gốc |
| `VP-KV04` | Khai vị | Gỏi cuốn tôm thịt nước chấm đậu phộng | Bánh tráng mềm cuốn tôm luộc, thịt ba chỉ, bún tươi và rau vườn chấm tương đậu phộng. | `89.000` | `Khai vị`, `Không cay`, `Ít dầu mỡ` | `available` | Mở rộng |
| `VP-KV05` | Khai vị | Bò bóp thấu khế chua | Thịt bò thăn tái chanh trộn khế chua, chuối chát, rau thơm và mè rang. | `155.000` | `Đặc sản`, `Khai vị` | `available` | Mở rộng |
| `VP-KV06` | Khai vị | Đậu hũ chiên giòn chà bông nấm | Đậu hũ non cắt khối chiên giòn ngoài mềm trong, phủ chà bông nấm đông cô và hành phi. | `79.000` | `Chay`, `Không cay`, `Trẻ em thích` | `available` | Mở rộng |
| `VP-MC01` | Món chính | Bò cuốn lá lốt nướng than | Thịt bò tươi ướp sả tiêu cuộn lá lốt nướng thơm lừng, cuốn bánh tráng rau sống mắm nêm. | `185.000` | `Đặc sản`, `Bán chạy` | `available` | `(*)` Gốc |
| `VP-MC02` | Món chính | Cơm chiên trái thơm hạt điều | Cơm chiên tơi hạt cùng tôm, rau củ, hạt điều rang giòn bày trong trái thơm tươi. | `125.000` | `Bán chạy`, `Gia đình` | `available` | `(*)` Gốc |
| `VP-MC03` | Món chính | Gà ta nướng mật ong xôi chiên phồng | Gà thả vườn nướng da vàng giòn thấm vị mật ong rừng, ăn kèm xôi chiên phồng nóng hổi. | `265.000` | `Đặc sản`, `Nhóm 4 người` | `available` | `(*)` Gốc |
| `VP-MC04` | Món chính | Sườn non kho tộ nước dừa xiêm | Sườn heo non rim mềm trong niêu đất với nước dừa tươi và tiêu xanh Phú Quốc. | `175.000` | `Truyền thống`, `Đưa cơm` | `available` | `(*)` Gốc |
| `VP-MC05` | Món chính | Cá kho tộ thịt ba rọi tiêu xanh | Cá basa cắt khúc kho niêu đất cùng thịt ba rọi, nước màu dừa và tiêu xanh nguyên chùm. | `165.000` | `Truyền thống`, `Đưa cơm`, `Gia đình` | `available` | Mở rộng |
| `VP-MC06` | Món chính | Thịt kho trứng nước dừa Nam Bộ | Thịt ba rọi kho mềm thấm vị nước dừa xiêm Bến Tre cùng trứng vịt chín bùi. | `158.000` | `Truyền thống`, `Không cay`, `Đưa cơm` | `available` | Mở rộng |
| `VP-MC07` | Món chính | Cơm chiên cá mặn gà xé | Cơm chiên vàng tơi cùng cá thu mặn thơm dịu, ức gà xé sợi và cải rổ giòn. | `135.000` | `Không cay`, `Gia đình` | `available` | Mở rộng |
| `VP-MC08` | Món chính | Bò lúc lắc khoai tây chiên | Thăn bò Úc cắt vuông xào lửa lớn cùng ớt chuông, hành tây và khoai tây chiên giòn. | `210.000` | `Không cay`, `Trẻ em thích`, `Bán chạy` | `available` | Mở rộng |
| `VP-OLD01` | Món chính | Lẩu cua đồng mùa cũ (Ngừng phục vụ) | Món theo mùa đã ngừng phục vụ — ẩn khỏi thực đơn công khai của khách hàng. | `280.000` | `Theo mùa` | `discontinued` | `(*)` Gốc (ẩn) |
| `VP-HS01` | Hải sản | Cá lóc đồng nướng trui mỡ hành | Cá lóc thịt chắc nướng thơm, phủ mỡ hành đậu phộng rang, cuốn bánh tráng rau vườn. | `245.000` | `Hải sản`, `Đặc sản` | `available` | `(*)` Gốc |
| `VP-HS02` | Hải sản | Tôm càng xanh nướng muối ớt | Tôm càng xanh tươi nguyên con nướng than hồng cùng muối ớt xiêm xanh cay nhẹ. | `320.000` | `Hải sản`, `Cay nhẹ` | `out_of_stock` | `(*)` Gốc (hết) |
| `VP-HS03` | Hải sản | Mực lá hấp gừng hành kiểu Vườn Phố | Mực lá dày thịt hấp chín tới cùng gừng sợi, cần tây, chấm nước mắm gừng đậm đà. | `215.000` | `Hải sản`, `Thanh đạm` | `available` | `(*)` Gốc |
| `VP-HS04` | Hải sản | Cá hồi nướng sốt chanh dây | Phi lê cá hồi áp chảo da giòn dùng kèm sốt chanh dây chua thanh và măng tây xanh. | `189.000` | `Hải sản`, `Không cay` | `available` | Mở rộng |
| `VP-HS05` | Hải sản | Mì xào hải sản sốt cay | Mì trứng xào săn cùng tôm sú, mực ống, nghêu và sốt sa tế cay nồng kích thích vị giác. | `135.000` | `Hải sản`, `Cay` | `available` | Mở rộng |
| `VP-HS06` | Hải sản | Cua Cà Mau rang me | Cua thịt Cà Mau chắc gạch rang sốt me chua ngọt đậm vị, ăn kèm bánh mì nóng. | `450.000` | `Hải sản`, `Đặc sản` | `out_of_stock` | Mở rộng (hết) |
| `VP-CH01` | Món chay | Nấm kho tiêu xanh niêu đất | Nấm đùi gà, nấm đông cô và đậu hũ non kho niêu đậm đà vị tiêu xanh cay thơm. | `95.000` | `Chay`, `Bán chạy` | `available` | `(*)` Gốc |
| `VP-CH02` | Món chay | Đậu hũ non sốt nấm đông cô cải thìa | Đậu hũ trứng mượt mà dùng cùng sốt nấm đông cô thanh ngọt và cải thìa xanh giòn. | `105.000` | `Chay`, `Thanh đạm` | `available` | `(*)` Gốc |
| `VP-CH03` | Món chay | Gỏi cuốn hoa chuối đậu hũ chay | Bánh tráng cuốn rau vườn, hoa chuối bào và đậu hũ chiên vàng chấm tương đậu phộng. | `85.000` | `Chay`, `Ít dầu mỡ` | `available` | `(*)` Gốc |
| `VP-CH04` | Món chay | Rau củ thập cẩm xào nấm đông cô | Bông cải xanh, cà rốt, bắp non và nấm đông cô xào lửa lớn giữ trọn độ giòn ngọt tự nhiên. | `88.000` | `Chay`, `Không cay`, `Thanh đạm` | `available` | Mở rộng |
| `VP-CH05` | Món chay | Lẩu nấm chay thanh ngọt | Nước dùng hầm từ lê, táo và củ cải trắng dùng kèm 5 loại nấm tươi, đậu hũ và mì rau củ. | `225.000` | `Chay`, `Không cay`, `Nhóm 4 người` | `available` | Mở rộng |
| `VP-LC01` | Lẩu & Canh | Lẩu gà lá é Phú Yên | Nước dùng gà ta hầm thanh ngọt, măng tươi giòn và lá é thơm nồng đặc trưng, kèm bún tươi. | `295.000` | `Đặc sản`, `Cay nhẹ`, `Nhóm 4 người` | `available` | `(*)` Gốc |
| `VP-LC02` | Lẩu & Canh | Canh chua cá bông lau Nam Bộ | Cá bông lau béo mềm nấu cùng bạc hà, đậu bắp, bông điên điển và rau ngổ thơm lừng. | `195.000` | `Truyền thống`, `Gia đình` | `out_of_stock` | `(*)` Gốc (hết) |
| `VP-LC03` | Lẩu & Canh | Lẩu thái hải sản chua cay | Nước dùng tom yum chua cay hài hòa từ sả riềng lá chanh, dùng kèm tôm, mực, nghêu và bún. | `325.000` | `Hải sản`, `Cay nhẹ`, `Nhóm 4 người` | `available` | Mở rộng |
| `VP-LC04` | Lẩu & Canh | Canh khổ qua thác lác | Khổ qua xanh dồn chả cá thác lác dai giòn nấu nước dùng xương hầm thanh nhiệt. | `138.000` | `Thanh đạm`, `Gia đình`, `Không cay` | `available` | Mở rộng |
| `VP-LC05` | Lẩu & Canh | Lẩu bò nhúng giấm cuốn bánh tráng | Nước dùng giấm gạo và nước dừa thanh chua dùng kèm bắp bò hoa thái mỏng, rau sống bánh tráng. | `315.000` | `Đặc sản`, `Nhóm 4 người` | `available` | Mở rộng |
| `VP-TM01` | Tráng miệng & Đồ uống | Chè hạt sen nhãn nhục đường phèn | Hạt sen Huế ninh bùi mềm cùng long nhãn Hưng Yên trong nước đường phèn thanh mát. | `55.000` | `Tráng miệng`, `Chay` | `available` | `(*)` Gốc |
| `VP-TM02` | Tráng miệng & Đồ uống | Trà sen vàng mật ong Vườn Phố | Trà ô long ủ lạnh thoang thoảng hương sen tươi, hạt sen giòn và lớp kem dịu nhẹ. | `49.000` | `Đồ uống`, `Đặc sản` | `available` | `(*)` Gốc |
| `VP-TM03` | Tráng miệng & Đồ uống | Chè khúc bạch hạnh nhân trái cây | Khúc bạch phô mai mềm mịn dùng cùng nhãn tươi, vải thiều và hạnh nhân lát rang thơm. | `59.000` | `Tráng miệng`, `Chay`, `Thanh mát` | `available` | Mở rộng |
| `VP-TM04` | Tráng miệng & Đồ uống | Trà đào cam sả tươi | Hồng trà ủ lạnh hòa quyện đào ngâm giòn ngọt, cam vàng tươi và sả cây thơm dịu. | `45.000` | `Đồ uống`, `Thanh mát`, `Bán chạy` | `available` | Mở rộng |
| `VP-TM05` | Tráng miệng & Đồ uống | Nước ép dưa hấu bạc hà | Nước ép dưa hấu đỏ nguyên chất không đường kết hợp lá bạc hà tươi mát lạnh. | `39.000` | `Đồ uống`, `Chay`, `Trẻ em thích` | `available` | Mở rộng |

---

## 3. Bộ Dữ liệu Khu vực & Sơ đồ Bàn (`3` khu vực, `20` bàn, `110` chỗ)

### 3.1 Danh sách `3` khu vực (`areas`)

| `sort_order` | Mã khu vực (`code`) | Tên khu vực (`name`) | Mô tả (`description`) | Số bàn | Tổng chỗ | Trạng thái |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: |
| `1` | `KV-SV` | **Sân vườn** | Không gian mở nhiều cây xanh, thoáng mát, phù hợp họp mặt bạn bè và gia đình buổi tối. | `8` *(7 hoạt động, 1 bảo trì)* | `32` *(`28` hoạt động)* | `is_active = true` |
| `2` | `KV-TT` | **Tầng trệt** | Sảnh chính máy lạnh, yên tĩnh, thuận tiện cho khách gia đình có trẻ nhỏ và tiếp khách công việc. | `8` | `36` | `is_active = true` |
| `3` | `KV-VIP` | **Phòng riêng VIP** | Phòng kín riêng tư cách âm tốt, phục vụ tiếp khách và tiệc gia đình ấm cúng (tối đa `12` người/phòng). | `4` | `42` | `is_active = true` |

### 3.2 Sơ đồ bố trí trực quan (`Canvas 1000 × 600` cho `US-14`)

```mermaid
flowchart LR
    subgraph SV["1. Khu vực Sân vườn (KV-SV · 8 bàn · 28/32 chỗ hoạt động)"]
        direction TB
        SV1["SV-01 (2c)"] --- SV2["SV-02 (2c · Ghép)"]
        SV3["SV-03 (4c · Ghép)"] --- SV4["SV-04 (4c · Ghép)"]
        SV5["SV-05 (4c)"] --- SV6["SV-06 (6c · Ghép)"]
        SV7["SV-07 (6c · Ghép)"] --- SV8["SV-08 (4c · Bảo trì)"]
    end

    subgraph TT["2. Khu vực Tầng trệt (KV-TT · 8 bàn · 36 chỗ)"]
        direction TB
        TT1["TT-01 (2c)"] --- TT2["TT-02 (2c · Ghép)"]
        TT3["TT-03 (4c · Ghép)"] --- TT4["TT-04 (4c · Ghép)"]
        TT5["TT-05 (4c)"] --- TT6["TT-06 (6c · Ghép)"]
        TT7["TT-07 (6c · Ghép)"] --- TT8["TT-08 (8c)"]
    end

    subgraph VIP["3. Phòng riêng VIP (KV-VIP · 4 phòng · 42 chỗ)"]
        direction TB
        V1["VIP-01 (8c · Không ghép)"] --- V2["VIP-02 (10c · Không ghép)"]
        V3["VIP-03 (12c · Không ghép)"] --- V4["VIP-04 (12c · Không ghép)"]
    end
```

### 3.3 Bảng tọa độ chi tiết `20` bàn (`tables`)

> **Quy tắc kiểm thử nghiệp vụ:** Bàn `SV-08` đặt trạng thái `inactive` (`Ngưng sử dụng`) để kiểm chứng trực tiếp tiêu chí chấp nhận của `US-13`, `US-17` và `US-23` (bàn bảo trì hiển thị đúng màu trên sơ đồ và **không nhận đơn mới**). Các bàn đánh dấu `can_combine = true` hỗ trợ kịch bản ghép bàn khi nhóm khách vượt sức chứa `1` bàn (`FR-04`, `FR-05`).

| Mã bàn (`code`) | Mã khu vực | Sức chứa (`capacity`) | Ghép bàn (`can_combine`) | Tọa độ `pos_x` | Tọa độ `pos_y` | Trạng thái (`status`) | Mục đích kiểm thử chính |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `SV-01` | `KV-SV` | `2` | `false` | `120` | `120` | `active` | Cặp đôi sân vườn |
| `SV-02` | `KV-SV` | `2` | `true` | `280` | `120` | `active` | Có thể ghép với `SV-01`/`SV-03` |
| `SV-03` | `KV-SV` | `4` | `true` | `460` | `120` | `active` | Nhóm 4 người, ghép thành nhóm 8 |
| `SV-04` | `KV-SV` | `4` | `true` | `640` | `120` | `active` | Nhóm 4 người, ghép thành nhóm 8 |
| `SV-05` | `KV-SV` | `4` | `false` | `120` | `320` | `active` | Bàn cố định cạnh tiểu cảnh |
| `SV-06` | `KV-SV` | `6` | `true` | `320` | `320` | `active` | Nhóm gia đình 6 người |
| `SV-07` | `KV-SV` | `6` | `true` | `520` | `320` | `active` | Ghép đôi `SV-06 + SV-07` = 12 người |
| `SV-08` | `KV-SV` | `4` | `false` | `720` | `320` | `inactive` | Test trạng thái **Ngưng sử dụng** |
| `TT-01` | `KV-TT` | `2` | `false` | `120` | `120` | `active` | Cặp đôi tầng trệt |
| `TT-02` | `KV-TT` | `2` | `true` | `280` | `120` | `active` | Ghép linh hoạt |
| `TT-03` | `KV-TT` | `4` | `true` | `460` | `120` | `active` | Nhóm 4 người trung tâm |
| `TT-04` | `KV-TT` | `4` | `true` | `640` | `120` | `active` | Nhóm 4 người trung tâm |
| `TT-05` | `KV-TT` | `4` | `false` | `120` | `320` | `active` | Bàn gia đình cố định |
| `TT-06` | `KV-TT` | `6` | `true` | `320` | `320` | `active` | Nhóm 6 người |
| `TT-07` | `KV-TT` | `6` | `true` | `520` | `320` | `active` | Nhóm 6 người |
| `TT-08` | `KV-TT` | `8` | `false` | `740` | `320` | `active` | Bàn dài 8 người |
| `VIP-01` | `KV-VIP` | `8` | `false` | `180` | `160` | `active` | Phòng VIP nhỏ (tối đa 8 khách) |
| `VIP-02` | `KV-VIP` | `10` | `false` | `520` | `160` | `active` | Phòng VIP vừa (tối đa 10 khách) |
| `VIP-03` | `KV-VIP` | `12` | `false` | `180` | `380` | `active` | Phòng VIP lớn (tối đa 12 khách) |
| `VIP-04` | `KV-VIP` | `12` | `false` | `520` | `380` | `active` | Phòng VIP lớn (tối đa 12 khách) |

---

## 4. Chính sách Vận hành, Tham số Nghiệp vụ, Tri thức AI & Tài khoản Mẫu

### 4.1 Cấu hình tham số nghiệp vụ mặc định (`business_configs` — `US-20`)

*(Thay đổi tham số bởi Quản lý chỉ áp dụng cho đơn đặt chỗ tạo mới, không làm thay đổi ngược các đơn đã chốt.)*

| Khóa (`key`) | Giá trị JSON (`value`) | Mô tả nghiệp vụ (`description`) |
| :--- | :--- | :--- |
| `timezone` | `"Asia/Ho_Chi_Minh"` | Múi giờ chuẩn hệ thống (`GMT+7`) |
| `currency` | `"VND"` | Đơn vị tiền tệ chuẩn (`VNĐ`) |
| `opening_hour` | `"10:00"` | Giờ mở cửa phục vụ hằng ngày (`GMT+7`) |
| `closing_hour` | `"22:00"` | Giờ đóng cửa phục vụ hằng ngày (`GMT+7`) |
| `slot_step_minutes` | `30` | Bước chia khung giờ đặt bàn (`30 phút`) |
| `serving_duration_minutes` | `90` | Thời lượng mặc định mỗi lượt dùng bữa (`90 phút`) |
| `min_advance_hours` | `2` | Thời gian đặt bàn trước tối thiểu (`2 giờ`) |
| `max_advance_days` | `30` | Thời gian đặt bàn trước tối đa (`30 ngày`) |
| `temp_hold_minutes` | `10` | Thời gian giữ bàn tạm thời trạng thái `pending_deposit` (`10 phút`) |
| `preorder_edit_cutoff_hours` | `2` | Hạn chót sửa/hủy món đặt trước (`2 giờ` trước giờ hẹn) |
| `deposit_percent_with_food` | `30` | Tỷ lệ tiền cọc mặc định (`30%` tổng tiền món đặt trước) |
| `deposit_min_per_guest_vnd` | `50000` | Mức cọc tối thiểu theo đầu khách khi chưa đặt món (`50.000 VNĐ/khách`) |
| `refund_full_hours` | `24` | Hủy trước `>= 24 giờ`: hoàn `100%` tiền cọc |
| `refund_half_hours` | `2` | Hủy trước từ `2 giờ` đến `< 24 giờ`: hoàn `50%`; dưới `2 giờ` hoặc `no_show`: `0%` |
| `noshow_grace_minutes` | `15` | Quá `15 phút` sau giờ hẹn chưa check-in thì cảnh báo nhân viên đánh dấu `no_show` |

*(Ngoài 15 khóa cốt lõi trên, cấu hình nhắc lịch `24h` / `2h` và retry `3 lần` áp dụng theo `SYSTEM_SPEC.md` mục 2.4 và `FR-10`.)*

### 4.2 Kho tri thức RAG chuẩn hóa cho Chatbot AI (`knowledge_docs` — `FR-13`, `FR-15`)

Bộ `10` tài liệu sau được thiết kế đồng nhất 100% với bộ câu hỏi kiểm thử [benchmark_prompts.json](../ollama/benchmark_prompts.json) để Chatbot AI trả lời chính xác, không bịa thông tin ngoài dữ liệu thực tế:

| STT | Phân loại (`category`) | Tiêu đề (`title`) | Nội dung chuẩn hóa (`content`) |
| :---: | :--- | :--- | :--- |
| `1` | `hours` | Giờ mở cửa và nhận khách đặt bàn | Nhà hàng Ẩm thực Vườn Phố mở cửa phục vụ từ 10:00 đến 22:00 hằng ngày (múi giờ GMT+7, kể cả cuối tuần và ngày lễ). Khách đặt bàn trực tuyến cần chọn khung giờ nằm trong khoảng 10:00 – 22:00. |
| `2` | `info` | Địa chỉ cơ sở và khu vực phục vụ | Nhà hàng hoạt động tại 1 cơ sở: Số 128 Đường Vườn Phố (mẫu ẩn danh), Phường Võ Thị Sáu, Quận 3, TP. Hồ Chí Minh; hotline mẫu 028-0000-1988. Nhà hàng có 3 khu vực: Sân vườn, Tầng trệt máy lạnh và Phòng riêng VIP (sức chứa tối đa 12 người/phòng). |
| `3` | `policy` | Quy định khung giờ và thời gian giữ bàn tạm thời | Khách có thể đặt bàn trước tối thiểu 2 giờ và tối đa 30 ngày theo giờ GMT+7. Khung giờ chia theo bước 30 phút, mỗi lượt dùng bữa mặc định 90 phút. Khi tạo đơn chờ cọc, hệ thống giữ bàn tạm trong 10 phút để khách hoàn tất thanh toán. |
| `4` | `policy` | Chính sách đặt cọc trực tuyến | Đơn đặt món trước yêu cầu đặt cọc 30% tổng giá trị món đã chọn. Với đơn chỉ đặt bàn chưa chọn món trước, tiền cọc áp dụng theo mức tối thiểu 50.000 VNĐ/khách. Khoản tiền cọc được trừ trực tiếp vào hóa đơn khi khách dùng bữa tại nhà hàng; hệ thống không lưu số thẻ của khách. |
| `5` | `policy` | Chính sách hủy đặt chỗ và hoàn cọc | Hủy trước giờ hẹn từ 24 giờ trở lên được hoàn 100% tiền cọc; hủy trước từ 2 giờ đến dưới 24 giờ được hoàn 50% tiền cọc; hủy dưới 2 giờ hoặc khách không đến (no-show quá 15 phút) sẽ không được hoàn cọc (0%). |
| `6` | `policy` | Quy định đặt món trước và hạn chót chỉnh sửa món | Khách có thể chọn từ 1 đến 20 phần cho mỗi món và ghi chú khẩu vị riêng. Giá món được khóa cố định tại thời điểm xác nhận. Khách chỉ được thêm, sửa hoặc xóa món đặt trước chậm nhất 2 giờ trước giờ hẹn. |
| `7` | `faq` | Lưu ý về dị ứng thực phẩm và chế độ ăn đặc biệt | Chatbot không cam kết an toàn y tế hoặc dị ứng tuyệt đối. Khách có tiền sử dị ứng hải sản, đậu phộng, nấm hoặc yêu cầu kiêng đặc biệt vui lòng ghi chú rõ khi đặt đơn và trao đổi trực tiếp với nhân viên phục vụ trước khi dùng bữa. |
| `8` | `faq` | Giải đáp tiện ích ngoài dữ liệu thực đơn và bàn | Đối với các tiện ích chưa có thông tin xác thực trong dữ liệu hệ thống (như chỗ đậu xe ô tô theo khung giờ cao điểm, dịch vụ trang trí tiệc riêng hoặc phòng hát karaoke), khách vui lòng liên hệ nhân viên qua hotline mẫu 028-0000-1988 để được xác nhận chính xác. |
| `9` | `faq` | Hướng dẫn đổi bàn, đổi khung giờ hoặc hủy đơn đã cọc | Khách có thể xem và hủy đơn tại mục Đặt chỗ của tôi trên website. Khi cần đổi bàn hoặc dời khung giờ cho đơn đã xác nhận, khách vui lòng cung cấp mã đặt bàn hoặc số điện thoại đã đăng ký để nhân viên kiểm tra bàn trống và hỗ trợ xử lý. |
| `10` | `faq` | Phạm vi hỗ trợ của Trợ lý AI Vườn Phố | Trợ lý AI chỉ hỗ trợ tư vấn món ăn, giá VNĐ, chính sách nhà hàng và tạo liên kết đặt bàn điền sẵn thông tin. Nhà hàng không phục vụ giao hàng tận nơi (delivery), không bán mang đi (take-away) và không tự cấp mã giảm giá qua khung chat. |

### 4.3 Tài khoản kiểm thử ẩn danh theo 3 vai trò RBAC (`FR-01`)

> **Lưu ý bảo mật:** Tuyệt đối **không** ghi mật khẩu plaintext hay chuỗi bí mật vào file Markdown hoặc script SQL commit trên GitHub. Khi cần tạo tài khoản seed, Dev Fullstack đọc mật khẩu từ biến môi trường local (ví dụ `SEED_DEMO_PASSWORD`) và băm bằng `app.core.security.hash_password` (`bcrypt`).

| Vai trò (`role`) | Họ và tên ẩn danh (`full_name`) | Email mẫu (`email`) | SĐT mẫu (`phone`) | Trạng thái mặc định |
| :--- | :--- | :--- | :--- | :--- |
| `customer` | Khách hàng Mẫu Vườn Phố | `customer.demo@vuonpho.example.vn` | `0900000001` | `is_active = true`, `email_verified = true` |
| `staff` | Nhân viên Lễ tân Mẫu | `staff.demo@vuonpho.example.vn` | `0900000002` | `is_active = true`, `email_verified = true` |
| `manager` | Quản lý Nhà hàng Mẫu | `manager.demo@vuonpho.example.vn` | `0900000003` | `is_active = true`, `email_verified = true` |

---

## 5. Script Nạp Dữ liệu Mẫu vào CSDL (Idempotent)

### 5.1 Phân vùng trách nhiệm & Cách chạy hiện hành

Theo quy ước **Zero File-Overlap** ([AGENTS.md](../AGENTS.md)):
- **Hiện tại trong repo:** [backend/scripts/seed_core.py](../backend/scripts/seed_core.py) thuộc sở hữu của `Dev Fullstack`, đã nạp idempotent `6` danh mục và `18` món gốc (`VP-KV01`..`VP-OLD01`).
- **Kế hoạch đồng bộ code Python (`Sprint 2`):**
  - `Dev Fullstack` (task `1.5.3.3`) mở rộng [seed_core.py](../backend/scripts/seed_core.py) từ bộ `36` món, `3` khu vực, `20` bàn và `15` cấu hình `business_configs` tại mục 2, 3, 4.1 của tài liệu này.
  - `AI Dev` (task `1.5.5.2`) tạo `backend/scripts/seed_ai.py` nạp `10` tài liệu `knowledge_docs` tại mục 4.2.

```powershell
# 1. Đảm bảo CSDL PostgreSQL đã chạy đủ migration cả 2 nhánh (core + ai)
docker compose exec backend alembic upgrade heads

# 2. Chạy script Python hiện có của Dev Fullstack (nạp 6 danh mục + 18 món gốc)
docker compose exec backend python -m scripts.seed_core

# 3. Hoặc chạy trực tiếp trên máy local từ thư mục backend/
.\.venv\Scripts\python.exe -m alembic upgrade heads
.\.venv\Scripts\python.exe -m scripts.seed_core
```

### 5.2 Script SQL PostgreSQL 16 hoàn chỉnh (chạy lặp lại an toàn 100%)

Có thể lưu khối SQL dưới đây thành tệp tạm local hoặc pipe trực tiếp vào `psql` sau khi đã chạy `alembic upgrade heads` để nạp **đầy đủ** `6` danh mục, `36` món, `3` khu vực, `20` bàn, `15` tham số `business_configs` và `10` tài liệu `knowledge_docs`:

```powershell
# Ví dụ nạp trực tiếp trên Docker Compose (từ khối SQL bên dưới lưu tạm ngoài repo hoặc truyền stdin)
docker compose exec -T postgres psql -U emenu_user -d emenu_db -v ON_ERROR_STOP=1 -f -
```

```sql
-- ============================================================================
-- SCRIPT NẠP DỮ LIỆU MẪU CHUẨN HÓA — NHÀ HÀNG ẨM THỰC VƯỜN PHỐ (US-16)
-- Mục tiêu : PostgreSQL 16 (sau khi đã chạy `alembic upgrade heads`)
-- Tính chất: Idempotent (chạy nhiều lần không lỗi và không tạo trùng bản ghi)
-- Bảo mật  : Zero PII — không chứa dữ liệu cá nhân hay mật khẩu thật
-- ============================================================================

BEGIN;

SET TIME ZONE 'Asia/Ho_Chi_Minh';

-- ----------------------------------------------------------------------------
-- 1. NẠP 6 DANH MỤC THỰC ĐƠN (categories)
-- Lưu ý: categories.name không có UNIQUE constraint nên upsert bằng CTE an toàn
-- ----------------------------------------------------------------------------
WITH src_categories(name, description, sort_order) AS (
    VALUES
        ('Khai vị', 'Món khai vị thanh mát, giòn thơm đánh thức vị giác đầu bữa.', 1),
        ('Món chính', 'Tinh hoa ẩm thực Việt truyền thống chế biến đậm đà từ nguyên liệu tươi.', 2),
        ('Hải sản', 'Hải sản tươi sống đánh bắt trong ngày, chế biến giữ trọn vị ngọt tự nhiên.', 3),
        ('Món chay', 'Thanh đạm từ nấm, rau củ hữu cơ và đậu hũ nhà làm.', 4),
        ('Lẩu & Canh', 'Nồi lẩu ấm cúng và canh chua Nam Bộ dành cho gia đình, nhóm bạn.', 5),
        ('Tráng miệng & Đồ uống', 'Chè thanh nhiệt và trà ủ hoa quả tươi đặc trưng Vườn Phố.', 6)
),
updated_categories AS (
    UPDATE categories c
    SET
        description = s.description,
        sort_order  = s.sort_order,
        is_deleted  = false,
        updated_at  = NOW()
    FROM src_categories s
    WHERE c.name = s.name
    RETURNING c.name
)
INSERT INTO categories (name, description, sort_order, is_deleted)
SELECT s.name, s.description, s.sort_order, false
FROM src_categories s
WHERE NOT EXISTS (
    SELECT 1 FROM categories c WHERE c.name = s.name
);

-- ----------------------------------------------------------------------------
-- 2. NẠP 36 MÓN ĂN & ĐỒ UỐNG (dishes — ON CONFLICT (code) DO UPDATE)
-- ----------------------------------------------------------------------------
WITH src_dishes(code, category_name, name, description, price, image_url, tags, status) AS (
    VALUES
        -- 1. Khai vị (6 món)
        ('VP-KV01', 'Khai vị', 'Gỏi ngó sen tôm thịt',
         'Ngó sen giòn mát trộn tôm sú tươi, thịt ba rọi, rau răm và nước mắm chua ngọt.',
         145000, 'https://images.unsplash.com/photo-1512058564366-18510be2db19?auto=format&fit=crop&w=900&q=80',
         '["Đặc sản", "Khai vị", "Ít cay"]'::json, 'available'),
        ('VP-KV02', 'Khai vị', 'Chả giò rế hải sản Vườn Phố',
         'Vỏ bánh tráng rế chiên giòn rụm, nhân tôm mực tươi béo bùi dùng kèm rau sống.',
         135000, 'https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=900&q=80',
         '["Hải sản", "Trẻ em thích"]'::json, 'available'),
        ('VP-KV03', 'Khai vị', 'Gỏi bưởi năm roi tôm khô',
         'Tép bưởi mọng nước kết hợp tôm khô Cà Mau, đậu phộng rang và hành phi thơm lừng.',
         128000, 'https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=900&q=80',
         '["Thanh mát", "Ít cay"]'::json, 'available'),
        ('VP-KV04', 'Khai vị', 'Gỏi cuốn tôm thịt nước chấm đậu phộng',
         'Bánh tráng mềm cuốn tôm luộc, thịt ba chỉ, bún tươi và rau vườn chấm tương đậu phộng.',
         89000, 'https://images.unsplash.com/photo-1534422298391-e4f8c172dddb?auto=format&fit=crop&w=900&q=80',
         '["Khai vị", "Không cay", "Ít dầu mỡ"]'::json, 'available'),
        ('VP-KV05', 'Khai vị', 'Bò bóp thấu khế chua',
         'Thịt bò thăn tái chanh trộn khế chua, chuối chát, rau thơm và mè rang.',
         155000, 'https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=900&q=80',
         '["Đặc sản", "Khai vị"]'::json, 'available'),
        ('VP-KV06', 'Khai vị', 'Đậu hũ chiên giòn chà bông nấm',
         'Đậu hũ non cắt khối chiên giòn ngoài mềm trong, phủ chà bông nấm đông cô và hành phi.',
         79000, 'https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&w=900&q=80',
         '["Chay", "Không cay", "Trẻ em thích"]'::json, 'available'),

        -- 2. Món chính (8 món đang phục vụ + 1 món ngừng bán)
        ('VP-MC01', 'Món chính', 'Bò cuốn lá lốt nướng than',
         'Thịt bò tươi ướp sả tiêu cuộn lá lốt nướng thơm lừng, cuốn bánh tráng rau sống mắm nêm.',
         185000, 'https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=900&q=80',
         '["Đặc sản", "Bán chạy"]'::json, 'available'),
        ('VP-MC02', 'Món chính', 'Cơm chiên trái thơm hạt điều',
         'Cơm chiên tơi hạt cùng tôm, rau củ, hạt điều rang giòn bày trong trái thơm tươi.',
         125000, 'https://images.unsplash.com/photo-1603133872878-684f208fb84b?auto=format&fit=crop&w=900&q=80',
         '["Bán chạy", "Gia đình"]'::json, 'available'),
        ('VP-MC03', 'Món chính', 'Gà ta nướng mật ong xôi chiên phồng',
         'Gà thả vườn nướng da vàng giòn thấm vị mật ong rừng, ăn kèm xôi chiên phồng nóng hổi.',
         265000, 'https://images.unsplash.com/photo-1598103442097-8b74394b95c6?auto=format&fit=crop&w=900&q=80',
         '["Đặc sản", "Nhóm 4 người"]'::json, 'available'),
        ('VP-MC04', 'Món chính', 'Sườn non kho tộ nước dừa xiêm',
         'Sườn heo non rim mềm trong niêu đất với nước dừa tươi và tiêu xanh Phú Quốc.',
         175000, 'https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=900&q=80',
         '["Truyền thống", "Đưa cơm"]'::json, 'available'),
        ('VP-MC05', 'Món chính', 'Cá kho tộ thịt ba rọi tiêu xanh',
         'Cá basa cắt khúc kho niêu đất cùng thịt ba rọi, nước màu dừa và tiêu xanh nguyên chùm.',
         165000, 'https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=900&q=80',
         '["Truyền thống", "Đưa cơm", "Gia đình"]'::json, 'available'),
        ('VP-MC06', 'Món chính', 'Thịt kho trứng nước dừa Nam Bộ',
         'Thịt ba rọi kho mềm thấm vị nước dừa xiêm Bến Tre cùng trứng vịt chín bùi.',
         158000, 'https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=900&q=80',
         '["Truyền thống", "Không cay", "Đưa cơm"]'::json, 'available'),
        ('VP-MC07', 'Món chính', 'Cơm chiên cá mặn gà xé',
         'Cơm chiên vàng tơi cùng cá thu mặn thơm dịu, ức gà xé sợi và cải rổ giòn.',
         135000, 'https://images.unsplash.com/photo-1603133872878-684f208fb84b?auto=format&fit=crop&w=900&q=80',
         '["Không cay", "Gia đình"]'::json, 'available'),
        ('VP-MC08', 'Món chính', 'Bò lúc lắc khoai tây chiên',
         'Thăn bò Úc cắt vuông xào lửa lớn cùng ớt chuông, hành tây và khoai tây chiên giòn.',
         210000, 'https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=900&q=80',
         '["Không cay", "Trẻ em thích", "Bán chạy"]'::json, 'available'),
        ('VP-OLD01', 'Món chính', 'Lẩu cua đồng mùa cũ (Ngừng phục vụ)',
         'Món theo mùa đã ngừng phục vụ — ẩn khỏi thực đơn công khai của khách hàng.',
         280000, NULL,
         '["Theo mùa"]'::json, 'discontinued'),

        -- 3. Hải sản (6 món)
        ('VP-HS01', 'Hải sản', 'Cá lóc đồng nướng trui mỡ hành',
         'Cá lóc thịt chắc nướng thơm, phủ mỡ hành đậu phộng rang, cuốn bánh tráng rau vườn.',
         245000, 'https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=900&q=80',
         '["Hải sản", "Đặc sản"]'::json, 'available'),
        ('VP-HS02', 'Hải sản', 'Tôm càng xanh nướng muối ớt',
         'Tôm càng xanh tươi nguyên con nướng than hồng cùng muối ớt xiêm xanh cay nhẹ.',
         320000, 'https://images.unsplash.com/photo-1565680018434-b513d5e5fd47?auto=format&fit=crop&w=900&q=80',
         '["Hải sản", "Cay nhẹ"]'::json, 'out_of_stock'),
        ('VP-HS03', 'Hải sản', 'Mực lá hấp gừng hành kiểu Vườn Phố',
         'Mực lá dày thịt hấp chín tới cùng gừng sợi, cần tây, chấm nước mắm gừng đậm đà.',
         215000, 'https://images.unsplash.com/photo-1559737558-2f5a35f4523b?auto=format&fit=crop&w=900&q=80',
         '["Hải sản", "Thanh đạm"]'::json, 'available'),
        ('VP-HS04', 'Hải sản', 'Cá hồi nướng sốt chanh dây',
         'Phi lê cá hồi áp chảo da giòn dùng kèm sốt chanh dây chua thanh và măng tây xanh.',
         189000, 'https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=900&q=80',
         '["Hải sản", "Không cay"]'::json, 'available'),
        ('VP-HS05', 'Hải sản', 'Mì xào hải sản sốt cay',
         'Mì trứng xào săn cùng tôm sú, mực ống, nghêu và sốt sa tế cay nồng kích thích vị giác.',
         135000, 'https://images.unsplash.com/photo-1559737558-2f5a35f4523b?auto=format&fit=crop&w=900&q=80',
         '["Hải sản", "Cay"]'::json, 'available'),
        ('VP-HS06', 'Hải sản', 'Cua Cà Mau rang me',
         'Cua thịt Cà Mau chắc gạch rang sốt me chua ngọt đậm vị, ăn kèm bánh mì nóng.',
         450000, 'https://images.unsplash.com/photo-1565680018434-b513d5e5fd47?auto=format&fit=crop&w=900&q=80',
         '["Hải sản", "Đặc sản"]'::json, 'out_of_stock'),

        -- 4. Món chay (5 món)
        ('VP-CH01', 'Món chay', 'Nấm kho tiêu xanh niêu đất',
         'Nấm đùi gà, nấm đông cô và đậu hũ non kho niêu đậm đà vị tiêu xanh cay thơm.',
         95000, 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=80',
         '["Chay", "Bán chạy"]'::json, 'available'),
        ('VP-CH02', 'Món chay', 'Đậu hũ non sốt nấm đông cô cải thìa',
         'Đậu hũ trứng mượt mà dùng cùng sốt nấm đông cô thanh ngọt và cải thìa xanh giòn.',
         105000, 'https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&w=900&q=80',
         '["Chay", "Thanh đạm"]'::json, 'available'),
        ('VP-CH03', 'Món chay', 'Gỏi cuốn hoa chuối đậu hũ chay',
         'Bánh tráng cuốn rau vườn, hoa chuối bào và đậu hũ chiên vàng chấm tương đậu phộng.',
         85000, 'https://images.unsplash.com/photo-1534422298391-e4f8c172dddb?auto=format&fit=crop&w=900&q=80',
         '["Chay", "Ít dầu mỡ"]'::json, 'available'),
        ('VP-CH04', 'Món chay', 'Rau củ thập cẩm xào nấm đông cô',
         'Bông cải xanh, cà rốt, bắp non và nấm đông cô xào lửa lớn giữ trọn độ giòn ngọt tự nhiên.',
         88000, 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=80',
         '["Chay", "Không cay", "Thanh đạm"]'::json, 'available'),
        ('VP-CH05', 'Món chay', 'Lẩu nấm chay thanh ngọt',
         'Nước dùng hầm từ lê, táo và củ cải trắng dùng kèm 5 loại nấm tươi, đậu hũ và mì rau củ.',
         225000, 'https://images.unsplash.com/photo-1547592166-23ac45744acd?auto=format&fit=crop&w=900&q=80',
         '["Chay", "Không cay", "Nhóm 4 người"]'::json, 'available'),

        -- 5. Lẩu & Canh (5 món)
        ('VP-LC01', 'Lẩu & Canh', 'Lẩu gà lá é Phú Yên',
         'Nước dùng gà ta hầm thanh ngọt, măng tươi giòn và lá é thơm nồng đặc trưng, kèm bún tươi.',
         295000, 'https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=900&q=80',
         '["Đặc sản", "Cay nhẹ", "Nhóm 4 người"]'::json, 'available'),
        ('VP-LC02', 'Lẩu & Canh', 'Canh chua cá bông lau Nam Bộ',
         'Cá bông lau béo mềm nấu cùng bạc hà, đậu bắp, bông điên điển và rau ngổ thơm lừng.',
         195000, 'https://images.unsplash.com/photo-1547592166-23ac45744acd?auto=format&fit=crop&w=900&q=80',
         '["Truyền thống", "Gia đình"]'::json, 'out_of_stock'),
        ('VP-LC03', 'Lẩu & Canh', 'Lẩu thái hải sản chua cay',
         'Nước dùng tom yum chua cay hài hòa từ sả riềng lá chanh, dùng kèm tôm, mực, nghêu và bún.',
         325000, 'https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=900&q=80',
         '["Hải sản", "Cay nhẹ", "Nhóm 4 người"]'::json, 'available'),
        ('VP-LC04', 'Lẩu & Canh', 'Canh khổ qua thác lác',
         'Khổ qua xanh dồn chả cá thác lác dai giòn nấu nước dùng xương hầm thanh nhiệt.',
         138000, 'https://images.unsplash.com/photo-1547592166-23ac45744acd?auto=format&fit=crop&w=900&q=80',
         '["Thanh đạm", "Gia đình", "Không cay"]'::json, 'available'),
        ('VP-LC05', 'Lẩu & Canh', 'Lẩu bò nhúng giấm cuốn bánh tráng',
         'Nước dùng giấm gạo và nước dừa thanh chua dùng kèm bắp bò hoa thái mỏng, rau sống bánh tráng.',
         315000, 'https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=900&q=80',
         '["Đặc sản", "Nhóm 4 người"]'::json, 'available'),

        -- 6. Tráng miệng & Đồ uống (5 món)
        ('VP-TM01', 'Tráng miệng & Đồ uống', 'Chè hạt sen nhãn nhục đường phèn',
         'Hạt sen Huế ninh bùi mềm cùng long nhãn Hưng Yên trong nước đường phèn thanh mát.',
         55000, 'https://images.unsplash.com/photo-1563805042-7684c019e1cb?auto=format&fit=crop&w=900&q=80',
         '["Tráng miệng", "Chay"]'::json, 'available'),
        ('VP-TM02', 'Tráng miệng & Đồ uống', 'Trà sen vàng mật ong Vườn Phố',
         'Trà ô long ủ lạnh thoang thoảng hương sen tươi, hạt sen giòn và lớp kem dịu nhẹ.',
         49000, 'https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80',
         '["Đồ uống", "Đặc sản"]'::json, 'available'),
        ('VP-TM03', 'Tráng miệng & Đồ uống', 'Chè khúc bạch hạnh nhân trái cây',
         'Khúc bạch phô mai mềm mịn dùng cùng nhãn tươi, vải thiều và hạnh nhân lát rang thơm.',
         59000, 'https://images.unsplash.com/photo-1563805042-7684c019e1cb?auto=format&fit=crop&w=900&q=80',
         '["Tráng miệng", "Chay", "Thanh mát"]'::json, 'available'),
        ('VP-TM04', 'Tráng miệng & Đồ uống', 'Trà đào cam sả tươi',
         'Hồng trà ủ lạnh hòa quyện đào ngâm giòn ngọt, cam vàng tươi và sả cây thơm dịu.',
         45000, 'https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80',
         '["Đồ uống", "Thanh mát", "Bán chạy"]'::json, 'available'),
        ('VP-TM05', 'Tráng miệng & Đồ uống', 'Nước ép dưa hấu bạc hà',
         'Nước ép dưa hấu đỏ nguyên chất không đường kết hợp lá bạc hà tươi mát lạnh.',
         39000, 'https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=900&q=80',
         '["Đồ uống", "Chay", "Trẻ em thích"]'::json, 'available')
)
INSERT INTO dishes (category_id, code, name, description, price, image_url, tags, status, is_deleted)
SELECT
    (SELECT id FROM categories c WHERE c.name = s.category_name AND c.is_deleted = false ORDER BY c.id LIMIT 1),
    s.code, s.name, s.description, s.price, s.image_url, s.tags, s.status, false
FROM src_dishes s
ON CONFLICT (code) DO UPDATE SET
    category_id = EXCLUDED.category_id,
    name        = EXCLUDED.name,
    description = EXCLUDED.description,
    price       = EXCLUDED.price,
    image_url   = EXCLUDED.image_url,
    tags        = EXCLUDED.tags,
    status      = EXCLUDED.status,
    is_deleted  = false,
    updated_at  = NOW();

-- ----------------------------------------------------------------------------
-- 3. NẠP 3 KHU VỰC PHỤC VỤ (areas — ON CONFLICT (code) DO UPDATE)
-- ----------------------------------------------------------------------------
INSERT INTO areas (code, name, description, sort_order, is_active)
VALUES
    ('KV-SV', 'Sân vườn', 'Không gian mở nhiều cây xanh, thoáng mát, phù hợp họp mặt bạn bè và gia đình buổi tối.', 1, true),
    ('KV-TT', 'Tầng trệt', 'Sảnh chính máy lạnh, yên tĩnh, thuận tiện cho khách gia đình có trẻ nhỏ và tiếp khách công việc.', 2, true),
    ('KV-VIP', 'Phòng riêng VIP', 'Phòng kín riêng tư cách âm tốt, phục vụ tiếp khách và tiệc gia đình ấm cúng (tối đa 12 người/phòng).', 3, true)
ON CONFLICT (code) DO UPDATE SET
    name        = EXCLUDED.name,
    description = EXCLUDED.description,
    sort_order  = EXCLUDED.sort_order,
    is_active   = EXCLUDED.is_active,
    updated_at  = NOW();

-- ----------------------------------------------------------------------------
-- 4. NẠP 20 BÀN & TỌA ĐỘ SƠ ĐỒ BÀN (tables — ON CONFLICT (code) DO UPDATE)
-- ----------------------------------------------------------------------------
WITH src_tables(area_code, code, capacity, can_combine, pos_x, pos_y, status) AS (
    VALUES
        ('KV-SV',  'SV-01',  2, false, 120.0, 120.0, 'active'),
        ('KV-SV',  'SV-02',  2, true,  280.0, 120.0, 'active'),
        ('KV-SV',  'SV-03',  4, true,  460.0, 120.0, 'active'),
        ('KV-SV',  'SV-04',  4, true,  640.0, 120.0, 'active'),
        ('KV-SV',  'SV-05',  4, false, 120.0, 320.0, 'active'),
        ('KV-SV',  'SV-06',  6, true,  320.0, 320.0, 'active'),
        ('KV-SV',  'SV-07',  6, true,  520.0, 320.0, 'active'),
        ('KV-SV',  'SV-08',  4, false, 720.0, 320.0, 'inactive'),
        ('KV-TT',  'TT-01',  2, false, 120.0, 120.0, 'active'),
        ('KV-TT',  'TT-02',  2, true,  280.0, 120.0, 'active'),
        ('KV-TT',  'TT-03',  4, true,  460.0, 120.0, 'active'),
        ('KV-TT',  'TT-04',  4, true,  640.0, 120.0, 'active'),
        ('KV-TT',  'TT-05',  4, false, 120.0, 320.0, 'active'),
        ('KV-TT',  'TT-06',  6, true,  320.0, 320.0, 'active'),
        ('KV-TT',  'TT-07',  6, true,  520.0, 320.0, 'active'),
        ('KV-TT',  'TT-08',  8, false, 740.0, 320.0, 'active'),
        ('KV-VIP', 'VIP-01', 8, false, 180.0, 160.0, 'active'),
        ('KV-VIP', 'VIP-02', 10, false, 520.0, 160.0, 'active'),
        ('KV-VIP', 'VIP-03', 12, false, 180.0, 380.0, 'active'),
        ('KV-VIP', 'VIP-04', 12, false, 520.0, 380.0, 'active')
)
INSERT INTO tables (area_id, code, capacity, can_combine, pos_x, pos_y, status, is_deleted)
SELECT
    a.id, t.code, t.capacity, t.can_combine, t.pos_x, t.pos_y, t.status, false
FROM src_tables t
JOIN areas a ON a.code = t.area_code
ON CONFLICT (code) DO UPDATE SET
    area_id     = EXCLUDED.area_id,
    capacity    = EXCLUDED.capacity,
    can_combine = EXCLUDED.can_combine,
    pos_x       = EXCLUDED.pos_x,
    pos_y       = EXCLUDED.pos_y,
    status      = EXCLUDED.status,
    is_deleted  = false,
    updated_at  = NOW();

-- ----------------------------------------------------------------------------
-- 5. NẠP 15 THAM SỐ NGHIỆP VỤ ĐỘNG (business_configs — ON CONFLICT (key))
-- ----------------------------------------------------------------------------
INSERT INTO business_configs (key, value, description)
VALUES
    ('timezone', '"Asia/Ho_Chi_Minh"'::json, 'Múi giờ chuẩn hệ thống (GMT+7)'),
    ('currency', '"VND"'::json, 'Đơn vị tiền tệ chuẩn (VNĐ)'),
    ('opening_hour', '"10:00"'::json, 'Giờ mở cửa phục vụ hằng ngày (GMT+7)'),
    ('closing_hour', '"22:00"'::json, 'Giờ đóng cửa phục vụ hằng ngày (GMT+7)'),
    ('slot_step_minutes', '30'::json, 'Bước chia khung giờ đặt bàn (30 phút)'),
    ('serving_duration_minutes', '90'::json, 'Thời lượng mặc định mỗi lượt dùng bữa (90 phút)'),
    ('min_advance_hours', '2'::json, 'Thời gian đặt bàn trước tối thiểu (2 giờ)'),
    ('max_advance_days', '30'::json, 'Thời gian đặt bàn trước tối đa (30 ngày)'),
    ('temp_hold_minutes', '10'::json, 'Thời gian giữ bàn tạm thời trạng thái pending_deposit (10 phút)'),
    ('preorder_edit_cutoff_hours', '2'::json, 'Hạn chót sửa/hủy món đặt trước (2 giờ trước giờ hẹn)'),
    ('deposit_percent_with_food', '30'::json, 'Tỷ lệ tiền cọc mặc định (30% tổng tiền món đặt trước)'),
    ('deposit_min_per_guest_vnd', '50000'::json, 'Mức cọc tối thiểu theo đầu khách khi chưa đặt món (50.000 VNĐ/khách)'),
    ('refund_full_hours', '24'::json, 'Hủy trước >= 24 giờ: hoàn 100% tiền cọc'),
    ('refund_half_hours', '2'::json, 'Hủy trước từ 2 giờ đến < 24 giờ: hoàn 50%; dưới 2 giờ hoặc no_show: 0%'),
    ('noshow_grace_minutes', '15'::json, 'Quá 15 phút sau giờ hẹn chưa check-in thì cảnh báo nhân viên đánh dấu no_show')
ON CONFLICT (key) DO UPDATE SET
    value       = EXCLUDED.value,
    description = EXCLUDED.description,
    updated_at  = NOW();

-- ----------------------------------------------------------------------------
-- 6. NẠP 10 TÀI LIỆU TRI THỨC CHATBOT AI (knowledge_docs — upsert theo category + title)
-- ----------------------------------------------------------------------------
WITH src_docs(category, title, content) AS (
    VALUES
        ('hours', 'Giờ mở cửa và nhận khách đặt bàn',
         'Nhà hàng Ẩm thực Vườn Phố mở cửa phục vụ từ 10:00 đến 22:00 hằng ngày (múi giờ GMT+7, kể cả cuối tuần và ngày lễ). Khách đặt bàn trực tuyến cần chọn khung giờ nằm trong khoảng 10:00 – 22:00.'),
        ('info', 'Địa chỉ cơ sở và khu vực phục vụ',
         'Nhà hàng hoạt động tại 1 cơ sở: Số 128 Đường Vườn Phố (mẫu ẩn danh), Phường Võ Thị Sáu, Quận 3, TP. Hồ Chí Minh; hotline mẫu 028-0000-1988. Nhà hàng có 3 khu vực: Sân vườn, Tầng trệt máy lạnh và Phòng riêng VIP (sức chứa tối đa 12 người/phòng).'),
        ('policy', 'Quy định khung giờ và thời gian giữ bàn tạm thời',
         'Khách có thể đặt bàn trước tối thiểu 2 giờ và tối đa 30 ngày theo giờ GMT+7. Khung giờ chia theo bước 30 phút, mỗi lượt dùng bữa mặc định 90 phút. Khi tạo đơn chờ cọc, hệ thống giữ bàn tạm trong 10 phút để khách hoàn tất thanh toán.'),
        ('policy', 'Chính sách đặt cọc trực tuyến',
         'Đơn đặt món trước yêu cầu đặt cọc 30% tổng giá trị món đã chọn. Với đơn chỉ đặt bàn chưa chọn món trước, tiền cọc áp dụng theo mức tối thiểu 50.000 VNĐ/khách. Khoản tiền cọc được trừ trực tiếp vào hóa đơn khi khách dùng bữa tại nhà hàng; hệ thống không lưu số thẻ của khách.'),
        ('policy', 'Chính sách hủy đặt chỗ và hoàn cọc',
         'Hủy trước giờ hẹn từ 24 giờ trở lên được hoàn 100% tiền cọc; hủy trước từ 2 giờ đến dưới 24 giờ được hoàn 50% tiền cọc; hủy dưới 2 giờ hoặc khách không đến (no-show quá 15 phút) sẽ không được hoàn cọc (0%).'),
        ('policy', 'Quy định đặt món trước và hạn chót chỉnh sửa món',
         'Khách có thể chọn từ 1 đến 20 phần cho mỗi món và ghi chú khẩu vị riêng. Giá món được khóa cố định tại thời điểm xác nhận. Khách chỉ được thêm, sửa hoặc xóa món đặt trước chậm nhất 2 giờ trước giờ hẹn.'),
        ('faq', 'Lưu ý về dị ứng thực phẩm và chế độ ăn đặc biệt',
         'Chatbot không cam kết an toàn y tế hoặc dị ứng tuyệt đối. Khách có tiền sử dị ứng hải sản, đậu phộng, nấm hoặc yêu cầu kiêng đặc biệt vui lòng ghi chú rõ khi đặt đơn và trao đổi trực tiếp với nhân viên phục vụ trước khi dùng bữa.'),
        ('faq', 'Giải đáp tiện ích ngoài dữ liệu thực đơn và bàn',
         'Đối với các tiện ích chưa có thông tin xác thực trong dữ liệu hệ thống (như chỗ đậu xe ô tô theo khung giờ cao điểm, dịch vụ trang trí tiệc riêng hoặc phòng hát karaoke), khách vui lòng liên hệ nhân viên qua hotline mẫu 028-0000-1988 để được xác nhận chính xác.'),
        ('faq', 'Hướng dẫn đổi bàn, đổi khung giờ hoặc hủy đơn đã cọc',
         'Khách có thể xem và hủy đơn tại mục Đặt chỗ của tôi trên website. Khi cần đổi bàn hoặc dời khung giờ cho đơn đã xác nhận, khách vui lòng cung cấp mã đặt bàn hoặc số điện thoại đã đăng ký để nhân viên kiểm tra bàn trống và hỗ trợ xử lý.'),
        ('faq', 'Phạm vi hỗ trợ của Trợ lý AI Vườn Phố',
         'Trợ lý AI chỉ hỗ trợ tư vấn món ăn, giá VNĐ, chính sách nhà hàng và tạo liên kết đặt bàn điền sẵn thông tin. Nhà hàng không phục vụ giao hàng tận nơi (delivery), không bán mang đi (take-away) và không tự cấp mã giảm giá qua khung chat.')
),
updated_docs AS (
    UPDATE knowledge_docs k
    SET
        content    = s.content,
        is_active  = true,
        updated_at = NOW()
    FROM src_docs s
    WHERE k.category = s.category AND k.title = s.title
    RETURNING k.category, k.title
)
INSERT INTO knowledge_docs (category, title, content, is_active)
SELECT s.category, s.title, s.content, true
FROM src_docs s
WHERE NOT EXISTS (
    SELECT 1 FROM knowledge_docs k
    WHERE k.category = s.category AND k.title = s.title
);

COMMIT;
```

### 5.3 Truy vấn kiểm chứng sau khi nạp CSDL

```sql
SELECT 'categories'       AS table_name, COUNT(*) AS row_count FROM categories       WHERE is_deleted = false
UNION ALL
SELECT 'dishes_total',                   COUNT(*)              FROM dishes           WHERE is_deleted = false
UNION ALL
SELECT 'dishes_available',               COUNT(*)              FROM dishes           WHERE is_deleted = false AND status = 'available'
UNION ALL
SELECT 'dishes_out_of_stock',            COUNT(*)              FROM dishes           WHERE is_deleted = false AND status = 'out_of_stock'
UNION ALL
SELECT 'dishes_discontinued',            COUNT(*)              FROM dishes           WHERE is_deleted = false AND status = 'discontinued'
UNION ALL
SELECT 'areas',                          COUNT(*)              FROM areas            WHERE is_active = true
UNION ALL
SELECT 'tables_total',                   COUNT(*)              FROM tables           WHERE is_deleted = false
UNION ALL
SELECT 'tables_active',                  COUNT(*)              FROM tables           WHERE is_deleted = false AND status = 'active'
UNION ALL
SELECT 'business_configs',               COUNT(*)              FROM business_configs
UNION ALL
SELECT 'knowledge_docs',                 COUNT(*)              FROM knowledge_docs   WHERE is_active = true;
```

---

## 6. Đối chiếu Tiêu chí Chấp nhận (`US-16`) & Xác nhận Đơn vị Áp dụng

### 6.1 Bảng kiểm chứng Tiêu chí Chấp nhận (`Acceptance Criteria`)

| STT | Tiêu chí chấp nhận của `US-16` | Bằng chứng đáp ứng | Trạng thái |
| :---: | :--- | :--- | :---: |
| `1` | **Có tệp dữ liệu thực đơn và sơ đồ bàn được đơn vị xác nhận** | Tài liệu này ([SAMPLE_DATA_VUON_PHO.md](SAMPLE_DATA_VUON_PHO.md)) cung cấp đầy đủ `6` danh mục, `36` món (`>= 30–50` món), `3` khu vực, `20` bàn (`110` chỗ) kèm tọa độ sơ đồ, `15` tham số chính sách và `10` tri thức AI, cùng biên bản xác nhận ở Mục 6.2. | Đạt (chờ ký xác nhận bản cứng/review) |
| `2` | **Có script nạp dữ liệu mẫu vào CSDL** | Đã có [backend/scripts/seed_core.py](../backend/scripts/seed_core.py) (`6` danh mục + `18` món gốc) và **script SQL PostgreSQL 16 idempotent đầy đủ** ở Mục 5.2 (sẵn sàng để `Dev Fullstack` & `AI Dev` đồng bộ vào `seed_core.py` / `seed_ai.py`). | Đạt |
| `3` | **Không chứa dữ liệu cá nhân thật (`Zero PII`)** | Toàn bộ địa chỉ, SĐT, email, họ tên đều đã ẩn danh theo quy chuẩn Mục 1.1; không có số thẻ hay mật khẩu thật. | Đạt |

### 6.2 Biên bản Xác nhận Bộ dữ liệu Mẫu (Dành cho Đơn vị Áp dụng & Nhóm Dự án)

| Vai trò | Họ và tên / Đại diện | Nội dung xác nhận | Trạng thái / Ngày |
| :--- | :--- | :--- | :---: |
| **Đại diện Đơn vị áp dụng** | Đại diện Nhà hàng Ẩm thực Vườn Phố *(đã ẩn danh)* | Xác nhận cơ cấu `6` danh mục, `36` món (tên món, đơn giá `VNĐ`, nhãn, trạng thái), `3` khu vực, `20` bàn (`110` chỗ), giờ mở cửa `10:00–22:00` và chính sách cọc/hoàn cọc `30%` – `100%/50%/0%` sát thực tế vận hành. | Chờ ký tại Demo S2 (`06/12/2026`) |
| **PO/BA (Người lập)** | **Võ Đăng Khoa** | Đã rà soát đầy đủ `36` món, `20` bàn, `15` tham số và `10` tài liệu RAG; đảm bảo `0` PII thật. | Đã hoàn tất (`03/12/2026`) |
| **Dev Fullstack** | **Nguyễn Văn Tiến** | Tiếp nhận mở rộng `seed_core.py` (`WBS 1.5.3.3`) cho `US-11`..`US-14` & Demo Sprint 2. | Tiếp nhận (`03/12/2026`) |
| **AI Dev** | **Nguyễn Đoàn Trường Vũ** | Tiếp nhận `10` tài liệu `knowledge_docs` vào `seed_ai.py` (`WBS 1.5.5.2`) phục vụ RAG Sprint 2. | Tiếp nhận (`03/12/2026`) |
