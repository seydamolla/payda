"""Exact numeric checks for the workshop's single-answer questions."""

import re
import unicodedata
from dataclasses import dataclass
from fractions import Fraction

from . import numeric_checker as numeric


_NUMBER = rf"[+−-]?{numeric._UNSIGNED_NUMBER}"
_VALUE = rf"{_NUMBER}(?:\s*/\s*{_NUMBER})?"
_QUANTITY = (
    rf"(?P<prefix>%|₺|\$|€|yüzde\s+)?\s*"
    rf"(?P<value>{_VALUE})(?:\s*(?P<unit>{numeric._UNIT_PATTERN}))?"
)
_QUANTITY_RE = re.compile(_QUANTITY, re.I)
_QUANTITIES = re.compile(rf"(?<![\w/.,]){_QUANTITY}(?![\w/]|[.,]\d)", re.I)
_PREFIX = re.compile(
    r"^\s*(?:soru\s+\d{1,3}[.):]\s*|\d{1,3}\)\s*|"
    r"\d{1,3}\.\s+(?!(?:sınıf|gün|kat|yıl|ay|sıra|adım|saat|hafta|soru|dönem|ürün|"
    r"ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)\w*\b))",
    re.I,
)
_EXPRESSION = r"[\d.,+−*/×÷()\s-]+"
_MATH_QUESTION = re.compile(
    rf"(?P<expression>{_EXPRESSION})\s*(?:=\s*\?|(?:işleminin\s+sonucu\s+)?"
    r"(?:kaç(?:tır)?|nedir|kaç\s+eder)\s*\?|işlemini\s+hesaplayın[.]?)", re.I,
)
_PERCENT_PART = re.compile(
    rf"(?<!\w){_NUMBER}(?:\s*{numeric._UNIT_PATTERN})?\s*"
    rf"(?:['’]n?[ıiuü]n|\s+sayısının)\s*(?:%|yüzde)\s*{_NUMBER}\s*"
    rf"(?:oranındaki\s+kısmı|kadarı)" + numeric._QUESTION_TAIL,
    re.I,
)
_EQUATION = re.compile(
    rf"(?<![\w.,/%])(?P<expression>{_EXPRESSION})\s*=\s*(?P<answer>{_QUANTITY})"
    r"(?![\w/]|[.,]\d)", re.I,
)
_CONCLUSION = re.compile(
    rf"\b(?:son\s+fiyat|nihai\s+fiyat|sonuç|(?:doğru\s+)?cevap|(?:doğru\s+)?yanıt)"
    rf"\s*(?:[:=]|olarak)?\s*(?P<answer>{_QUANTITY})"
    r"(?:\s*(?:olur|eder|kalır|çıkar|olmalıdır|bulunur)|['’]d[ıiuü]r)?[.!?]?\s*$", re.I,
)


@dataclass(frozen=True)
class _Amount:
    value: Fraction
    dimension: str = "number"
    factor: Fraction = Fraction(1)

    @property
    def raw(self) -> Fraction:
        return self.value / self.factor


def _text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().replace("\u0307", "").split())


def _option(text: str) -> str:
    return re.sub(r"^\(?[a-e](?:\)|\.\s+)\s*", "", _text(text)).strip(" .!?;:…")


def strip_question_number(text: str) -> str:
    return _PREFIX.sub("", text)


def _quantity(match: re.Match, *, dotted_decimal: bool = False) -> _Amount | None:
    if match["prefix"] and match["unit"]:
        return None
    dimension, factor = numeric._unit(match["prefix"] or match["unit"])
    if dimension == "percent":
        dimension, factor = "number", Fraction(1, 100)
    try:
        parts = match["value"].split("/")
        values = [
            Fraction(part.strip()) if dotted_decimal else numeric._number(part.strip().lstrip("+"))
            for part in parts
        ]
        value = values[0] if len(values) == 1 else values[0] / values[1]
    except (ValueError, ZeroDivisionError):
        return None
    return _Amount(value * factor, dimension, Fraction(factor))


