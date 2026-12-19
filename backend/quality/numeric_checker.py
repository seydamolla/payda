"""Deterministic checks for explicit quantities, dates and simple calculations.

Numbers use Turkish decimal commas and grouped thousands. Unsupported natural
language calculations, mathematical expressions and ambiguous results require
human review; this module does not attempt to interpret arbitrary mathematics.
"""

import re
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from .issue_manager import Issue


_NUMBER = r"[−-]?\d{1,50}(?:[.,]\d{1,50}){0,8}"
_MONTHS = {
    name: index
    for index, name in enumerate(
        ("ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz",
         "ağustos", "eylül", "ekim", "kasım", "aralık"), 1
    )
}

# Canonical units and exact conversion factors, expressed in base units.
_UNITS = {
    "tl": ("TRY", 1), "try": ("TRY", 1), "₺": ("TRY", 1),
    "usd": ("USD", 1), "$": ("USD", 1), "eur": ("EUR", 1), "€": ("EUR", 1),
    "%": ("percent", 1), "yüzde": ("percent", 1),
    "kg": ("mass", 1000), "kilogram": ("mass", 1000),
    "g": ("mass", 1), "gram": ("mass", 1), "mg": ("mass", Fraction(1, 1000)),
    "ton": ("mass", 1000000),
    "km": ("length", 1000), "kilometre": ("length", 1000),
    "m": ("length", 1), "metre": ("length", 1),
    "cm": ("length", Fraction(1, 100)), "santimetre": ("length", Fraction(1, 100)),
    "mm": ("length", Fraction(1, 1000)), "milimetre": ("length", Fraction(1, 1000)),
    "l": ("volume", 1000), "litre": ("volume", 1000),
    "ml": ("volume", 1), "mililitre": ("volume", 1),
    "saat": ("duration", 3600), "dakika": ("duration", 60), "dk": ("duration", 60),
    "saniye": ("duration", 1), "sn": ("duration", 1),
    "gün": ("duration", 86400),
}
_UNIT_PATTERN = "(?:" + "|".join(map(re.escape, sorted(_UNITS, key=len, reverse=True))) + r")(?!\w)"
_DATE_PATTERN = (
    r"(?:\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}[-./]\d{1,2}[-./]\d{4}|"
    r"\d{1,2}\s+(?:" + "|".join(_MONTHS) + r")\s+\d{4})"
)
_TOKEN = re.compile(
    rf"(?<!\w)(?:(?P<date>{_DATE_PATTERN})(?!\w)|"
    rf"(?P<prefix>%|₺|\$|€|yüzde\s+)\s*(?P<prefix_number>{_NUMBER})(?![\w.,]\d)|"
    rf"(?P<number>{_NUMBER})(?:\s*(?P<unit>{_UNIT_PATTERN}))?)(?!\d)",
    re.IGNORECASE,
)
_EXPRESSION = re.compile(
    rf"(?<![\w.,])(?P<left>{_NUMBER})\s*(?P<op>[+−*/×÷-])\s*"
    rf"(?P<right>{_NUMBER})(?:\s*(?P<equals>=|≈)\s*(?P<result>{_NUMBER}))?(?![\w.,]\d)"
)
_CONVERSION = re.compile(
    rf"(?<!\w)(?P<number>{_NUMBER})\s*(?P<unit>{_UNIT_PATTERN})\s*(?:=|≈)\s*"
    rf"(?P<result>{_NUMBER})\s*(?P<target>{_UNIT_PATTERN})", re.IGNORECASE,
)
_CONVERSION_QUESTION = re.compile(
    rf"(?<!\w)(?P<number>{_NUMBER})\s*(?P<unit>{_UNIT_PATTERN})\s+"
    rf"(?:kaç|ne kadar)\s+(?P<target>{_UNIT_PATTERN})", re.IGNORECASE,
)


def _number(raw: str) -> Fraction:
    raw = raw.replace("−", "-")
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", raw):
        raw = raw.replace(".", "")
    return Fraction(raw)


def _unit(raw: str | None) -> tuple[str, Fraction | int]:
    return _UNITS.get((raw or "").strip().lower().replace("\u0307", ""), ("number", 1))


def _date(raw: str) -> date:
    raw = raw.translate(str.maketrans({"I": "ı", "İ": "i"})).lower()
    if " " in raw:
        day, month, year = raw.split()
        return date(int(year), _MONTHS[month], int(day))
    first, middle, last = re.split(r"[-./]", raw)
    if len(first) == 4:
        return date(int(first), int(middle), int(last))
    return date(int(last), int(middle), int(first))


