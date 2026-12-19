"""Workshop validation shared by generation, teacher edits and publication."""

from .grounding import relevant
from .workshop_math import leaks_answer, math_issues
from .workshop_pedagogy import pedagogical_issues

STEPS = ("initial", "plain", "probe", "transfer")


def lesson_issues(lesson, *, similarity=None, similarity_threshold=.94):
    """Only uncertain findings can be acknowledged by the teacher."""
    for step in STEPS:
        question = getattr(lesson, step)
        if question is None:
            continue
        for message in math_issues(question):
            yield step, "blocking", message
        if step != "transfer" and leaks_answer(question.explanation, lesson.transfer.correct):
            yield step, "blocking", "Açıklama yeni uygulama sorusunun yanıtını içeriyor."
        for tag in question.wrong_tags or ():
            hint = lesson.misconceptions[tag].hint
            if hint and any(leaks_answer(hint, key) for key in (question.correct, lesson.transfer.correct)):
                yield step, "blocking", f"{tag} için ipucu yanıtı açıklıyor. İpucunu değiştirin veya kaldırın."
    for field in ("foundation", "strategy", "reading"):
        text = getattr(lesson, field)
        if text and leaks_answer(text, lesson.transfer.correct):
            yield "transfer", "blocking", f"{field} desteği yeni sorunun yanıtını açıklıyor."
    yield from pedagogical_issues(lesson, similarity=similarity, similarity_threshold=similarity_threshold)


def source_error(lesson, blocks, *, price_pair=None):
    """Check every quote against trusted blocks in the publication transaction."""
    for step in STEPS:
        question = getattr(lesson, step)
        if question is None:
            continue
        refs = question.source_refs
        if step == "plain" and refs is None:
            refs = lesson.initial.source_refs
        if not refs:
            return f"{step} için kaynak kanıtı eksik."
        seen = set()
        for ref in refs:
            text = blocks.get(ref.block_id)
            if not text or ref.excerpt not in text:
                return f"{step} için kaynak bloğu veya birebir alıntı doğrulanamadı."
            if (ref.block_id, ref.excerpt) in seen:
                return f"{step} için aynı kaynak alıntısı tekrarlanmış."
            seen.add((ref.block_id, ref.excerpt))
            if price_pair is not None:
                # The exact amount AND rate can be sufficient evidence for a
                # verified arithmetic question without shared subject words.
                matches = price_pair(question, ref.excerpt)
                if matches is not None:
                    if not matches:
                        return f"{step} için alıntıdaki tutar ve yüzde eşleşmiyor."
                    continue
            if not relevant(f"{question.prompt} {question.correct}", ref.excerpt):
                return f"{step} için soruyla ilgisiz kaynak alıntısı."
    return None
