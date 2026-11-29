"""Đối chiếu hai CanonicalDoc theo từng trường.

Deterministic (không LLM) để kết quả giải thích được và tái lập — quan trọng với
chứng từ pháp lý. Kết quả gồm trạng thái từng field + so khớp dòng hàng.
"""
from __future__ import annotations

from ..schema import CanonicalDoc, CORE_FIELDS
from ..extract.normalize import norm_text, norm_match, parse_number

# Ngưỡng lệch tương đối cho số (0.1%) — chỉ đủ nuốt sai số làm tròn/định dạng,
# vẫn bắt được lệch nhỏ thật (vd 1250.5 vs 1255.0). Chứng từ cần bắt chặt.
NUMERIC_TOL = 0.001


def _get(doc: CanonicalDoc, path: str):
    obj = doc
    for part in path.split("."):
        obj = getattr(obj, part, None)
        if obj is None:
            return None
    return obj


def _compare_values(a, b) -> str:
    """Trả 'match' | 'mismatch' | 'missing'."""
    a_empty = a is None or (isinstance(a, str) and not a.strip())
    b_empty = b is None or (isinstance(b, str) and not b.strip())
    if a_empty and b_empty:
        return "match"            # cả hai cùng trống -> coi như không mâu thuẫn
    if a_empty or b_empty:
        return "missing"          # một bên có, một bên thiếu

    na, nb = parse_number(a), parse_number(b)
    if na is not None and nb is not None:
        denom = max(abs(na), abs(nb), 1e-9)
        return "match" if abs(na - nb) / denom <= NUMERIC_TOL else "mismatch"

    if norm_text(str(a)) == norm_text(str(b)):
        return "match"
    # So khớp "nương dấu": bỏ qua sai lệch dấu tiếng Việt (thường do OCR đọc sai dấu).
    if norm_match(str(a)) == norm_match(str(b)):
        return "match"
    return "mismatch"


def reconcile(hard: CanonicalDoc, soft: CanonicalDoc) -> dict:
    fields = []
    counts = {"match": 0, "mismatch": 0, "missing": 0}

    for path, label in CORE_FIELDS.items():
        va, vb = _get(hard, path), _get(soft, path)
        status = _compare_values(va, vb)
        counts[status] += 1
        fields.append({
            "field": path,
            "label": label,
            "hard": "" if va is None else va,
            "soft": "" if vb is None else vb,
            "status": status,
        })

    line_result = _reconcile_line_items(hard.line_items, soft.line_items)

    total = len(fields) + len(line_result["rows"])
    matched = counts["match"] + line_result["match"]
    score = round(100 * matched / total, 1) if total else 100.0

    verdict = "KHỚP" if counts["mismatch"] == 0 and line_result["mismatch"] == 0 \
        else "CÓ ĐIỂM LỆCH"

    return {
        "verdict": verdict,
        "match_score": score,
        "summary": {
            "field_match": counts["match"],
            "field_mismatch": counts["mismatch"],
            "field_missing": counts["missing"],
            "line_match": line_result["match"],
            "line_mismatch": line_result["mismatch"],
            "line_missing": line_result["missing"],
        },
        "fields": fields,
        "line_items": line_result["rows"],
        "needs_review": sorted(set(hard.needs_review) | set(soft.needs_review)),
    }


def _item_key(desc: str, hs: str) -> str:
    # nương dấu để dòng hàng khớp dù OCR đọc sai dấu mô tả tiếng Việt
    return norm_match(hs) or norm_match(desc)


def _reconcile_line_items(hard_items, soft_items) -> dict:
    rows = []
    counts = {"match": 0, "mismatch": 0, "missing": 0}

    soft_map = {}
    for it in soft_items:
        soft_map.setdefault(_item_key(it.description, it.hs_code), []).append(it)

    used = set()
    for h in hard_items:
        key = _item_key(h.description, h.hs_code)
        match = None
        for idx, s in enumerate(soft_map.get(key, [])):
            if (key, idx) not in used:
                match, used_idx = s, idx
                used.add((key, idx))
                break
        if match is None:
            counts["missing"] += 1
            rows.append(_line_row(h, None, "missing"))
            continue

        qty = _compare_values(h.quantity, match.quantity)
        price = _compare_values(h.unit_price, match.unit_price)
        amt = _compare_values(h.amount, match.amount)
        status = "match" if qty == price == amt == "match" else \
            ("missing" if "missing" in (qty, price, amt) else "mismatch")
        counts[status] += 1
        rows.append(_line_row(h, match, status))

    # dòng chỉ có ở bản mềm
    for key, items in soft_map.items():
        for idx, s in enumerate(items):
            if (key, idx) not in used:
                counts["missing"] += 1
                rows.append(_line_row(None, s, "missing"))

    return {"rows": rows, **counts}


def _line_row(h, s, status) -> dict:
    def d(it):
        if it is None:
            return None
        return {
            "description": it.description, "hs_code": it.hs_code,
            "quantity": it.quantity, "unit_price": it.unit_price, "amount": it.amount,
        }
    return {"hard": d(h), "soft": d(s), "status": status}
