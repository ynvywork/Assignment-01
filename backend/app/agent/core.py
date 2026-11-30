"""Vòng lặp Agent: quan sát -> quyết định -> gọi tool -> quan sát ... -> trả lời.

Hai 'bộ não' (reasoner):
- LLMReasoner: LLM thật (Ollama/OpenAI-compatible) TỰ chọn tool. Đây là agent đúng nghĩa.
- HeuristicReasoner: luật tĩnh, minh bạch — chạy offline khi chưa có LLM, để thấy CƠ CHẾ
  vòng lặp/điều phối động. (Không phải suy luận thật; bật Ollama để có agent thật.)
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .tools import TOOLS, tools_spec
from ..llm import get_llm


@dataclass
class Step:
    thought: str
    tool: str = ""
    args: dict = field(default_factory=dict)
    observation: str = ""


@dataclass
class AgentResult:
    answer: str
    trace: list[Step]
    reasoner: str


# ---------------- Reasoners ----------------

class LLMReasoner:
    name = "LLM (tự suy luận)"

    def __init__(self, llm):
        self.llm = llm

    def decide(self, request: str, history: list[Step]) -> dict:
        hist = "\n".join(
            f"Bước {i+1}: gọi {s.tool}({json.dumps(s.args, ensure_ascii=False)}) "
            f"-> {s.observation}" for i, s in enumerate(history)
        ) or "(chưa có)"
        prompt = f"""Bạn là agent xử lý chứng từ. Có các công cụ:
{tools_spec()}

Yêu cầu của người dùng: {request}

Lịch sử đã làm:
{hist}

Hãy quyết định bước tiếp theo. Trả về DUY NHẤT một JSON:
- Gọi công cụ: {{"thought":"...", "tool":"<tên>", "args":{{...}}}}
- Nếu đã đủ thông tin để trả lời: {{"thought":"...", "final":"<câu trả lời cho người dùng>"}}
JSON:"""
        out = self.llm.complete(prompt, "Chỉ trả về JSON hợp lệ, không giải thích thêm.")
        m = re.search(r"\{.*\}", out, re.DOTALL)
        if not m:
            return {"thought": "Không parse được, kết thúc.", "final": out.strip() or "(trống)"}
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return {"thought": "JSON lỗi, kết thúc.", "final": out.strip()}


class HeuristicReasoner:
    name = "Luật tĩnh (offline demo — KHÔNG phải LLM)"

    _IMG = re.compile(r"\S+\.(?:png|jpg|jpeg|pdf)", re.IGNORECASE)
    _LIST = re.compile(r"liệt kê|bao nhiêu|mấy|chứng từ nào|khác|cùng|danh sách", re.IGNORECASE)

    def decide(self, request: str, history: list[Step]) -> dict:
        done = {s.tool for s in history}
        img = (self._IMG.search(request) or [None])
        img = img.group(0) if hasattr(img, "group") else None

        # Có ảnh -> luồng scan/đối chiếu, dựa vào quan sát để rẽ nhánh
        if img:
            if "read_qr" not in done and "ocr_image" not in done:
                return {"thought": "Yêu cầu có ảnh bản cứng — thử đọc mã QR trước.",
                        "tool": "read_qr", "args": {"image_path": img}}

            qr_obs = next((s.observation for s in history if s.tool == "read_qr"), "")
            key = _grab_key(qr_obs)

            if not key and "ocr_image" not in done:
                return {"thought": "Ảnh không có QR — chuyển sang OCR để lấy số chứng từ.",
                        "tool": "ocr_image", "args": {"image_path": img}}
            if not key:
                key = _grab_key(next((s.observation for s in history if s.tool == "ocr_image"), ""))

            if key and "reconcile_scan" not in done:
                return {"thought": f"Đã có mã {key} — đối chiếu bản cứng với bản mềm trong kho.",
                        "tool": "reconcile_scan", "args": {"image_path": img, "soft_key": key}}

            # Yêu cầu kép: còn hỏi tổng hợp -> tra thêm KB
            if self._LIST.search(request) and "kb_search" not in done:
                return {"thought": "Yêu cầu còn phần tra cứu tổng hợp — hỏi thêm hệ thống.",
                        "tool": "kb_search", "args": {"query": request}}

            return {"thought": "Đã đủ thông tin.", "final": _compose(history)}

        # Không ảnh -> câu hỏi tra cứu toàn hệ thống
        if "kb_search" not in done:
            return {"thought": "Đây là câu hỏi tra cứu — hỏi trên toàn hệ thống.",
                    "tool": "kb_search", "args": {"query": request}}
        return {"thought": "Đã có kết quả.", "final": _compose(history)}


def _grab_key(obs: str):
    m = re.search(r"(?:Mã QR trên ảnh|Số chứng từ nhận ra):\s*([A-Za-z0-9\-/]+)", obs)
    if m and m.group(1) not in ("None", "(không", "(không rõ)"):
        return m.group(1)
    return None


def _compose(history: list[Step]) -> str:
    """Ghép câu trả lời cuối từ các quan sát (dùng cho reasoner luật)."""
    parts = [s.observation for s in history if s.tool in ("reconcile_scan", "kb_search", "doc_lookup")]
    return "\n\n".join(parts) if parts else (history[-1].observation if history else "(không có kết quả)")


# ---------------- Agent loop ----------------

class Agent:
    def __init__(self, reasoner=None, max_steps: int = 6):
        if reasoner is None:
            llm = get_llm()
            reasoner = LLMReasoner(llm) if getattr(llm, "available", False) else HeuristicReasoner()
        self.reasoner = reasoner
        self.max_steps = max_steps

    def run(self, request: str) -> AgentResult:
        trace: list[Step] = []
        for _ in range(self.max_steps):
            d = self.reasoner.decide(request, trace)
            if "final" in d:
                trace.append(Step(thought=d.get("thought", ""), tool="(final)",
                                  observation=d["final"]))
                return AgentResult(d["final"], trace, self.reasoner.name)
            tool_name = d.get("tool", "")
            args = d.get("args", {}) or {}
            tool = TOOLS.get(tool_name)
            if not tool:
                obs = f"Không có công cụ '{tool_name}'."
            else:
                try:
                    obs = tool.fn(**args)
                except Exception as e:
                    obs = f"Lỗi khi chạy {tool_name}: {e}"
            trace.append(Step(thought=d.get("thought", ""), tool=tool_name, args=args, observation=obs))
        return AgentResult(_compose(trace), trace, self.reasoner.name)
