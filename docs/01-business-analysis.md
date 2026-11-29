# 01 — Business Analysis (BA)

## 1. Bối cảnh
Công ty xuất nhập khẩu mỗi ngày nhận và đối chiếu **lượng lớn chứng từ**. Một bộ chứng từ
thường tồn tại ở **2 dạng**:
- **Bản mềm**: file do đối tác/hệ thống gửi (PDF, Excel, ảnh chụp có text, email).
- **Bản cứng**: bản in/scan, thường **có chữ ký, dấu mộc, ghi chú viết tay, chỉnh sửa tay**.

Nghiệp vụ cần: kiểm tra **bản cứng có khớp bản mềm không**, lệch ở đâu, rồi tra cứu nhanh.

## 2. Các loại chứng từ (phạm vi: "tất cả giấy tờ XNK")
- Commercial Invoice, Proforma Invoice
- Packing List
- Bill of Lading (B/L) / Air Waybill
- Tờ khai hải quan, C/O (Certificate of Origin)
- L/C, hợp đồng ngoại thương, phụ lục viết tay

Hệ thống dùng **một schema chuẩn hóa chung** (xem §4) để mọi loại chứng từ quy về cùng
tập trường cốt lõi + phần `raw_fields` mở rộng cho trường đặc thù.

## 3. User stories
- **US-01** — Nhân viên chứng từ upload ảnh scan bản cứng + file bản mềm, hệ thống OCR và
  trích xuất tự động.
- **US-02** — Hệ thống hiển thị **bảng đối chiếu**: trường nào khớp, trường nào lệch, lệch
  bao nhiêu, trích nguyên văn 2 bên.
- **US-03** — Nhân viên **hỏi đáp bằng ngôn ngữ tự nhiên** ("số invoice là bao nhiêu?",
  "tổng tiền 2 bản có khác nhau không?") qua chatbot, có trích dẫn nguồn.
- **US-04** — Những trường **không chắc chắn** (độ tin cậy OCR thấp, chữ viết tay) được
  **đánh dấu để con người review** (human-in-the-loop).

## 4. Trường dữ liệu cốt lõi cần đối chiếu
| Nhóm | Trường |
|------|--------|
| Định danh | loại chứng từ, số chứng từ, ngày |
| Các bên | người bán/mua (tên, địa chỉ, mã số thuế) |
| Thương mại | Incoterm, đồng tiền, tổng tiền |
| Hàng hóa | dòng hàng: mô tả, HS code, số lượng, đơn vị, đơn giá, thành tiền |
| Vận chuyển | số container, trọng lượng gross/net |

## 5. Tiêu chí chấp nhận (Definition of Done cho prototype)
1. Upload/paste được 2 phía → ra text.
2. Trích xuất ra JSON chuẩn cho cả 2 phía.
3. Bảng đối chiếu chỉ rõ MATCH / MISMATCH / MISSING từng trường, có chuẩn hóa (số, ngày,
   hoa-thường, khoảng trắng).
4. Chatbot trả lời được câu hỏi dựa trên nội dung 2 chứng từ.
5. Chạy được offline, không phụ thuộc dịch vụ trả phí.

## 6. Ngoài phạm vi prototype (ghi nhận cho bản production)
- OCR chữ viết tay độ chính xác cao (cần VietOCR/Vision-LLM + GPU).
- Phân loại chứng từ tự động bằng model.
- Hàng đợi xử lý số lượng lớn, lưu trữ lâu dài, phân quyền.
