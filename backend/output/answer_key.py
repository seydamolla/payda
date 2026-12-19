"""Teacher-only answer key, rendered separately from worksheets."""

from .worksheet_template import paragraph, render_pdf, styles


def answer_key_pdf(activity):
    style = styles(wide=False)
    story = [
        paragraph("Öğretmen cevap anahtarı", style["title"]),
        paragraph(activity.subject, style["subject"]),
        paragraph(activity.title, style["instruction"]),
    ]
    for number, question in enumerate(activity.questions, 1):
        story.append(paragraph(f"{number}. {question.prompt}", style["question"]))
        if question.id not in activity.answers:
            raise ValueError("Sorunun cevap anahtarı eksik.")
        story.append(paragraph(activity.answers[question.id], style["answer"]))
    return render_pdf(story, "PAYDA Öğretmen Cevap Anahtarı")
