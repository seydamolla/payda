"""Conservative Turkish workshop checks without model or network dependencies."""

from collections.abc import Callable
from difflib import SequenceMatcher
from itertools import combinations
import math
import re
from typing import TYPE_CHECKING

from .readability import _normalize, sentence_profile
from .workshop_math import strip_question_number

if TYPE_CHECKING:
    from backend.tutor import Lesson


_STEPS = ("initial", "probe", "transfer")
_LABELS = {"initial": "İlk soru", "probe": "Takip sorusu", "transfer": "Yeni uygulama", "plain": "Sade soru"}
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_WORD_QUESTION = re.compile(r"\b(?:eş|aynı|yakın|zıt|karşıt)\s+anlam")
_DOMAINS = {
    "word": _WORD_QUESTION,
    "reading": re.compile(r"\b(?:ana (?:fikir|fikr|düşünce|duygu)|neden.?sonuç|metni yorum)"),
    "geography": re.compile(r"\b(?:başkent|hangi (?:il|şehir|ülke)\b)"),
    "history": re.compile(r"\b(?:hangi yıl|kronoloji|tarihsel sır|tarih sırası)"),
    "percent": re.compile(r"\byüzde|%\s*\d|\bindirim\w*|\bzam(?:\b|lan|lı)"),
    "fraction": re.compile(r"\b(?:kesir|payda|bileşik kesir)"),
    "sum": re.compile(r"\b(?:topla\w*|artı\b|eklen\w*)|\d\s*\+\s*\d"),
    "subtraction": re.compile(r"\b(?:çıkarma|çıkarıl\w*|eksi\b|eksilt\w*)|\d\s*[−-]\s*\d"),
    "multiplication": re.compile(r"\b(?:çarpma|çarpım|çarpılır|çarpıp)\w*|\d\s*[×*]\s*\d"),
    "division": re.compile(r"\b(?:bölme|bölüm|bölünür)\w*|\d\s*[÷/]\s*\d"),
    "geometry": re.compile(r"\b(?:üçgen|dörtgen|dikdörtgen|çember|hipotenüs|pisagor|çevre uzunluğu)"),
}
_ARITHMETIC = {"sum", "subtraction", "multiplication", "division", "fraction", "percent"}
_QUOTED = re.compile(r'["“”«»]([^"“”«»]+)["“”«»]')
_BROKEN_ENCODING = re.compile(r"\ufffd|Ã[\x80-\xbf¼§¶œ‡]|Ä[\x80-\xbf°±]|Å[\x80-\xbfŸž]|â€|ðŸ")
_VOWELS = set("aeıioöuüâîû")
_INCOMPLETE = re.compile(r"(?:\.{3}|…|\b(?:ve|veya|ise|olursa|çünkü|ancak|göre))\s*[?.!]*$")
_QUESTION_REQUEST = re.compile(r"\b(?:hangi\w*|kaç\w*|ne\w*|neden|niçin|kim\w*|nasıl|m[ıiuü])\b")
_DIRECTION = re.compile(r"\b(?:zam(?!an)|artış|artır|yüksel|indirim|azalış|azalt|düş)")


def _canonical(text: str) -> str:
    # Retain math symbols and quantities: they distinguish otherwise identical stems.
    return " ".join(re.findall(r"\d+(?:[.,]\d+)?|[^\W\d_]+|[%+×*/÷=−^≤≥<>():-]", _normalize(text)))


def _same_prompt(a: str, b: str) -> bool:
    first, second = _canonical(a), _canonical(b)
    if first == second:
        return True
    # Uppercasing outside the Turkish locale may erase the dotted/dotless distinction.
    return (a.isupper() or b.isupper()) and first.replace("ı", "i") == second.replace("ı", "i")


def _domains(text: str) -> set[str]:
    detected = {name for name, pattern in _DOMAINS.items() if pattern.search(_normalize(text))}
    if "percent" in detected or "fraction" in detected or "geometry" in detected:
        detected -= {"sum", "subtraction", "multiplication", "division"}
    return detected


def _word_relation(text: str) -> str | None:
    if re.search(r"\b(?:zıt|karşıt)\s+anlam", text):
        return "opposite"
    if re.search(r"\b(?:eş|aynı)\s+anlam", text):
        return "same"
    if re.search(r"\byakın\s+anlam", text):
        return "near"
    return None


