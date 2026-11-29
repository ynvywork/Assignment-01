"""Trích xuất text -> CanonicalDoc.

Hai chiến lược:
- LLMExtractor: nhờ LLM trả JSON theo schema (khi có provider on-prem/cloud).
- RuleExtractor: regex các field phổ biến của chứng từ XNK, chạy hoàn toàn offline.

get_extractor() ưu tiên LLM nếu available, nếu không rơi về rule-based.
"""
from __future__ import annotations

import json
import re

from ..schema import CanonicalDoc, Party, LineItem
from ..llm import get_llm
from .normalize import norm_space, parse_number, parse_date


# ---------- Rule-based ----------

_DOC_TYPE_HINTS = [
    ("packing list", "packing_list"),
    ("bill of lading", "bill_of_lading"),
    ("b/l", "bill_of_lading"),
    ("air waybill", "air_waybill"),
    ("tờ khai", "customs"),
    ("customs declaration", "customs"),
    ("certificate of origin", "certificate_of_origin"),
    ("proforma", "proforma_invoice"),
    ("commercial invoice", "invoice"),
    ("invoice", "invoice"),
    ("hợp đồng", "contract"),
    ("contract", "contract"),
]

_INCOTERMS = ["EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"]
_CURRENCIES = ["USD", "EUR", "VND", "JPY", "CNY", "GBP", "KRW", "SGD", "AUD"]


def _find(patterns: list[str], text: str, flags=re.IGNORECASE) -> str:
    for p in patterns:
        m = re.search(p, text, flags)
        if m:
            return norm_space(m.group(1))
    return ""


