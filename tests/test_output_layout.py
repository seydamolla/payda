from io import BytesIO
from types import SimpleNamespace

import pymupdf
import pytest
from pypdf import PdfReader

from backend.output.layout import Layout
from backend.output.pdf_generator import worksheet_pdf
from backend.output.print_plan import measure_pages, plan_summary
from backend.output.worksheet_template import AnswerArea, styles


def _activity(
    title="Öyküyü anlayalım",
    subject="Türkçe",
    adapted_text="Çağrı, ışığı söndürdü. Güneş doğmuştu. çğıöşüÇĞİÖŞÜ",
    questions=None,
):
    if questions is None:
        questions = [
            SimpleNamespace(prompt="Çağrı ne yaptı?", hint="İlk cümleye dön."),
        ]
    return SimpleNamespace(
        title=title,
        subject=subject,
        instruction="Metni dikkatle okuyunuz.",
        adapted_text=adapted_text,
        questions=questions,
    )


def _line_counts(pdf_bytes):
    ops = PdfReader(BytesIO(pdf_bytes)).pages[0].get_contents().operations
    horizontal = vertical = 0
    for (start, op), (end, next_op) in zip(ops, ops[1:]):
        if op == b"m" and next_op == b"l":
            horizontal += start[1] == end[1]
            vertical += start[0] == end[0]
    return horizontal, vertical


def _rect_count(pdf_bytes):
    ops = PdfReader(BytesIO(pdf_bytes)).pages[0].get_contents().operations
    return sum(1 for _, op in ops if op == b"re")


def _assert_spans_in_margins(pdf_bytes, margin=30.0):
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    for page in doc:
        w, h = page.rect.width, page.rect.height
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if not span["text"].strip():
                        continue
                    x0, y0, x1, y1 = span["bbox"]
                    assert x0 >= margin - 1.0, f"Left overflow: {span['text']!r} x0={x0}"
                    assert x1 <= w - margin + 1.0, f"Right overflow: {span['text']!r} x1={x1} w={w}"
                    assert y0 >= 0 and y1 <= h


class TestLayoutValidation:
    def test_defaults_and_frozen(self):
        layout = Layout()
        assert layout.font_size == 11.5
        assert layout.line_spacing == 1.5
        assert layout.answer_lines == 3
        assert layout.header is True
        with pytest.raises(AttributeError):
            layout.font_size = 12  # type: ignore[misc]

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"font_size": 9.9},
            {"font_size": 18.1},
            {"font_size": True},
            {"font_size": "12"},
            {"line_spacing": 1.19},
            {"line_spacing": 2.01},
            {"line_spacing": False},
            {"answer_lines": 0},
            {"answer_lines": 13},
            {"answer_lines": 3.5},
            {"answer_lines": True},
            {"header": 1},
            {"header": "evet"},
        ],
    )
    def test_invalid_layout_raises_turkish_value_error(self, kwargs):
        with pytest.raises(ValueError):
            Layout(**kwargs)

    def test_from_supports_wide_spacing(self):
        wide = Layout.from_supports(["wide_spacing"])
        assert wide == Layout(font_size=13, line_spacing=1.8, answer_lines=5, header=True)
        normal = Layout.from_supports([])
        assert normal == Layout()


