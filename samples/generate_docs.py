"""Sinh bộ chứng từ XNK giả để test.

Mỗi bộ tạo ra:
  {name}_soft.txt        bản mềm (text sạch — file gốc đối tác gửi)
  {name}_hard.png        bản cứng "giống scan" (ảnh in, xoay nhẹ + nhiễu) để test OCR
  {name}_hard_truth.txt  text đúng của ảnh (ground-truth, để test đối chiếu mà không cần OCR,
                         hoặc để chấm độ chính xác OCR)
  {name}_expected.json   các điểm lệch cần phát hiện (QC biết trước đáp án)

Bản cứng = bản mềm nhưng đã bị "sửa" vài chỗ (mô phỏng điều chỉnh tay / sai lệch chứng từ).

Chạy:  cd samples && python generate_docs.py
Yêu cầu: pip install pillow
"""
from __future__ import annotations

import copy
import json
import random
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageFilter

random.seed(42)  # tái lập được

OUT = Path(__file__).resolve().parent / "generated"
FONT_DIR = Path("C:/Windows/Fonts")


def _font(name: str, size: int):
    try:
        return ImageFont.truetype(str(FONT_DIR / name), size)
    except Exception:
        return ImageFont.load_default()


F_TITLE = _font("arialbd.ttf", 30)
F_H = _font("arialbd.ttf", 17)
F = _font("arial.ttf", 17)
F_MONO = _font("consola.ttf", 16)


# --------------------------------------------------------------------------- #
# Định nghĩa các bộ chứng từ. mutations = thay đổi áp cho BẢN CỨNG.
# --------------------------------------------------------------------------- #
DOCSETS = [
    {
        "name": "01_commercial_invoice",
        "key": "INV-2024-0912",
        "title": "COMMERCIAL INVOICE",
        "fields": [
            ("Invoice No", "INV-2024-0912"),
            ("Date", "15/03/2024"),
            ("Seller", "GLOBAL TRADING CO., LTD"),
            ("Seller Tax Code", "0101234567"),
            ("Buyer", "VIETNAM IMPORT JSC"),
            ("Buyer Tax Code", "0309876543"),
            ("Incoterm", "CIF"),
            ("Currency", "USD"),
            ("Container No", "TCLU 1234567"),
        ],
        "items": [
            ("Cotton T-Shirt", "6109.10", "1000", "3.50", "3500.00"),
            ("Denim Jacket", "6203.42", "200", "18.00", "3600.00"),
            ("Leather Belt", "4203.30", "500", "4.20", "2100.00"),
        ],
        "footer": [
            ("Gross Weight", "1250.5 kg"),
            ("Net Weight", "1100.0 kg"),
            ("Total Amount", "USD 9200.00"),
        ],
        "mutations": {
            "items": {1: {"qty": "250", "amount": "4500.00"}},   # sửa tay số lượng
            "footer": {"Total Amount": "USD 10100.00"},          # tổng tiền đổi theo
        },
    },
    {
        "name": "02_packing_list",
        "key": "PL-2024-0912",
        "title": "PACKING LIST",
        "fields": [
            ("Packing List No", "PL-2024-0912"),
            ("Date", "15/03/2024"),
            ("Shipper", "GLOBAL TRADING CO., LTD"),
            ("Consignee", "VIETNAM IMPORT JSC"),
            ("Container No", "TCLU 1234567"),
        ],
        "items": [
            ("Cotton T-Shirt (carton)", "", "50", "20", "1000"),
            ("Denim Jacket (carton)", "", "20", "10", "200"),
            ("Leather Belt (carton)", "", "25", "20", "500"),
        ],
        "footer": [
            ("Total Cartons", "95"),
            ("Gross Weight", "1250.5 kg"),
            ("Net Weight", "1100.0 kg"),
        ],
        "mutations": {
            "footer": {"Gross Weight": "1255.0 kg"},   # cân lại lệch nhẹ
        },
    },
    {
        "name": "03_bill_of_lading",
        "key": "MAEU-7788991",
        "title": "BILL OF LADING",
        "fields": [
            ("B/L No", "MAEU-7788991"),
            ("Date", "16/03/2024"),
            ("Shipper", "GLOBAL TRADING CO., LTD"),
            ("Consignee", "VIETNAM IMPORT JSC"),
            ("Port of Loading", "Shanghai, China"),
            ("Port of Discharge", "Hai Phong, Vietnam"),
            ("Vessel", "EVER GIVEN 042E"),
            ("Container No", "TCLU 1234567"),
        ],
        "items": [
            ("Garments in cartons", "", "95", "", ""),
        ],
        "footer": [
            ("Gross Weight", "1250.5 kg"),
            ("Freight", "PREPAID"),
        ],
        "mutations": {
            # Số container bị đọc/ghi nhầm — lỗi hay gặp O<->0, I<->1
            "fields": {"Container No": "TCLU 1284567"},
        },
    },
    {
        "name": "04_to_khai_hai_quan",
        "key": "103456789012",
        "title": "TỜ KHAI HẢI QUAN NHẬP KHẨU",
        "fields": [
            ("Số tờ khai", "103456789012"),
            ("Ngày đăng ký", "17/03/2024"),
            ("Người nhập khẩu", "CÔNG TY CP XUẤT NHẬP KHẨU VIỆT NAM"),
            ("Mã số thuế", "0309876543"),
            ("Người xuất khẩu", "GLOBAL TRADING CO., LTD"),
            ("Điều kiện giao hàng", "CIF"),
            ("Đồng tiền", "USD"),
            ("Số container", "TCLU 1234567"),
        ],
        "items": [
            ("Áo thun cotton", "6109.10", "1000", "3.50", "3500.00"),
            ("Áo khoác jean", "6203.42", "200", "18.00", "3600.00"),
            ("Thắt lưng da", "4203.30", "500", "4.20", "2100.00"),
        ],
        "footer": [
            ("Tổng trị giá", "USD 9200.00"),
            ("Thuế suất NK", "20%"),
        ],
        "mutations": {
            "fields": {"Ngày đăng ký": "18/03/2024"},     # lệch ngày
            "footer": {"Tổng trị giá": "USD 9200.00"},    # giữ nguyên (khớp)
        },
    },
    {
        "name": "05_certificate_of_origin",
        "key": "E24-0456789",
        "title": "CERTIFICATE OF ORIGIN (FORM E)",
        "fields": [
            ("C/O No", "E24-0456789"),
            ("Date", "16/03/2024"),
            ("Exporter", "GLOBAL TRADING CO., LTD"),
            ("Consignee", "VIETNAM IMPORT JSC"),
            ("Country of Origin", "CHINA"),
            ("Incoterm", "CIF"),
        ],
        "items": [
            ("Cotton T-Shirt", "6109.10", "1000", "3.50", "3500.00"),
            ("Denim Jacket", "6203.42", "200", "18.00", "3600.00"),
            ("Leather Belt", "4203.30", "500", "4.20", "2100.00"),
        ],
        "footer": [
            ("Total Amount", "USD 9200.00"),
        ],
        "mutations": {},   # KHỚP hoàn toàn — để test trường hợp không lệch
    },
]


