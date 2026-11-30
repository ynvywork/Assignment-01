"""Knowledge Base — hỏi đáp trên TOÀN BỘ chứng từ trong hệ thống (kho bản mềm).

Khác với chatbot phiên (chỉ biết cặp vừa đối chiếu), KB index mọi chứng từ trong
`soft_repo` để trả lời câu hỏi về bất kỳ chứng từ nào, kèm trích nguồn là mã chứng từ.

Hỗ trợ 2 kiểu hỏi:
- Tra cứu (retrieval): "Tổng tiền của INV-2024-0912?" -> tìm đoạn liên quan + nguồn.
- Tổng hợp (aggregate): "Có mấy chứng từ dùng CIF?", "Liệt kê chứng từ của người mua X".

Prototype: đọc lại kho mỗi câu hỏi (kho nhỏ). Production: cache/persist + embedding.
"""
from __future__ import annotations

import re
import unicodedata

from .store import BM25Index
from ..llm import get_llm
from ..extract.extractor import get_extractor
from ..extract.normalize import norm_text
from .. import repo

_INCOTERMS = ["EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"]
_CURRENCIES = ["USD", "EUR", "VND", "JPY", "CNY", "GBP", "KRW", "SGD", "AUD"]
_LIST_INTENT = re.compile(
    r"liệt kê|danh sách|những|nào|bao nhiêu|mấy|có\s+\d|gồm|list|which|how many|count",
    re.IGNORECASE,
)
_CORPUS = re.compile(r"chứng từ|tài liệu|hệ thống|tất cả|trong kho", re.IGNORECASE)
# Người dùng gõ Ý ĐỊNH HÀNH ĐỘNG (không phải câu hỏi) -> hướng dẫn thao tác, đừng tra cứu
_WANT_RECONCILE = re.compile(
    r"^\s*(kiểm tra|bắt đầu|thực hiện|làm|chạy|tiến hành)?\s*(đối chiếu|so khớp|đối soát)\s*$",
    re.IGNORECASE,
)
_WANT_PROVIDE = re.compile(
    r"cung cấp|đính kèm|tải lên|upload|gửi\s+(file|bản|tài liệu|ảnh)|thêm\s+(file|bản|chứng từ)|quét|scan",
    re.IGNORECASE,
)
_GUIDE_RECONCILE = (
    "Để ĐỐI CHIẾU, hãy đưa chứng từ vào bằng các nút ở khung soạn (phía dưới):\n"
    "• Nhanh nhất: bấm “Quét mã (tự tra)” → chọn ảnh/PDF bản cứng, tôi tự tìm bản mềm.\n"
    "• Hoặc: đính kèm “Bản cứng” + “Bản mềm” rồi bấm “Đối chiếu 2 bản”.\n"
    "Khung chat này dùng để HỎI về chứng từ đã có trong hệ thống."
)
_GUIDE_PROVIDE = (
    "Bạn đưa file vào qua các nút ở khung soạn (phía dưới), không gửi qua ô chat:\n"
    "• “Bản mềm”: đính kèm file bản mềm (hiện nhận .txt).\n"
    "• “Bản cứng” / “Quét mã (tự tra)”: đưa ảnh/PDF bản cứng để OCR & đối chiếu."
)
# Câu hỏi có nhắc tới kết quả đối chiếu của phiên thì mới dùng ngữ cảnh phiên
_RECON_REF = re.compile(r"đối chiếu|lệch|khớp|kết quả|vừa|bản cứng|bản mềm", re.IGNORECASE)

_SYSTEM = (
    "Bạn là trợ lý tra cứu chứng từ xuất nhập khẩu. Chỉ trả lời dựa trên ngữ cảnh "
    "được cung cấp, nêu rõ nguồn là mã chứng từ. Nếu không có, nói không tìm thấy. "
    "Trả lời tiếng Việt, ngắn gọn."
)
_PROMPT = "Ngữ cảnh:\n{context}\n\nCâu hỏi: {question}\n\nTrả lời (kèm mã chứng từ):"


