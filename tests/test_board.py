from io import BytesIO
from types import SimpleNamespace

import pymupdf
import pytest
from pypdf import PdfReader

from backend.output.board_generator import board_content, board_pdf, board_slides


def _activity():
    long_text = " ".join(
        [
            f"Cümle {i}: Okul kütüphanesinde ilk hafta 32 kitap ödünç verildi."
            for i in range(1, 12)
        ]
    )
    return SimpleNamespace(
        title="Kütüphanede iki hafta",
        subject="Matematik",
        instruction="Metni oku ve soruları yanıtla.",
        adapted_text=long_text,
        questions=[
            SimpleNamespace(id="q1", prompt="Hangi hafta daha fazla?", hint="Sayıları yaz."),
            SimpleNamespace(id="q2", prompt="Aradaki farkı açıkla.", hint=None),
        ],
        answers={"q1": "PRIVATE-13 kitap", "q2": "PRIVATE-45-32"},
    )


def test_board_content_unchanged():
    act = _activity()
    result = board_content(act)
    assert set(result.keys()) == {"title", "subject", "instruction", "adapted_text", "questions"}
    assert result["title"] == "Kütüphanede iki hafta"
    assert result["questions"][0] == {"number": 1, "prompt": "Hangi hafta daha fazla?", "hint": "Sayıları yaz."}


def test_board_slides_split_long_text_and_neutral_tasks():
    act = _activity()
    slides = board_slides(act, max_chars=220)
    text_slides = [s for s in slides if s["kind"] == "text"]
    task_slides = [s for s in slides if s["kind"] == "task"]

    assert len(text_slides) >= 2
    for ts in text_slides:
        assert len(ts["body"]) <= 220
        assert ts["body"].rstrip().endswith(".")  # split at sentence boundary
        assert "PRIVATE-" not in ts["body"]

    assert [s["title"] for s in task_slides] == ["Görev 1", "Görev 2"]
    assert [s["number"] for s in task_slides] == [1, 2]
    assert "İpucu: Sayıları yaz." in task_slides[0]["body"]
    assert "PRIVATE-" not in str(slides)


def test_board_pdf_landscape_large_font_and_margins():
    act = _activity()
    act.adapted_text = "Okul kütüphanesinde ilk hafta 32 kitap, ikinci hafta 45 kitap ödünç verildi. çğıöşüÇĞİÖŞÜ"
    slides = board_slides(act)
    data = board_pdf(slides, preview=True)

    reader = PdfReader(BytesIO(data))
    assert len(reader.pages) == len(slides)
    for page in reader.pages:
        assert float(page.mediabox.width) == pytest.approx(841.89, abs=0.5)
        assert float(page.mediabox.height) == pytest.approx(595.28, abs=0.5)
    assert "çğıöşüÇĞİÖŞÜ" in reader.pages[0].extract_text()
    assert "ONAYSIZ" in reader.pages[0].extract_text()

    doc = pymupdf.open(stream=data, filetype="pdf")
    body_fonts = []
    for page in doc:
        w, h = page.rect.width, page.rect.height
        assert len(page.get_fonts(full=True)) > 0
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if not span["text"].strip():
                        continue
                    x0, y0, x1, y1 = span["bbox"]
                    assert x0 >= 29.0, f"Left margin breach: {span['text']!r} x0={x0}"
                    assert x1 <= w - 29.0, f"Right margin breach: {span['text']!r} x1={x1}"
                    assert y0 >= 0 and y1 <= h
                    if "32 kitap" in span["text"]:
                        body_fonts.append(span["size"])
    assert body_fonts and min(body_fonts) >= 28.0
