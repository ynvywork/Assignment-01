"""VLM OCR — đọc chứng từ (gồm chữ viết tay + hiểu bố cục) bằng Vision-LLM.

Đây là lời giải cho bài toán "đọc điểm viết tay": VLM vừa đọc chữ tay, vừa hiểu ô nào
thuộc cột nào, nên trả về bản ghi văn bản đúng bố cục mà extractor parse được ngay.

Hỗ trợ 2 nhà cung cấp (đặt qua biến môi trường):
  VLM_PROVIDER = anthropic | openai
  VLM_API_KEY  = <key>
  VLM_MODEL    = claude-sonnet-4-6 (anthropic)  |  gpt-4o (openai)
  VLM_BASE_URL = (openai-compatible) mặc định https://api.openai.com

Cài: pip install requests
"""
from __future__ import annotations

import base64
import os

_PROMPT = (
    "Đây là ảnh một chứng từ xuất nhập khẩu, có cả chữ IN và chữ VIẾT TAY. "
    "Hãy chép lại TOÀN BỘ nội dung thành văn bản thuần, GIỮ ĐÚNG bố cục từng dòng. "
    "Với bảng hàng hóa, mỗi dòng ghi theo thứ tự: Mô tả | HS Code | Số lượng | Đơn giá | Thành tiền, "
    "phân tách bằng khoảng trắng. ĐỌC CẢ số/chữ viết tay trong các ô. "
    "Không thêm giải thích, chỉ trả về văn bản chép lại."
)


def available() -> bool:
    return bool(os.getenv("VLM_API_KEY"))


def transcribe(image_png_bytes: bytes) -> str:
    """Gọi VLM đọc ảnh -> văn bản (gồm chữ viết tay). Raise nếu chưa cấu hình key."""
    provider = os.getenv("VLM_PROVIDER", "anthropic").lower()
    key = os.getenv("VLM_API_KEY")
    if not key:
        raise RuntimeError("Chưa đặt VLM_API_KEY.")
    import requests

    b64 = base64.b64encode(image_png_bytes).decode()

    if provider == "anthropic":
        model = os.getenv("VLM_MODEL", "claude-sonnet-4-6")
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={
                "model": model, "max_tokens": 2000,
                "messages": [{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64",
                                                 "media_type": "image/png", "data": b64}},
                    {"type": "text", "text": _PROMPT},
                ]}],
            }, timeout=120,
        )
        resp.raise_for_status()
        return "".join(b.get("text", "") for b in resp.json()["content"])

    # openai-compatible (OpenAI, vLLM, LM Studio, Ollama /v1 ...)
    base = os.getenv("VLM_BASE_URL", "https://api.openai.com").rstrip("/")
    model = os.getenv("VLM_MODEL", "gpt-4o")
    resp = requests.post(
        base + "/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": model, "max_tokens": 2000,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": _PROMPT},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ]}],
        }, timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]
