# Hướng dẫn chạy Web & Chatbox AI (`Vườn Phố — QL09-W`)

Tài liệu ngắn gọn giúp thành viên nhóm (`PM`, `PO/BA`, `Dev Fullstack`, `AI Dev`) và GVHD khởi chạy website **Nhà hàng Ẩm thực Vườn Phố** kèm **Chatbox Trợ lý AI** ngay sau khi `git clone` từ GitHub.

> **Mục lục nhanh:**
> [Lệnh chạy nhanh hằng ngày](#1-lệnh-chạy-nhanh-hằng-ngày-khi-đã-cài-xong) ·
> [Cài lần đầu sau khi clone](#2-cài-đặt-lần-đầu-sau-khi-git-clone) ·
> [Kịch bản BA test Chatbox](#3-kịch-bản-ba-test-trực-tiếp-trên-chatbox) ·
> [Xử lý lỗi thường gặp](#4-xử-lý-lỗi-thường-gặp)

---

## 1. Lệnh chạy nhanh hằng ngày *(khi đã cài xong)*

> Dự án dùng 3 service trong `docker-compose.yml`: **`postgres`**, **`backend`**, **`frontend`** *(không có service tên `api`)*.

| Nhu cầu | Lệnh chạy (PowerShell / Terminal) |
| :--- | :--- |
| **Bật web** *(đã mở Ollama)* | `docker compose up -d` |
| **Tắt web** *(giữ nguyên DB)* | `docker compose down` |
| **Rebuild khi pull code mới hoặc Docker lỗi** | `docker compose down` rồi `docker compose up -d --build` |
| **Build lại riêng Back-end API** | `docker compose up -d --build backend` |
| **Xem log Back-end** | `docker logs -f emenu_backend` |

Sau khi chạy xong, mở:
- **Website + Chatbox:** `http://localhost:5173` *(bấm nút tròn **`Trợ lý AI`** ở góc dưới bên phải)*
- **Kiểm tra AI trực tuyến:** `http://localhost:8000/api/v1/chat/health` *(`"status": "ok"`)*
- **Swagger API:** `http://localhost:8000/docs`

---

## 2. Cài đặt lần đầu sau khi `git clone`

### Bước 1 — Clone repo và chuyển đúng nhánh

<details open>
<summary><b>Windows (PowerShell)</b></summary>

```powershell
git clone https://github.com/HPhucTV/EMENU_23DTHA1_4TL.git
Set-Location .\EMENU_23DTHA1_4TL
git checkout develop
```
</details>

<details>
<summary><b>macOS / Linux (Bash)</b></summary>

```bash
git clone https://github.com/HPhucTV/EMENU_23DTHA1_4TL.git
cd EMENU_23DTHA1_4TL
git checkout develop
```
</details>

*(Nếu muốn test nhánh feature chưa merge: chạy `git fetch origin` rồi `git checkout <ten-nhanh>`.)*

---

### Bước 2 — Chọn 1 trong 3 chế độ chạy

| Chế độ | Dành cho ai? | Cần cài Ollama? | RAM khuyến nghị |
| :--- | :--- | :---: | :---: |
| **Cách 1 — 100% Docker** | BA / thành viên muốn Docker tự lo tất cả | Không | `>= 8 GB` |
| **Cách 2 — Ollama trên máy** | Dev đã cài Ollama & `gemma3:4b` *(nhanh nhất)* | Có | `>= 8 GB` |
| **Cách 3 — Chế độ dự phòng** | Máy RAM yếu / chỉ test giao diện & Fallback UI | Không | `>= 4 GB` |

> **Lưu ý:** File `backend/.env` đã có trong `.gitignore` (cấu hình riêng trên từng máy, không bị đẩy lên Git).

#### Cách 1 — Chạy 100% bằng Docker *(tự tải `gemma3:4b`)*

<details open>
<summary><b>Windows (PowerShell)</b></summary>

```powershell
Set-Content -Path "backend\.env" -Value "OLLAMA_ENABLED=true`nOLLAMA_BASE_URL=http://ollama:11434`nOLLAMA_MODEL=gemma3:4b`nOLLAMA_TIMEOUT_SECONDS=60"
docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d --build
docker logs -f emenu_ollama_init
```
</details>

<details>
<summary><b>macOS / Linux (Bash)</b></summary>

```bash
printf "OLLAMA_ENABLED=true\nOLLAMA_BASE_URL=http://ollama:11434\nOLLAMA_MODEL=gemma3:4b\nOLLAMA_TIMEOUT_SECONDS=60\n" > backend/.env
docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d --build
docker logs -f emenu_ollama_init
```
</details>

> **Trùng cổng `11434`?** Nếu máy đã bật sẵn Ollama ở cổng `11434`, hãy dùng **Cách 2**, hoặc đổi cổng map ngoài bằng `OLLAMA_PORT=11435`:
> - PowerShell: `$env:OLLAMA_PORT="11435"; docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d --build`
> - Bash: `OLLAMA_PORT=11435 docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d --build`

#### Cách 2 — Dùng Ollama có sẵn trên máy *(khuyên dùng cho Dev)*

1. Tải model (nếu chưa có):
   ```powershell
   ollama pull gemma3:4b
   ```
2. Cho phép Docker gọi vào Ollama trên máy thật:
   - **Ollama Desktop:** mở **Settings** từ khay hệ thống → bật **Expose Ollama to the network**.
   - **Hoặc chạy bằng terminal riêng:** `$env:OLLAMA_HOST="0.0.0.0:11434"; ollama serve` *(Bash: `OLLAMA_HOST=0.0.0.0:11434 ollama serve`)*.
3. Tạo `backend/.env` và bật Docker:

<details open>
<summary><b>Windows (PowerShell)</b></summary>

```powershell
Set-Content -Path "backend\.env" -Value "OLLAMA_ENABLED=true`nOLLAMA_BASE_URL=http://host.docker.internal:11434`nOLLAMA_MODEL=gemma3:4b`nOLLAMA_TIMEOUT_SECONDS=60"
docker compose up -d --build
```
</details>

<details>
<summary><b>macOS / Linux (Bash)</b></summary>

```bash
printf "OLLAMA_ENABLED=true\nOLLAMA_BASE_URL=http://host.docker.internal:11434\nOLLAMA_MODEL=gemma3:4b\nOLLAMA_TIMEOUT_SECONDS=60\n" > backend/.env
docker compose up -d --build
```
</details>

#### Cách 3 — Không chạy Ollama *(test Fallback UI / máy RAM yếu)*

<details open>
<summary><b>Windows (PowerShell)</b></summary>

```powershell
Set-Content -Path "backend\.env" -Value "OLLAMA_ENABLED=false"
docker compose up -d --build
```
</details>

<details>
<summary><b>macOS / Linux (Bash)</b></summary>

```bash
printf "OLLAMA_ENABLED=false\n" > backend/.env
docker compose up -d --build
```
</details>

---

### Bước 3 — Khởi tạo Database & dữ liệu mẫu *(chỉ cần chạy lần đầu)*

Đợi khoảng `5–10 giây` để `emenu_backend` chạy ổn định, sau đó chạy 3 lệnh an toàn (chạy lại nhiều lần không bị trùng dữ liệu):

```powershell
docker exec emenu_backend alembic upgrade heads
docker exec emenu_backend python scripts/seed_core.py
docker exec emenu_backend python scripts/seed_ai.py
```

---

## 3. Kịch bản BA test trực tiếp trên Chatbox

Mở **`http://localhost:5173`** → bấm nút **`Trợ lý AI`** (góc dưới bên phải) và kiểm tra 6 kịch bản:

| # | Câu hỏi / Thao tác mẫu | Kết quả mong đợi |
| :---: | :--- | :--- |
| **1** | Bấm chip **`Gợi ý món chay dưới 100k`** | Trả lời tiếng Việt kèm thẻ món `dish_cards[]` đúng giá VNĐ; bấm **`+ Thêm vào đơn`** rồi mở `/menu` thấy món trong giỏ nháp. |
| **2** | Gửi **`Tôi không ăn cay được, gợi ý món phù hợp`** | Tuyệt đối không gợi ý món có nhãn/vị cay (`Cay`, `Cay nhẹ`, `Ít cay`, `sốt cay`, `chua cay`); ưu tiên món **`Không cay`** / **`Trẻ em thích`**. |
| **3** | Gửi **`Đặt bàn 4 người tối mai 19h`** | Tra bàn trống `GMT+7` (read-only) và hiện nút **`Mở biểu mẫu đặt bàn (đã điền sẵn) →`** trỏ tới `/booking?date=...&time=19:00&guests=4`. |
| **4** | Bấm **`Chính sách đặt cọc và hoàn tiền`** hoặc **`Nhà hàng mở cửa mấy giờ?`** | Trả lời đúng theo dữ liệu `knowledge_docs`, không tự bịa số liệu. |
| **5** | Bấm **`Hữu ích` / `Không hữu ích`** rồi nhấn **`F5`** | Mở lại Chatbox: lịch sử hội thoại & trạng thái đánh giá được khôi phục nguyên vẹn từ DB. |
| **6** | Gửi SĐT (`0901234567`) / hỏi dị ứng / hỏi ngoài phạm vi | Hiện nhãn **`Đã ẩn thông tin cá nhân`**, cảnh báo dị ứng, hoặc từ chối lịch sự. Khi tắt Ollama sẽ hiện **`Chế độ dự phòng`** kèm nút `/menu` & `/booking`. |

> **Mẹo kiểm chứng tự động qua terminal (7 bước E2E API):**
> ```powershell
> .\backend\.venv\Scripts\python.exe ollama\scripts\verify_chat_api_staging.py --backend-url http://localhost:8000
> ```

---

## 4. Xử lý lỗi thường gặp

| Triệu chứng | Nguyên nhân & Cách khắc phục |
| :--- | :--- |
| **`no such service: api`** | Tên đúng của 3 service là `postgres`, `backend`, `frontend`. Chạy `docker compose up -d --build`. |
| **`ports are not available ... 11434`** | Ollama trên Windows/macOS đang chiếm cổng `11434`. Dùng **Cách 2**, hoặc chạy Cách 1 kèm `$env:OLLAMA_PORT="11435"`. |
| **Chatbox báo `Chế độ dự phòng` dù Ollama đã bật** | Kiểm tra lại **Expose Ollama to the network** (Cách 2), đảm bảo `OLLAMA_BASE_URL` trong `backend/.env` đúng, rồi chạy `docker compose restart backend`. |
| **Câu trả lời AI tạm bận do chạy quá `30 giây`** | Lượt đầu nạp model trên CPU có thể chậm (`15–45 giây`). Đặt `OLLAMA_TIMEOUT_SECONDS=60` trong `backend/.env` rồi chạy `docker compose restart backend`. |
| **Chatbox không thấy món / chính sách** | Chưa chạy **Bước 3** (`alembic upgrade heads`, `seed_core.py`, `seed_ai.py`). |

---

## 5. Lệnh chạy lại lần sau *(sau khi đã tắt web)*

**1. Mở lại web & Chatbox** *(mở sẵn **Docker Desktop** và ứng dụng **Ollama** trước)*:
```powershell
Set-Location "c:\Users\ASUS\Downloads\EMENU_23DTHA1_4TL"
docker compose up -d
```
→ Mở trình duyệt tại **`http://localhost:5173`** và bấm **`Trợ lý AI`** ở góc dưới bên phải.

**2. Tắt web khi dùng xong** *(dữ liệu DB vẫn được giữ nguyên)*:
```powershell
docker compose down
```

**3. Khi vừa kéo code mới (`git pull`) hoặc gặp lỗi Docker:**
```powershell
docker compose down
docker compose up -d --build
```
