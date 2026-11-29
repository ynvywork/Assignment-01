"""Kho bản mềm — tra file mềm theo khóa định danh (mã trên bản cứng).

Prototype: kho là thư mục samples/soft_repo/ gồm các file <KEY>.txt (tên file = khóa).
Production: thay bằng truy vấn DB/hệ thống lưu trữ chứng từ, cùng interface find().
"""
from __future__ import annotations

from pathlib import Path

from .extract.normalize import norm_text

SOFT_DIR = Path(__file__).resolve().parents[2] / "samples" / "soft_repo"


def _index() -> dict[str, Path]:
    """Map khóa -> file. Dựng lại mỗi lần gọi để kho thay đổi là nhận ngay (prototype)."""
    if not SOFT_DIR.exists():
        return {}
    return {p.stem: p for p in SOFT_DIR.glob("*.txt")}


def find(key: str) -> tuple[str, str] | None:
    """Tìm bản mềm theo khóa. Trả (nội dung, tên khóa khớp) hoặc None.

    Khớp chính xác trước; nếu không, khớp theo chuẩn hóa (bỏ dấu câu/hoa thường)
    để chịu được sai khác nhỏ khi OCR đọc mã.
    """
    if not key:
        return None
    idx = _index()
    if key in idx:
        return idx[key].read_text(encoding="utf-8"), key
    nk = norm_text(key)
    for stem, p in idx.items():
        if norm_text(stem) == nk:
            return p.read_text(encoding="utf-8"), stem
    return None


def list_keys() -> list[str]:
    return sorted(_index().keys())
