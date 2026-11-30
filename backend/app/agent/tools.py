"""Bộ công cụ (tools) cho agent — mỗi tool bọc một năng lực đã có của pipeline.

Agent (LLM) sẽ TỰ CHỌN gọi tool nào. Mỗi tool nhận tham số dạng chuỗi đơn giản và
trả về 'quan sát' (observation) ngắn gọn để đưa lại cho LLM quyết bước tiếp.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..ocr import get_ocr
from ..barcode import read_codes, extract_key
from ..extract.extractor import get_extractor
from ..reconcile.reconciler import reconcile
from ..rag.kb import KnowledgeBase
from .. import repo

_ex = None
_kb = None


def _extractor():
    global _ex
    if _ex is None:
        _ex = get_extractor()
    return _ex


def _knowledge():
    global _kb
    if _kb is None:
        _kb = KnowledgeBase()
    return _kb


# ---------- Tool implementations ----------

def list_documents() -> str:
    keys = repo.list_keys()
    return f"Hệ thống có {len(keys)} chứng từ: {', '.join(keys)}" if keys else "Kho trống."


def read_qr(image_path: str) -> str:
    try:
        b = Path(image_path).read_bytes()
    except Exception as e:
        return f"Lỗi đọc ảnh: {e}"
    key = extract_key(read_codes(b))
    return f"Mã QR trên ảnh: {key}" if key else "Ảnh không có mã QR đọc được."


def ocr_image(image_path: str) -> str:
    try:
        b = Path(image_path).read_bytes()
    except Exception as e:
        return f"Lỗi đọc ảnh: {e}"
    r = get_ocr().image_to_text(b)
    doc = _extractor().extract(r.text)
    return (f"OCR xong (độ tin cậy {r.confidence:.0%}). "
            f"Số chứng từ nhận ra: {doc.doc_number or '(không rõ)'}. "
            f"Loại: {doc.doc_type}. Tổng tiền: {doc.total_amount}.")


def doc_lookup(key: str) -> str:
    found = repo.find(key)
    if not found:
        return f"Không có chứng từ '{key}' trong hệ thống. Hiện có: {', '.join(repo.list_keys())}"
    text, matched = found
    return f"Tìm thấy bản mềm {matched}:\n{text[:1200]}"


def reconcile_scan(image_path: str, soft_key: str) -> str:
    """OCR ảnh bản cứng + lấy bản mềm theo mã -> đối chiếu, trả tóm tắt lệch."""
    try:
        b = Path(image_path).read_bytes()
    except Exception as e:
        return f"Lỗi đọc ảnh: {e}"
    found = repo.find(soft_key)
    if not found:
        return f"Không tìm thấy bản mềm '{soft_key}' để đối chiếu."
    hard = _extractor().extract(get_ocr().image_to_text(b).text)
    soft = _extractor().extract(found[0])
    r = reconcile(hard, soft)
    diffs = [f"{f['label']} (cứng {f['hard']} ≠ mềm {f['soft']})"
             for f in r["fields"] if f["status"] == "mismatch"]
    line_m = r["summary"]["line_mismatch"]
    return (f"Đối chiếu {soft_key}: {r['verdict']} (khớp {r['match_score']}%). "
            f"Lệch field: {'; '.join(diffs) or 'không'}"
            f"{f'; {line_m} dòng hàng lệch' if line_m else ''}.")


def kb_search(query: str) -> str:
    """Hỏi đáp trên toàn bộ chứng từ trong hệ thống (tra cứu + tổng hợp)."""
    return _knowledge().answer(query)["answer"]


# ---------- Registry ----------

@dataclass
class Tool:
    name: str
    description: str
    params: list[str]
    fn: Callable


TOOLS: dict[str, Tool] = {
    "list_documents": Tool("list_documents",
        "Liệt kê các chứng từ hiện có trong hệ thống. Không cần tham số.", [], list_documents),
    "read_qr": Tool("read_qr",
        "Đọc mã QR trên ảnh bản cứng để lấy mã định danh chứng từ.", ["image_path"], read_qr),
    "ocr_image": Tool("ocr_image",
        "OCR nội dung ảnh bản cứng (dùng khi ảnh KHÔNG có QR) để lấy số chứng từ.", ["image_path"], ocr_image),
    "doc_lookup": Tool("doc_lookup",
        "Lấy nội dung bản mềm trong kho theo mã định danh.", ["key"], doc_lookup),
    "reconcile_scan": Tool("reconcile_scan",
        "Đối chiếu ảnh bản cứng với bản mềm (theo mã) và trả về điểm lệch.", ["image_path", "soft_key"], reconcile_scan),
    "kb_search": Tool("kb_search",
        "Hỏi đáp/tra cứu/tổng hợp trên toàn bộ chứng từ trong hệ thống bằng câu hỏi tự nhiên.", ["query"], kb_search),
}


def tools_spec() -> str:
    """Mô tả danh sách tool cho LLM."""
    lines = []
    for t in TOOLS.values():
        p = ", ".join(t.params) if t.params else "(không tham số)"
        lines.append(f"- {t.name}({p}): {t.description}")
    return "\n".join(lines)
