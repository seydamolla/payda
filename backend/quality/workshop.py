"""Workshop validation shared by generation, teacher edits and publication."""

import re
import unicodedata

from .grounding import relevant
from .workshop_math import leaks_answer, math_issues
from .workshop_pedagogy import pedagogical_issues

STEPS = ("initial", "plain", "probe", "transfer")
_CANNED_96 = {"96 tl", "96", "₺96", "₺ 96", "96 ₺", "96tl"}


def _normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(str.maketrans({"İ": "i", "I": "ı"})).casefold().replace("\u0307", "")
    return " ".join(text.split()).rstrip(".!?;:… ")


def memorization_error(lesson, source: str | None = None) -> str | None:
    """Reject example lessons, verbatim source copies, and canned percentage leakage."""
    if getattr(lesson, "generation_method", None) == "example":
        return "Hazır örnek ders kullanılamaz; kaynaktan veya konudan yeni soru üretin."
    if not source:
        return None
    norm_source = _normalize_text(source)
    if len(norm_source) >= 25:
        for step in STEPS:
            question = getattr(lesson, step, None)
            if question is None:
                continue
            norm_prompt = _normalize_text(question.prompt)
            if len(norm_prompt) >= 25 and norm_prompt in norm_source:
                return "Soru metni kaynaktan birebir kopyalanmış; kaynaktan yeni bir soru üretin."
    if len(source.strip()) >= 10:
        has_100 = bool(re.search(r"(?<!\d)100(?!\d)", norm_source))
        has_pct20 = bool(re.search(r"%\s*20(?!\d)|\byüzde\s+20(?!\d)", norm_source))
        initial = getattr(lesson, "initial", None)
        if not has_100 and not has_pct20 and initial is not None:
            norm_initial = _normalize_text(initial.prompt)
            norm_correct = _normalize_text(initial.correct)
            if (
                re.search(r"(?<!\d)100(?!\d)", norm_initial)
                and re.search(r"%\s*20(?!\d)|\byüzde\s+20(?!\d)", norm_initial)
                and norm_correct in _CANNED_96
            ):
                return "Kaynakla ilgisiz ezber soru algılandı. Verilen kaynağı kullanın."
    return None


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


def source_error(lesson, blocks):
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
            if not relevant(f"{question.prompt} {question.correct}", ref.excerpt):
                return f"{step} için soruyla ilgisiz kaynak alıntısı."
    return None