def _requested_price(text: str) -> str | None:
    # Use the final request, not the narrative mentioning the earlier price.
    tail = re.split(r"[.!?](?!\d)", text.rstrip(" ?.!"))[-1]
    for target, pattern in (
        ("final", r"son fiyat|indirimli fiyat|zamlı fiyat|(?:ne kadar|kaç\s+tl)\s+öde"),
        ("discount", r"indirim(?:in)?\s+(?:tutar|miktar)|kaç\s+tl\s+indirim"),
        ("increase", r"zam(?:mın)?\s+(?:tutar|miktar)|kaç\s+tl\s+zam"),
        ("initial", r"(?:başlangıç|ilk|eski)\s+fiyat"),
    ):
        if re.search(pattern, tail):
            return target
    return None


def _plain_changed(initial: str, plain: str) -> bool:
    a, b = _normalize(strip_question_number(initial)), _normalize(strip_question_number(plain))
    if _NUMBER.findall(a) != _NUMBER.findall(b):
        return True
    original, simplified = _domains(a), _domains(b)
    if original and simplified and original.isdisjoint(simplified):
        return True
    for signature in (_word_relation, _requested_price):
        before, after = signature(a), signature(b)
        if before and after and before != after:
            return True
    if "word" in original and "word" in simplified:
        first, second = _QUOTED.findall(a), _QUOTED.findall(b)
        if len(first) == len(second) == 1 and first != second:
            return True
    if "geography" in original and "geography" in simplified:
        # Possessive proper names in common capital/country questions.
        names = r"\b([\w]+)['’](?:nın|nin|nun|nün|ın|in|un|ün)\b"
        first, second = re.findall(names, a), re.findall(names, b)
        if first and second and first != second:
            return True
    before = re.search(r"\b(?:değil\w*|yanlış\w*|olamaz|bulunmaz)\b", a)
    after = re.search(r"\b(?:değil\w*|yanlış\w*|olamaz|bulunmaz)\b", b)
    return bool(before) != bool(after) and SequenceMatcher(None, a, b).ratio() >= .72


def _garbled(text: str) -> bool:
    if re.search(_BROKEN_ENCODING, text) or re.search(r"([^\W\d_])\1{5,}", text, re.I):
        return True
    # Ignore short abbreviations and uppercase technical identifiers.
    vowelless = [word for word in re.findall(r"[^\W\d_]+", text)
                 if len(word) >= 5 and not word.isupper() and not (_VOWELS & set(_normalize(word)))]
    return len(vowelless) >= 2


def _incomplete(text: str) -> bool:
    normalized = _normalize(text.strip())
    if re.search(r"^(?:yukarıdaki|önceki|aşağıdaki)\s+(?:metne|paragrafa|görsele|şekle|tabloya|grafiğe)\s+göre\b", normalized):
        # A paragraph/figure referred to here is absent from the standalone prompt.
        return True
    if re.fullmatch(r"(?:hangisi|ne|nasıl|kaç|soru(?: metni)?)[?!.\s]*", normalized):
        return True
    return bool(_INCOMPLETE.search(normalized))


def _option_set(question) -> frozenset[str]:
    return frozenset(_canonical(re.sub(r"^\(?[a-e][).]\s*", "", option, flags=re.I))
                     for option in (question.correct, *question.wrong))


def _near_repeat(a: str, b: str) -> bool:
    # Similar phrasing with changed quantities or named vocabulary is normal practice.
    if _NUMBER.findall(a) != _NUMBER.findall(b):
        return False
    if _QUOTED.findall(a) != _QUOTED.findall(b):
        return False
    return min(len(a), len(b)) >= 30 and SequenceMatcher(None, _canonical(a), _canonical(b)).ratio() >= .86


def _difficulty(prompt: str) -> tuple[int, int]:
    normalized = _normalize(prompt)
    # Count explicit operations as a rough workload signal, independently of correctness.
    operations = len(_DIRECTION.findall(normalized))
    operations += len(re.findall(r"(?<=\d)\s*[+×*/÷−-]\s*(?=\d)", normalized))
    operations = max(operations, max(0, len(_NUMBER.findall(normalized)) - 1))
    return operations, sentence_profile(prompt)["words"]


def _off_topic(expected: set[str], text: str) -> bool:
    detected = _domains(text)
    if not expected or not detected or expected & detected:
        return False
    # Arithmetic subskills can legitimately appear inside a percentage/fraction solution.
    return not (expected & _ARITHMETIC and detected <= _ARITHMETIC)


