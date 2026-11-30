"""DocMatch API — OCR + đối chiếu + chatbot cho chứng từ XNK."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .ocr import get_ocr
from .imaging import ensure_image_bytes
from .barcode import read_codes, extract_key
from . import repo
from .extract.extractor import get_extractor
from .reconcile.reconciler import reconcile
from .rag.chatbot import Chatbot, _summarize_reconcile
from .rag.kb import KnowledgeBase

app = FastAPI(title="DocMatch", version="0.1.0")

# State đơn giản cho prototype (1 phiên). Production: tách theo session/DB.
_state = {"hard_text": "", "soft_text": "", "reconcile": None}
_chatbot = Chatbot()
_kb = KnowledgeBase()  # hỏi đáp toàn hệ thống (kho bản mềm)

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend" / "index.html"
SAMPLES = ROOT / "samples"
if SAMPLES.exists():
    app.mount("/samples", StaticFiles(directory=str(SAMPLES)), name="samples")


@app.get("/", response_class=HTMLResponse)
def index():
    if FRONTEND.exists():
        return FRONTEND.read_text(encoding="utf-8")
    return "<h1>DocMatch API</h1><p>Frontend không tìm thấy.</p>"


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ocr_engine": settings.OCR_ENGINE,
        "llm_provider": settings.LLM_PROVIDER,
        "llm_model": settings.LLM_MODEL if settings.LLM_PROVIDER != "mock" else None,
        "kb_count": _kb.stats()["count"],
    }


async def _read_input(text: str | None, file: UploadFile | None) -> tuple[str, dict]:
    """Ưu tiên text dán tay; nếu có file ảnh thì chạy OCR."""
    meta = {"source": "text", "ocr_confidence": None, "ocr_engine": None}
    if text and text.strip():
        return text, meta
    if file is not None:
        content = await file.read()
        name = (file.filename or "").lower()
        if name.endswith((".txt", ".md", ".json", ".csv")):
            return content.decode("utf-8", errors="replace"), {**meta, "source": "file_text"}
        content = ensure_image_bytes(file.filename, content)  # PDF -> ảnh
        ocr = get_ocr()
        result = ocr.image_to_text(content)
        return result.text, {
            "source": "ocr",
            "ocr_confidence": round(result.confidence, 3),
            "ocr_engine": result.engine,
        }
    return "", meta


@app.post("/api/ingest")
async def ingest(
    hard_text: str | None = Form(None),
    soft_text: str | None = Form(None),
    hard_file: UploadFile | None = File(None),
    soft_file: UploadFile | None = File(None),
):
    """Nhận 2 phía (dán text hoặc upload) -> OCR/extract -> đối chiếu -> nạp chatbot."""
    hard_raw, hard_meta = await _read_input(hard_text, hard_file)
    soft_raw, soft_meta = await _read_input(soft_text, soft_file)

    if not hard_raw.strip() or not soft_raw.strip():
        return JSONResponse(
            status_code=400,
            content={"error": "Cần nội dung cho cả bản cứng và bản mềm (dán text hoặc upload file)."},
        )

    extractor = get_extractor()
    hard_doc = extractor.extract(hard_raw)
    soft_doc = extractor.extract(soft_raw)

    result = reconcile(hard_doc, soft_doc)

    _state.update({"hard_text": hard_raw, "soft_text": soft_raw, "reconcile": result})
    _chatbot.load(hard_raw, soft_raw, result)

    return {
        "reconcile": result,
        "hard_doc": hard_doc.to_dict(),
        "soft_doc": soft_doc.to_dict(),
        "hard_meta": hard_meta,
        "soft_meta": soft_meta,
    }


@app.post("/api/scan")
async def scan(hard_file: UploadFile = File(...)):
    """Scan 1 ảnh bản cứng -> đọc mã QR -> tự tra bản mềm trong kho -> đối chiếu.

    Nếu không có QR, fallback: OCR ảnh rồi lấy số chứng từ làm khóa tra cứu.
    """
    content = await hard_file.read()
    content = ensure_image_bytes(hard_file.filename, content)  # PDF scan -> ảnh

    # 1) Đọc khóa từ QR/barcode
    codes = read_codes(content)
    key = extract_key(codes)
    key_source = "qr" if key else None

    # 2) OCR nội dung bản cứng (để đối chiếu)
    ocr = get_ocr()
    ocr_res = ocr.image_to_text(content)
    hard_text = ocr_res.text
    extractor = get_extractor()
    hard_doc = extractor.extract(hard_text)

    # 3) Không có QR -> dùng số chứng từ OCR được làm khóa
    if not key:
        key = hard_doc.doc_number
        key_source = "ocr" if key else None

    if not key:
        return JSONResponse(status_code=422, content={
            "error": "Không đọc được mã định danh (QR) và cũng không trích được số chứng từ từ ảnh."
        })

    # 4) Tra kho bản mềm theo khóa
    found = repo.find(key)
    if not found:
        return JSONResponse(status_code=404, content={
            "error": f"Không tìm thấy bản mềm cho mã '{key}' trong kho.",
            "detected_key": key, "key_source": key_source,
            "available_keys": repo.list_keys(),
        })
    soft_text, matched_key = found
    soft_doc = extractor.extract(soft_text)

    result = reconcile(hard_doc, soft_doc)
    _state.update({"hard_text": hard_text, "soft_text": soft_text, "reconcile": result})
    _chatbot.load(hard_text, soft_text, result)

    return {
        "detected_key": key,
        "matched_key": matched_key,
        "key_source": key_source,         # 'qr' hoặc 'ocr'
        "reconcile": result,
        "hard_doc": hard_doc.to_dict(),
        "soft_doc": soft_doc.to_dict(),
        "hard_meta": {"source": "ocr", "ocr_confidence": round(ocr_res.confidence, 3),
                      "ocr_engine": ocr_res.engine},
    }


def _session_ctx() -> dict | None:
    """Ngữ cảnh phiên: kết quả đối chiếu vừa chạy (nếu có) để hỏi đáp tham chiếu được."""
    if _state["reconcile"]:
        return {"text": _summarize_reconcile(_state["reconcile"]), "source": "kết quả đối chiếu"}
    return None


@app.post("/api/ask")
async def ask(question: str = Form(...)):
    """Hỏi đáp TOÀN HỆ THỐNG: tra cứu/tổng hợp trên mọi chứng từ trong kho,
    cộng thêm kết quả đối chiếu của phiên hiện tại (nếu có)."""
    return _kb.answer(question, extra=_session_ctx())


@app.post("/api/chat")
async def chat(question: str = Form(...)):
    """Giữ tương thích: giờ chat cũng hỏi được toàn hệ thống (qua KB)."""
    return _kb.answer(question, extra=_session_ctx())
