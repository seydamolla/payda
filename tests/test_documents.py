from io import BytesIO

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from backend.demo import app
from backend.documents import document_parser, ocr_service, pdf_extractor
from backend.documents.file_validator import DocumentError, MAX_BYTES
from backend.documents.image_processor import prepare_image

client = TestClient(app)
extract = "/api/documents/extract"


def send(name, data):
    return client.post(extract, files={"file": (name, data, "application/octet-stream")})


def png():
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=480, height=90)
        page.insert_text((20, 55), "PAYDA 12345", fontsize=32)
        return page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")


def mixed_pdf():
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 50), "Matematik 12")
        scan = pdf.new_page(width=480, height=90)
        scan.insert_image(scan.rect, stream=png())
        return pdf.tobytes()


def test_health():
    data = client.get("/api/health").json()
    assert data["ok"] and isinstance(data["ocr"], bool)


def test_direct_text_unicode_and_offsets():
    source = "\ufeffİğde   çok güzel.\r\n\r\n🌍 E-posta: ogretmen@example.org\fTel 0532 123 45 67"
    r = client.post(extract, data={"text": source})
    assert r.status_code == 200
    data = r.json()
    assert data["method"] == "text"
    assert data["pages"][0]["paragraphs"] == ["İğde çok güzel.", "🌍 E-posta: ogretmen@example.org"]
    assert len(data["pages"]) == 2
    spans = []
    for hit in data["warnings"]:
        encoded = data["pages"][hit["page"] - 1]["text"].encode("utf-16-le")
        spans.append(encoded[hit["start"] * 2:hit["end"] * 2].decode("utf-16-le"))
    assert spans == ["ogretmen@example.org", "0532 123 45 67"]


def test_numbers_and_paragraphs():
    r = send("MATEMATİK.TXT", " 5 - 2 = 3  \n\n\n Türkçe  ışık   ŞşĞğ".encode("utf-16"))
    assert r.status_code == 200
    assert r.json()["pages"][0]["paragraphs"] == ["5 - 2 = 3", "Türkçe ışık ŞşĞğ"]


@pytest.mark.parametrize("name,data,status", [
    ("video.mp4", b"video", 415), ("kopya.jpg", png(), 415),
    ("sahte.pdf", b"txt", 415), ("bozuk.png", b"bad", 422),
    ("bozuk.pdf", b"%PDF-1.6\nxxx", 422), ("dosya.txt", b"", 422),
    ("sayfa.txt", b"\0" * 50, 415), ("fazla.txt", b"1\f2\f3\f4\f5\f6", 413),
    pytest.param("buyuk.png", b"a" * (MAX_BYTES + 1), 413, id="oversize-png"),
])
def test_errors(name, data, status):
    r = send(name, data)
    assert r.status_code == status
    assert isinstance(r.json()["detail"], str)


def test_single_source_only():
    r = client.post(extract, data={"text": "A"}, files={"file": ("test.txt", b"B")})
    assert r.status_code == 400


def test_page_limit_and_password():
    with pymupdf.open() as pdf:
        for _ in range(6):
            pdf.new_page()
        assert send("long.pdf", pdf.tobytes()).status_code == 413
        protected = pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="example", owner_pw="owner")
        r = send("password.pdf", protected)
        assert r.status_code == 422
        assert "Şifreli" in r.json()["detail"]


def test_blank_and_native_pdf_without_ocr(monkeypatch):
    monkeypatch.setattr(pdf_extractor, "read_image", lambda *_: pytest.fail("Unexpected OCR"))
    with pymupdf.open() as pdf:
        pdf.new_page()
        assert send("blank.pdf", pdf.tobytes()).status_code == 422
        pdf.new_page().insert_text((20, 40), "Fizik 10")
        record = send("native.pdf", pdf.tobytes()).json()
        assert record["method"] == "pdf"
        assert record["pages"][1]["text"] == "Fizik 10"


def test_mixed_pdf(monkeypatch):
    monkeypatch.setattr(pdf_extractor, "read_image", lambda *_: "Taranan  sayfa")
    record = send("mixed.pdf", mixed_pdf()).json()
    assert record["method"] == "mixed"
    assert [p["text"] for p in record["pages"]] == ["Matematik 12", "Taranan sayfa"]


