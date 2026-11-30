"""Chứng minh: với VLM OCR, luồng ĐỐI CHIẾU ĐIỂM VIẾT TAY chạy đúng.

- Có VLM_API_KEY  -> gọi VLM thật đọc ảnh/PDF (tự động hoàn toàn).
- Chưa có key      -> dùng bản ghi mà một VLM đã đọc từ chính PDF của bạn (nhãn [VLM-demo]),
                      để thấy phần CÒN LẠI của hệ thống (extract + đối chiếu) hoạt động đúng.
                      Khi cắm key, bước đọc này được tự động hóa.

Chạy:
  cd backend
  # Tự động thật:
  VLM_PROVIDER=anthropic VLM_API_KEY=sk-... python vlm_demo.py "<đường dẫn PDF/ảnh>"
  # Demo không key (dùng bản VLM đã đọc sẵn):
  PYTHONIOENCODING=utf-8 python vlm_demo.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.imaging import ensure_image_bytes
from app.barcode import read_codes, extract_key
from app.extract.extractor import get_extractor
from app.reconcile.reconciler import reconcile
from app import repo
from app import vlm_ocr

DEFAULT_PDF = r"C:\Users\LAP16434\Downloads\COMMERCIAL INVOICE.pdf"

# Bản ghi một VLM đọc được từ PDF viết tay của bạn (SL viết tay: 1000 / 2500 / 500).
VLM_DEMO_TRANSCRIPT = """COMMERCIAL INVOICE
Invoice No: INV-2024-TEST
Date: 20/03/2024
Seller: GLOBAL TRADING CO., LTD
Buyer: VIETNAM IMPORT JSC
Incoterm: CIF
Currency: USD
Description        HS Code    SL      Unit Price   Amount
Cotton T-Shirt     6109.10    1000    3.50         3500.00
Denim Jacket       6203.42    2500    18.00        3600.00
Leather Belt       4203.30    500     4.20         2100.00
Total Amount: USD 9200.00
Ghi chú: Đã kiểm hàng
Người kiểm: Vy
"""


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PDF
    content = ensure_image_bytes(src, Path(src).read_bytes())

    key = extract_key(read_codes(content))
    print(f"[1] Đọc mã QR trên bản cứng: {key}")

    if vlm_ocr.available():
        print("[2] VLM đọc ảnh (tự động, có API key)…")
        transcript = vlm_ocr.transcribe(content)
        tag = "VLM (API)"
    else:
        print("[2] Chưa có VLM_API_KEY -> dùng bản ghi [VLM-demo] một VLM đã đọc từ ảnh này.")
        transcript = VLM_DEMO_TRANSCRIPT
        tag = "VLM-demo"

    print("    --- Văn bản VLM đọc (gồm chữ viết tay) ---")
    for ln in transcript.strip().splitlines():
        print("    " + ln)

    found = repo.find(key) if key else None
    if not found:
        print(f"[3] Không thấy bản mềm cho mã {key}."); return
    print(f"[3] Tra bản mềm trong kho: {found[1]}")

    ex = get_extractor()
    r = reconcile(ex.extract(transcript), ex.extract(found[0]))
    print(f"\n[4] ĐỐI CHIẾU ({tag}): {r['verdict']} — khớp {r['match_score']}%")
    print("    Số lượng (viết tay) bản cứng vs bản mềm:")
    for it in r["line_items"]:
        h = it.get("hard") or {}; s = it.get("soft") or {}
        mark = {"match": "KHỚP", "mismatch": "LỆCH", "missing": "THIẾU"}[it["status"]]
        print(f"      - {(h.get('description') or s.get('description')):18} "
              f"cứng={h.get('quantity')}  mềm={s.get('quantity')}  -> {mark}")


if __name__ == "__main__":
    main()
