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
        # Dựng lại theo dòng bằng (block, par, line) để giữ bố cục.
        lines: dict = {}
        confs = []
        n = len(data["text"])
        for i in range(n):
            w = data["text"][i].strip()
            if not w:
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(w)
            try:
                cf = float(data["conf"][i])
                if cf >= 0:
                    confs.append(cf)
            except ValueError:
                pass
        text = "\n".join(" ".join(ws) for _, ws in sorted(lines.items()))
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
        results = self._reader.readtext(arr)  # (box, text, conf)
        # Gom các box có tâm y gần nhau thành cùng một dòng, sắp theo x.
        boxes = []
        for box, text, conf in results:
            ys = [p[1] for p in box]
            xs = [p[0] for p in box]
            boxes.append({
                "cy": sum(ys) / 4, "x": min(xs),
                "h": max(ys) - min(ys), "text": text, "conf": conf,
            })
        boxes.sort(key=lambda b: b["cy"])
        lines, cur, cur_y = [], [], None
        for b in boxes:
            tol = max(b["h"] * 0.6, 8)
            if cur_y is None or abs(b["cy"] - cur_y) <= tol:
                cur.append(b)
                cur_y = b["cy"] if cur_y is None else (cur_y + b["cy"]) / 2
            else:
                lines.append(cur)
                cur, cur_y = [b], b["cy"]
        if cur:
            lines.append(cur)
        text = "\n".join(
            " ".join(b["text"] for b in sorted(ln, key=lambda b: b["x"]))
            for ln in lines
        )
        confs = [b["conf"] for b in boxes]
        conf = (sum(confs) / len(confs)) if confs else 0.0
        return OCRResult(text=text, confidence=conf, engine="easyocr")


class VietOCR(BaseOCR):
    """OCR tiếng Việt (in + viết tay) — pipeline: EasyOCR detect vùng chữ -> VietOCR nhận dạng.

    VietOCR (pbcquoc) chuyên tiếng Việt, mạnh hơn hẳn ở chữ viết tay. Nó chỉ nhận dạng
    một ảnh dòng/chữ đã cắt, nên dùng detector của EasyOCR để tìm box rồi crop từng box.

    Cài: pip install vietocr --no-deps && pip install einops gdown pyyaml
    (torch/pillow/numpy đã có sẵn từ EasyOCR). Lần đầu tự tải model (~gdown).
    Có GPU: đặt OCR_VIETOCR_DEVICE=cuda để nhanh hơn nhiều.
    """
    name = "vietocr"

    def __init__(self):
        import os
        from vietocr.tool.predictor import Predictor
        from vietocr.tool.config import Cfg
        import easyocr
        import numpy as np
        from PIL import Image
        import io

        cfg = Cfg.load_config_from_name("vgg_transformer")  # độ chính xác cao (gồm viết tay)
        cfg["device"] = os.getenv("OCR_VIETOCR_DEVICE", "cpu")
        cfg["predictor"]["beamsearch"] = False
        self._predictor = Predictor(cfg)
        self._detector = easyocr.Reader(["vi"], gpu=False)  # chỉ dùng để dò vùng chữ
        self._np = np
        self._Image = Image
        self._io = io
        self.available = True

    def image_to_text(self, image_bytes: bytes) -> OCRResult:
        img = self._Image.open(self._io.BytesIO(image_bytes)).convert("RGB")
        arr = self._np.array(img)
        # EasyOCR detect -> danh sách box ngang [x_min, x_max, y_min, y_max]
        horizontal, _ = self._detector.detect(arr)
        boxes = horizontal[0] if horizontal else []

        items = []
        confs = []
        for b in boxes:
            x_min, x_max, y_min, y_max = [int(v) for v in b]
            x_min, y_min = max(0, x_min), max(0, y_min)
            if x_max - x_min < 3 or y_max - y_min < 3:
                continue
            crop = img.crop((x_min, y_min, x_max, y_max))
            try:
                text, prob = self._predictor.predict(crop, return_prob=True)
            except Exception:
                continue
            if text and text.strip():
                cy = (y_min + y_max) / 2
                items.append({"cy": cy, "x": x_min, "h": y_max - y_min, "text": text.strip()})
                confs.append(float(prob))

        # Gom box cùng dòng (y gần nhau), sắp theo x
        items.sort(key=lambda it: it["cy"])
        lines, cur, cur_y = [], [], None
        for it in items:
            tol = max(it["h"] * 0.6, 8)
            if cur_y is None or abs(it["cy"] - cur_y) <= tol:
                cur.append(it)
                cur_y = it["cy"] if cur_y is None else (cur_y + it["cy"]) / 2
            else:
                lines.append(cur)
                cur, cur_y = [it], it["cy"]
        if cur:
            lines.append(cur)
        text = "\n".join(
            " ".join(i["text"] for i in sorted(ln, key=lambda i: i["x"])) for ln in lines
        )
        conf = (sum(confs) / len(confs)) if confs else 0.0
        return OCRResult(text=text, confidence=conf, engine="vietocr")


class VLMOcr(BaseOCR):
    """Đọc ảnh bằng Vision-LLM (đọc được chữ viết tay + hiểu bố cục). Cần VLM_API_KEY."""
    name = "vlm"

    def __init__(self):
        from ..vlm_ocr import available, transcribe
        if not available():
            raise RuntimeError("VLM_API_KEY chưa đặt — không bật được engine vlm.")
        self._transcribe = transcribe
        self.available = True

    def image_to_text(self, image_bytes: bytes) -> OCRResult:
        text = self._transcribe(image_bytes)
        return OCRResult(text=text, confidence=0.9, engine="vlm")


_ENGINES = {
    "tesseract": TesseractOCR,
    "easyocr": EasyOCR,
    "vietocr": VietOCR,
    "vlm": VLMOcr,
}


def get_ocr() -> BaseOCR:
    engine = settings.OCR_ENGINE.lower()
    if engine == "auto":
        # Thử lần lượt engine thật, cái nào khởi tạo được thì dùng.
        for name in ("easyocr", "tesseract"):
            try:
                return _ENGINES[name]()
            except Exception:
                continue
        print("[ocr] auto: không có engine thật; dùng mock.")
        return MockOCR()
    try:
        if engine in _ENGINES:
            return _ENGINES[engine]()
    except Exception as e:
        print(f"[ocr] engine '{engine}' không khả dụng ({e}); dùng mock.")
    return MockOCR()
