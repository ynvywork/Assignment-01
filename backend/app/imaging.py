"""Tiện ích ảnh: đảm bảo đầu vào là ảnh (PNG). Hỗ trợ PDF scan (render bằng PyMuPDF).

Chứng từ thật hay ở dạng PDF scan -> cần render thành ảnh trước khi OCR / đọc QR.
"""
from __future__ import annotations


def is_pdf(filename: str | None, content: bytes) -> bool:
    if filename and filename.lower().endswith(".pdf"):
        return True
    return content[:5] == b"%PDF-"


def pdf_to_png(content: bytes, page: int = 0, dpi: int = 200) -> bytes:
    """Render 1 trang PDF -> PNG bytes. Cần `pip install PyMuPDF`."""
    import pymupdf
    doc = pymupdf.open(stream=content, filetype="pdf")
    pix = doc[page].get_pixmap(dpi=dpi)
    return pix.tobytes("png")


def ensure_image_bytes(filename: str | None, content: bytes) -> bytes:
    """Nếu là PDF -> trả PNG của trang đầu; ngược lại giữ nguyên."""
    if is_pdf(filename, content):
        return pdf_to_png(content)
    return content