@dataclass(frozen=True)
class _Token:
    key: tuple[str, Fraction | date]
    raw: str
    number: Fraction | None = None


def _tokens(text: str) -> list[_Token]:
    values = []
    for match in _TOKEN.finditer(text):
        try:
            if match["date"]:
                values.append(_Token(("date", _date(match["date"])), match[0]))
            else:
                number = _number(match["prefix_number"] or match["number"])
                dimension, factor = _unit(match["prefix"] or match["unit"])
                values.append(_Token((dimension, number * factor), match[0], number))
        except (KeyError, ValueError, ZeroDivisionError, OverflowError):
            continue
    return values


def numeric_issues(source: str, text: str, protected: list[str], path: str) -> list[Issue]:
    """Compare explicitly protected numbers, and flag other differences for review."""
    source_tokens = _tokens(source)
    actual_tokens = _tokens(text)
    original = {token.key: token.raw for token in source_tokens}
    actual = {token.key: token.raw for token in actual_tokens}
    required = {}
    for phrase in protected:
        for token in _tokens(phrase):
            if token.key[0] == "number":
                # A bare protected number can refer to an amount in its source context.
                matching = [item for item in source_tokens if item.number == token.number]
                if matching:
                    required.update((item.key, item.raw) for item in matching)
                    continue
            required[token.key] = token.raw

    issues = []
    for key, raw in required.items():
        if key not in actual:
            issues.append(Issue(
                "BLOCKED", "protected_number_changed", path,
                "Korunması gereken sayısal değer veya tarih eksik ya da değişmiş.",
                "Kaynakta belirtilen değeri ve birimini koruyun.", raw,
            ))

    missing = [raw for key, raw in original.items() if key not in actual and key not in required]
    added = [raw for key, raw in actual.items() if key not in original and key not in required]
    if missing or added:
        issues.append(Issue(
            "REVIEW", "numeric_difference", path,
            "Kaynak ve içerik arasında sayısal değer farkı var.",
            "Değişen değerlerin doğruluğunu kaynakla karşılaştırın.",
            ", ".join(missing), ", ".join(added),
        ))
    issues.extend(arithmetic_issues("", text, path))
    return issues


def _calculation(left: Fraction, operator: str, right: Fraction) -> Fraction:
    if operator == "+":
        return left + right
    if operator in ("-", "−"):
        return left - right
    if operator in ("*", "×"):
        return left * right
    return left / right


def _simple_expressions(text: str):
    for match in _EXPRESSION.finditer(text):
        # A substring of a longer expression is not an independent equation.
        prefix = text[:match.start()]
        suffix = text[match.end():]
        if re.search(r"[\d+*/×÷^−(-]\s*$", prefix) or re.match(r"\s*[+*/×÷^−)-]", suffix):
            continue
        if re.match(r"\s*[/.-]\d", suffix):
            continue
        if match["op"] == "-" and match["result"] is None:
            years = all(re.fullmatch(r"(?:18|19|20|21)\d{2}", match[group]) for group in ("left", "right"))
            if years or re.search(r"\b(?:ara(?:sı|lığ)\w*|yıl(?:lar)?\w*)\b", suffix, re.IGNORECASE):
                continue
        yield match


def _wrong_result(path: str, expected: Fraction, actual: Fraction, raw: str, source: str) -> Issue | None:
    if actual == expected:
        return None
    normalized = raw.replace("−", "-")
    decimal = re.search(r",(\d+)$", normalized)
    if not decimal and "." in normalized and not re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", normalized):
        decimal = re.search(r"\.(\d+)$", normalized)
    rounded = decimal and abs(actual - expected) <= Fraction(1, 2 * 10 ** len(decimal[1]))
    return Issue(
        "REVIEW" if rounded else "BLOCKED", "arithmetic_rounding" if rounded else "arithmetic_mismatch", path,
        "Sonuç yuvarlanmış olabilir." if rounded else "Sayısal işlem sonucu hatalı.",
        "İşlem sonucunu ve yuvarlama hassasiyetini kontrol edin.",
        source, raw,
    )


def _review(path: str, source: str) -> Issue:
    return Issue("REVIEW", "arithmetic_uncertain", path, "İşlem sonucu kesin olarak doğrulanamadı.",
                 "İşlemi ve sonucu elle doğrulayın.", source)


