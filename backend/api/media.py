"""Image contrast enhancement and PDF extraction utilities for PAYDA V4 API."""

from __future__ import annotations

import io
import uuid

import pymupdf
from PIL import Image, ImageEnhance, ImageOps

from .schemas import BlockModel, ContrastPreset

MAX_SOURCE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PDF_PAGES = 5

ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_SOURCE_MIMES = ALLOWED_IMAGE_MIMES | {"application/pdf"}


class MediaValidationError(ValueError):
    """Raised when uploaded media violates format, size, or page constraints."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def enhance_image_bytes(
    data: bytes,
    preset: ContrastPreset = "document",
) -> tuple[bytes, int, int]:
    """Apply real Pillow contrast/sharpness processing for uploaded photos."""
    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img)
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
    """Validate page count (<=5) and extract text blocks per page via PyMuPDF."""
    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise MediaValidationError("PDF dosyası okunamadı veya bozuk.", status_code=422) from exc

    try:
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
        for page_index in range(page_count):
            page = doc.load_page(page_index)
            text = (page.get_text("text") or "").strip()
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
                    text=(
                        "PDF sayfalarından doğrudan metin çıkarılamadı (taranmış görsel olabilir). "
                        "Metni düzenleyerek veya OCR sonrası ekleyerek onaylayın."
                    ),
                    page_number=1,
                    included=True,
                    teacher_confirmed=False,
                )
            )
        return page_count, blocks
    finally:
        doc.close()
