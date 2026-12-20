from io import BytesIO

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.documents import document_parser, pdf_extractor
from backend.api import media
from backend.demo import app
from backend.documents.document_parser import parse_document
from backend.documents.file_validator import DocumentError
from backend.api.media import extract_pdf_blocks


@pytest.fixture
def local_ocr(monkeypatch):
    calls = []

    def read(image, deadline):
        calls.append(image.copy())
        return "Kesirler 1/2"

    monkeypatch.setattr(document_parser, "read_image", read)
    monkeypatch.setattr(pdf_extractor, "read_image", read)
    monkeypatch.setattr(media, "read_image", read)
    return calls


def pdf_bytes(page_count=1, scanned=False):
    with pymupdf.open() as pdf:
        for _ in range(page_count):
            page = pdf.new_page()
            if scanned:
                page.insert_image(page.rect, stream=image_bytes())
            else:
                page.insert_text((40, 40), "Fractions")
        return pdf.tobytes()


def image_bytes():
    image = Image.new("RGB", (120, 80), "white")
    image.paste("black", (10, 10, 60, 40))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_uploaded_pdf_transcribes_all_pages_in_order(local_ocr):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 40), "Fractions")
        page = pdf.new_page()
        page.insert_image(page.rect, stream=image_bytes())
        source = pdf.tobytes()
    response = TestClient(app).post(
        "/api/documents/extract", files={"file": ("source.pdf", source)}
    )
    assert response.status_code == 200
    assert [p["text"] for p in response.json()["pages"]] == ["Fractions", "Kesirler 1/2"]
    assert len(local_ocr) == 1


def test_uploaded_image_uses_processed_crop(local_ocr):
    result = parse_document(image_bytes(), "notes.png", rotation=90, crop=(0, 0, 1, 0.5))
    assert result["pages"][0]["text"] == "Kesirler 1/2"
    assert local_ocr[0].size == (80, 60)


def test_invalid_pdf_page_count_rejected_before_ocr(local_ocr):
    with pytest.raises(DocumentError) as result:
        parse_document(pdf_bytes(6), "long.pdf")
    assert result.value.status == 413
    assert local_ocr == []


def test_legacy_pdf_blocks_use_local_transcription(local_ocr):
    count, blocks = extract_pdf_blocks("src-test", pdf_bytes(scanned=True))
    assert count == 1
    assert [(b.page_number, b.text, b.teacher_confirmed) for b in blocks] == [(1, "Kesirler 1/2", False)]


def test_local_pdf_keeps_visible_handwriting_annotations(local_ocr):
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=100, height=100)
        page.add_ink_annot([[(10, 10), (50, 20), (90, 10)]])
        source = pdf.tobytes()
    parse_document(source, "source.pdf")
    assert min(local_ocr[0].convert("L").getextrema()) < 200


def test_legacy_ocr_unavailable_allows_manual_entry(monkeypatch):
    def fail(*args, **kwargs):
        raise DocumentError("OCR unavailable", 503)

    monkeypatch.setattr(document_parser, "read_image", fail)
    monkeypatch.setattr(media, "read_image", fail)
    jpeg, _, _ = media.enhance_image_bytes(image_bytes(), mime_type="image/png")
    assert media.extract_image_blocks("src-photo", jpeg) == []
    count, blocks = extract_pdf_blocks("src-test", pdf_bytes(scanned=True))
    assert count == 1 and blocks[0].teacher_confirmed is False


def test_legacy_pdf_unreadable_scan_mixed_with_native_text_requires_review(monkeypatch):
    def fail(*args, **kwargs):
        raise DocumentError("OCR unavailable", 503)

    monkeypatch.setattr(media, "read_image", fail)
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 40), "Fractions")
        page = pdf.new_page()
        page.insert_image(page.rect, stream=image_bytes())
        source = pdf.tobytes()
    count, blocks = extract_pdf_blocks("src-mixed", source)
    assert count == 2
    assert blocks[0].text == "Fractions"
    assert blocks[1].page_number == 2 and blocks[1].teacher_confirmed is False


def test_legacy_pdf_shares_primary_processing_slot():
    source = pdf_bytes()
    with document_parser.processing_slot():
        with pytest.raises(media.MediaValidationError) as error:
            extract_pdf_blocks("src-busy", source)
    assert error.value.status_code == 429
    assert extract_pdf_blocks("src-ready", source)[0] == 1


def test_legacy_image_blocks_use_local_transcription(local_ocr):
    from backend.api.media import enhance_image_bytes, extract_image_blocks

    jpeg, _, _ = enhance_image_bytes(image_bytes())
    blocks = extract_image_blocks("src-photo", jpeg)
    assert [(b.page_number, b.text, b.teacher_confirmed) for b in blocks] == [(1, "Kesirler 1/2", False)]


def test_native_pdf_and_plain_text_require_no_ocr(local_ocr):
    result = parse_document(b"A private text source", "source.txt")
    assert result["pages"][0]["text"] == "A private text source"
    assert parse_document(pdf_bytes(), "source.pdf")["pages"][0]["text"] == "Fractions"
    assert local_ocr == []


def test_legacy_image_mime_must_match_actual_file():
    from backend.api.media import MediaValidationError, enhance_image_bytes

    with pytest.raises(MediaValidationError) as error:
        enhance_image_bytes(image_bytes(), mime_type="image/jpeg")
    assert error.value.status_code == 415


def test_legacy_image_rejects_animation():
    from backend.api.media import MediaValidationError, enhance_image_bytes

    output = BytesIO()
    Image.new("RGB", (20, 20), "white").save(
        output, format="PNG", save_all=True,
        append_images=[Image.new("RGB", (20, 20), "black")],
    )
    with pytest.raises(MediaValidationError):
        enhance_image_bytes(output.getvalue(), mime_type="image/png")