def pedagogical_issues(
    lesson: "Lesson",
    *,
    similarity: Callable[[str, str], float] | None = None,
    similarity_threshold: float = .94,
) -> list[tuple[str, str, str]]:
    """Return actionable issues by student step; heuristic suspicions require review.

    The optional similarity function returns a score for two raw question stems.
    Its model-only findings require teacher review, since related skills often
    have highly similar embeddings. A plain twin is deliberately excluded.
    """
    issues = []
    expected = _domains(lesson.skill)
    questions = {step: getattr(lesson, step) for step in _STEPS}
    if lesson.plain:
        questions["plain"] = lesson.plain
        if (_plain_changed(lesson.initial.prompt, lesson.plain.prompt)
                or _option_set(lesson.initial) != _option_set(lesson.plain)
                or _canonical(lesson.initial.correct) != _canonical(lesson.plain.correct)):
            issues.append(("plain", "blocking", "Sade soru ilk sorunun anlamını, işlemini veya seçeneklerini değiştiriyor."))

    for step, question in questions.items():
        label = _LABELS[step]
        detected = _domains(question.prompt)
        if _off_topic(expected, question.prompt):
            issues.append((step, "blocking", f"{label} hedef beceriyle uyuşmuyor."))
        elif expected and detected and expected.isdisjoint(detected):
            issues.append((step, "review", f"{label} başka bir matematik becerisini ölçüyor olabilir."))
        if _incomplete(question.prompt):
            issues.append((step, "blocking", f"{label} eksik veya verilen metni içermiyor."))
        elif not (_QUESTION_REQUEST.search(_normalize(question.prompt)) or "?" in question.prompt
                    or re.search(r"\b(?:bul|seç|hesapla|işaretle|belirle|tamamla)\w*\s*[.!]?$", _normalize(question.prompt))):
            issues.append((step, "review", f"{label} açık bir soru isteği içermiyor olabilir."))
        if any(_garbled(value) for value in (question.prompt, question.correct, *question.wrong, question.explanation)):
            issues.append((step, "blocking", f"{label} bozuk Türkçe veya okunamayan karakterler içeriyor."))

    for earlier, later in combinations(_STEPS, 2):
        a, b = questions[earlier], questions[later]
        first, second = strip_question_number(a.prompt), strip_question_number(b.prompt)
        if _same_prompt(first, second):
            issues.append((later, "blocking", f"{_LABELS[later]} {_LABELS[earlier].lower()} ile aynı; soru tekrar edilmiş."))
        else:
            near = _near_repeat(first, second)
            if similarity is not None and not near:
                try:
                    score = similarity(a.prompt, b.prompt)
                    if not math.isfinite(score) or not -1 <= score <= 1:
                        raise ValueError("Invalid cosine similarity")
                    near = score >= similarity_threshold
                except (OSError, ValueError, TypeError):
                    # A failed optional scorer must not bypass other deterministic checks.
                    issues.append(("transfer", "review", "Anlamsal benzerlik ölçülemedi. Üç soruyu karşılaştırın."))
                    similarity = None
            if near:
                issues.append((later, "review", f"{_LABELS[later]} önceki sorunun anlamca tekrarı olabilir."))
        if _option_set(a) == _option_set(b):
            # Different tasks can share alternatives. Duplicate choices *within* one
            # question are always blocked by the question and numeric validators.
            issues.append((later, "review", f"{_LABELS[later]} önceki soruyla aynı seçenek kümesini kullanıyor."))

    initial_operations, initial_words = _difficulty(lesson.initial.prompt)
    for step in ("probe", "transfer"):
        operations, words = _difficulty(questions[step].prompt)
        operation_gap = 2 if step == "probe" else 3
        if (operations - initial_operations >= operation_gap
                or words >= max(initial_words * 2, initial_words + 25)):
            issues.append((step, "review", f"{_LABELS[step]} ilk soruya göre belirgin biçimde daha zor olabilir."))

    for field, step, support in (
        ("Temel bilgi", "probe", lesson.foundation),
        ("Yöntem", "probe", lesson.strategy),
        ("Okuma", "plain", lesson.reading),
    ):
        if not support:
            continue
        if _garbled(support):
            issues.append((step, "blocking", f"{field} destek metni bozuk Türkçe veya okunamayan karakterler içeriyor."))
        elif _off_topic(expected, support):
            issues.append((step, "blocking", f"{field} destek metni hedef beceriden farklı bir konuya yöneliyor."))

    misconceptions = lesson.misconceptions or {}
    for step, question in questions.items():
        for tag in question.wrong_tags or []:
            misconception = misconceptions.get(tag)
            if not misconception:
                continue
            hint = getattr(misconception, "hint", None)
            if not hint:
                continue
            if _garbled(hint):
                issues.append((step, "blocking", "Yanılgı ipucu bozuk Türkçe veya okunamayan karakterler içeriyor."))
            elif _off_topic(_domains(misconception.ad + " " + misconception.note) or expected, hint):
                issues.append((step, "review", "Yanılgı ipucu belirtilen yanılgıdan farklı bir konuya yöneliyor olabilir."))

    return list(dict.fromkeys(issues))
