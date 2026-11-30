"""Tạo FILE NHÁP để in ra, điền SỐ LƯỢNG + GHI CHÚ bằng tay, rồi scan test OCR chữ viết tay.

Sinh:
  samples/draft/INV-2024-TEST_draft.png   -> in ra giấy, điền tay vào ô trống
  samples/soft_repo/INV-2024-TEST.txt      -> bản mềm "đúng" trong kho (để đối chiếu)

Chạy:  cd samples && python make_draft.py
"""
from pathlib import Path
import json

import qrcode
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "draft"
SOFT = Path(__file__).resolve().parent / "soft_repo"
FONT_DIR = Path("C:/Windows/Fonts")

KEY = "INV-2024-TEST"

# Bản mềm "đúng" trong kho: số lượng chuẩn là 1000 / 200 / 500
ITEMS = [
    ("Cotton T-Shirt", "6109.10", "1000", "3.50", "3500.00"),
    ("Denim Jacket",   "6203.42", "200",  "18.00", "3600.00"),
    ("Leather Belt",   "4203.30", "500",  "4.20",  "2100.00"),
]
FIELDS = [
    ("Invoice No", KEY), ("Date", "20/03/2024"),
    ("Seller", "GLOBAL TRADING CO., LTD"), ("Buyer", "VIETNAM IMPORT JSC"),
    ("Incoterm", "CIF"), ("Currency", "USD"),
]
TOTAL = "USD 9200.00"


def _font(name, size):
    try:
        return ImageFont.truetype(str(FONT_DIR / name), size)
    except Exception:
        return ImageFont.load_default()


def make_soft_text() -> str:
    lines = ["COMMERCIAL INVOICE", ""]
    for k, v in FIELDS:
        lines.append(f"{k}: {v}")
    lines.append("")
    lines.append(f"{'Description':30}{'HS Code':12}{'Qty':>8}{'Unit Price':>14}{'Amount':>14}")
    for d, hs, qty, pr, am in ITEMS:
        lines.append(f"{d:30}{hs:12}{qty:>8}{pr:>14}{am:>14}")
    lines.append("")
    lines.append(f"Total Amount: {TOTAL}")
    return "\n".join(lines)


def make_draft_png():
    W, H = 1000, 1350
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f_title = _font("arialbd.ttf", 30)
    f_h = _font("arialbd.ttf", 18)
    f = _font("arial.ttf", 18)
    f_small = _font("arial.ttf", 14)
    x0 = 55

    # QR góc phải
    qr = qrcode.QRCode(border=3, box_size=9, error_correction=qrcode.constants.ERROR_CORRECT_H)
    qr.add_data(json.dumps({"id": KEY, "type": "invoice"}))
    qr.make(fit=True)
    qrimg = qr.make_image(fill_color="black", back_color="white").convert("RGB").resize((170, 170))
    img.paste(qrimg, (W - 170 - 55, 35))
    d.text((W - 170 - 55, 210), f"Mã: {KEY}", font=f_small, fill="black")

    y = 45
    d.text((x0, y), "COMMERCIAL INVOICE", font=f_title, fill="black")
    y += 40
    d.text((x0, y), "(BẢN NHÁP — điền ô có nền xám bằng TAY)", font=f_small, fill="#b45309")
    y += 40
    d.line((x0, y, W - 240, y), fill="black", width=2)
    y += 22

    for k, v in FIELDS:
        d.text((x0, y), f"{k}:", font=f_h, fill="black")
        d.text((x0 + 170, y), v, font=f, fill="black")
        y += 32

    y += 18
    # bảng
    cols = [x0, x0 + 250, x0 + 400, x0 + 600, x0 + 780]
    heads = ["Description", "HS Code", "SL (viết tay)", "Unit Price", "Amount"]
    for cx, h in zip(cols, heads):
        d.text((cx, y), h, font=f_h, fill="black")
    y += 30
    d.line((x0, y, W - 55, y), fill="gray", width=1)
    y += 12
    for dsc, hs, qty, pr, am in ITEMS:
        rowh = 56
        d.text((cols[0], y + 14), dsc, font=f, fill="black")
        d.text((cols[1], y + 14), hs, font=f, fill="black")
        # ô trống điền tay (nền xám)
        bx0, by0, bx1, by1 = cols[2] - 6, y + 2, cols[2] + 120, y + rowh - 8
        d.rectangle((bx0, by0, bx1, by1), fill="#f0f0f0", outline="#9ca3af", width=1)
        d.text((cols[3], y + 14), pr, font=f, fill="black")
        d.text((cols[4], y + 14), am, font=f, fill="black")
        y += rowh
        d.line((x0, y, W - 55, y), fill="#e5e7eb", width=1)

    y += 16
    d.text((x0, y), f"Total Amount: {TOTAL}", font=f_h, fill="black")
    y += 46

    # ô ghi chú viết tay
    d.text((x0, y), "Ghi chú (viết tay):", font=f_h, fill="black")
    y += 30
    d.rectangle((x0, y, W - 55, y + 90), fill="#f0f0f0", outline="#9ca3af", width=1)
    y += 110
    d.text((x0, y), "Người kiểm (ký/ghi tên tay):", font=f_h, fill="black")
    d.rectangle((x0 + 290, y - 6, W - 55, y + 46), fill="#f0f0f0", outline="#9ca3af", width=1)

    return img


def main():
    OUT.mkdir(exist_ok=True)
    SOFT.mkdir(exist_ok=True)
    (SOFT / f"{KEY}.txt").write_text(make_soft_text(), encoding="utf-8")
    make_draft_png().save(OUT / f"{KEY}_draft.png")
    print(f"Đã tạo:\n  {OUT / f'{KEY}_draft.png'}  (in ra, điền tay)\n  {SOFT / f'{KEY}.txt'}  (bản mềm trong kho)")


if __name__ == "__main__":
    main()