# --------------------------------------------------------------------------- #
def _apply_mutations(doc: dict) -> dict:
    """Trả về bản cứng (đã sửa) từ định nghĩa gốc (bản mềm)."""
    hard = copy.deepcopy(doc)
    mut = doc.get("mutations", {})

    for label, val in mut.get("fields", {}).items():
        hard["fields"] = [(l, val if l == label else v) for l, v in hard["fields"]]
    for label, val in mut.get("footer", {}).items():
        hard["footer"] = [(l, val if l == label else v) for l, v in hard["footer"]]
    for idx, changes in mut.get("items", {}).items():
        desc, hs, qty, price, amount = hard["items"][idx]
        qty = changes.get("qty", qty)
        price = changes.get("unit_price", price)
        amount = changes.get("amount", amount)
        hard["items"][idx] = (desc, hs, qty, price, amount)
    return hard


def _expected_diffs(doc: dict) -> list[dict]:
    diffs = []
    mut = doc.get("mutations", {})
    for label, newv in mut.get("fields", {}).items():
        oldv = dict(doc["fields"]).get(label)
        if newv != oldv:
            diffs.append({"where": label, "soft": oldv, "hard": newv})
    for label, newv in mut.get("footer", {}).items():
        oldv = dict(doc["footer"]).get(label)
        if newv != oldv:
            diffs.append({"where": label, "soft": oldv, "hard": newv})
    for idx, changes in mut.get("items", {}).items():
        desc = doc["items"][idx][0]
        diffs.append({"where": f"line_item[{desc}]", "changes": changes})
    return diffs


def _to_text(doc: dict) -> str:
    lines = [doc["title"], ""]
    for label, val in doc["fields"]:
        lines.append(f"{label}: {val}")
    lines.append("")
    lines.append(f"{'Description':30}{'HS Code':12}{'Qty':>8}{'Unit Price':>14}{'Amount':>14}")
    for desc, hs, qty, price, amount in doc["items"]:
        lines.append(f"{desc:30}{hs:12}{qty:>8}{price:>14}{amount:>14}")
    lines.append("")
    for label, val in doc["footer"]:
        lines.append(f"{label}: {val}")
    return "\n".join(lines)


