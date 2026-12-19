"""Shared printable layout and embedded Turkish-capable fonts."""

import os
from io import BytesIO
from pathlib import Path
from threading import Lock
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import BaseDocTemplate, Flowable, Frame, PageTemplate, Paragraph, SimpleDocTemplate
from reportlab.platypus.doctemplate import LayoutError

from .layout import coerce_layout


FONT = "PaydaRegular"
BOLD = "PaydaBold"
MARGIN = 42
TOP = 78
BODY_HEIGHT = A4[1] - TOP - MARGIN - 12  # Default frame padding.
_FONT_LOCK = Lock()

_MATH_SUBJECTS = {"matematik", "math", "mathematics"}
RESPONSE_TYPES = {"short", "open", "calculation", "steps", "drawing"}


def register_fonts():
    with _FONT_LOCK:
        if FONT in pdfmetrics.getRegisteredFontNames() and BOLD in pdfmetrics.getRegisteredFontNames():
            return
        windows_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        candidates = (
            (windows_fonts / "arial.ttf", windows_fonts / "arialbd.ttf"),
            (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
             Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
            (Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
             Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")),
        )
        for regular_path, bold_path in candidates:
            if regular_path.is_file() and bold_path.is_file():
                pdfmetrics.registerFont(TTFont(FONT, str(regular_path)))
                pdfmetrics.registerFont(TTFont(BOLD, str(bold_path)))
                return
        raise ValueError("PDF oluşturmak için Türkçe destekleyen Arial veya DejaVu Sans fontu gerekli.")


def _normalize_subject(subject: str) -> str:
    return subject.casefold().replace("\u0307", "").strip()


def resolve_response_type(question, subject: str, response_type: str | None = None) -> str:
    explicit = response_type if response_type is not None else getattr(question, "response_type", None)
    if explicit is not None:
        if explicit not in RESPONSE_TYPES:
            raise ValueError("Geçersiz yanıt alanı türü.")
        return explicit
    if getattr(question, "kind", None) == "open":
        return "open"
    if _normalize_subject(subject) in _MATH_SUBJECTS:
        return "calculation"
    return "short"


def styles(wide):
    register_fonts()
    layout = coerce_layout(wide)
    base_size = layout.font_size
    body_leading = round(base_size * layout.line_spacing, 1)
    tight_leading = round(base_size * max(1.3, layout.line_spacing * 0.95), 1)
    title_size = 22 if base_size <= 13 else round(base_size + 9, 1)
    subject_size = max(11, round(base_size * 0.85, 1)) if base_size > 13 else 11
    hint_size = max(9.5, base_size - 1)
    return {
        "title": ParagraphStyle("Title", fontName=BOLD, fontSize=title_size,
                                leading=round(title_size * 1.25, 1), spaceAfter=12,
                                textColor=colors.HexColor("#163949")),
        "subject": ParagraphStyle("Subject", fontName=BOLD, fontSize=subject_size,
                                  leading=round(subject_size * 1.35, 1), spaceAfter=5,
                                  textColor=colors.HexColor("#00685E")),
        "instruction": ParagraphStyle("Instruction", fontName=BOLD, fontSize=base_size,
                                      leading=tight_leading, spaceAfter=18, leftIndent=9, rightIndent=9,
                                      borderPadding=8, backColor=colors.HexColor("#E9F4F0")),
        "body": ParagraphStyle("Body", fontName=FONT, fontSize=base_size,
                               leading=body_leading, spaceAfter=20),
        "question": ParagraphStyle("Question", fontName=BOLD, fontSize=base_size,
                                   leading=tight_leading, spaceAfter=5),
        "hint": ParagraphStyle("Hint", fontName=FONT, fontSize=hint_size,
                               leading=round(hint_size * max(1.25, layout.line_spacing * 0.9), 1),
                               spaceAfter=5, textColor=colors.HexColor("#454545")),
        "answer": ParagraphStyle("Answer", fontName=FONT, fontSize=base_size,
                                 leading=tight_leading, spaceAfter=13),
        "label": ParagraphStyle("Label", fontName=BOLD, fontSize=max(9.5, base_size - 1.5),
                                leading=round(max(9.5, base_size - 1.5) * 1.3, 1), spaceAfter=3,
                                textColor=colors.HexColor("#00685E")),
        "table_head": ParagraphStyle("TableHead", fontName=BOLD, fontSize=10,
                                     leading=13, textColor=colors.HexColor("#163949")),
        "table_cell": ParagraphStyle("TableCell", fontName=FONT, fontSize=10,
                                     leading=13.5, textColor=colors.HexColor("#1F2933")),
    }


def paragraph(value, style):
    """Only plain text may enter the XML-based paragraph formatter."""
    glyphs = pdfmetrics.getFont(style.fontName).face.charWidths
    if any(ord(char) not in glyphs for char in value if char not in "\r\n\t"):
        raise ValueError("Seçilen PDF fontu metindeki bazı karakterleri desteklemiyor.")
    return Paragraph(escape(value).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br/>"), style)


class AnswerArea(Flowable):
    def __init__(self, subject, wide, response_type=None):
        super().__init__()
        register_fonts()
        layout = coerce_layout(wide)
        self.layout = layout
        if response_type is not None:
            if response_type not in RESPONSE_TYPES:
                raise ValueError("Geçersiz yanıt alanı türü.")
            self.response_type = response_type
        else:
            self.response_type = "calculation" if _normalize_subject(subject) in _MATH_SUBJECTS else "short"
        self.math = self.response_type == "calculation"
        self.line_gap = max(20, round(layout.font_size * layout.line_spacing * 1.05))
        if self.response_type == "short":
            self.line_count = layout.answer_lines
            self.height = self.line_count * self.line_gap
        elif self.response_type == "open":
            self.line_count = layout.answer_lines + 2
            self.label_height = 16
            self.height = self.label_height + self.line_count * self.line_gap
        elif self.response_type == "calculation":
            raw_height = max(60, layout.answer_lines * self.line_gap)
            self.height = ((raw_height + 11) // 12) * 12
        elif self.response_type == "steps":
            self.line_count = layout.answer_lines
            self.row_height = max(24, self.line_gap)
            self.height = self.line_count * self.row_height
        else:  # drawing
            self.height = max(90, layout.answer_lines * self.line_gap)
        self.spaceAfter = 12

    def wrap(self, available_width, available_height):
        self.width = available_width
        return self.width, self.height

    def draw(self):
        self.canv.saveState()
        self.canv.setStrokeColor(colors.HexColor("#B0B0B0"))
        self.canv.setLineWidth(0.45)
        if self.response_type == "calculation":
            for y in range(0, self.height + 1, 12):
                self.canv.line(0, y, self.width, y)
            for x in range(0, int(self.width) + 1, 12):
                self.canv.line(x, 0, x, self.height // 12 * 12)
            self.canv.line(self.width, 0, self.width, self.height // 12 * 12)
        elif self.response_type == "open":
            self.canv.setFillColor(colors.HexColor("#455A64"))
            self.canv.setFont(FONT, 9.5)
            self.canv.drawString(0, self.height - 11, "Gerekçeni yaz")
            for idx in range(self.line_count):
                y = idx * self.line_gap
                self.canv.line(0, y, self.width, y)
        elif self.response_type == "steps":
            self.canv.setFillColor(colors.HexColor("#455A64"))
            self.canv.setFont(FONT, 9.5)
            obs_x = self.width * 0.48
            for idx in range(self.line_count):
                number = idx + 1
                y = (self.line_count - number) * self.row_height
                self.canv.drawString(0, y + 5, f"{number}.")
                self.canv.line(18, y + 2, obs_x - 10, y + 2)
                self.canv.drawString(obs_x, y + 5, "Gözlem:")
                self.canv.line(obs_x + 42, y + 2, self.width, y + 2)
        elif self.response_type == "drawing":
            self.canv.setStrokeColor(colors.HexColor("#8DA8AA"))
            self.canv.setLineWidth(0.8)
            self.canv.rect(0, 0, self.width, self.height, stroke=1, fill=0)
        else:  # short
            for idx in range(self.line_count):
                y = idx * self.line_gap
                self.canv.line(0, y, self.width, y)
        self.canv.restoreState()


class QuestionBlock(Flowable):
    """An indivisible group of question, optional hint and writing area."""

    def __init__(self, flowables):
        super().__init__()
        self.flowables = flowables

    def wrap(self, available_width, available_height):
        self.width = available_width
        self.parts = []
        self.height = 0
        for item in self.flowables:
            _, height = item.wrap(available_width, BODY_HEIGHT)
            self.parts.append((item, height))
            self.height += height + item.getSpaceBefore() + item.getSpaceAfter()
        if self.height > BODY_HEIGHT:
            raise ValueError("Soru, ipucu ve yanıt alanı tek sayfaya sığmıyor. Soruyu kısaltın.")
        return self.width, self.height

    def draw(self):
        y = self.height
        for item, height in self.parts:
            y -= item.getSpaceBefore() + height
            item.drawOn(self.canv, 0, y)
            y -= item.getSpaceAfter()


def _draw_chrome(canvas, document, *, teacher=False, preview=False, header=True):
    canvas.saveState()
    left, right, top = 48, A4[0] - 48, A4[1] - 49
    canvas.setFillColor(colors.HexColor("#00685E"))
    canvas.setFont(BOLD, 15)
    canvas.drawString(left, top, "PAYDA")
    canvas.setFillColor(colors.HexColor("#163949"))
    canvas.setFont(FONT, 10)
    if teacher:
        canvas.drawRightString(right, top, "Öğretmene özel")
    elif header:
        canvas.drawRightString(
            right,
            top,
            "Ad soyad  ............................................       Tarih  .... / .... / ........",
        )
    canvas.setStrokeColor(colors.HexColor("#8DA8AA"))
    canvas.line(left, top - 13, right, top - 13)
    canvas.line(left, 44, right, 44)
    canvas.setFont(FONT, 9)
    canvas.drawRightString(right, 33, f"Sayfa  {document.page}")
    if preview:
        canvas.setFillColor(colors.HexColor("#9B3616"))
        canvas.setFont(BOLD, 10)
        canvas.drawString(left, 33, "ONAYSIZ  /  Quality Lab önizlemesi")
    canvas.restoreState()


class PaydaCanvas(Canvas):
    """Canvas initialized with the embedded Turkish font to avoid unused Helvetica."""

    def __init__(self, *args, **kwargs):
        if not kwargs.get("initialFontName"):
            kwargs["initialFontName"] = FONT
        if not kwargs.get("initialFontSize"):
            kwargs["initialFontSize"] = 11
        super().__init__(*args, **kwargs)


def render_pdf_with_pages(story, title, *, teacher=False, preview=False, header=True,
                          mixed_headers=False) -> tuple[bytes, int]:
    register_fonts()
    output = BytesIO()
    if mixed_headers:
        doc = BaseDocTemplate(
            output,
            pagesize=A4,
            title=title,
            author="PAYDA",
            leftMargin=MARGIN,
            rightMargin=MARGIN,
            topMargin=TOP,
            bottomMargin=MARGIN,
        )
        frame_w = A4[0] - 2 * MARGIN
        frame_h = A4[1] - TOP - MARGIN
        doc.addPageTemplates([
            PageTemplate(
                id="header_on",
                frames=[Frame(MARGIN, MARGIN, frame_w, frame_h, id="body_on")],
                onPage=lambda c, d: _draw_chrome(c, d, teacher=teacher, preview=preview, header=True),
            ),
            PageTemplate(
                id="header_off",
                frames=[Frame(MARGIN, MARGIN, frame_w, frame_h, id="body_off")],
                onPage=lambda c, d: _draw_chrome(c, d, teacher=teacher, preview=preview, header=False),
            ),
        ])
        try:
            doc.build(story, canvasmaker=PaydaCanvas)
        except LayoutError as exc:
            raise ValueError("PDF içeriği sayfaya sığdırılamadı.") from exc
        return output.getvalue(), doc.page

    def page(canvas, document):
        _draw_chrome(canvas, document, teacher=teacher, preview=preview, header=header)

    doc = SimpleDocTemplate(
        output,
        pagesize=A4,
        title=title,
        author="PAYDA",
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=TOP,
        bottomMargin=MARGIN,
    )
    try:
        doc.build(story, onFirstPage=page, onLaterPages=page, canvasmaker=PaydaCanvas)
    except LayoutError as exc:
        raise ValueError("PDF içeriği sayfaya sığdırılamadı.") from exc
    return output.getvalue(), doc.page


def render_pdf(story, title, *, teacher=False, preview=False, header=True):
    data, _ = render_pdf_with_pages(story, title, teacher=teacher, preview=preview, header=header)
    return data
