"""Teacher-only answer key, rendered separately from worksheets."""

from reportlab.lib import colors
from reportlab.platypus import Spacer, Table, TableStyle

from .worksheet_template import A4, FONT, MARGIN, QuestionBlock, paragraph, render_pdf, styles


def normalize_key_entry(value) -> dict:
    """Normalize a string or structured teacher key dict."""
    if isinstance(value, str):
        if not value.strip():
            raise ValueError("Cevap anahtarı metni boş olamaz.")
        return {"answer": value, "check": None, "accept": None, "rubric": None}
    if isinstance(value, dict):
        answer = value.get("answer")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Cevap anahtarındaki 'answer' alanı boş olmayan bir metin olmalı.")
        check = value.get("check")
        if check is not None and not isinstance(check, str):
            raise ValueError("Cevap anahtarındaki 'check' alanı metin olmalı.")
        accept = value.get("accept")
        if accept is not None and not isinstance(accept, str):
            raise ValueError("Cevap anahtarındaki 'accept' alanı metin olmalı.")
        rubric = value.get("rubric")
        if rubric is not None:
            if not isinstance(rubric, list):
                raise ValueError("Rubrik bir liste olmalı.")
            validated = []
            for item in rubric:
                if (
                    not isinstance(item, dict)
                    or not isinstance(item.get("criterion"), str)
                    or not item["criterion"].strip()
                    or type(item.get("points")) is not int
                    or item["points"] < 0
                ):
                    raise ValueError("Rubrik öğeleri geçerli ölçüt ve negatif olmayan tam puan içermeli.")
                validated.append({"criterion": item["criterion"], "points": item["points"]})
            rubric = validated
        return {"answer": answer, "check": check, "accept": accept, "rubric": rubric}
    raise ValueError("Cevap anahtarı metin veya sözlük olmalı.")


def build_rubric_table(rubric: list[dict], style):
    """Build a ReportLab Table showing rubric criteria, points, and 'Toplam N puan'."""
    total = sum(item["points"] for item in rubric)
    rows = [[paragraph("Ölçüt", style["table_head"]), paragraph("Puan", style["table_head"])]]
    for item in rubric:
        rows.append([
            paragraph(item["criterion"], style["table_cell"]),
            paragraph(f"{item['points']} puan", style["table_cell"]),
        ])
    rows.append([
        paragraph("Değerlendirme toplamı", style["table_head"]),
        paragraph(f"Toplam {total} puan", style["table_head"]),
    ])
    usable_width = A4[0] - 2 * MARGIN
    table = Table(rows, colWidths=[usable_width * 0.72, usable_width * 0.28], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E9F4F0")),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F2F6F7")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#8DA8AA")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def answer_key_pdf(activity, *, preview=False):
    style = styles(wide=False)
    story = [
        paragraph("Öğretmen cevap anahtarı", style["title"]),
        paragraph(activity.subject, style["subject"]),
        paragraph(activity.title, style["instruction"]),
    ]
    for number, question in enumerate(activity.questions, 1):
        if question.id not in activity.answers:
            raise ValueError("Sorunun cevap anahtarı eksik.")
        entry = normalize_key_entry(activity.answers[question.id])
        label = "Ölçüt" if getattr(question, "kind", None) == "open" else "Yanıt"
        parts = [
            paragraph(f"{number}. {question.prompt}", style["question"]),
            paragraph(f"{label} · " + entry["answer"], style["answer"]),
        ]
        if entry["check"]:
            parts.append(paragraph(f"Kontrol: {entry['check']}", style["hint"]))
        if entry["accept"]:
            parts.append(paragraph(f"Kabul notu: {entry['accept']}", style["hint"]))
        if entry["rubric"]:
            parts.append(Spacer(1, 4))
            parts.append(build_rubric_table(entry["rubric"], style))
            parts.append(Spacer(1, 10))
        story.append(QuestionBlock(parts))
    return render_pdf(story, "PAYDA Öğretmen Cevap Anahtarı", teacher=True, preview=preview)
