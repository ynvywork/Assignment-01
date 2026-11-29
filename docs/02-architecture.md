# 02 — Kiến trúc (Solution Architect)

## 1. Nguyên tắc thiết kế
- **Pluggable adapters**: OCR và LLM đứng sau interface. Dev-mode dùng engine nhẹ/mock;
  prod-mode on-prem swap bằng biến môi trường, **không sửa code lõi**.
- **Degrade gracefully**: thiếu Tesseract/GPU/LLM thì vẫn chạy được luồng đầy đủ (mock + rule-based).
- **Deterministic ở phần đối chiếu**: so khớp field là code thuần (không LLM) → giải thích được,
  tái lập được, dễ audit — quan trọng với chứng từ pháp lý.

## 2. Thành phần
```
frontend/index.html ──HTTP──► FastAPI (app/main.py)
                                 │
        ┌────────────┬──────────┼───────────┬─────────────┐
        ▼            ▼          ▼           ▼             ▼
   ocr/ (OCR)   extract/   reconcile/    rag/          llm/
  adapter      field→JSON  field-diff   BM25+chat   adapter
```

## 3. Điểm swap Dev ↔ On-prem

| Lớp | Dev (bài tập) | On-prem (giao khách) | Cấu hình |
|-----|---------------|----------------------|----------|
| OCR | `mock` / dán text / `tesseract` | `vietocr` (chữ viết tay VN) hoặc `vlm` (Qwen2.5-VL local) | `OCR_ENGINE=` |
| LLM | `mock` (rule-based) | `ollama` (llama3/qwen local) | `LLM_PROVIDER=`, `LLM_MODEL=`, `LLM_BASE_URL=` |
| RAG | BM25 thuần Python | BM25 hoặc embedding local | — |

Ví dụ chạy on-prem:
```bash
export OCR_ENGINE=vietocr
export LLM_PROVIDER=ollama
export LLM_MODEL=qwen2.5:7b
export LLM_BASE_URL=http://localhost:11434
```

## 4. Luồng xử lý một lần đối chiếu
1. `POST /api/ingest` (phía cứng + phía mềm) → OCR/parse ra text.
2. `extract` quy mỗi text về `CanonicalDoc` (JSON chuẩn).
3. `reconcile` so từng trường (có chuẩn hóa) → danh sách `FieldResult`.
4. Nạp cả 2 text vào `rag` index (BM25).
5. `POST /api/chat` → tìm đoạn liên quan → LLM trả lời có trích dẫn (fallback extractive).

## 5. Gợi ý nền tảng open-source cho bản production (thay vì tự code hết)
- **RAGFlow** (`infiniflow/ragflow`) — có engine parse tài liệu + OCR + RAG + trích dẫn sẵn.
- **Dify** (`langgenius/dify`) — low-code workflow + chatbot, dễ cho team vận hành.
- **VietOCR** (`pbcquoc/vietocr`) — OCR tiếng Việt, hỗ trợ chữ viết tay.
- **PaddleOCR** — chữ in + bảng/layout phức tạp.
- **Ollama** — chạy LLM on-prem (Qwen2.5, Llama 3).

> Prototype này tự code lõi để **minh họa và kiểm soát phần đối chiếu**; bản production có thể
> đặt phần RAG/OCR lên RAGFlow/Dify và giữ nguyên engine reconcile.

## 6. Bảo mật (production)
- Toàn bộ on-prem, không gọi API ngoài.
- Log truy cập, mã hóa file lưu trữ, phân quyền theo phòng ban.
- Human-in-the-loop cho trường độ tin cậy thấp trước khi chốt.
