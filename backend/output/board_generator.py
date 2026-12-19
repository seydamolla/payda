"""Explicit student-facing board projection and landscape board PDF slides."""

from io import BytesIO
import re
from types import SimpleNamespace

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, SimpleDocTemplate
from reportlab.platypus.doctemplate import LayoutError

from .worksheet_template import BOLD, FONT, PaydaCanvas, paragraph, register_fonts


def board_content(activity):
    return {
        "title": activity.title,
        "subject": activity.subject,
        "instruction": activity.instruction,
        "adapted_text": activity.adapted_text,
        "questions": [
            {"number": number, "prompt": question.prompt, "hint": question.hint}
            for number, question in enumerate(activity.questions, 1)
        ],
    }


def _split_long_sentence(sentence: str, max_chars: int) -> list[str]:
    words = sentence.split()
    chunks = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip() if current else word
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            if len(word) <= max_chars:
                current = word
            else:
                for idx in range(0, len(word), max_chars):
                    part = word[idx:idx + max_chars]
                    if len(part) == max_chars:
                        chunks.append(part)
                        current = ""
                    else:
                        current = part
    if current:
        chunks.append(current)
    return chunks


def _split_text(text: str, max_chars: int = 420) -> list[str]:
    cleaned = re.sub(r"[ \t]+", " ", text.strip())
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    sentences = []
    for block in re.split(r"\n+", cleaned):
        block = block.strip()
        if not block:
            continue
        sentences.extend(re.split(r"(?<=[.!?…])\s+", block))

    chunks = []
    current = ""
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_split_long_sentence(sentence, max_chars))
            continue
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)
    return chunks


def _extract_activity(activity_or_job, *, variant_id=None, header=None):
    if isinstance(activity_or_job, dict) and "variants" in activity_or_job:
        if not variant_id:
            raise ValueError("İş nesnesinden tahta slaytı üretmek için variant_id gerekli.")
        variant = next((v for v in activity_or_job["variants"] if v.get("id") == variant_id), None)
        if variant is None:
            raise ValueError("Varyant bulunamadı.")
        hdr = header or {}
        title = hdr.get("title") or variant.get("title") or "Etkinlik"
        subject = hdr.get("subject") or variant.get("subject") or "Etkinlik"
        instruction = (
            variant.get("instruction")
            if variant.get("instruction") is not None
            else hdr.get("instruction", "")
        )
        adapted_text = (
            variant.get("adapted_text")
            if variant.get("adapted_text") is not None
            else hdr.get("adapted_text", "")
        )
        questions = [
            SimpleNamespace(prompt=item["prompt"], hint=item.get("hint"))
            for item in variant.get("items", ())
        ]
        return SimpleNamespace(
            title=title,
            subject=subject,
            instruction=instruction,
            adapted_text=adapted_text,
            questions=questions,
        )
    if isinstance(activity_or_job, dict):
        return SimpleNamespace(
            title=activity_or_job["title"],
            subject=activity_or_job.get("subject", ""),
            instruction=activity_or_job.get("instruction", ""),
            adapted_text=activity_or_job.get("adapted_text", ""),
            questions=[
                SimpleNamespace(
                    prompt=q["prompt"] if isinstance(q, dict) else q.prompt,
                    hint=q.get("hint") if isinstance(q, dict) else getattr(q, "hint", None),
                )
                for q in activity_or_job.get("questions", ())
            ],
        )
    return activity_or_job


def board_slides(activity_or_job, *, variant_id=None, header=None, max_chars=420) -> list[dict]:
    """Build neutral classroom board slides with no teacher keys or variant labels."""
    if type(max_chars) is not int or max_chars < 40:
        raise ValueError("Slayt karakter sınırı en az 40 olan bir tam sayı olmalı.")
    activity = _extract_activity(activity_or_job, variant_id=variant_id, header=header)
    slides = []
    for chunk in _split_text(getattr(activity, "adapted_text", "") or "", max_chars):
        slides.append({
            "title": activity.title,
            "kind": "text",
            "body": chunk,
        })
    for number, question in enumerate(getattr(activity, "questions", ()), 1):
        prompt = question.prompt
        hint = getattr(question, "hint", None)
        body = f"{prompt}\n\nİpucu: {hint}" if hint else prompt
        slides.append({
            "title": f"Görev {number}",
            "kind": "task",
            "body": body,
            "number": number,
        })
    if not slides:
        raise ValueError("Tahta slaytı oluşturulacak içerik bulunamadı.")
    return slides


def board_pdf(slides, *, preview=False) -> bytes:
    """Render high-contrast landscape A4 classroom board slides (>= 28pt body)."""
    if not slides:
        raise ValueError("Tahta slayt listesi boş olamaz.")
    register_fonts()
    page_w, page_h = landscape(A4)
    margin_x = 48
    margin_top = 92
    margin_bottom = 56
    total = len(slides)

    title_style = ParagraphStyle(
        "BoardTitle",
        fontName=BOLD,
        fontSize=32,
        leading=38,
        spaceAfter=18,
        textColor=colors.HexColor("#00594F"),
    )
    body_style = ParagraphStyle(
        "BoardBody",
        fontName=FONT,
        fontSize=28,
        leading=36,
        spaceAfter=12,
        textColor=colors.HexColor("#0F2936"),
    )

    story = []
    for index, slide in enumerate(slides):
        if index > 0:
            story.append(PageBreak())
        story.append(paragraph(str(slide.get("title", "")), title_style))
        story.append(paragraph(str(slide.get("body", "")), body_style))

    def draw_page(canvas, document):
        canvas.saveState()
        left, right = 48, page_w - 48
        top = page_h - 46
        canvas.setFillColor(colors.HexColor("#00685E"))
        canvas.setFont(BOLD, 16)
        canvas.drawString(left, top, "PAYDA")
        canvas.setFillColor(colors.HexColor("#163949"))
        canvas.setFont(BOLD, 14)
        canvas.drawRightString(right, top, f"Slayt {document.page} / {total}")
        canvas.setStrokeColor(colors.HexColor("#8DA8AA"))
        canvas.setLineWidth(1.0)
        canvas.line(left, top - 14, right, top - 14)
        canvas.line(left, 44, right, 44)
        if preview:
            canvas.setFillColor(colors.HexColor("#9B3616"))
            canvas.setFont(BOLD, 11)
            canvas.drawString(left, 33, "ONAYSIZ  /  Quality Lab önizlemesi")
        canvas.restoreState()

    output = BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=(page_w, page_h),
        title="PAYDA Tahta Sunumu",
        author="PAYDA",
        leftMargin=margin_x,
        rightMargin=margin_x,
        topMargin=margin_top,
        bottomMargin=margin_bottom,
    )
    try:
        doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page, canvasmaker=PaydaCanvas)
    except LayoutError as exc:
        raise ValueError("Tahta slaytı sayfaya sığdırılamadı. max_chars değerini küçültün.") from exc
    return output.getvalue()