def _parse(text: str, expected: _Amount | None = None) -> _Amount | None:
    match = _QUANTITY_RE.fullmatch(_option(text))
    if match is None:
        return None
    amount = _quantity(match)
    # Existing workshop lessons permit three-place dotted decimal currency keys
    # only when the independently calculated result resolves the ambiguity.
    if expected and amount and not _same(amount, expected, expected):
        if re.fullmatch(r"[+−-]?\d{1,3}\.\d{3}", match["value"]):
            decimal = _quantity(match, dotted_decimal=True)
            if decimal and _same(decimal, expected, expected):
                return decimal
    return amount


def _in_context(amount: _Amount, context: _Amount | None) -> tuple[str, Fraction]:
    if context and amount.dimension == "number" and amount.factor == 1 and context.dimension != "number":
        return context.dimension, amount.value * context.factor
    return amount.dimension, amount.value


def _same(left: _Amount, right: _Amount, context: _Amount | None = None) -> bool:
    return _in_context(left, context) == _in_context(right, context)


def _expected(prompt: str) -> _Amount | None:
    """Calculate only recognized question forms with an unambiguous target."""
    prompt = re.sub(
        r"^(?:[^\d%+*/=−-]{1,100}[:!]|(?:bir\s+)?[^\W\d_]+(?:da|de|ta|te))\s+(?=[(0-9])",
        "", prompt, count=1,
    )
    tokens = numeric._tokens(prompt)
    if any(token.key[0] == "date" for token in tokens):
        return None
    rates = [token for token in tokens if token.key[0] == "percent"]
    if len(rates) >= 2:
        currencies = {token.key[0] for token in tokens if token.key[0] in ("TRY", "USD", "EUR")}
        if len(currencies) != 1:
            return None
        currency = currencies.pop()
        # The established grammar handles TL. Reuse it for the same grammar in
        # USD/EUR only after confirming every explicit currency agrees.
        translated = prompt
        if currency != "TRY":
            names = r"usd|\$" if currency == "USD" else r"eur|€"
            foreign = r"tl|try|₺|eur|€" if currency == "USD" else r"tl|try|₺|usd|\$"
            if re.search(rf"(?<!\w)(?:{foreign})(?!\w)", prompt, re.I):
                return None
            translated = re.sub(rf"(?<!\w)(?:{names})(?!\w)", "TL", prompt, flags=re.I)
        value = numeric._successive_fraction(translated)
        return _Amount(value, currency) if value is not None else None

    if len(tokens) == 1 and (match := numeric._CONVERSION_QUESTION.search(prompt)):
        source_dimension, source_factor = numeric._unit(match["unit"])
        target_dimension, target_factor = numeric._unit(match["target"])
        if source_dimension == target_dimension:
            return _Amount(numeric._number(match["number"]) * source_factor, target_dimension, Fraction(target_factor))

    if len(rates) == 1 and len(tokens) == 2:
        amount = next(token for token in tokens if token.key[0] != "percent")
        dimension = amount.key[0]
        rate = rates[0].key[1] / 100
        target = numeric._PERCENT_QUESTION.search(prompt) or _PERCENT_PART.search(prompt)
        factor = rate
        if re.search(r"\bindirim\w*\b", prompt, re.I):
            if dimension not in ("TRY", "USD", "EUR") or not 0 <= rate <= 1:
                return None
            target = numeric._DISCOUNT_AMOUNT.search(prompt)
            if target is None:
                target = numeric._DISCOUNT_PRICE.search(prompt)
                factor = 1 - rate
        if target and (not target["target"] or numeric._unit(target["target"])[0] == dimension):
            return _Amount(amount.key[1] * factor, dimension)

    if match := _MATH_QUESTION.fullmatch(prompt):
        expression = match["expression"].strip()
        if re.search(r"[+−*/×÷-]", expression.lstrip(" (+−-")):
            return _Amount(numeric._evaluate(f"({expression})"))
    return None


def _rounded(amount: _Amount, expected: _Amount, text: str) -> bool:
    # Preserve the existing arithmetic checker's policy for approximate answers.
    match = _QUANTITY_RE.fullmatch(_option(text))
    digits = re.search(r"[.,](\d+)$", match["value"]) if match else None
    if not digits or not re.fullmatch(r"[+−-]?\d+[.,]\d+", match["value"]):
        return False
    actual_dimension, actual_value = _in_context(amount, expected)
    scale = expected.factor if amount.dimension == "number" and expected.dimension != "number" else amount.factor
    return actual_dimension == expected.dimension and abs(actual_value - expected.value) <= scale / (2 * 10 ** len(digits[1]))


