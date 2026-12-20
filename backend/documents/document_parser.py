from contextlib import contextmanager
from time import monotonic
from threading import Lock
from typing import Iterable

from .file_validator import (
    DocumentError, MAX_BYTES, check_pages, check_text, time_left, validate_file,
)
from .image_processor import prepare_image
from .ocr_service import read_image
from .pdf_extractor import extract_pages
from .text_cleaner import clean, decode_txt, warnings_for

# One local extraction at a time. PyMuPDF must not be called concurrently.
_processing_lock = Lock()


@contextmanager
def processing_slot():
    """Serialize document processing, including legacy media routes."""
    if not _processing_lock.acquire(timeout=2):
        raise DocumentError("Başka bir belge işleniyor. Kısa süre sonra tekrar deneyin.", 429)
    try:
        yield
    finally:
        _processing_lock.release()


def _assemble(source: Iterable[tuple[str, str]], deadline: float) -> dict:
    pages, warnings, methods = [], [], set()
    size = 0
    for number, (content, method) in enumerate(source, start=1):
        time_left(deadline)
        check_pages(number)
        check_text(size + len(content))
        text = clean(content)
        size += len(text)
        if text:
            methods.add(method)
            warnings.extend(warnings_for(text, number))
        paragraphs = text.split("\n\n") if text else []
        pages.append({"number": number, "text": text, "paragraphs": paragraphs})
    if not size:
        raise DocumentError("Okunabilir metin bulunamadı. Daha net bir görüntü veya metin yükleyin.")
    return {"method": methods.pop() if len(methods) == 1 else "mixed", "pages": pages, "warnings": warnings}


def parse_document(data: bytes, filename: str, rotation: int = 0,
                   crop: tuple[float, float, float, float] | None = None) -> dict:
    ext = validate_file(filename, data)
    deadline = monotonic() + 110
    if ext == ".txt":
        raw = decode_txt(data)
        return parse_text(raw)
    with processing_slot():
        if ext == ".pdf":
            return _assemble(extract_pages(data, deadline), deadline)
        image = prepare_image(data, ext, rotation, crop)
        return _assemble([(read_image(image, deadline), "ocr")], deadline)


def parse_text(text: str) -> dict:
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise DocumentError("Metin boyutu 10 MB sınırını aşıyor.", 413)
    check_pages(text.count("\f") + 1)
    check_text(len(text))
    return _assemble(((s, "text") for s in text.split("\f")), monotonic() + 10)
