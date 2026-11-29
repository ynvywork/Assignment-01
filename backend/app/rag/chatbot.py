"""Chatbot RAG: tìm đoạn liên quan (BM25) -> LLM trả lời có trích dẫn.

Không có LLM -> fallback extractive: trả thẳng các đoạn khớp nhất. Luôn kèm nguồn
('bản cứng' / 'bản mềm') để người dùng kiểm chứng.
"""
from __future__ import annotations

from .store import BM25Index
from ..llm import get_llm

_SYSTEM = (
    "Bạn là trợ lý tra cứu chứng từ xuất nhập khẩu. Chỉ trả lời dựa trên ngữ cảnh được "
    "cung cấp. Nếu ngữ cảnh không có thông tin, nói rõ là không tìm thấy. Trả lời tiếng Việt, "
    "ngắn gọn, và nêu nguồn (bản cứng/bản mềm)."
)

_PROMPT = """Ngữ cảnh:
{context}

Câu hỏi: {question}

Trả lời (kèm nguồn):"""


class Chatbot:
    def __init__(self):
        self.index = BM25Index()
        self.llm = get_llm()
        self._reconcile_summary: str = ""

    def load(self, hard_text: str, soft_text: str, reconcile_result: dict | None = None):
        self.index = BM25Index()
        self.index.add(hard_text, "bản cứng")
        self.index.add(soft_text, "bản mềm")
        if reconcile_result:
            self._reconcile_summary = _summarize_reconcile(reconcile_result)
            self.index.add(self._reconcile_summary, "kết quả đối chiếu")

    def ask(self, question: str) -> dict:
        hits = self.index.search(question, top_k=4)
        if not hits:
            return {"answer": "Chưa có tài liệu nào được nạp. Hãy đối chiếu trước.",
                    "sources": []}

        context = "\n\n".join(f"[{h['source']}] {h['text']}" for h in hits)
        sources = [{"source": h["source"], "snippet": h["text"][:200], "score": h["score"]}
                   for h in hits]

        if getattr(self.llm, "available", False):
            try:
                answer = self.llm.complete(
                    _PROMPT.format(context=context, question=question), _SYSTEM
                ).strip()
                if answer:
                    return {"answer": answer, "sources": sources}
            except Exception as e:
                print(f"[chat] LLM lỗi ({e}); fallback extractive.")

        # Fallback extractive (khi chưa bật LLM): trả đoạn liên quan nhất, tự nhiên hơn.
        top = hits[0]
        answer = f"Theo {top['source']}, tôi thấy thông tin liên quan:\n{top['text']}"
        return {"answer": answer, "sources": sources}


def _summarize_reconcile(r: dict) -> str:
    lines = [f"Kết luận đối chiếu: {r.get('verdict')} (điểm khớp {r.get('match_score')}%)."]
    for f in r.get("fields", []):
        if f["status"] != "match":
            lines.append(
                f"Lệch trường {f['label']}: bản cứng='{f['hard']}' vs bản mềm='{f['soft']}' "
                f"({f['status']})."
            )
    return "\n".join(lines)
