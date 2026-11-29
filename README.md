# DocMatch — Hệ thống OCR + Đối chiếu + Hỏi đáp chứng từ Xuất Nhập Khẩu

Prototype cho bài toán: **scan giấy tờ bản cứng (có chữ viết tay) → OCR → đối chiếu với bản mềm → hỏi đáp qua chatbot**.

Thiết kế theo nguyên tắc **pluggable**: chạy được offline ngay cho bài tập, và swap sang
**on-prem** (VietOCR / Vision-LLM + Ollama) khi triển khai cho khách — không đổi code lõi.

```
┌──────────┐   OCR    ┌───────────┐  extract  ┌──────────────┐
│ Bản cứng │ ───────► │ Text thô  │ ────────► │ JSON chuẩn A │ ┐
│ (ảnh/PDF)│          └───────────┘           └──────────────┘ │  reconcile
└──────────┘                                                    ├──────────► Bảng lệch
┌──────────┐  parse   ┌───────────┐  extract  ┌──────────────┐ │
│ Bản mềm  │ ───────► │ Text/field│ ────────► │ JSON chuẩn B │ ┘
└──────────┘          └───────────┘           └──────────────┘
                                                      │
                            Index (BM25) ◄────────────┘
                                   │
                                   ▼
                            Chatbot RAG (hỏi đáp)
```

## Chạy nhanh (offline, không cần cài gì nặng)

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate
# Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Mở http://localhost:8000 → upload 2 chứng từ (hoặc dán text) → xem bảng đối chiếu → chat hỏi đáp.

> Core chạy được **không cần Tesseract, không cần GPU, không cần internet**: phần OCR có
> adapter mock + ô dán text, phần trích xuất & chat có fallback rule-based. Cắm engine thật
> bằng biến môi trường (xem `docs/02-architecture.md`).

## Dữ liệu test (chứng từ giả)

Sinh sẵn 5 bộ chứng từ XNK để test (invoice, packing list, B/L, tờ khai hải quan, C/O),
mỗi bộ có điểm lệch đã biết trước:

```bash
pip install pillow
cd samples && python generate_docs.py     # tạo vào samples/generated/
```

Mỗi bộ gồm:
- `*_soft.txt` — bản mềm (file gốc)
- `*_hard.png` — **ảnh "giống scan"** (xoay nhẹ + nhiễu) để test OCR
- `*_hard_truth.txt` — text đúng của ảnh (để test đối chiếu tách khỏi sai số OCR)
- `*_expected.json` — đáp án: điểm lệch cần phát hiện

Chạy QC đối chiếu cả 5 bộ và so với đáp án:
```bash
cd backend && python -m tests.verify_generated
```

**Test OCR ảnh thật**: bật engine (`OCR_ENGINE=tesseract` hoặc `easyocr`), vào UI upload
`*_hard.png` ở ô bản cứng + dán `*_soft.txt` ở ô bản mềm → bấm Đối chiếu.
> Bản viết tay thật của bạn: upload trực tiếp như `*_hard.png`. Để OCR chữ viết tay chính
> xác cần `OCR_ENGINE=vietocr` (xem `docs/02-architecture.md`).

## Cấu trúc

| Thư mục | Vai trò |
|---------|---------|
| `docs/` | Tài liệu BA / Kiến trúc / Backlog của team |
| `backend/app/ocr/` | Adapter OCR (mock, tesseract, easyocr, vlm) |
| `backend/app/extract/` | Trích xuất field có cấu trúc (rule-based + LLM) |
| `backend/app/reconcile/` | Engine đối chiếu field-by-field |
| `backend/app/rag/` | Index BM25 + chatbot RAG |
| `backend/app/llm/` | Adapter LLM (mock / ollama / openai-compatible) |
| `frontend/` | UI một trang (upload + bảng lệch + chat) |
| `samples/` | Dữ liệu mẫu để test |