@pytest.mark.parametrize("format_name,ext", [("JPEG", "jpg"), ("PNG", "png"), ("WEBP", "webp")])
def test_image_formats_and_crop_rotation(monkeypatch, format_name, ext):
    im = Image.new("RGB", (60, 30), "white")
    im.paste("black", (0, 0, 30, 30))
    buffer = BytesIO()
    im.save(buffer, format=format_name)
    data = buffer.getvalue()
    processed = prepare_image(data, "." + ext, rotation=90, crop=(0, 0, 1, 0.5))
    assert processed.size == (30, 30)
    assert max(processed.getpixel((15, 15))) < 10
    monkeypatch.setattr(document_parser, "read_image", lambda *_: "Öğretmen")
    assert send("image." + ext, data).json()["method"] == "ocr"


def test_missing_ocr(monkeypatch):
    monkeypatch.setenv("TESSERACT_CMD", "missing-payda-tesseract")
    assert not client.get("/api/health").json()["ocr"]
    r = send("scan.png", png())
    assert r.status_code == 503
    assert "Tesseract" in r.json()["detail"]


def test_ocr_uses_user_turkish_data_if_system_data_is_missing(monkeypatch, tmp_path):
    from subprocess import CompletedProcess

    system_command = tmp_path / "system" / "tesseract.exe"
    user_data = tmp_path / "local" / "Tesseract-OCR" / "tessdata"
    user_data.mkdir(parents=True)
    (user_data / "tur.traineddata").touch()
    monkeypatch.setenv("TESSERACT_CMD", str(system_command))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.delenv("TESSDATA_PREFIX", raising=False)

    def list_languages(command, *, env, **kwargs):
        assert command == [str(system_command), "--list-langs"]
        if env.get("TESSDATA_PREFIX") == str(user_data):
            return CompletedProcess(command, 0, b"eng\ntur\n", b"")
        return CompletedProcess(command, 0, b"eng\nosd\n", b"")

    monkeypatch.setattr(ocr_service.subprocess, "run", list_languages)
    assert ocr_service.ocr_languages() == "tur+eng"


def test_invalid_crop_and_rotation():
    with pytest.raises(DocumentError, match="Kırpma"):
        prepare_image(png(), ".png", crop=(0.5, 0, 0.5, 1))
    with pytest.raises(DocumentError, match="Döndürme"):
        prepare_image(png(), ".png", rotation=45)


def test_five_pages_and_personal_data_review():
    text = "1\f2\f3\f4\fAd Soyad: Örnek Kişi\nT.C. 12345678901\nAdres: Deneme Mahallesi\nTR00 0000 0000 0000 0000 0000 00"
    r = client.post(extract, files={"text": (None, text)})
    assert r.status_code == 200
    data = r.json()
    assert len(data["pages"]) == 5
    assert {w["kind"] for w in data["warnings"]} == {"Ad soyad", "Kimlik numarası", "Adres", "IBAN"}
    assert all(w["page"] == 5 for w in data["warnings"])


def test_request_size_limit_without_large_allocation():
    r = client.post(extract, data={"text": "test"}, headers={"Content-Length": str(20 * MAX_BYTES)})
    assert r.status_code == 413


def test_real_ocr_if_installed():
    if not client.get("/api/health").json()["ocr"]:
        pytest.skip("Tesseract Türkçe dil paketi bulunamadı.")
    for name, data, method in [("scan.png", png(), "ocr"), ("scan.pdf", mixed_pdf(), "mixed")]:
        r = send(name, data)
        assert r.status_code == 200, r.text
        assert r.json()["method"] == method
        assert "12345" in r.json()["pages"][-1]["text"]


def test_real_turkish_image_ocr_if_installed():
    if not client.get("/api/health").json()["ocr"]:
        pytest.skip("Tesseract Türkçe dil paketi bulunamadı.")
    for font_name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            font = ImageFont.truetype(font_name, 64)
            break
        except OSError:
            continue
    else:
        pytest.skip("Türkçe karakterleri destekleyen test yazı tipi bulunamadı.")

    expected = "Öğrenci ışığı gördü."
    image = Image.new("RGB", (1200, 220), "white")
    ImageDraw.Draw(image).text((40, 60), expected, fill="black", font=font)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    response = send("turkce.png", buffer.getvalue())
    assert response.status_code == 200, response.text
    record = response.json()
    assert record["method"] == "ocr"
    assert record["pages"][0]["text"] == expected


if __name__ == "__main__":
    from pathlib import Path

    folder = Path("test-results")
    folder.mkdir(exist_ok=True)
    (folder / "payda-test.png").write_bytes(png())
    (folder / "payda-test.pdf").write_bytes(mixed_pdf())
