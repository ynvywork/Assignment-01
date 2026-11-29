"""QC batch: đối chiếu toàn bộ chứng từ sinh ra và so với đáp án expected.json.

Dùng text ground-truth (soft vs hard_truth) để kiểm tra riêng logic extract+reconcile,
tách khỏi sai số OCR. Muốn test OCR thật thì OCR ảnh *_hard.png rồi reconcile với *_soft.txt.

    cd backend && python -m tests.verify_generated
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.extract.extractor import RuleExtractor
from app.reconcile.reconciler import reconcile

GEN = Path(__file__).resolve().parents[2] / "samples" / "generated"


def main():
    if not GEN.exists():
        print("Chưa có dữ liệu. Chạy: cd samples && python generate_docs.py")
        sys.exit(1)

    ex = RuleExtractor()
    manifest = json.loads((GEN / "manifest.json").read_text(encoding="utf-8"))
    passed = 0

    for entry in manifest:
        name = entry["name"]
        soft = (GEN / f"{name}_soft.txt").read_text(encoding="utf-8")
        hard = (GEN / f"{name}_hard_truth.txt").read_text(encoding="utf-8")

        r = reconcile(ex.extract(hard), ex.extract(soft))
        actual_match = r["verdict"] == "KHỚP"
        expect_match = entry["should_match"]

        ok = actual_match == expect_match
        passed += ok
        tag = "✓" if ok else "✗ SAI"
        print(f"{tag}  {name:32} verdict={r['verdict']:14} score={r['match_score']:5}%"
              f"  (kỳ vọng {'KHỚP' if expect_match else 'LỆCH'})")
        if not expect_match:
            diffs = [f"{f['label']}({f['hard']}≠{f['soft']})"
                     for f in r["fields"] if f["status"] == "mismatch"]
            lines = r["summary"]["line_mismatch"]
            print(f"     ↳ phát hiện: {', '.join(diffs) or '—'}"
                  f"{f' + {lines} dòng hàng lệch' if lines else ''}")

    print(f"\n{passed}/{len(manifest)} bộ PASS")
    sys.exit(0 if passed == len(manifest) else 1)


if __name__ == "__main__":
    main()
