"""Cấu hình đọc từ biến môi trường — điểm swap Dev <-> On-prem."""
import os


class Settings:
    # OCR: mock | tesseract | easyocr | vietocr | vlm
    OCR_ENGINE = os.getenv("OCR_ENGINE", "mock")

    # LLM: mock | ollama | openai
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "mock")
    LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:7b")
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434")
    LLM_API_KEY = os.getenv("LLM_API_KEY", "")

    # Ngôn ngữ OCR mặc định
    OCR_LANG = os.getenv("OCR_LANG", "vie")


settings = Settings()
