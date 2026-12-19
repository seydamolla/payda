"""Student worksheet PDFs. Only student-facing fields are read."""

import re

from reportlab.platypus import NextPageTemplate, PageBreak

from .layout import coerce_layout
from .worksheet_template import (
    AnswerArea,
    QuestionBlock,
    paragraph,
    render_pdf_with_pages,
    resolve_response_type,
    styles,
)


def _worksheet_story(activity, wide_or_layout):
    layout = coerce_layout(wide_or_layout)
    style = styles(layout)
    story = [
        paragraph(activity.subject, style["subject"]),
        paragraph(activity.title, style["title"]),
        paragraph(activity.instruction, style["instruction"]),
        paragraph(activity.adapted_text, style["body"]),
    ]
    for number, question in enumerate(activity.questions, 1):
        prompt_text = (
            question.prompt
            if re.match(rf"^\s*{number}\.\s+", question.prompt)
            else f"{number}. {question.prompt}"
        )
        question_parts = [paragraph(prompt_text, style["question"])]
        if question.hint:
            question_parts.append(paragraph(f"İpucu: {question.hint}", style["hint"]))
        rtype = resolve_response_type(question, activity.subject)
        question_parts.append(AnswerArea(activity.subject, layout, response_type=rtype))
        story.append(QuestionBlock(question_parts))
    return story


def worksheet_batch(items, *, preview=False):
    """Render ordered (activity, copies, wide_or_layout) tuples, each copy on a new page."""
    if not items:
        raise ValueError("Baskı paketi boş olamaz.")

    normalized = []
    for activity, copies, wide_or_layout in items:
        if type(copies) is not int or copies < 1:
            raise ValueError("Kopya sayısı pozitif bir tam sayı olmalı.")
        layout = coerce_layout(wide_or_layout)
        normalized.append((activity, copies, layout))

    header_flags = {layout.header for _, _, layout in normalized}
    mixed_headers = len(header_flags) > 1
    first_header = normalized[0][2].header

    story = []
    if mixed_headers:
        story.append(NextPageTemplate("header_on" if first_header else "header_off"))

    for activity, copies, layout in normalized:
        tpl_id = "header_on" if layout.header else "header_off"
        for _ in range(copies):
            if any(not isinstance(item, NextPageTemplate) for item in story):
                if mixed_headers:
                    story.append(NextPageTemplate(tpl_id))
                story.append(PageBreak())
            elif mixed_headers:
                story[-1] = NextPageTemplate(tpl_id)
            story.extend(_worksheet_story(activity, layout))

    data, _ = render_pdf_with_pages(
        story,
        "PAYDA Etkinlik",
        preview=preview,
        header=first_header,
        mixed_headers=mixed_headers,
    )
    return data


def worksheet_pdf(activity, copies=1, wide=True, *, preview=False):
    return worksheet_batch([(activity, copies, wide)], preview=preview)
