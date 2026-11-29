"""Lớp OCR pluggable.

- mock     : không chạy OCR thật; dùng cho demo khi đã có text (dán tay / file text).
- tesseract: pytesseract + Tesseract-OCR (gói ngôn ngữ 'vie'). Tốt cho chữ in.
- easyocr  : EasyOCR, hỗ trợ tiếng Việt.
- vietocr  : (production) OCR tiếng Việt + chữ viết tay — chỗ cắm sẵn, raise NotImplemented.
- vlm      : (production) Vision-LLM local (Qwen2.5-VL...) — chỗ cắm sẵn.

Mọi engine nhận bytes ảnh -> trả (text, confidence 0..1). Lỗi/không có lib -> engine
báo available=False để caller fallback.
"""
from __future__ import annotations

from ..config import settings


class OCRResult:
    def __init__(self, text: str, confidence: float = 1.0, engine: str = "mock"):
        self.text = text
        self.confidence = confidence
        self.engine = engine


class BaseOCR:
    name = "base"
    available = False

    def image_to_text(self, image_bytes: bytes) -> OCRResult:
        raise NotImplementedError


class MockOCR(BaseOCR):
    name = "mock"
    available = True

    def image_to_text(self, image_bytes: bytes) -> OCRResult:
        # Không giải mã ảnh — luồng demo dùng ô dán text thay cho OCR thật.
        return OCRResult(
            text="[MOCK OCR] Chưa bật engine OCR thật. Hãy dán nội dung vào ô text, "
                 "hoặc đặt OCR_ENGINE=tesseract/easyocr.",
            confidence=0.0,
            engine="mock",
        )


class TesseractOCR(BaseOCR):
    name = "tesseract"

    def __init__(self):
        import pytesseract
        from PIL import Image
        import io
        self._pt = pytesseract
        self._Image = Image
        self._io = io
        self.available = True

    def image_to_text(self, image_bytes: bytes) -> OCRResult:
        img = self._Image.open(self._io.BytesIO(image_bytes))
        data = self._pt.image_to_data(
            img, lang=settings.OCR_LANG, output_type=self._pt.Output.DICT
        )
        words, confs = [], []
        for w, c in zip(data["text"], data["conf"]):
            if w.strip():
                words.append(w)
                try:
                    cf = float(c)
                    if cf >= 0:
                        confs.append(cf)
                except ValueError:
                    pass
        text = " ".join(words)
        conf = (sum(confs) / len(confs) / 100.0) if confs else 0.0
        return OCRResult(text=text, confidence=conf, engine="tesseract")


class EasyOCR(BaseOCR):
    name = "easyocr"

    def __init__(self):
        import easyocr
        import numpy as np
        from PIL import Image
        import io
        self._reader = easyocr.Reader(["vi", "en"], gpu=False)
        self._np = np
        self._Image = Image
        self._io = io
        self.available = True

    def image_to_text(self, image_bytes: bytes) -> OCRResult:
        img = self._Image.open(self._io.BytesIO(image_bytes)).convert("RGB")
        arr = self._np.array(img)
        results = self._reader.readtext(arr)
        texts = [r[1] for r in results]
        confs = [r[2] for r in results]
        conf = (sum(confs) / len(confs)) if confs else 0.0
        return OCRResult(text=" ".join(texts), confidence=conf, engine="easyocr")


class VietOCR(BaseOCR):
    """(Production) Cắm VietOCR cho chữ viết tay tiếng Việt.

    Luồng thực tế: detector (CRAFT/PaddleOCR) cắt từng dòng -> VietOCR nhận dạng.
    Để trống có chủ đích — đây là ranh giới việc cho giai đoạn on-prem.
    """
    name = "vietocr"

    def __init__(self):
        raise NotImplementedError(
            "VietOCR adapter là phần production. Cài `vietocr` + detector dòng và "
            "hiện thực image_to_text() tại đây."
        )


def get_ocr() -> BaseOCR:
    engine = settings.OCR_ENGINE.lower()
    try:
        if engine == "tesseract":
            return TesseractOCR()
        if engine == "easyocr":
            return EasyOCR()
        if engine == "vietocr":
            return VietOCR()
    except Exception as e:
        print(f"[ocr] engine '{engine}' không khả dụng ({e}); dùng mock.")
    return MockOCR()
