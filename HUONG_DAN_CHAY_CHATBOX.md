# HƯỚNG DẪN CHẠY WEB & CHATBOX AI KHI CLONE CODE TỪ GIT (`QL09-W`)

Tài liệu dành cho thành viên nhóm (`PM`, `PO/BA`, `Dev Fullstack`, `AI Dev`) và GVHD chạy thử toàn bộ website **Nhà hàng Ẩm thực Vườn Phố** kèm **Chatbox Trợ lý AI** ngay sau khi `git clone` từ GitHub.

---

## 0. Yêu cầu tối thiểu trên máy

| Công cụ | Bắt buộc? | Ghi chú |
| :--- | :---: | :--- |
| **Git** | Có | Để clone và chuyển nhánh |
| **Docker Desktop** | Có | Đã kèm `docker compose` (chạy PostgreSQL 16 + FastAPI + React Web) |
| **Ollama (Desktop/CLI)** | Tùy chọn | Chỉ cần nếu chọn **Cách 2**; dùng **Cách 1** thì Docker tự tải Ollama |
| **RAM khuyến nghị** | `>= 8 GB` | Nếu máy `<= 4 GB` RAM hoặc không cần chạy LLM thật, dùng **Cách 3** |

---

## Bước 1. Clone repo và chuyển đúng nhánh

### Windows (PowerShell)
```powershell
git clone https://github.com/HPhucTV/EMENU_23DTHA1_4TL.git
Set-Location .\EMENU_23DTHA1_4TL
git checkout develop
```
*(Nếu cần test nhánh feature chưa merge, chạy `git fetch origin` rồi `git checkout <ten-nhanh>`.)*

### macOS / Linux (Bash)
```bash
git clone https://github.com/HPhucTV/EMENU_23DTHA1_4TL.git
cd EMENU_23DTHA1_4TL
git checkout develop
```

---

## Bước 2. Chọn 1 trong 3 cách chạy hệ thống

> **Lưu ý:** File `backend/.env` đã được khai báo trong `.gitignore` (dùng cấu hình cục bộ trên từng máy, không đẩy lên Git).

### Cách 1: Chạy 100% bằng Docker (Không cần cài Ollama trên máy)
Phù hợp cho **BA / thành viên chưa cài Ollama** muốn Docker tự bật cả Web + API + DB + Ollama + model `gemma3:4b`.

**Windows (PowerShell):**
```powershell
Set-Content -Path "backend\.env" -Value "OLLAMA_ENABLED=true`nOLLAMA_BASE_URL=http://ollama:11434`nOLLAMA_MODEL=gemma3:4b"
docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d --build
```

**macOS / Linux (Bash):**
```bash
printf "OLLAMA_ENABLED=true\nOLLAMA_BASE_URL=http://ollama:11434\nOLLAMA_MODEL=gemma3:4b\n" > backend/.env
docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d --build
```

- Lần đầu chạy, container `emenu_ollama_init` sẽ tự tải `gemma3:4b` (~3.3 GB) và warm-up model. Theo dõi tiến độ bằng:
  ```powershell
  docker logs -f emenu_ollama_init
  ```
- **Nếu máy bạn đang mở sẵn Ollama ở cổng `11434` và bị lỗi `bind: 11434`:** dùng **Cách 2** (nhanh nhất), hoặc đổi cổng map ra ngoài cho container Ollama bằng:
  - PowerShell: `$env:OLLAMA_PORT="11435"; docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d --build`
  - Bash: `OLLAMA_PORT=11435 docker compose -f docker-compose.yml -f docker-compose.ollama.yml up -d --build`

---

### Cách 2: Dùng Ollama đã cài sẵn trên máy (Khuyên dùng cho Dev — nhanh nhất)
Phù hợp khi máy đã có Ollama Desktop/CLI và đã pull `gemma3:4b` (không phải tải lại model trong Docker).

1. Tải model (nếu chưa có):
   ```powershell
   ollama pull gemma3:4b
   ```
2. Cho phép Docker kết nối tới Ollama trên máy thật:
   - **Nếu dùng Ollama Desktop (Windows/macOS):** mở Settings từ khay hệ thống → bật **"Expose Ollama to the network"**.
   - **Hoặc chạy bằng terminal riêng:**
     - PowerShell: `$env:OLLAMA_HOST="0.0.0.0:11434"; ollama serve`
     - Bash: `OLLAMA_HOST=0.0.0.0:11434 ollama serve`
3. Tạo `backend/.env` và khởi động Web + Back-end + DB:
   - **Windows (PowerShell):**
     ```powershell
     Set-Content -Path "backend\.env" -Value "OLLAMA_ENABLED=true`nOLLAMA_BASE_URL=http://host.docker.internal:11434`nOLLAMA_MODEL=gemma3:4b"
     docker compose up -d --build
     ```
   - **macOS / Linux (Bash):**
     ```bash
     printf "OLLAMA_ENABLED=true\nOLLAMA_BASE_URL=http://host.docker.internal:11434\nOLLAMA_MODEL=gemma3:4b\n" > backend/.env
     docker compose up -d --build
     ```

---

### Cách 3: Máy RAM yếu / Chỉ test giao diện & Fallback (Không chạy Ollama)
Web và Chatbox vẫn chạy bình thường, truy xuất món ăn + đặt bàn qua DB realtime và hiển thị **Chế độ dự phòng** sạch sẽ (`is_fallback: true`).

- **Windows (PowerShell):**
  ```powershell
  Set-Content -Path "backend\.env" -Value "OLLAMA_ENABLED=false"
  docker compose up -d --build
  ```
- **macOS / Linux (Bash):**
  ```bash
  printf "OLLAMA_ENABLED=false\n" > backend/.env
  docker compose up -d --build
  ```

---

## Bước 3. Nạp bảng Database & Dữ liệu mẫu (Chỉ cần chạy lần đầu)

Chờ khoảng `5–10 giây` để `emenu_backend` khởi động xong rồi chạy 3 lệnh idempotent sau:

```powershell
docker exec emenu_backend alembic upgrade heads
docker exec emenu_backend python scripts/seed_core.py
docker exec emenu_backend python scripts/seed_ai.py
```

Kiểm tra nhanh API & Ollama đã sẵn sàng chưa:
- Mở **`http://localhost:8000/api/v1/chat/health`** → thấy `"status": "ok"` và `"is_fallback": false` là Ollama đã thông (nếu chạy **Cách 3**, trạng thái là `"unavailable"` và `"is_fallback": true` — đúng thiết kế).
- Tài liệu API Swagger: **`http://localhost:8000/docs`**.

