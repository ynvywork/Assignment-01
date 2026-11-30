"""So sánh PIPELINE (nhánh master) vs AGENT (nhánh này) trên cùng các tình huống.

Chạy:
  cd backend
  OCR_ENGINE=easyocr PYTHONIOENCODING=utf-8 python agent_demo.py
  # Có Ollama thì agent dùng LLM thật tự suy luận:
  LLM_PROVIDER=ollama LLM_MODEL=qwen2.5:7b OCR_ENGINE=easyocr python agent_demo.py
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.agent.core import Agent
from app.ocr import get_ocr
from app.barcode import read_codes, extract_key
from app.extract.extractor import get_extractor
from app.reconcile.reconciler import reconcile
from app import repo

IMG = "../samples/generated/01_commercial_invoice_hard.png"


# ---- PIPELINE: thứ tự bước CỐ ĐỊNH, chỉ làm đúng một việc nó được lập trình ----
def pipeline_scan(image_path: str) -> list[str]:
    log = []
    b = Path(image_path).read_bytes()
    log.append("B1 (cứng): đọc QR  -> " + (f"mã {extract_key(read_codes(b))}"))
    key = extract_key(read_codes(b))
    log.append("B2 (cứng): OCR ảnh bản cứng")
    hard = get_extractor().extract(get_ocr().image_to_text(b).text)
    found = repo.find(key) if key else None
    log.append("B3 (cứng): tra kho bản mềm theo mã -> " + ("thấy " + found[1] if found else "KHÔNG thấy"))
    if not found:
        return log + ["=> Dừng (không có bản mềm)."]
    r = reconcile(hard, get_extractor().extract(found[0]))
    log.append(f"B4 (cứng): đối chiếu -> {r['verdict']} ({r['match_score']}%)")
    return log


def banner(t):
    print("\n" + "=" * 78 + f"\n  {t}\n" + "=" * 78)


def show_agent(request):
    res = Agent().run(request)
    print(f"  [AGENT · bộ não: {res.reasoner}]")
    for i, s in enumerate(res.trace, 1):
        if s.tool == "(final)":
            print(f"   └─ TRẢ LỜI: {s.observation.splitlines()[0][:110]}")
        else:
            print(f"   {i}. nghĩ: {s.thought}")
            print(f"      → gọi {s.tool}({s.args}) ")
            print(f"      ← {s.observation.splitlines()[0][:100]}")


def main():
    # CASE 1 — tình huống scan chuẩn (pipeline được thiết kế cho đúng việc này)
    banner("CASE 1 — 'Kiểm tra giúp chứng từ trong ảnh này' (có QR)")
    print("  [PIPELINE · thứ tự cố định]")
    for l in pipeline_scan(IMG):
        print("   " + l)
    show_agent(f"Kiểm tra giúp chứng từ trong ảnh {IMG}")
    print("  >> Cùng kết quả — nhưng agent TỰ chọn chuỗi bước, pipeline thì cứng.")

    # CASE 2 — câu hỏi tra cứu (pipeline scan KHÔNG làm được)
    banner("CASE 2 — 'Tổng tiền của INV-2024-0912 là bao nhiêu?' (không có ảnh)")
    print("  [PIPELINE scan] Không xử lý được: endpoint /api/scan bắt buộc có ẢNH.")
    print("   => Con người phải tự biết gọi sang chức năng khác (/api/ask).")
    show_agent("Tổng tiền của INV-2024-0912 là bao nhiêu?")
    print("  >> Agent tự định tuyến sang công cụ tra cứu — không cần người chọn endpoint.")

    # CASE 3 — yêu cầu KÉP (pipeline không có luồng nào làm cả 2)
    banner("CASE 3 — 'Kiểm tra ảnh này VÀ liệt kê các chứng từ của VIETNAM IMPORT JSC'")
    print("  [PIPELINE] Không có luồng đơn nào làm cả 2 việc — phải gọi 2 chức năng tách rời.")
    show_agent(f"Kiểm tra ảnh {IMG} và liệt kê các chứng từ của VIETNAM IMPORT JSC")
    print("  >> Agent tự ghép nhiều công cụ (đối chiếu + tra cứu) trong một yêu cầu.")

    print("\n" + "-" * 78)
    print("  KẾT LUẬN: pipeline = nhanh/chắc cho ĐÚNG việc đã lập trình; agent = linh hoạt,")
    print("  tự điều phối cho yêu cầu tự do/kép. (Bật Ollama để agent suy luận thật.)")


if __name__ == "__main__":
    main()