def _answer_result(answer: str, expected_dimension: str = "number") -> tuple[Fraction, str] | None:
    tokens = [token for token in _tokens(answer) if token.number is not None]
    if len(tokens) != 1:
        return None
    token = tokens[0]
    if token.key[0] not in ("number", expected_dimension):
        return None
    # If a unit is absent, callers may interpret the bare value in the requested unit.
    return token.key[1], token.raw


def arithmetic_issues(prompt: str, answer: str, path: str) -> list[Issue]:
    """Check standalone binary equations and clearly specified simple questions."""
    issues = []
    answer_expressions = [m for m in _simple_expressions(answer) if m["result"] is not None]
    for match in answer_expressions:
        try:
            expected = _calculation(_number(match["left"]), match["op"], _number(match["right"]))
            issue = _wrong_result(path, expected, _number(match["result"]), match["result"], match[0])
            if issue:
                issues.append(issue)
        except ZeroDivisionError:
            issues.append(Issue("BLOCKED", "arithmetic_division_by_zero", path,
                                "Sıfıra bölme tanımsızdır.", "İşlemi düzeltin.", match[0]))
        except ValueError:
            issues.append(_review(path, match[0]))

    for match in _CONVERSION.finditer(answer):
        source_dimension, source_factor = _unit(match["unit"])
        target_dimension, target_factor = _unit(match["target"])
        if source_dimension != target_dimension:
            issues.append(_review(path, match[0]))
            continue
        try:
            expected = _number(match["number"]) * source_factor / target_factor
            issue = _wrong_result(path, expected, _number(match["result"]), match["result"], match[0])
            if issue:
                issues.append(issue)
        except ValueError:
            issues.append(_review(path, match[0]))

    if issues:
        return issues

    prompt_tokens = _tokens(prompt)
    if any(token.key[0] == "date" for token in prompt_tokens):
        return issues

    conversion = _CONVERSION_QUESTION.search(prompt)
    if conversion:
        dimension, source_factor = _unit(conversion["unit"])
        target_dimension, target_factor = _unit(conversion["target"])
        if dimension != target_dimension:
            return [_review(path, conversion[0])]
        answer_tokens = [token for token in _tokens(answer) if token.number is not None]
        if len(answer_tokens) == 1:
            result_token = answer_tokens[0]
        elif len(answer_tokens) == 2 and _CONVERSION.fullmatch(answer.strip().rstrip(".")):
            result_token = answer_tokens[-1]
        else:
            return [_review(path, conversion[0])]
        if result_token.key[0] not in ("number", dimension):
            return [_review(path, conversion[0])]
        try:
            expected = _number(conversion["number"]) * source_factor
            actual = result_token.key[1]
            if result_token.key[0] == "number":
                actual *= target_factor
            issue = _wrong_result(path, expected, actual, result_token.raw, conversion[0])
            return [issue] if issue else []
        except ValueError:
            return [_review(path, conversion[0])]

    money = [token for token in prompt_tokens if token.key[0] in ("TRY", "USD", "EUR")]
    rates = [token for token in prompt_tokens if token.key[0] == "percent"]
    if re.search(r"\bindirim\b", prompt, re.IGNORECASE) and len(money) == len(rates) == 1:
        rate = rates[0].key[1] / 100
        if not 0 <= rate <= 1:
            return [_review(path, prompt)]
        discount_only = re.search(r"indirim\s+(?:tutar[ıi]|miktar[ıi])", prompt, re.IGNORECASE)
        expected = money[0].key[1] * (rate if discount_only else 1 - rate)
        result = _answer_result(answer, money[0].key[0])
        if result is None:
            return [_review(path, prompt)]
        issue = _wrong_result(path, expected, result[0], result[1], prompt)
        return [issue] if issue else []

    expressions = list(_simple_expressions(prompt))
    if len(expressions) > 1 or (not expressions and re.search(
        r"\d\s*[+*/×÷^−-]\s*\(?\s*\d+(?:[.,]\d+)?\s*\)?\s*[+*/×÷^−-]", prompt
    )):
        return [_review(path, prompt)]
    if len(expressions) == 1:
        match = expressions[0]
        try:
            expected = _calculation(_number(match["left"]), match["op"], _number(match["right"]))
            result = _answer_result(answer)
            if result is None and len(answer_expressions) == 1:
                raw = answer_expressions[0]["result"]
                result = (_number(raw), raw)
            if result is None:
                return [_review(path, match[0])]
            issue = _wrong_result(path, expected, result[0], result[1], match[0])
            return [issue] if issue else []
        except (ValueError, ZeroDivisionError):
            return [_review(path, match[0])]
    return []
