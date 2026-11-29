"""Lớp LLM pluggable: mock (offline) | ollama (on-prem) | openai (compatible)."""
from __future__ import annotations

from ..config import settings


class BaseLLM:
    available: bool = False

    def complete(self, prompt: str, system: str = "") -> str:
        raise NotImplementedError


class MockLLM(BaseLLM):
    """Không có LLM thật: trả chuỗi rỗng để caller dùng fallback rule-based."""
    available = False

    def complete(self, prompt: str, system: str = "") -> str:
        return ""


class OllamaLLM(BaseLLM):
    """On-prem qua Ollama (http://host:11434). Cần `requests`."""
    available = True

    def __init__(self):
        import requests  # noqa: F401 — kiểm tra có lib
        self._requests = requests

    def complete(self, prompt: str, system: str = "") -> str:
        url = settings.LLM_BASE_URL.rstrip("/") + "/api/generate"
        full = (system + "\n\n" + prompt) if system else prompt
        resp = self._requests.post(
            url,
            json={"model": settings.LLM_MODEL, "prompt": full, "stream": False},
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json().get("response", "")


class OpenAICompatLLM(BaseLLM):
    """OpenAI-compatible endpoint (vLLM, LM Studio, OpenAI...). Cần `requests`."""
    available = True

    def __init__(self):
        import requests  # noqa: F401
        self._requests = requests

    def complete(self, prompt: str, system: str = "") -> str:
        url = settings.LLM_BASE_URL.rstrip("/") + "/v1/chat/completions"
        headers = {"Content-Type": "application/json"}
        if settings.LLM_API_KEY:
            headers["Authorization"] = f"Bearer {settings.LLM_API_KEY}"
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = self._requests.post(
            url,
            json={"model": settings.LLM_MODEL, "messages": messages},
            headers=headers,
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


def get_llm() -> BaseLLM:
    provider = settings.LLM_PROVIDER.lower()
    try:
        if provider == "ollama":
            return OllamaLLM()
        if provider == "openai":
            return OpenAICompatLLM()
    except Exception as e:  # thiếu lib/không kết nối -> degrade về mock
        print(f"[llm] provider '{provider}' không khả dụng ({e}); dùng mock.")
    return MockLLM()
