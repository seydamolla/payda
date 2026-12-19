"""Teacher-only answer key, rendered separately from worksheets."""

from .worksheet_template import QuestionBlock, paragraph, render_pdf, styles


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
        label = "Ölçüt" if getattr(question, "kind", None) == "open" else "Yanıt"
        story.append(QuestionBlock([
            paragraph(f"{number}. {question.prompt}", style["question"]),
            paragraph(f"{label} · " + activity.answers[question.id], style["answer"]),
        ]))
    return render_pdf(story, "PAYDA Öğretmen Cevap Anahtarı", teacher=True, preview=preview)
