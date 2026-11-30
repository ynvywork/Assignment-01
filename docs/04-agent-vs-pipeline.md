# 04 — Agent vs Pipeline (nhánh `agent`)

Nhánh này giữ nguyên toàn bộ pipeline của `master` và **thêm một lớp Agent** để so sánh trực
tiếp: cùng một tình huống, pipeline xử lý thế nào và agent xử lý thế nào.

## Khác biệt cốt lõi

| | **Pipeline** (master) | **Agent** (nhánh này) |
|---|---|---|
| Ai quyết thứ tự bước? | **Lập trình viên** viết cứng trong code | **LLM** tự quyết theo yêu cầu |
| Cấu trúc | Hàm gọi tuần tự cố định | Vòng lặp: quan sát → chọn công cụ → gọi → quan sát … |
| Yêu cầu tự do / kép | Không xử lý được | Tự ghép nhiều công cụ |
| Tính đoán trước / audit | Cao (luôn chạy đúng 1 lối) | Thấp hơn (LLM có thể chọn khác nhau) |
| Hợp cho | Nghiệp vụ chuẩn hóa, cần chính xác & audit | Yêu cầu đa dạng, trợ lý linh hoạt |

## Các công cụ (tools) agent được trao

Chính là các năng lực đã có của pipeline, bọc lại cho LLM tự gọi (`app/agent/tools.py`):
`list_documents`, `read_qr`, `ocr_image`, `doc_lookup`, `reconcile_scan`, `kb_search`.

## Hai "bộ não" (reasoner) — `app/agent/core.py`

- **LLMReasoner** — LLM thật (Ollama/OpenAI-compatible) tự chọn tool. **Agent đúng nghĩa.**
- **HeuristicReasoner** — luật tĩnh, minh bạch, chạy **offline** để thấy *cơ chế* vòng lặp khi
  chưa cài LLM. (Không phải suy luận thật — chỉ minh họa kiến trúc.)

Agent tự chọn reasoner: có LLM (`LLM_PROVIDER=ollama`) thì dùng LLMReasoner, không thì Heuristic.

## Chạy demo so sánh

```bash
cd backend
# Offline (reasoner luật minh họa):
OCR_ENGINE=easyocr PYTHONIOENCODING=utf-8 python agent_demo.py

# Agent THẬT (LLM tự suy luận) — cần Ollama:
#   1) cài Ollama, chạy:  ollama pull qwen2.5:7b
#   2) LLM_PROVIDER=ollama LLM_MODEL=qwen2.5:7b OCR_ENGINE=easyocr python agent_demo.py
```

## Ba tình huống minh họa (xem output `agent_demo.py`)

1. **Scan chuẩn** (*"Kiểm tra chứng từ trong ảnh này"*) — pipeline chạy đúng chuỗi cố định
   `read_qr → ocr → lookup → reconcile`; agent **tự chọn** đúng chuỗi đó. Cùng kết quả.
2. **Câu hỏi tra cứu** (*"Tổng tiền của INV-2024-0912?"*) — pipeline `/api/scan` **bó tay**
   (bắt buộc có ảnh); agent **tự định tuyến** sang `kb_search`.
3. **Yêu cầu kép** (*"Kiểm tra ảnh này VÀ liệt kê chứng từ của người mua X"*) — pipeline không
   có luồng đơn nào làm cả hai; agent **tự ghép** `reconcile_scan` + `kb_search`.

## Kết luận

- **Pipeline**: nhanh, rẻ, chắc chắn, dễ audit — đúng cho nghiệp vụ đối chiếu đã chuẩn hóa.
- **Agent**: linh hoạt, tự điều phối cho yêu cầu đa dạng/kép — nhưng cần LLM, khó đoán hơn.

Lựa chọn thực tế thường là **lai**: lõi nghiệp vụ nhạy cảm (đối chiếu) để pipeline deterministic;
agent đứng ngoài làm lớp "trợ lý" định tuyến yêu cầu và ghép công cụ.
