"""Explicit student-facing board projection with no private teacher fields."""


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