def _equations(text: str):
    for match in _EQUATION.finditer(text):
        expression = match["expression"].strip()
        if not re.search(r"[+−*/×÷-]", expression.lstrip(" (+−-")):
            continue
        # A unit-bearing RHS can be the label of the numeric calculation.
        amount = _parse(match["answer"])
        if amount is None:
            continue
        try:
            calculated = numeric._evaluate(f"({expression})")
        except ValueError:
            continue
        expected = _Amount(calculated, amount.dimension, amount.factor)
        if amount.dimension != "number":
            expected = _Amount(calculated * amount.factor, amount.dimension, amount.factor)
        amount = _parse(match["answer"], expected)
        yield match, amount, expected


def math_issues(q) -> list[str]:
    """Return blocking numeric findings; unsupported question forms stay reviewable."""
    prompt = _text(strip_question_number(q.prompt))
    try:
        expected = _expected(prompt)
    except ValueError:
        expected = None
    except ZeroDivisionError:
        return ["Sıfıra bölme tanımsızdır."]
    correct = _parse(q.correct, expected)
    options = [correct, *(_parse(option) for option in q.wrong)]
    context = expected
    if context is None and correct and correct.dimension in ("TRY", "USD", "EUR"):
        context = correct
    identities = [_in_context(option, context) for option in options if option is not None]
    issues = []
    if len(set(identities)) != len(identities):
        issues.append("Aynı değeri gösteren seçenekleri değiştirin.")
    key_match = _QUANTITY_RE.fullmatch(_option(q.correct))
    if key_match and correct is None and "/" in key_match["value"]:
        issues.append("Cevap anahtarındaki kesir tanımsız.")
    if expected and correct and not _same(correct, expected, expected):
        exact_distractor = any(option and _same(option, expected, expected) for option in options[1:])
        if exact_distractor or not _rounded(correct, expected, q.correct):
            issues.append("Cevap anahtarı hesapla uyuşmuyor.")

    explanation = _text(q.explanation)
    final_amount = None
    try:
        for match, amount, calculated in _equations(explanation):
            if not _same(amount, calculated) and not _rounded(amount, calculated, match["answer"]):
                issues.append("Çözümde işlem hatası var.")
                break
            if not explanation[match.end():].strip(" .!?;"):
                final_amount = amount
    except ZeroDivisionError:
        issues.append("Çözümde sıfıra bölme tanımsızdır.")

    for match in numeric._CONVERSION.finditer(explanation):
        source = _parse(match["number"] + " " + match["unit"])
        target_text = match["result"] + " " + match["target"]
        target = _parse(target_text)
        if source and target and source.dimension == target.dimension:
            if not _same(source, target) and not _rounded(target, source, target_text):
                if "Çözümde işlem hatası var." not in issues:
                    issues.append("Çözümde işlem hatası var.")
            if not explanation[match.end():].strip(" .!?;"):
                final_amount = target
    if match := _CONCLUSION.search(explanation):
        # A worked example may state both the discount and the final price.
        # Compare the latter with the key only when it is the requested quantity.
        price_statement = match[0].startswith(("son fiyat", "nihai fiyat"))
        asks_difference = re.search(r"(?:indirim|azalma|fark)(?: tutarı| miktarı)? (?:kaç|ne kadar)", prompt)
        if not (price_statement and asks_difference):
            final_amount = _parse(match["answer"], correct)
    if final_amount and correct:
        final_context = context or correct
        if not _same(final_amount, correct, final_context):
            issues.append("Cevap anahtarı çözümdeki sonuçla uyuşmuyor.")
    return issues


def leaks_answer(text: str, answer: str) -> bool:
    """Recognize whole textual answers and equivalent numeric values in support."""
    normalized = _text(text)
    amount = _parse(answer)
    if amount is None:
        return bool(re.search(rf"(?<!\w){re.escape(_option(answer))}(?!\w)", normalized))
    for match in _QUANTITIES.finditer(normalized):
        candidate = _quantity(match)
        if candidate is None:
            continue
        if _same(candidate, amount):
            return True
        if candidate.factor == amount.factor == 1 and "number" in (candidate.dimension, amount.dimension):
            if candidate.value == amount.value:
                return True
    return False
