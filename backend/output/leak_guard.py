"""Runtime leak guard for student-facing projections and board slides."""

import re

_ERROR_MESSAGE = "Öğrenci çıktısında öğretmen anahtarı veya yasaklı etiket bulundu."

_FORBIDDEN_LABELS = (
    "kolay",
    "zayıf öğrenci",
    "BEP",
    "özel eğitim",
    "tanı",
    "disleksi",
    "DEHB",
    "otizm",
    "destekli sürüm",
    "standart sürüm",
    "adım adım sürüm",
    "guided",
    "standard",
)

_ANSWER_MARKERS = (
    "cevap anahtarı",
    "yanıt anahtarı",
    "beklenen yanıt",
    "öğretmene özel",
    "rubrik",
)


def _tr_norm(text: str) -> str:
    return (
        text.replace("İ", "i")
        .replace("I", "ı")
        .casefold()
        .replace("\u0307", "")
    )


def _norm_phrase(text: str) -> str:
    collapsed = re.sub(r"\s+", " ", _tr_norm(text)).strip()
    return collapsed.strip(".,;:!?\"'()[]{}«»“”‘’")


def _contains_term(haystack_norm: str, needle_norm: str) -> bool:
    if not needle_norm:
        return False
    pattern = re.compile(r"(?<!\w)" + re.escape(needle_norm) + r"(?!\w)")
    return pattern.search(haystack_norm) is not None


def _get_field(obj, name):
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)


def _extract_fields(student_projection):
    """Return (all_fields, non_passage_fields) as lists of strings."""
    all_fields = []
    non_passage = []

    if isinstance(student_projection, list):
        for slide in student_projection:
            if not isinstance(slide, dict):
                continue
            title = slide.get("title")
            body = slide.get("body")
            kind = slide.get("kind")
            if isinstance(title, str) and title:
                all_fields.append(title)
                non_passage.append(title)
            if isinstance(body, str) and body:
                all_fields.append(body)
                if kind != "text":
                    non_passage.append(body)
        return all_fields, non_passage

    for field in ("title", "subject", "instruction", "adapted_text"):
        val = _get_field(student_projection, field)
        if isinstance(val, str) and val:
            all_fields.append(val)
            if field in ("title", "instruction"):
                non_passage.append(val)

    questions = _get_field(student_projection, "questions") or ()
    for question in questions:
        for field in ("prompt", "hint"):
            val = _get_field(question, field)
            if isinstance(val, str) and val:
                all_fields.append(val)
                non_passage.append(val)

    return all_fields, non_passage


def _add_answer_phrases(phrases: list[str], text: str):
    norm = _norm_phrase(text)
    if norm and (len(norm.split()) >= 2 or re.search(r"\d{2,}", norm)):
        phrases.append(norm)
    parts = re.split(r"[.!?…\n]+", text)
    if len([p for p in parts if p.strip()]) > 1:
        for part in parts:
            part_norm = _norm_phrase(part)
            if part_norm and len(part_norm.split()) >= 3:
                phrases.append(part_norm)


def _extract_sensitive_phrases(teacher_keys):
    phrases = []
    if not isinstance(teacher_keys, dict):
        return phrases
    for value in teacher_keys.values():
        if isinstance(value, str):
            _add_answer_phrases(phrases, value)
        elif isinstance(value, dict):
            answer = value.get("answer")
            if isinstance(answer, str):
                _add_answer_phrases(phrases, answer)
            rubric = value.get("rubric") or ()
            if isinstance(rubric, list):
                for item in rubric:
                    if isinstance(item, dict):
                        criterion = item.get("criterion")
                        if isinstance(criterion, str):
                            norm = _norm_phrase(criterion)
                            if norm and len(norm.split()) >= 3:
                                phrases.append(norm)
    return phrases


def assert_no_leak(student_projection, teacher_keys: dict[str, str | dict], *, source_text: str = ""):
    """Raise PermissionError if student fields contain forbidden labels, markers, or teacher answers."""
    all_fields, non_passage_fields = _extract_fields(student_projection)
    source_norm = _tr_norm(source_text or "")

    for text in all_fields:
        text_norm = _tr_norm(text)
        for marker in _ANSWER_MARKERS:
            if _contains_term(text_norm, _tr_norm(marker)):
                raise PermissionError(_ERROR_MESSAGE)
        for label in _FORBIDDEN_LABELS:
            label_norm = _tr_norm(label)
            if _contains_term(text_norm, label_norm) and not _contains_term(source_norm, label_norm):
                raise PermissionError(_ERROR_MESSAGE)

    sensitive_phrases = _extract_sensitive_phrases(teacher_keys)
    if sensitive_phrases:
        for text in non_passage_fields:
            text_norm = re.sub(r"\s+", " ", _tr_norm(text))
            for phrase in sensitive_phrases:
                if _contains_term(text_norm, phrase):
                    raise PermissionError(_ERROR_MESSAGE)
