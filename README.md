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

## Hỏi đáp toàn hệ thống (tra cứu mọi chứng từ)

Ngoài hỏi về cặp vừa đối chiếu, có thể hỏi về **bất kỳ chứng từ nào trong kho** mà không cần
mở trước. `POST /api/ask` (hoặc gõ thẳng vào khung chat):
- **Tra cứu**: *"Tổng tiền của INV-2024-0912?"*, *"Số container của tờ khai 103456789012?"* —
  nếu câu hỏi có mã chứng từ, hệ thống chỉ tra trong đúng chứng từ đó rồi trích nguồn.
- **Tổng hợp**: *"Chứng từ nào dùng điều kiện CIF?"*, *"Có bao nhiêu chứng từ của VIETNAM
  IMPORT JSC?"* — lọc theo Incoterm / đồng tiền / tên các bên.

Kho tri thức (`app/rag/kb.py`) index toàn bộ `samples/soft_repo`. Bật LLM (`LLM_PROVIDER=ollama`)
để câu trả lời tra cứu tự nhiên hơn; không có LLM thì trả đoạn liên quan nhất kèm mã chứng từ.

## Scan QR → tự tra bản mềm (không cần upload 2 bản)

Chứng từ XNK thường có **mã định danh duy nhất in sẵn** (số tờ khai, số B/L, số invoice, hoặc
mã vạch hải quan). DocMatch tận dụng điều này: nhân viên **chỉ scan 1 ảnh bản cứng** có **QR** →
hệ thống đọc mã → **tự tìm đúng bản mềm** trong kho → đối chiếu. Không phải chọn tay bản nào.

- Chứng từ mẫu được in sẵn **QR** (mã hóa khóa định danh, vd `INV-2024-0912`).
- Kho bản mềm: `samples/soft_repo/<KHÓA>.txt` (production: thay bằng DB/hệ thống lưu trữ, cùng
  interface `app/repo.py: find()`).
- Luồng: `POST /api/scan` (chỉ 1 ảnh) → đọc QR (OpenCV) → tra kho → OCR + đối chiếu.
- Không có QR? Hệ thống fallback: OCR ảnh rồi lấy **số chứng từ** làm khóa tra cứu.

Trên UI: bấm **“📷 Scan bản cứng (tự tra bản mềm)”**, chọn ảnh `samples/generated/*_hard.png`.

> Đọc QR dùng OpenCV (đi kèm EasyOCR). Muốn đọc thêm **barcode 1D** (mã vạch hải quan Code 39):
> `pip install pyzbar`.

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

### Test OCR ảnh thật (không cần GPU)

Cài một engine OCR (chạy CPU được):
```bash
pip install easyocr         # hỗ trợ tiếng Việt, tự tải model lần đầu, KHÔNG cần GPU
# hoặc: pip install pytesseract pillow   (cần cài thêm Tesseract-OCR + gói ngôn ngữ 'vie')
```

**Cách 1 — CLI** (nhanh, không cần mở server):
```bash
cd backend
OCR_ENGINE=easyocr PYTHONIOENCODING=utf-8 python ocr_image.py \
    ../samples/generated/01_commercial_invoice_hard.png \
    --soft ../samples/generated/01_commercial_invoice_soft.txt
```
→ OCR ảnh bản cứng, trích xuất, rồi in bảng đối chiếu ngay trên terminal.

**Cách 2 — UI**: chạy server với `OCR_ENGINE=easyocr` (hoặc `auto` để tự dò engine có sẵn),
vào http://localhost:8000 → upload `*_hard.png` ở ô bản cứng + dán `*_soft.txt` ở ô bản mềm → Đối chiếu.
```bash
OCR_ENGINE=auto PYTHONIOENCODING=utf-8 python -m uvicorn app.main:app --port 8000
```

> **Chữ viết tay tiếng Việt**: EasyOCR/Tesseract đọc chữ *in* tốt nhưng *viết tay* kém. Dùng
> **VietOCR** (đã cắm sẵn): `OCR_ENGINE=vietocr`. Pipeline: EasyOCR dò vùng chữ → VietOCR nhận
> dạng. Cài trên Python 3.13:
> ```bash
> pip install vietocr --no-deps && pip install einops gdown pyyaml
> OCR_ENGINE=vietocr python ocr_image.py <ảnh_viết_tay>    # có GPU: OCR_VIETOCR_DEVICE=cuda
> ```

**So khớp "nương dấu"**: khâu đối chiếu **bỏ qua sai lệch dấu tiếng Việt** (OCR đọc `KHẨU`→`KHAU`
không bị tính là lệch), giảm báo nhầm — xem `app/extract/normalize.py: norm_match`.

**Kết quả thực nghiệm (EasyOCR CPU, 5 bộ mẫu):** cả 5 cho verdict đúng đáp án — 4 bộ "CÓ ĐIỂM
LỆCH" (kể cả tờ khai tiếng Việt), 1 bộ "KHỚP" (C/O, không báo nhầm dù OCR nhiễu). Đối chiếu
**mức field** (số chứng từ, ngày, các bên, tổng tiền, container) rất tin cậy. **Giới hạn đã biết:**
OCR đôi khi làm mất dấu chấm thập phân ở đuôi (vd `2100.00`→`2100 00`) khiến *thành tiền* một
số dòng hàng bị sai → hệ thống **flag để người review**. Muốn trích bảng chính xác tuyệt đối từ
ảnh scan: bật extractor LLM (`LLM_PROVIDER=ollama`) hoặc OCR tốt hơn (VietOCR/VLM).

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