def _make_qr(payload: str, size: int = 185) -> Image.Image:
    # ECC mức H (sửa tới ~30%) để QR vẫn đọc được qua nhiễu/xoay của ảnh scan.
    qr = qrcode.QRCode(border=3, box_size=9,
                       error_correction=qrcode.constants.ERROR_CORRECT_H)
    qr.add_data(payload)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB").resize((size, size))


def _render_image(doc: dict, scan: bool = True) -> Image.Image:
    W, H = 960, 1200
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    x0, y = 50, 40

    # Mã QR in sẵn ở góc phải (khóa định danh để scan là tự tra bản mềm)
    if doc.get("key"):
        payload = json.dumps({"id": doc["key"], "type": doc["name"][3:]}, ensure_ascii=False)
        qr = _make_qr(payload)
        img.paste(qr, (W - qr.width - 50, 35))
        d.text((W - qr.width - 50, 35 + qr.height + 2), f"Mã: {doc['key']}", font=_font("arial.ttf", 13), fill="black")

    d.text((x0, y), doc["title"], font=F_TITLE, fill="black")
    y += 55
    # Gạch chân tiêu đề: dừng trước cột QR để không cắt ngang mã (làm hỏng QR).
    line_right = (W - 185 - 70) if doc.get("key") else (W - 50)
    d.line((x0, y, line_right, y), fill="black", width=2)
    y += 20

    for label, val in doc["fields"]:
        d.text((x0, y), f"{label}:", font=F_H, fill="black")
        d.text((x0 + 230, y), str(val), font=F, fill="black")
        y += 30

    y += 14
    cols = [x0, x0 + 330, x0 + 470, x0 + 600, x0 + 760]
    heads = ["Description", "HS Code", "Qty", "Unit Price", "Amount"]
    for cx, h in zip(cols, heads):
        d.text((cx, y), h, font=F_H, fill="black")
    y += 26
    d.line((x0, y, W - 50, y), fill="gray", width=1)
    y += 8
    for row in doc["items"]:
        for cx, cell in zip(cols, row):
            d.text((cx, y), str(cell), font=F_MONO, fill="black")
        y += 28

    y += 16
    d.line((x0, y, W - 50, y), fill="gray", width=1)
    y += 14
    for label, val in doc["footer"]:
        d.text((x0, y), f"{label}:", font=F_H, fill="black")
        d.text((x0 + 230, y), str(val), font=F, fill="black")
        y += 30

    if scan:
        img = _scan_effect(img)
    return img


def _scan_effect(img: Image.Image) -> Image.Image:
    """Giả lập ảnh scan: xoay nhẹ, nhiễu hạt, mờ nhẹ, ngả vàng."""
    angle = random.uniform(-1.2, 1.2)
    img = img.rotate(angle, expand=True, fillcolor="white")
    # nhiễu muối tiêu nhẹ (đủ trông giống scan, không phá chữ số)
    px = img.load()
    w, h = img.size
    for _ in range(int(w * h * 0.005)):
        xx = random.randint(0, w - 1)
        yy = random.randint(0, h - 1)
        shade = random.randint(140, 190)
        px[xx, yy] = (shade, shade, shade)
    # không blur: giữ dấu chấm thập phân rõ (scan chất lượng khá). Bật nếu muốn khó hơn:
    # img = img.filter(ImageFilter.GaussianBlur(0.3))
    # ngả vàng giấy
    overlay = Image.new("RGB", img.size, (252, 250, 242))
    img = Image.blend(img, overlay, 0.08)
    return img


SOFT_REPO = Path(__file__).resolve().parent / "soft_repo"


def main():
    OUT.mkdir(exist_ok=True)
    SOFT_REPO.mkdir(exist_ok=True)
    manifest = []
    for doc in DOCSETS:
        name = doc["name"]
        hard = _apply_mutations(doc)

        (OUT / f"{name}_soft.txt").write_text(_to_text(doc), encoding="utf-8")
        (OUT / f"{name}_hard_truth.txt").write_text(_to_text(hard), encoding="utf-8")
        _render_image(hard, scan=True).save(OUT / f"{name}_hard.png")

        # Kho bản mềm: đặt tên theo khóa để scan QR là tra ra ngay
        if doc.get("key"):
            (SOFT_REPO / f"{doc['key']}.txt").write_text(_to_text(doc), encoding="utf-8")

        expected = {
            "name": name,
            "title": doc["title"],
            "should_match": len(_expected_diffs(doc)) == 0,
            "expected_diffs": _expected_diffs(doc),
        }
        (OUT / f"{name}_expected.json").write_text(
            json.dumps(expected, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        manifest.append(expected)
        flag = "KHỚP" if expected["should_match"] else f"{len(expected['expected_diffs'])} điểm lệch"
        print(f"[gen] {name:32} -> {flag}")

    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nĐã tạo {len(DOCSETS)} bộ chứng từ trong: {OUT}")


if __name__ == "__main__":
    main()
