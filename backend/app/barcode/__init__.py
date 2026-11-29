"""Đọc QR / barcode từ ảnh chứng từ để lấy mã định danh (khóa tra cứu).

- QR: dùng OpenCV QRCodeDetector (có sẵn theo EasyOCR, không cần cài thêm).
- Barcode 1D (vd mã vạch hải quan Code 39): dùng pyzbar nếu được cài (tùy chọn).

Trả về danh sách chuỗi đã giải mã (đã khử trùng lặp).
"""
from __future__ import annotations

import io


def read_codes(image_bytes: bytes) -> list[str]:
    results: list[str] = []

    # --- QR qua OpenCV: thử nhiều biến thể ảnh để chịu nhiễu/xoay của scan ---
    try:
        import cv2
        import numpy as np
        arr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is not None:
            det = cv2.QRCodeDetector()
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            variants = [
                img,
                gray,
                cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC),
                cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1],
            ]
            for v in variants:
                ok, decoded, _, _ = det.detectAndDecodeMulti(v)
                if ok:
                    results.extend(d for d in decoded if d)
                if not results:
                    d, _, _ = det.detectAndDecode(v)
                    if d:
                        results.append(d)
                if results:
                    break
    except Exception as e:
        print(f"[barcode] OpenCV QR lỗi ({e})")

    # --- Barcode 1D qua pyzbar (tùy chọn) ---
    try:
        from pyzbar.pyzbar import decode as zdecode
        from PIL import Image
        for b in zdecode(Image.open(io.BytesIO(image_bytes))):
            results.append(b.data.decode("utf-8", "replace"))
    except Exception:
        pass  # không có pyzbar thì bỏ qua, QR là đủ cho demo

    # khử trùng lặp, giữ thứ tự
    return list(dict.fromkeys(r for r in results if r))


def extract_key(codes: list[str]) -> str | None:
    """Lấy khóa định danh từ nội dung mã. Hỗ trợ payload JSON {"id": "..."} hoặc chuỗi thô."""
    import json
    for c in codes:
        c = c.strip()
        if c.startswith("{"):
            try:
                data = json.loads(c)
                if data.get("id"):
                    return str(data["id"])
            except json.JSONDecodeError:
                pass
        if c:
            return c
    return None
