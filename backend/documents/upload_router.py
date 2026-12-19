from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteError

from .document_parser import parse_document, parse_text
from .file_validator import DocumentError, FORM_LIMIT, MAX_BYTES
from .ocr_service import ocr_languages

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    try:
        has_ocr = bool(ocr_languages())
    except DocumentError:
        has_ocr = False
    return {"ok": True, "ocr": has_ocr}


@router.post("/documents/extract")
async def extract(request: Request):
    """Accept either multipart file or a text field. No persistent upload storage."""
    try:
        if int(request.headers.get("content-length", 0)) > FORM_LIMIT:
            raise DocumentError("Dosya boyutu 10 MB sınırını aşıyor.", 413)
        # Limit chunked uploads before handing the body to Starlette's form parser.
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > FORM_LIMIT:
                raise DocumentError("Dosya boyutu 10 MB sınırını aşıyor.", 413)
            body.extend(chunk)

        async def receive():
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        bounded = Request(request.scope, receive)
        async with bounded.form(max_files=1, max_fields=1, max_part_size=MAX_BYTES) as form:
            file, text = form.get("file"), form.get("text")
            if len(form.multi_items()) != 1:
                raise DocumentError("Tek bir dosya veya metin gönderin.", 400)
            if isinstance(file, UploadFile):
                data = await file.read(MAX_BYTES + 1)
                filename = file.filename or ""
            elif isinstance(text, str):
                return await run_in_threadpool(parse_text, text)
            else:
                raise DocumentError("Dosya veya metin seçin.", 400)
        return await run_in_threadpool(parse_document, data, filename)
    except DocumentError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    except (ValueError, StarletteError):
        raise HTTPException(400, "Dosya yükleme isteği okunamadı. Tek bir dosya veya metin seçin.") from None