class RuleExtractor:
    available = True

    def extract(self, text: str) -> CanonicalDoc:
        doc = CanonicalDoc()
        low = text.lower()

        for hint, dtype in _DOC_TYPE_HINTS:
            if hint in low:
                doc.doc_type = dtype
                break
        else:
            doc.doc_type = "other"

        doc.doc_number = _find([
            r"invoice\s*(?:no|number|#)\s*[:.]?\s*([A-Za-z0-9\-/]+)",
            r"(?:số|so)\s*(?:hóa đơn|chứng từ|hđ|tờ khai)\s*[:.]?\s*([A-Za-z0-9\-/]+)",
            r"(?:b/l|c/o|packing list)\s*(?:no|number)?\s*[:.]?\s*([A-Za-z0-9\-/]+)",
            r"\b(?:no|number)\s*[:.]?\s*([A-Za-z0-9][A-Za-z0-9\-/]{2,})",
        ], text)

        # Cho phép có nhãn (vd "Ngày đăng ký:") giữa từ khóa và giá trị ngày:
        # [^\d\n]{0,25} nuốt phần chữ nhãn tới nhóm số đầu tiên.
        raw_date = _find([
            r"(?:date|ngày|dated)[^\d\n]{0,25}([0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{2,4})",
            r"(?:date|ngày|dated)[^\d\n]{0,25}([0-9]{4}[-/.][0-9]{1,2}[-/.][0-9]{1,2})",
            r"(?:date|ngày|dated)[^\d\n]{0,25}([0-9]{1,2}\s+[A-Za-z]{3,}\s+[0-9]{4})",
        ], text)
        doc.doc_date = parse_date(raw_date) or raw_date

        for inc in _INCOTERMS:
            if re.search(rf"\b{inc}\b", text):
                doc.incoterm = inc
                break

        for cur in _CURRENCIES:
            if re.search(rf"\b{cur}\b", text):
                doc.currency = cur
                break

        # tot\w* để chịu lỗi OCR 'Total'->'Totai'; chấp nhận currency trước số.
        total_raw = _find([
            r"(?:grand\s*tot\w*|tot\w*\s*amount|tổng\s*(?:cộng|tiền|trị giá|tiền thanh toán))"
            r"\s*[:.]?\s*(?:[A-Z]{3})?\s*([0-9][0-9.,]*)",
            r"\btot\w*\b\s*[:.]?\s*(?:[A-Z]{3})?\s*([0-9][0-9.,]*)",
        ], text)
        doc.total_amount = parse_number(total_raw)

        doc.seller.name = _find([
            r"(?:seller|shipper|exporter|người bán|bên bán)\s*[:.]?\s*([^\n]{3,80})",
        ], text)
        doc.buyer.name = _find([
            r"(?:buyer|consignee|importer|người mua|bên mua)\s*[:.]?\s*([^\n]{3,80})",
        ], text)

        doc.seller.tax_code = _find([
            r"(?:seller|shipper|exporter|người bán)[^\n]{0,60}?"
            r"(?:tax\s*(?:code|id)|mst|mã số thuế)\s*[:.]?\s*([0-9\-]{8,})",
        ], text)
        doc.buyer.tax_code = _find([
            r"(?:buyer|consignee|importer|người mua)[^\n]{0,60}?"
            r"(?:tax\s*(?:code|id)|mst|mã số thuế)\s*[:.]?\s*([0-9\-]{8,})",
        ], text)

        doc.container_no = _find([
            r"(?:container|cont)\s*(?:no|number)?\s*[:.]?\s*([A-Z]{4}\s*[0-9]{6,7})",
        ], text)

        gw = _find([r"(?:gross\s*weight|trọng lượng\s*(?:cả bì|gross))\s*[:.]?\s*([0-9][0-9.,]*)"], text)
        nw = _find([r"(?:net\s*weight|trọng lượng\s*(?:tịnh|net))\s*[:.]?\s*([0-9][0-9.,]*)"], text)
        doc.gross_weight = parse_number(gw)
        doc.net_weight = parse_number(nw)

        doc.line_items = self._extract_line_items(text)

        # Đánh dấu field rỗng quan trọng để con người để ý
        for key, val in [
            ("doc_number", doc.doc_number),
            ("doc_date", doc.doc_date),
            ("total_amount", doc.total_amount),
        ]:
            if not val:
                doc.needs_review.append(key)

        return doc

    # Từ khóa của các dòng KHÔNG phải hàng hóa (header/metadata). 'tota'/'amount'
    # để loại dòng tổng tiền (kể cả OCR 'Totai').
    _NOT_ITEM = re.compile(
        r"invoice|date|ngày|seller|buyer|shipper|consignee|exporter|importer|"
        r"tax|mst|mã số|container|cont\b|weight|trọng lượng|incoterm|currency|"
        r"đồng tiền|tota|tổng|amount|trị giá|address|địa chỉ|\bno\b|number|\bsố\b|"
        r"port|vessel|freight|form|country|origin|xuất xứ|điều kiện|người|hs code",
        re.IGNORECASE,
    )
    _MONEY = re.compile(r"\d[\d,]*\.\d{1,2}\b")               # số kiểu tiền: 3.50 / 3500.00
    # HS 6109.10 / 6109.10.00; chịu khi OCR đọc chấm giữa thành space ("6109 10").
    # Nhóm thứ 3 chỉ nhận dấu chấm để không nuốt nhầm số lượng đứng sau.
    _HS = re.compile(r"\b(\d{4}[.\s]\d{2}(?:\.\d{2,4})?)\b")

    def _extract_line_items(self, text: str) -> list[LineItem]:
        """Trích dòng hàng, bền với text OCR (ngăn bằng 1 space, HS lẫn trong dòng).

        - Tách HS code ra trước rồi loại khỏi danh sách số (tránh tính HS thành SL).
        - Mô tả = cụm chữ dẫn đầu trước con số đầu tiên (chuẩn hóa để khớp giữa cứng/mềm).
        - Nhận dòng có số tiền thập phân HOẶC >=3 số (bảng số lượng nguyên như packing list).
        """
        items: list[LineItem] = []
        for line in text.splitlines():
            if self._NOT_ITEM.search(line):
                continue
            if not re.search(r"[A-Za-zÀ-ỹ]{3,}", line):
                continue
            hsm = self._HS.search(line)
            hs = hsm.group(1) if hsm else ""
            work = line.replace(hs, " ", 1) if hs else line
            nums = [parse_number(n) for n in re.findall(r"\d[\d.,]*", work)]
            nums = [n for n in nums if n is not None]
            has_money = bool(self._MONEY.search(line))
            if not (has_money or len(nums) >= 3) or len(nums) < 2:
                continue
            # mô tả = chữ dẫn đầu (chỉ chữ cái/ký hiệu) tới con số đầu tiên
            dm = re.match(r"\s*([A-Za-zÀ-ỹ][A-Za-zÀ-ỹ&().,'\- ]*?)\s+\d", line)
            desc = norm_space(dm.group(1)) if dm else norm_space(line)
            it = LineItem(description=desc[:80], hs_code=hs)
            it.amount = nums[-1]
            it.quantity = nums[0]
            it.unit_price = nums[-2] if len(nums) >= 3 else None
            items.append(it)
        return items[:50]


