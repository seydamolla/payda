"""Student worksheet PDFs. Only student-facing fields are read."""

from reportlab.platypus import PageBreak

from .worksheet_template import AnswerArea, QuestionBlock, paragraph, render_pdf, styles


def _worksheet_story(activity, wide):
    style = styles(wide)
    story = [
        paragraph(activity.subject, style["subject"]),
        paragraph(activity.title, style["title"]),
        paragraph(activity.instruction, style["instruction"]),
        paragraph(activity.adapted_text, style["body"]),
    ]
    for number, question in enumerate(activity.questions, 1):
        question_parts = [paragraph(f"{number}. {question.prompt}", style["question"])]
        if question.hint:
            question_parts.append(paragraph(f"İpucu: {question.hint}", style["hint"]))
        question_parts.append(AnswerArea(activity.subject, wide))
        story.append(QuestionBlock(question_parts))
    return story


def worksheet_batch(items, *, preview=False):
    """Render ordered (activity, copies, wide) tuples, each copy on a new page."""
    story = []
    for activity, copies, wide in items:
        if type(copies) is not int or copies < 1:
            raise ValueError("Kopya sayısı pozitif bir tam sayı olmalı.")
        for _ in range(copies):
            if story:
                story.append(PageBreak())
            story.extend(_worksheet_story(activity, wide))
    if not story:
        raise ValueError("Baskı paketi boş olamaz.")
    return render_pdf(story, "PAYDA Etkinlik", preview=preview)


def worksheet_pdf(activity, copies=1, wide=True, *, preview=False):
    return worksheet_batch([(activity, copies, wide)], preview=preview)
