"""CLI test OCR ảnh -> (tùy chọn) đối chiếu với bản mềm. Không cần server.

Ví dụ:
  # Chỉ OCR xem text đọc ra sao:
  OCR_ENGINE=easyocr python ocr_image.py ../samples/generated/01_commercial_invoice_hard.png

  # OCR ảnh bản cứng rồi đối chiếu với bản mềm:
  OCR_ENGINE=easyocr python ocr_image.py \
      ../samples/generated/01_commercial_invoice_hard.png \
      --soft ../samples/generated/01_commercial_invoice_soft.txt

Trên Windows nhớ: set PYTHONIOENCODING=utf-8 (hoặc dùng Git Bash với tiền tố biến môi trường).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.ocr import get_ocr
from app.config import settings
from app.extract.extractor import get_extractor
from app.reconcile.reconciler import reconcile


def _print_table(result: dict):
    print(f"\n  KẾT LUẬN: {result['verdict']}   (điểm khớp {result['match_score']}%)")
    s = result["summary"]
    print(f"  Field: {s['field_match']} khớp / {s['field_mismatch']} lệch / {s['field_missing']} thiếu"
          f"   |   Dòng hàng: {s['line_match']} / {s['line_mismatch']} / {s['line_missing']}")
    print("  " + "-" * 78)
    print(f"  {'Trường':22}{'Bản cứng (OCR)':26}{'Bản mềm':22}{'TT'}")
    print("  " + "-" * 78)
    mark = {"match": "=", "mismatch": "X", "missing": "?"}
    for f in result["fields"]:
        print(f"  {f['label'][:21]:22}{str(f['hard'])[:25]:26}{str(f['soft'])[:21]:22}"
              f"{mark.get(f['status'], '')} {f['status']}")
    if result["line_items"]:
        print("  " + "-" * 78)
        print("  DÒNG HÀNG (SL/Đơn giá/Thành tiền  — cứng vs mềm):")
        for it in result["line_items"]:
            h, so = it.get("hard") or {}, it.get("soft") or {}
            desc = (h.get("description") or so.get("description") or "")[:28]
            print(f"    [{mark.get(it['status'],'')}] {desc:30}"
                  f"{h.get('quantity')}/{h.get('unit_price')}/{h.get('amount')}"
                  f"  vs  {so.get('quantity')}/{so.get('unit_price')}/{so.get('amount')}")
    if result["needs_review"]:
        print("  " + "-" * 78)
        print("  ⚠ Cần người review:", ", ".join(result["needs_review"]))


def main():
    ap = argparse.ArgumentParser(description="OCR ảnh + đối chiếu")
    ap.add_argument("image", help="đường dẫn ảnh bản cứng (png/jpg)")
    ap.add_argument("--soft", help="file text bản mềm để đối chiếu", default=None)
    ap.add_argument("--show-text", action="store_true", help="in toàn bộ text OCR")
    args = ap.parse_args()

    ocr = get_ocr()
    print(f"[engine OCR] {settings.OCR_ENGINE} -> {ocr.name}"
          f"{' (CHƯA cài engine thật, đang mock)' if ocr.name == 'mock' else ''}")

    img_bytes = Path(args.image).read_bytes()
    print(f"[OCR] đang đọc {args.image} ...")
    res = ocr.image_to_text(img_bytes)
    print(f"[OCR] xong — độ tin cậy ~{res.confidence:.0%}, {len(res.text)} ký tự")

    if args.show_text or ocr.name == "mock":
        print("\n----- TEXT OCR -----")
        print(res.text)
        print("--------------------")

    if not args.soft:
        print("\n(Không truyền --soft nên chỉ OCR. Thêm --soft <file> để đối chiếu.)")
        return

    soft_text = Path(args.soft).read_text(encoding="utf-8")
    extractor = get_extractor()
    hard_doc = extractor.extract(res.text)
    soft_doc = extractor.extract(soft_text)
    _print_table(reconcile(hard_doc, soft_doc))


if __name__ == "__main__":
    main()