class KnowledgeBase:
    def __init__(self):
        self.llm = get_llm()
        self.extractor = get_extractor()

    def _load(self) -> list[dict]:
        docs = []
        for key in repo.list_keys():
            found = repo.find(key)
            if not found:
                continue
            text, _ = found
            docs.append({"key": key, "text": text, "doc": self.extractor.extract(text)})
        return docs

    def stats(self) -> dict:
        docs = self._load()
        return {"count": len(docs), "keys": [d["key"] for d in docs]}

    def answer(self, question: str, extra: dict | None = None) -> dict:
        # Chuẩn hóa về NFC: client (trình duyệt) có thể gửi tiếng Việt dạng NFD khiến
        # các regex nhận dạng ý định không khớp.
        question = unicodedata.normalize("NFC", question or "")

        # Ý định hành động (ra lệnh) -> hướng dẫn thao tác thay vì tra cứu/trả kết quả cũ
        if _WANT_RECONCILE.search(question):
            return {"answer": _GUIDE_RECONCILE, "sources": []}
        if _WANT_PROVIDE.search(question):
            return {"answer": _GUIDE_PROVIDE, "sources": []}

        docs = self._load()
        if not docs and not extra:
            return {"answer": "Kho chứng từ đang trống. Hãy thêm chứng từ vào hệ thống trước.",
                    "sources": []}

        # 1) Câu hỏi tổng hợp (đếm / liệt kê theo thuộc tính)
        if _LIST_INTENT.search(question):
            agg = self._aggregate(question, docs)
            if agg:
                return agg

        # 2) Tra cứu theo nội dung.
        # Nếu câu hỏi nhắc tới MÃ chứng từ cụ thể -> chỉ tra trong đúng chứng từ đó
        # (quan trọng khi chưa bật LLM: tránh trả nhầm chứng từ khác cùng từ khóa).
        qn = norm_text(question)
        keyed = [d for d in docs
                 if d["key"].lower() in question.lower() or norm_text(d["key"]) in qn]
        search_docs = keyed if keyed else docs

        idx = BM25Index()
        for d in search_docs:
            idx.add(d["text"], d["key"])
        # Chỉ trộn ngữ cảnh phiên (kết quả đối chiếu) khi câu hỏi thực sự nhắc tới nó
        if extra and extra.get("text") and _RECON_REF.search(question):
            idx.add(extra["text"], extra.get("source", "kết quả đối chiếu"))

        hits = idx.search(question, top_k=4)
        if not hits:
            return {"answer": "Tôi không tìm thấy thông tin phù hợp trong hệ thống.", "sources": []}

        context = "\n\n".join(f"[{h['source']}] {h['text']}" for h in hits)
        sources = [{"source": h["source"], "snippet": h["text"][:200], "score": h["score"]}
                   for h in hits]

        if getattr(self.llm, "available", False):
            try:
                ans = self.llm.complete(_PROMPT.format(context=context, question=question),
                                        _SYSTEM).strip()
                if ans:
                    return {"answer": ans, "sources": sources}
            except Exception as e:
                print(f"[kb] LLM lỗi ({e}); fallback extractive.")

        top = hits[0]
        return {"answer": f"Theo chứng từ {top['source']}, tôi thấy:\n{top['text']}",
                "sources": sources}

    # ---- Tổng hợp theo thuộc tính (không cần LLM) ----
    def _aggregate(self, q: str, docs: list[dict]) -> dict | None:
        qnorm = norm_text(q)

        # xác định bộ lọc
        filt_label, matches = None, []

        for inc in _INCOTERMS:
            if re.search(rf"\b{inc}\b", q, re.IGNORECASE):
                filt_label = f"Incoterm {inc}"
                matches = [d for d in docs if d["doc"].incoterm.upper() == inc]
                break

        if not filt_label:
            for cur in _CURRENCIES:
                if re.search(rf"\b{cur}\b", q, re.IGNORECASE):
                    filt_label = f"đồng tiền {cur}"
                    matches = [d for d in docs if d["doc"].currency.upper() == cur]
                    break

        if not filt_label:
            # lọc theo tên các bên (người mua/bán)
            parties = {}
            for d in docs:
                for p in (d["doc"].seller.name, d["doc"].buyer.name):
                    if p:
                        parties[norm_text(p)] = p
            for pnorm, pname in parties.items():
                # cần phần lớn token của tên bên xuất hiện trong câu hỏi
                toks = [t for t in pnorm.split() if len(t) > 1]
                if toks and sum(t in qnorm for t in toks) >= max(2, len(toks) // 2):
                    filt_label = f"bên “{pname}”"
                    matches = [d for d in docs
                               if norm_text(d["doc"].seller.name) == pnorm
                               or norm_text(d["doc"].buyer.name) == pnorm]
                    break

        if not filt_label:
            # Câu hỏi chung về kho (vd "có bao nhiêu chứng từ", "liệt kê/phân loại") -> thống kê
            if _CORPUS.search(q):
                by_type: dict[str, list[str]] = {}
                for d in docs:
                    by_type.setdefault(_doc_kind(d["doc"]), []).append(d["key"])
                lines = [f"• {t}: {len(ks)} ({', '.join(ks)})" for t, ks in sorted(by_type.items())]
                return {
                    "answer": f"Hệ thống hiện có {len(docs)} chứng từ, phân theo loại:\n"
                              + "\n".join(lines),
                    "sources": [{"source": d["key"], "snippet": "", "score": 1.0} for d in docs],
                }
            return None  # không nhận ra bộ lọc -> để retrieval xử lý

        if not matches:
            return {"answer": f"Không có chứng từ nào thuộc {filt_label} trong hệ thống.",
                    "sources": []}
        keys = [d["key"] for d in matches]
        listing = "\n".join(f"• {k} ({_doc_kind(d['doc'])})" for k, d in zip(keys, matches))
        return {
            "answer": f"Có {len(matches)} chứng từ thuộc {filt_label}:\n{listing}",
            "sources": [{"source": k, "snippet": "", "score": 1.0} for k in keys],
        }


def _doc_kind(doc) -> str:
    return doc.doc_type or "chứng từ"
