# 03 — Backlog & phân việc (PO)

PO quản lý danh sách feature, chẻ task cho Dev, QC test cơ bản. Trạng thái prototype:

## Epic A — Thu nhận & OCR
| ID | Task | Owner | DoD | Trạng thái |
|----|------|-------|-----|-----------|
| A1 | Interface OCR adapter + registry | OCR Eng | Chọn engine qua `OCR_ENGINE` | ✅ |
| A2 | Mock OCR + input dán text | OCR Eng | Chạy không cần cài gì | ✅ |
| A3 | Adapter Tesseract / EasyOCR (optional) | OCR Eng | Dùng nếu lib có mặt | ✅ |
| A4 | (Prod) Adapter VietOCR/VLM | OCR Eng | Có chỗ cắm, ghi TODO | ⏳ production |

## Epic B — Trích xuất field
| ID | Task | Owner | DoD | Trạng thái |
|----|------|-------|-----|-----------|
| B1 | Schema `CanonicalDoc` cho chứng từ XNK | BA+Dev | JSON chuẩn, có line items | ✅ |
| B2 | Extractor rule-based (regex field phổ biến) | Dev | Chạy offline | ✅ |
| B3 | Extractor qua LLM (khi có provider) | Dev | Bật bằng `LLM_PROVIDER` | ✅ |

## Epic C — Đối chiếu
| ID | Task | Owner | DoD | Trạng thái |
|----|------|-------|-----|-----------|
| C1 | Chuẩn hóa (số, tiền, ngày, case, space) | Dev | So khớp không nhiễu | ✅ |
| C2 | So field-by-field → MATCH/MISMATCH/MISSING | Backend | Trích nguyên văn 2 bên | ✅ |
| C3 | So line-items theo dòng | Backend | Khớp theo mô tả/HS | ✅ |

## Epic D — Chatbot RAG
| ID | Task | Owner | DoD | Trạng thái |
|----|------|-------|-----|-----------|
| D1 | Chunk + index BM25 thuần Python | RAG Eng | Không cần GPU | ✅ |
| D2 | Trả lời có trích dẫn + fallback extractive | RAG Eng | Chạy khi không có LLM | ✅ |

## Epic E — UI
| ID | Task | Owner | DoD | Trạng thái |
|----|------|-------|-----|-----------|
| E1 | Trang upload/paste 2 phía | Frontend | Gọi `/api/ingest` | ✅ |
| E2 | Bảng đối chiếu màu hóa | Frontend | Xanh/đỏ/vàng | ✅ |
| E3 | Khung chat | Frontend | Gọi `/api/chat` | ✅ |

## Epic F — QC
| ID | Task | Owner | DoD | Trạng thái |
|----|------|-------|-----|-----------|
| F1 | Smoke test API đầu-cuối | QC | Script `tests/smoke.py` | ✅ |
| F2 | Dữ liệu mẫu có case lệch | QC | `samples/` | ✅ |

> Những phần cần người (độ tin cậy OCR thấp, duyệt chốt) được đánh dấu `needs_review`
> trong kết quả — human-in-the-loop sẽ xử lý sau.