class TestStylesAndResponseTypes:
    def test_styles_accept_bool_or_layout(self):
        s_false = styles(False)
        s_true = styles(True)
        s_layout = styles(Layout(font_size=16, line_spacing=1.8, answer_lines=4))
        assert s_true["body"].fontSize > s_false["body"].fontSize
        assert s_layout["body"].fontSize == 16
        assert s_layout["body"].leading == pytest.approx(16 * 1.8, abs=0.5)

    def test_answer_area_accepts_bool_or_layout(self):
        area = AnswerArea("Türkçe", Layout(answer_lines=6))
        w, h = area.wrap(400, 500)
        assert w == 400 and h > 0

    def test_all_response_types_render(self):
        for rtype in ("short", "open", "calculation", "steps", "drawing"):
            q = SimpleNamespace(prompt=f"{rtype} sorusu", hint=None, response_type=rtype)
            data = worksheet_pdf(_activity(subject="Fen Bilimleri", questions=[q]), wide=Layout(answer_lines=4))
            reader = PdfReader(BytesIO(data))
            text = reader.pages[0].extract_text()
            assert f"{rtype} sorusu" in text
            _assert_spans_in_margins(data)
            horiz, vert = _line_counts(data)
            if rtype == "short":
                assert horiz >= 4
                assert vert == 0
            elif rtype == "open":
                assert "Gerekçeni yaz" in text
                assert horiz >= 6
                assert vert == 0
            elif rtype == "calculation":
                assert horiz > 0 and vert > 0
            elif rtype == "steps":
                for i in range(1, 5):
                    assert f"{i}." in text
                assert "Gözlem:" in text
            elif rtype == "drawing":
                assert _rect_count(data) >= 1

    def test_open_kind_fallback_and_math_subject_fallback(self):
        q_open = SimpleNamespace(prompt="Açık uçlu soru", hint=None, kind="open")
        data_open = worksheet_pdf(_activity(subject="Türkçe", questions=[q_open]), wide=False)
        assert "Gerekçeni yaz" in PdfReader(BytesIO(data_open)).pages[0].extract_text()

        q_short = SimpleNamespace(prompt="Sayı sorusu", hint=None)
        data_math = worksheet_pdf(_activity(subject="MATEMATİK", questions=[q_short]), wide=False)
        horiz, vert = _line_counts(data_math)
        assert horiz > 0 and vert > 0

    def test_header_false_omits_student_name_date_line(self):
        no_header = Layout(header=False)
        data = worksheet_pdf(_activity(), wide=no_header)
        text = PdfReader(BytesIO(data)).pages[0].extract_text()
        assert "Ad soyad" not in text
        assert "Tarih" not in text
        assert "PAYDA" in text

    def test_font_size_16_yields_more_pages_than_11_5(self):
        long_text = " ".join(["Okul kütüphanesinde düzenli okuma alışkanlığı gelişir."] * 10)
        qs = [SimpleNamespace(prompt=f"Soru {i}: Metni kendi cümlelerinle açıkla.", hint="Ana fikri bul.") for i in range(1, 5)]
        act = _activity(adapted_text=long_text, questions=qs)
        p_small = measure_pages(act, Layout(font_size=11.5, line_spacing=1.5, answer_lines=3))
        p_large = measure_pages(act, Layout(font_size=16, line_spacing=1.5, answer_lines=3))
        assert p_large > p_small
        assert p_small == len(PdfReader(BytesIO(worksheet_pdf(act, wide=Layout(font_size=11.5)))).pages)
        assert p_large == len(PdfReader(BytesIO(worksheet_pdf(act, wide=Layout(font_size=16)))).pages)

    def test_turkish_glyphs_and_embedded_fonts(self):
        act = _activity()
        data = worksheet_pdf(act, wide=Layout())
        reader = PdfReader(BytesIO(data))
        page = reader.pages[0]
        assert float(page.mediabox.width) == pytest.approx(595.28, abs=0.5)
        assert float(page.mediabox.height) == pytest.approx(841.89, abs=0.5)
        assert "çğıöşüÇĞİÖŞÜ" in page.extract_text()
        _assert_spans_in_margins(data)
        doc = pymupdf.open(stream=data, filetype="pdf")
        fonts = doc[0].get_fonts(full=True)
        assert len(fonts) > 0
        assert all(f[3] for f in fonts)  # basefont present and embedded subset


class TestPrintPlan:
    def test_guide_example_18x1_plus_6x2(self):
        single = plan_summary([("A", 1, 18), ("B", 2, 6)], duplex=False)
        assert single["total_pages"] == 30
        assert single["sheets"] == 30
        assert single["duplex"] is False
        assert single["entries"][0] == {"label": "A", "copies": 18, "pages_per_copy": 1, "pages": 18}
        assert single["entries"][1] == {"label": "B", "copies": 6, "pages_per_copy": 2, "pages": 12}

        duplex = plan_summary([("A", 1, 18), ("B", 2, 6)], duplex=True)
        assert duplex["total_pages"] == 30
        assert duplex["sheets"] == 24
        assert duplex["duplex"] is True

    def test_duplex_odd_multipage(self):
        res = plan_summary([("C", 3, 5)], duplex=True)
        assert res["total_pages"] == 15
        assert res["sheets"] == 10  # ceil(3/2)*5 = 2*5

    def test_invalid_plan_summary_inputs(self):
        with pytest.raises(ValueError):
            plan_summary([])
        with pytest.raises(ValueError):
            plan_summary([("A", 0, 1)])
        with pytest.raises(ValueError):
            plan_summary([("A", 1, True)])