# ---------- LLM-based ----------

_EXTRACT_SYSTEM = (
    "Bạn là trợ lý trích xuất dữ liệu chứng từ xuất nhập khẩu. "
    "Chỉ trả về JSON hợp lệ theo schema, không giải thích."
)

_EXTRACT_PROMPT = """Trích xuất thông tin từ chứng từ dưới đây thành JSON đúng schema:
{{
  "doc_type": "", "doc_number": "", "doc_date": "YYYY-MM-DD",
  "seller": {{"name":"","address":"","tax_code":""}},
  "buyer": {{"name":"","address":"","tax_code":""}},
  "incoterm": "", "currency": "", "total_amount": null,
  "gross_weight": null, "net_weight": null, "container_no": "",
  "line_items": [{{"description":"","hs_code":"","quantity":null,"unit":"","unit_price":null,"amount":null}}]
}}
Số để dạng number thuần (không dấu phân tách nghìn). Không bịa dữ liệu; thiếu thì để rỗng/null.

CHỨNG TỪ:
---
{text}
---
JSON:"""


class LLMExtractor:
    def __init__(self, llm):
        self.llm = llm
        self.available = getattr(llm, "available", False)
        self._fallback = RuleExtractor()

    def extract(self, text: str) -> CanonicalDoc:
        try:
            out = self.llm.complete(_EXTRACT_PROMPT.format(text=text[:6000]), _EXTRACT_SYSTEM)
            data = _parse_json(out)
            if not data:
                raise ValueError("LLM không trả JSON hợp lệ")
            return _dict_to_doc(data)
        except Exception as e:
            print(f"[extract] LLM lỗi ({e}); fallback rule-based.")
            return self._fallback.extract(text)


def _parse_json(s: str) -> dict | None:
    if not s:
        return None
    m = re.search(r"\{.*\}", s, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def _dict_to_doc(d: dict) -> CanonicalDoc:
    doc = CanonicalDoc()
    doc.doc_type = d.get("doc_type", "") or ""
    doc.doc_number = str(d.get("doc_number", "") or "")
    doc.doc_date = parse_date(str(d.get("doc_date", "") or "")) or str(d.get("doc_date", "") or "")
    for role in ("seller", "buyer"):
        p = d.get(role) or {}
        setattr(doc, role, Party(
            name=p.get("name", "") or "",
            address=p.get("address", "") or "",
            tax_code=str(p.get("tax_code", "") or ""),
        ))
    doc.incoterm = d.get("incoterm", "") or ""
    doc.currency = d.get("currency", "") or ""
    doc.total_amount = parse_number(d.get("total_amount"))
    doc.gross_weight = parse_number(d.get("gross_weight"))
    doc.net_weight = parse_number(d.get("net_weight"))
    doc.container_no = d.get("container_no", "") or ""
    for li in d.get("line_items", []) or []:
        doc.line_items.append(LineItem(
            description=li.get("description", "") or "",
            hs_code=str(li.get("hs_code", "") or ""),
            quantity=parse_number(li.get("quantity")),
            unit=li.get("unit", "") or "",
            unit_price=parse_number(li.get("unit_price")),
            amount=parse_number(li.get("amount")),
        ))
    return doc


def get_extractor():
    llm = get_llm()
    if getattr(llm, "available", False):
        return LLMExtractor(llm)
    return RuleExtractor()
