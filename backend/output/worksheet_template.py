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
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate
from reportlab.platypus.doctemplate import LayoutError


FONT = "PaydaRegular"
BOLD = "PaydaBold"
MARGIN = 42
BODY_HEIGHT = A4[1] - 2 * MARGIN - 12  # Default frame padding.
_FONT_LOCK = Lock()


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


def styles(wide):
    register_fonts()
    base_size = 13 if wide else 11.5
    return {
        "title": ParagraphStyle("Title", fontName=BOLD, fontSize=22,
                                leading=27, spaceAfter=8),
        "subject": ParagraphStyle("Subject", fontName=BOLD, fontSize=11,
                                  leading=15, spaceAfter=5, textColor=colors.HexColor("#454545")),
        "instruction": ParagraphStyle("Instruction", fontName=BOLD, fontSize=base_size,
                                      leading=base_size + 5, spaceAfter=10),
        "body": ParagraphStyle("Body", fontName=FONT, fontSize=base_size,
                               leading=base_size + 5, spaceAfter=13),
        "question": ParagraphStyle("Question", fontName=BOLD, fontSize=base_size,
                                   leading=base_size + 5, spaceAfter=5),
        "hint": ParagraphStyle("Hint", fontName=FONT, fontSize=base_size - 1,
                               leading=base_size + 3, spaceAfter=5, textColor=colors.HexColor("#454545")),
        "answer": ParagraphStyle("Answer", fontName=FONT, fontSize=base_size,
                                 leading=base_size + 5, spaceAfter=13),
    }


def paragraph(value, style):
    """Only plain text may enter the XML-based paragraph formatter."""
    glyphs = pdfmetrics.getFont(style.fontName).face.charWidths
    if any(ord(char) not in glyphs for char in value if char not in "\r\n\t"):
        raise ValueError("Seçilen PDF fontu metindeki bazı karakterleri desteklemiyor.")
    return Paragraph(escape(value).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br/>"), style)


class AnswerArea(Flowable):
    def __init__(self, subject, wide):
        super().__init__()
        normalized = subject.casefold().replace("\u0307", "").strip()
        self.math = normalized in {"matematik", "math", "mathematics"}
        self.height = 66 if wide else 42
        self.spaceAfter = 12

    def wrap(self, available_width, available_height):
        self.width = available_width
        return self.width, self.height

    def draw(self):
        self.canv.setStrokeColor(colors.HexColor("#B0B0B0"))
        self.canv.setLineWidth(0.45)
        if self.math:
            for y in range(0, self.height + 1, 12):
                self.canv.line(0, y, self.width, y)
            for x in range(0, int(self.width) + 1, 12):
                self.canv.line(x, 0, x, self.height // 12 * 12)
            self.canv.line(self.width, 0, self.width, self.height // 12 * 12)
        else:
            for y in range(0, self.height - 12, 21):
                self.canv.line(0, y, self.width, y)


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


def _footer(canvas, document):
    canvas.saveState()
    canvas.setFont(FONT, 9)
    canvas.setFillColor(colors.HexColor("#555555"))
    canvas.drawRightString(A4[0] - MARGIN, 24, str(document.page))
    canvas.restoreState()


def render_pdf(story, title):
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, title=title, author="PAYDA",
                            leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=MARGIN, bottomMargin=MARGIN)
    try:
        doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    except LayoutError as exc:
        raise ValueError("PDF içeriği sayfaya sığdırılamadı.") from exc
    return output.getvalue()
