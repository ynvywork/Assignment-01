"""Hàm chuẩn hóa dùng chung cho extract và reconcile."""
from __future__ import annotations

import re
import unicodedata


def norm_space(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def strip_accents(s: str) -> str:
    """Bỏ dấu tiếng Việt: 'KHẨU' -> 'KHAU', 'Người' -> 'Nguoi', 'đ/Đ' -> 'd/D'."""
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", s)
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


def norm_match(s: str) -> str:
    """Chuẩn hóa để so khớp 'nương dấu': bỏ dấu câu + bỏ dấu tiếng Việt + gộp space.

    Dùng cho đối chiếu để sai lệch dấu do OCR (KHAU vs KHẨU) không bị tính là lệch.
    """
    return strip_accents(norm_text(s))


def norm_text(s: str) -> str:
    """Chuẩn hóa để so khớp text: bỏ dấu câu, hạ hoa thường, gộp khoảng trắng.

    Bỏ dấu câu giúp 'CO., LTD' == 'CO. LTD' (sai khác dấu phẩy do OCR không tính là lệch).
    """
    s = (s or "").lower()
    s = re.sub(r"[^\w\s]", " ", s)      # thay dấu câu bằng khoảng trắng
    return re.sub(r"\s+", " ", s).strip()


def parse_number(s) -> float | None:
    """Đọc số có phân tách nghìn/thập phân ở nhiều định dạng.

    Hỗ trợ '1,234.56' và '1.234,56' và '1 234,56'. Trả None nếu không parse được.
    """
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s)
    t = re.sub(r"[^\d.,\-]", "", t)
    if not t:
        return None
    if "," in t and "." in t:
        # dấu nào xuất hiện sau cùng là dấu thập phân
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        # nếu phần sau dấu phẩy có đúng 2 chữ số -> thập phân, ngược lại là phân tách nghìn
        parts = t.split(",")
        if len(parts[-1]) == 2 and len(parts) == 2:
            t = t.replace(",", ".")
        else:
            t = t.replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def parse_date(s: str) -> str | None:
    """Chuẩn hóa ngày về YYYY-MM-DD. Hỗ trợ dd/mm/yyyy, yyyy-mm-dd, '12 Jan 2024'."""
    if not s:
        return None
    t = norm_space(s)
    m = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", t)
    if m:
        y, mo, d = m.groups()
        return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
    m = re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", t)
    if m:
        d, mo, y = m.groups()
        return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3})[A-Za-z]*\s+(\d{4})", t)
    if m:
        d, mon, y = m.groups()
        mo = _MONTHS.get(mon.lower())
        if mo:
            return f"{int(y):04d}-{mo:02d}-{int(d):02d}"
    return None
