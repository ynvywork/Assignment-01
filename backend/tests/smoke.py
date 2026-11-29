"""QC smoke test — chạy pipeline đầu-cuối không cần server/lib ngoài.

    cd backend && python -m tests.smoke
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.extract.extractor import RuleExtractor
from app.reconcile.reconciler import reconcile
from app.rag.chatbot import Chatbot

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


def main():
    hard = (SAMPLES / "invoice_hard.txt").read_text(encoding="utf-8")
    soft = (SAMPLES / "invoice_soft.txt").read_text(encoding="utf-8")

    ex = RuleExtractor()
    hdoc, sdoc = ex.extract(hard), ex.extract(soft)

    assert hdoc.doc_number == "INV-2024-0912", f"doc_number sai: {hdoc.doc_number}"
    assert hdoc.currency == "USD", f"currency sai: {hdoc.currency}"
    assert hdoc.total_amount == 10100.0, f"total hard sai: {hdoc.total_amount}"
    assert sdoc.total_amount == 9200.0, f"total soft sai: {sdoc.total_amount}"
    print("[OK] extract: doc_number, currency, total")

    assert len(hdoc.line_items) == 3, f"phải có 3 dòng hàng, có {len(hdoc.line_items)}"
    print(f"[OK] line items: {len(hdoc.line_items)} dòng")

    r = reconcile(hdoc, sdoc)
    assert r["verdict"] == "CÓ ĐIỂM LỆCH", f"verdict sai: {r['verdict']}"
    total_field = next(f for f in r["fields"] if f["field"] == "total_amount")
    assert total_field["status"] == "mismatch", "total phải lệch"
    dnum = next(f for f in r["fields"] if f["field"] == "doc_number")
    assert dnum["status"] == "match", "doc_number phải khớp"
    assert r["summary"]["line_mismatch"] == 1, "phải có đúng 1 dòng hàng lệch (Denim Jacket)"
    print(f"[OK] reconcile: verdict='{r['verdict']}', score={r['match_score']}%")
    print(f"     field: {r['summary']}")

    bot = Chatbot()
    bot.load(hard, soft, r)
    ans = bot.ask("Tổng tiền là bao nhiêu?")
    assert ans["answer"], "chatbot không trả lời"
    assert ans["sources"], "chatbot không có nguồn"
    print(f"[OK] chatbot trả lời ({len(ans['sources'])} nguồn)")

    print("\nTẤT CẢ SMOKE TEST PASS ✓")


if __name__ == "__main__":
    main()
