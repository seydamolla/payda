"""Image contrast enhancement and PDF extraction utilities for PAYDA V4 API."""

from __future__ import annotations

import io
import uuid
from time import monotonic

import pymupdf
from PIL import Image, ImageEnhance, ImageOps

from ..documents.document_parser import parse_document, processing_slot
from ..documents.file_validator import DocumentError, check_text, time_left, validate_file
from ..documents.image_processor import prepare_image
from ..documents.ocr_service import read_image
from ..documents.pdf_extractor import render_page_for_ocr
from .schemas import BlockModel, ContrastPreset

MAX_SOURCE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PDF_PAGES = 5

ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_SOURCE_MIMES = ALLOWED_IMAGE_MIMES | {"application/pdf"}
PDF_MANUAL_TEXT = (
    "PDF sayfasından doğrudan metin çıkarılamadı (taranmış görsel olabilir). "
    "Metni düzenleyerek veya OCR sonrası ekleyerek onaylayın."
)


class MediaValidationError(ValueError):
    """Raised when uploaded media violates format, size, or page constraints."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def enhance_image_bytes(
    data: bytes,
    preset: ContrastPreset = "document",
    *,
    mime_type: str | None = None,
) -> tuple[bytes, int, int]:
    """Apply real Pillow contrast/sharpness processing for uploaded photos."""
    if mime_type is not None:
        extensions = {"image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
        ext = extensions.get(mime_type)
        if ext is None:
            raise MediaValidationError("Desteklenmeyen görsel formatı.", status_code=415)
        try:
            validate_file("source" + ext, data)
            img = prepare_image(data, ext)
        except DocumentError as exc:
            raise MediaValidationError(str(exc), status_code=exc.status) from None
    else:
        with Image.open(io.BytesIO(data)) as raw:
            img = ImageOps.exif_transpose(raw)

    with img:
        if preset == "high":
            rgb = img.convert("RGB")
            enhanced = ImageOps.autocontrast(rgb, cutoff=1)
            enhanced = ImageEnhance.Contrast(enhanced).enhance(1.45)
            enhanced = ImageEnhance.Sharpness(enhanced).enhance(1.3)
            out_img = enhanced
        elif preset == "document":
            gray = img.convert("L")
            gray = ImageOps.autocontrast(gray, cutoff=2)
            gray = ImageEnhance.Contrast(gray).enhance(1.6)
            gray = ImageEnhance.Sharpness(gray).enhance(1.5)
            out_img = gray.convert("RGB")
        else:
            out_img = img.convert("RGB")

        out_img.thumbnail((1800, 1800))
        buf = io.BytesIO()
        out_img.save(buf, format="JPEG", quality=90, optimize=True)
        return buf.getvalue(), out_img.width, out_img.height


def split_text_into_blocks(
    source_id: str,
    text: str,
    page_number: int | None = None,
    start_order: int = 1,
) -> list[BlockModel]:
    """Split raw text into clean paragraph blocks preserving order."""
    raw_chunks = [chunk.strip() for chunk in text.replace("\r\n", "\n").split("\n\n")]
    chunks = [c for c in raw_chunks if c]
    if not chunks:
        cleaned = text.strip()
        chunks = [cleaned] if cleaned else []

    blocks: list[BlockModel] = []
    for idx, chunk in enumerate(chunks):
        blocks.append(
            BlockModel(
                id=f"blk-{uuid.uuid4().hex[:8]}",
                source_id=source_id,
                order=start_order + idx,
                text=chunk,
                page_number=page_number,
                included=True,
                teacher_confirmed=False,
            )
        )
    return blocks


def extract_pdf_blocks(source_id: str, pdf_bytes: bytes) -> tuple[int, list[BlockModel]]:
    """Validate PDF and extract native text or local OCR blocks per page."""
    try:
        validate_file("source.pdf", pdf_bytes)
        with processing_slot():
            return _extract_pdf_blocks(source_id, pdf_bytes)
    except DocumentError as exc:
        raise MediaValidationError(str(exc), status_code=exc.status) from None


def _extract_pdf_blocks(source_id: str, pdf_bytes: bytes) -> tuple[int, list[BlockModel]]:
    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise MediaValidationError("PDF dosyası okunamadı veya bozuk.", status_code=422) from exc

    try:
        if not doc.is_pdf or doc.needs_pass:
            raise MediaValidationError("PDF dosyası geçersiz veya şifreli.", status_code=422)
        page_count = doc.page_count
        if page_count < 1:
            raise MediaValidationError("PDF dosyası boş görünüyor.", status_code=422)
        if page_count > MAX_PDF_PAGES:
            raise MediaValidationError(
                f"Seçilen PDF {page_count} sayfa içeriyor. En fazla {MAX_PDF_PAGES} sayfa yüklenebilir.",
                status_code=422,
            )

        blocks: list[BlockModel] = []
        order_cursor = 1
        deadline = monotonic() + 110
        text_length = 0
        for page_index in range(page_count):
            time_left(deadline)
            page = doc.load_page(page_index)
            text = (page.get_text("text") or "").strip()
            if not text:
                image = render_page_for_ocr(page)
                if image.getextrema()[0] != image.getextrema()[1]:
                    try:
                        text = read_image(image, deadline).strip()
                    except DocumentError as exc:
                        if exc.status not in (422, 503):
                            raise
                    if not text:
                        text = PDF_MANUAL_TEXT
            text_length += len(text)
            check_text(text_length)
            if text:
                page_blocks = split_text_into_blocks(
                    source_id=source_id,
                    text=text,
                    page_number=page_index + 1,
                    start_order=order_cursor,
                )
                blocks.extend(page_blocks)
                order_cursor += len(page_blocks)

        if not blocks:
            blocks.append(
                BlockModel(
                    id=f"blk-{uuid.uuid4().hex[:8]}",
                    source_id=source_id,
                    order=1,
                    text=PDF_MANUAL_TEXT,
                    page_number=1,
                    included=True,
                    teacher_confirmed=False,
                )
            )
        return page_count, blocks
    except (DocumentError, MediaValidationError):
        raise
    except (RuntimeError, ValueError, OSError, OverflowError, IndexError, TypeError):
        raise MediaValidationError("PDF sayfaları okunamadı.", status_code=422) from None
    finally:
        doc.close()


def extract_image_blocks(source_id: str, jpeg_bytes: bytes) -> list[BlockModel]:
    """Read an uploaded source photo locally, if OCR is available."""
    try:
        result = parse_document(jpeg_bytes, "source.jpg")
    except DocumentError as exc:
        if exc.status in (422, 503):
            return []
        raise MediaValidationError(str(exc), status_code=exc.status) from None
    return split_text_into_blocks(source_id, result["pages"][0]["text"], 1)
