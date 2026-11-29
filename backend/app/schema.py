"""Schema chuẩn hóa cho mọi loại chứng từ XNK.

Mọi chứng từ (invoice, packing list, B/L, tờ khai...) đều quy về CanonicalDoc để
có thể đối chiếu theo cùng một tập trường. Trường đặc thù không nằm trong các field
cốt lõi được giữ ở `raw_fields`.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class LineItem:
    description: str = ""
    hs_code: str = ""
    quantity: Optional[float] = None
    unit: str = ""
    unit_price: Optional[float] = None
    amount: Optional[float] = None


@dataclass
class Party:
    name: str = ""
    address: str = ""
    tax_code: str = ""


@dataclass
class CanonicalDoc:
    doc_type: str = ""            # invoice | packing_list | bill_of_lading | customs | other
    doc_number: str = ""
    doc_date: str = ""           # chuẩn hóa về YYYY-MM-DD khi parse được
    seller: Party = field(default_factory=Party)
    buyer: Party = field(default_factory=Party)
    incoterm: str = ""
    currency: str = ""
    total_amount: Optional[float] = None
    gross_weight: Optional[float] = None
    net_weight: Optional[float] = None
    container_no: str = ""
    line_items: list[LineItem] = field(default_factory=list)
    raw_fields: dict = field(default_factory=dict)
    # Trường nào OCR/extract không chắc chắn -> cần người review
    needs_review: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


# Các field cốt lõi đưa vào bảng đối chiếu (nhãn hiển thị tiếng Việt)
CORE_FIELDS = {
    "doc_type": "Loại chứng từ",
    "doc_number": "Số chứng từ",
    "doc_date": "Ngày",
    "seller.name": "Người bán",
    "seller.tax_code": "MST người bán",
    "buyer.name": "Người mua",
    "buyer.tax_code": "MST người mua",
    "incoterm": "Điều kiện giao hàng",
    "currency": "Đồng tiền",
    "total_amount": "Tổng tiền",
    "gross_weight": "Trọng lượng gross",
    "net_weight": "Trọng lượng net",
    "container_no": "Số container",
}