---

## Bước 4. Mở Web & Kịch bản BA test trực tiếp Chatbox

1. Truy cập **`http://localhost:5173`**.
2. Ở góc dưới bên phải mọi trang khách (`Trang chủ`, `Thực đơn`, `Đặt bàn`, `Đặt chỗ của tôi`...), nhấn nút **`Trợ lý AI`** để mở khung chatbox.
3. Chạy lần lượt 6 kịch bản kiểm thử:

| # | Thao tác trên Chatbox | Kết quả mong đợi |
| :---: | :--- | :--- |
| **1** | Bấm chip **"Gợi ý món chay dưới 100k"** | Hiện câu trả lời tiếng Việt + danh sách thẻ món `dish_cards[]` đúng giá VNĐ. Bấm **`+ Thêm vào đơn`** rồi bấm **`Mở Thực đơn →`** sang `/menu` sẽ thấy món đã nằm sẵn trong đơn nháp. |
| **2** | Gửi **"Đặt bàn 4 người tối mai 19h"** | Trợ lý kiểm tra bàn trống (read-only `FR-05`, `GMT+7`) và hiện nút **`Mở biểu mẫu đặt bàn (đã điền sẵn) →`** trỏ tới `/booking?date=...&time=19:00&guests=4`. |
| **3** | Bấm chip **"Chính sách đặt cọc và hoàn tiền"** hoặc **"Nhà hàng mở cửa mấy giờ?"** | Trả lời theo dữ liệu thật trong `knowledge_docs` (không bịa số). |
| **4** | Bấm **`Hữu ích`** hoặc **`Không hữu ích`** dưới tin nhắn AI, sau đó nhấn **`F5`** tải lại trang | Mở lại Chatbox: lịch sử hội thoại và trạng thái đánh giá (`Đã ghi nhận đánh giá`) vẫn được khôi phục nguyên vẹn từ DB. |
| **5** | Gửi **"Số mình 0901234567, mình dị ứng hải sản ăn món gì?"** hoặc **"Giá vàng hôm nay?"** | Hiện nhãn **`Đã ẩn thông tin cá nhân`** (che SĐT/email), cảnh báo dị ứng (`Lưu ý dị ứng / sức khỏe`), hoặc từ chối khéo câu hỏi ngoài phạm vi. |
| **6** | Tắt thử Ollama (`docker compose -f docker-compose.ollama.yml stop ollama` hoặc đặt `OLLAMA_ENABLED=false`) rồi gửi tin | Chatbox không treo hay văng lỗi; hiển thị hộp **`Chế độ dự phòng`** kèm 2 nút mở thẳng **`Xem thực đơn →`** và **`Đặt bàn ngay →`**. |

### Kiểm chứng nhanh toàn bộ Chat API qua terminal (tùy chọn)
```powershell
docker exec emenu_backend python -c "import httpx; r=httpx.get('http://localhost:8000/api/v1/chat/health'); print(r.status_code, r.json())"
```
Hoặc dùng script kiểm chứng E2E 7 bước ở repo root (khi máy có Python venv ở `backend\.venv`):
```powershell
.\backend\.venv\Scripts\python.exe ollama\scripts\verify_chat_api_staging.py --backend-url http://localhost:8000
```

---

## Bước 5. Xử lý sự cố thường gặp & Dừng Docker

| Vấn đề | Nguyên nhân & Cách xử lý nhanh |
| :--- | :--- |
| Lỗi `ports are not available ... 11434` khi chạy Cách 1 | Trên máy đã bật sẵn Ollama Desktop/CLI chiếm cổng `11434`. Hãy chuyển sang **Cách 2**, hoặc chạy Cách 1 với `$env:OLLAMA_PORT="11435"`. |
| Chatbox hiện **"Chế độ dự phòng"** dù Ollama đang bật | Nếu dùng **Cách 2**, kiểm tra đã bật **"Expose Ollama to the network"** trong Ollama Desktop chưa và kiểm tra `backend\.env` có đúng `OLLAMA_BASE_URL=http://host.docker.internal:11434` rồi chạy `docker compose restart backend`. Nếu dùng **Cách 1**, kiểm tra `docker logs emenu_ollama_init` xem đã tải xong `gemma3:4b` chưa. |
| Chatbot báo chưa có món / chưa có chính sách | Chưa chạy **Bước 3** (`alembic upgrade heads` + `seed_core.py` + `seed_ai.py`). |
| Câu trả lời đầu tiên mất `15–30 giây` | Bình thường khi Ollama nạp model vào RAM/VRAM lần đầu tiên trên CPU; các câu tiếp theo sẽ nhanh hơn. |
| Dừng toàn bộ hệ thống khi làm việc xong | Chạy `docker compose down` (hoặc `docker compose -f docker-compose.yml -f docker-compose.ollama.yml down` nếu dùng Cách 1). Dữ liệu DB & model vẫn được giữ nguyên trong Docker volumes. |
