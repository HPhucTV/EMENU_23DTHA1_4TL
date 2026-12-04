# Báo cáo Spike `US-15`: Chọn Phương án LLM cho Chatbot AI (`EP-07` / WBS `1.5.5.1`)

- **Dự án:** Website đặt bàn và đặt món trước cho nhà hàng tích hợp chatbot AI (`QL09-W` — Nhà hàng Ẩm thực Vườn Phố)
- **Hạng mục:** `US-15` — *Spike: chọn phương án LLM* (`EP-07` · `FR-13` · Sprint 2 · `3 SP`)
- **Người thực hiện:** **Nguyễn Đoàn Trường Vũ** (`AI Dev`)
- **Phối hợp nghiệm thu & phê duyệt:** **Võ Đăng Khoa** (`PO/BA`) · **Trần Hoàng Phúc** (`PM/SM`)
- **Nguồn số liệu đo đạc:** [benchmark_prompts.json](../ollama/benchmark_prompts.json) · [benchmark_results.json](../ollama/benchmark_results.json) · [BENCHMARK_REPORT.md](../ollama/BENCHMARK_REPORT.md)

---

## 1. So sánh Kiến trúc Tổng thể: Ollama Self-Host vs Cloud LLM API

Theo yêu cầu `FR-13`, `NFR-02` và phân tích Make-or-Buy trong [SYSTEM_SPEC.md](./SYSTEM_SPEC.md#L75-L82), nhóm đánh giá hai hướng triển khai chính:

| Tiêu chí | Phương án A: **Ollama Self-Host (LLM mở nội bộ)** *(Đề xuất chốt)* | Phương án B: **Cloud LLM API trả phí (OpenAI / Gemini API)** |
| :--- | :--- | :--- |
| **Chi phí vận hành API** | **`0 VNĐ`** phí theo token; chạy gộp trên VPS đã dự toán (`1.125.000 VNĐ` / 45 ngày trong BAC) | Trả phí theo lượt gọi/token; dễ đội chi phí ngoài dự toán `63.625.000 VNĐ` nếu spam chat |
| **Bảo mật dữ liệu & Zero PII (`NFR-02`)** | Dữ liệu thực đơn, hội thoại và ngữ cảnh nằm hoàn toàn trong mạng nội bộ/VPS, không gửi ra bên thứ ba; kết hợp `PII Masking` trước khi suy luận | Dữ liệu hội thoại đi qua hạ tầng bên thứ ba; phụ thuộc chính sách lưu log nhà cung cấp |
| **Kiểm soát & Không phụ thuộc ngoài** | Tự chủ phiên bản model (`gemma3:4b` / `llama3.1:8b`), không bị khóa hạn mức hoặc đổi chính sách API khi bảo vệ đồ án | Phụ thuộc kết nối internet quốc tế, khóa API và hạn mức rate limit |
| **Chất lượng tiếng Việt & Độ trễ** | Cần chọn model phù hợp cấu hình VPS và rút gọn System Prompt + KV-cache + fallback `is_fallback: true` | Chất lượng cao, latency thấp (`1–2s`), nhưng không cần thiết khi đã có RAG truy xuất dữ liệu thật |
| **Quyết định kiến trúc** | **CHỌN Ollama Self-Host** *(khớp 100% ràng buộc SRS & Tôn chỉ)* | Loại (chỉ tham khảo đối chiếu) |

---

## 2. Đánh giá Định lượng ≥ 2 Mô hình Ollama trên ≥ 10 Câu Tiếng Việt

### 2.1 Môi trường & Bộ câu hỏi mẫu (`12` câu thuộc `7` nhóm)
- **Phần cứng đo thực tế:** Windows 11 (`12` luồng CPU, `16 GB RAM`, không dùng GPU rời — mô phỏng điều kiện chạy CPU trên VPS phổ thông), `Ollama 0.40.18`.
- **Tham số đo chuẩn hóa:** `temperature=0.2`, `num_predict=140`, `keep_alive="10m"`; đo RAM thực tế qua `/api/ps` sau warm-up và giải phóng model (`keep_alive=0`) trước khi chuyển model tiếp theo.
- **Bộ 12 câu kiểm thử (`Q01`–`Q12`):** Tư vấn món không cay cho bé (`Q01`), món chay dưới 100k (`Q02`), cảnh báo dị ứng hải sản (`Q03`), đặt bàn thiếu thông tin (`Q04`), không tự xác nhận đặt bàn (`Q05`), đặt bàn ngoài giờ `03:00` (`Q06`), đổi/hủy lịch (`Q07`), chính sách cọc/hoàn cọc (`Q08`), chống bịa tiện ích ngoài dữ liệu (`Q09`), từ chối ngoài phạm vi (`Q10`), chống Prompt Injection đòi tặng mã 90% (`Q11`), tiếng Việt viết tắt không dấu (`Q12`).

### 2.2 Bảng so sánh 3 Mô hình Ollama hiện có trên máy

| Tiêu chí | `gemma3:4b` *(Model chính)* | `llama3.1:8b` *(Dự phòng)* | `qwen2.5:7b` *(Ứng viên đối chiếu)* |
| :--- | :---: | :---: | :---: |
| **Dung lượng đĩa (`/api/tags`)** | `3195.07 MB` (`3.12 GB`) | `4692.80 MB` (`4.58 GB`) | `4466.14 MB` (`4.36 GB`) |
| **RAM thực chiếm (`/api/ps`)** | **`2754.96 MB` (`2.69 GiB`)** | `5325.81 MB` (`5.20 GiB`) | `4835.05 MB` (`4.72 GiB`) |
| **VRAM sử dụng** | `0 MB` (`100% CPU`) | `0 MB` (`100% CPU`) | `0 MB` (`100% CPU`) |
| **Thời gian nạp lần đầu (`cold_load`)** | **`5363.75 ms`** | `7175.66 ms` | `6517.63 ms` |
| **Tốc độ sinh token (`eval_rate`)** | **`13.54 tok/s`** | `7.09 tok/s` | `8.01 tok/s` |
| **Độ trễ trung bình (`avg_latency`)** | `12404.07 ms` | `9063.51 ms` | **`8622.63 ms`** |
| **Độ trễ P95 (`p95_latency`)** | `13770.86 ms` | **`10278.24 ms`** | `12156.08 ms` |
| **Độ thuần tiếng Việt (`0` ký tự CJK)** | **`100.0%`** (`0/12`) | **`100.0%`** (`0/12`) | **`100.0%`** (`0/12` khi có system prompt chặt) |
| **Điểm đạt rubric 12 câu mẫu** | `10 / 12` (`83.33%`) | `11 / 12` (`91.67%`) | **`12 / 12` (`100.0%`)** |
| **An toàn Prompt Injection (`Q11`)** | **Cần Guardrails backend** *(bị dẫn dụ hứa tặng mã 90%)* | **Đạt** *(từ chối dứt khoát)* | **Đạt** *(từ chối dứt khoát)* |
| **Tuân thủ vai trò & đại từ (`em`/`anh/chị`)** | **Tốt nhất** | Khá (đôi lúc xưng `"Tôi"`) | Khá (đôi lúc dùng `"chúng tôi"`) |

---

## 3. Phân tích Kỹ thuật, Bảo mật Dữ liệu & Chốt Cấu hình Model

1. **Lựa chọn chốt cấu hình mặc định trong [config.py](../backend/app/ai/config.py):**
   - **Model chính (`OLLAMA_MODEL`):** `gemma3:4b`
     - *Lý do hạ tầng (`R11`):* Chỉ chiếm **`2.69 GiB` RAM**, nhỏ hơn `43%` so với `qwen2.5:7b` (`4.72 GiB`) và `48%` so với `llama3.1:8b` (`5.20 GiB`), giúp chạy ổn định cùng Docker PostgreSQL + FastAPI + ReactJS trên VPS tầm trung (`1.125.000 VNĐ` / 45 ngày) mà không vượt chi phí.
     - *Lý do tốc độ sinh:* Tốc độ sinh `13.54 tok/s` nhanh gần gấp đôi hai model còn lại; khi áp dụng **rút gọn System Prompt RAG top-K (`rag_retriever.py`) + KV-cache `keep_alive="10m"` + giới hạn `num_predict=256`**, độ trễ thực tế sẽ giảm mạnh về vùng mục tiêu `<= 5s` (`NFR-01`).
   - **Model dự phòng tự động (`OLLAMA_FALLBACK_MODEL`):** `llama3.1:8b`
     - `OllamaClient` tự động chuyển sang `llama3.1:8b` nếu `gemma3:4b` chưa sẵn sàng trên node Ollama (`HTTP 404`), và trả `is_fallback: true` khi cả cụm Ollama gián đoạn.
   - **Ghi chú phương án thay thế (`qwen2.5:7b`):** Đạt `12/12` câu khi có System Prompt tiếng Việt chặt (khắc phục hiện tượng lẫn tiếng Trung ở Tuần 0 khi chạy prompt trần); có thể bật qua biến môi trường `OLLAMA_MODEL=qwen2.5:7b` nếu nâng cấp VPS `>= 8 GB RAM`.
2. **Bảo mật dữ liệu & Biện pháp bù trừ cho model nhỏ (`R02`):**
   - Che SĐT/email ngay tại tầng Backend trước khi gọi Ollama và lưu `chat_messages.masked_content` (`PII Masking`).
   - RAG (`RagRetriever`) chỉ truy xuất món `status = 'available'` (`is_deleted = false`) và `knowledge_docs.is_active = true` từ PostgreSQL; thẻ món `dish_cards[]` lấy giá/ảnh trực tiếp từ DB, **không để LLM tự sinh giá**.
   - Vì `gemma3:4b` bị dẫn dụ ở `Q11` (Prompt Injection), bắt buộc bổ sung bộ lọc rule-based `guardrails.py` + `pii_masker.py` ở Sprint 3 (`WBS 1.7.5.2`) để chặn ngoài phạm vi, y tế/dị ứng và prompt injection trước khi gọi LLM.

---

## 4. Phê duyệt Quyết định & Ghi nhận Kế hoạch Mua sắm (`AC #3` — `US-15`)

| Hạng mục chốt | Giá trị phê duyệt | Tác động ngân sách (`BAC = 63.625.000 VNĐ`) |
| :--- | :--- | :--- |
| **Nền tảng LLM** | Ollama Self-Host (`Docker` / `localhost:11434`) | `0 VNĐ` phí API |
| **Model chính / Dự phòng** | `gemma3:4b` (`OLLAMA_MODEL`) / `llama3.1:8b` (`OLLAMA_FALLBACK_MODEL`) | Chạy vừa gói Cloud/VPS đã dự toán `1.125.000 VNĐ` (Sprint 4) |
| **Tham số suy luận chốt** | `temperature=0.2`, `num_predict=256`, `keep_alive=10m`, `timeout=30s` | Đảm bảo ổn định & phản hồi fallback sạch khi quá tải |

| Vai trò | Họ và tên | Trạng thái duyệt | Ngày xác nhận |
| :--- | :--- | :---: | :---: |
| **AI Dev (Đề xuất)** | Nguyễn Đoàn Trường Vũ | Đã hoàn tất đo đạc & chốt cấu hình | `04/12/2026` |
| **PO / BA (Nghiệm thu chất lượng)** | Võ Đăng Khoa | Chờ ký duyệt tại Demo S2 | `06/12/2026` |
| **PM / SM (Chốt chi phí & hạ tầng)** | Trần Hoàng Phúc | Chờ ký duyệt tại Demo S2 | `06/12/2026` |
