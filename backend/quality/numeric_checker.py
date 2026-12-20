"""Deterministic checks for explicit quantities, dates and simple calculations.

Numbers use Turkish decimal commas and grouped thousands. Unsupported natural
language calculations, mathematical expressions and ambiguous results require
human review; this module does not attempt to interpret arbitrary mathematics.
"""

import re
from collections import deque
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction

from .issue_manager import Issue


_UNSIGNED_NUMBER = r"\d{1,50}(?:[.,]\d{1,50}){0,8}"
_NUMBER = rf"[−-]?{_UNSIGNED_NUMBER}"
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
    "kg": ("mass", 1000), "kilogram": ("mass", 1000), "kilograms": ("mass", 1000),
    "g": ("mass", 1), "gram": ("mass", 1), "grams": ("mass", 1), "mg": ("mass", Fraction(1, 1000)),
    "ton": ("mass", 1000000),
    "km": ("length", 1000), "kilometre": ("length", 1000), "kilometers": ("length", 1000),
    "m": ("length", 1), "metre": ("length", 1), "meter": ("length", 1), "meters": ("length", 1),
    "cm": ("length", Fraction(1, 100)), "santimetre": ("length", Fraction(1, 100)), "centimeters": ("length", Fraction(1, 100)),
    "mm": ("length", Fraction(1, 1000)), "milimetre": ("length", Fraction(1, 1000)),
    "l": ("volume", 1000), "litre": ("volume", 1000), "liter": ("volume", 1000), "liters": ("volume", 1000),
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
_BINARY_EXPRESSION = re.compile(rf"{_NUMBER}\s*[+−*/×÷-]\s*{_NUMBER}")
_MATH_FRAGMENT = re.compile(r"(?<![\w.,])[\d(+−-][\d., \t+−*/×÷^xX()=≈%\-]*")
_MATH_TOKEN = re.compile(rf"{_UNSIGNED_NUMBER}|[+−*/×÷()-]")
_PRECEDENCE = {"+": 1, "-": 1, "−": 1, "*": 2, "×": 2, "/": 2, "÷": 2}
_CONVERSION = re.compile(
    rf"(?<!\w)(?P<number>{_NUMBER})\s*(?P<unit>{_UNIT_PATTERN})\s*(?:=|≈)\s*"
    rf"(?P<result>{_NUMBER})\s*(?P<target>{_UNIT_PATTERN})", re.IGNORECASE,
)
_CONVERSION_QUESTION = re.compile(
    rf"(?<!\w)(?P<number>{_NUMBER})\s*(?P<unit>{_UNIT_PATTERN})\s+"
    rf"(?:kaç|ne kadar)\s+(?P<target>{_UNIT_PATTERN})", re.IGNORECASE,
)
_EN_CONVERSION_QUESTION = re.compile(
    rf"\bhow\s+many\s+(?P<target>{_UNIT_PATTERN})\s+(?:are\s+)?in\s+"
    rf"(?P<number>{_NUMBER})\s*(?P<unit>{_UNIT_PATTERN})", re.IGNORECASE,
)
_QUESTION_TAIL = rf"(?:\s+(?:kaç(?:tır)?|nedir|ne kadar(?:dır)?)(?:\s+(?P<target>{_UNIT_PATTERN}))?(?:\s+(?:olur|eder|çıkar))?)?\s*[?.]?\s*$"
_PERCENT_QUESTION = re.compile(
    rf"(?<!\w){_NUMBER}(?:\s*{_UNIT_PATTERN})?\s*(?:['’]n?[ıiuü]n|\s+sayısının)\s*"
    rf"(?:%|yüzde)\s*{_NUMBER}\s*['’]s?[ıiuü]{_QUESTION_TAIL}", re.IGNORECASE,
)
_DISCOUNT_AMOUNT = re.compile(r"\bindirim\s+(?:tutar[ıi]|miktar[ıi])" + _QUESTION_TAIL, re.IGNORECASE)
_DISCOUNT_PRICE = re.compile(r"\bindirim(?:li|\s+sonrası)\s+fiyat[ıi]?" + _QUESTION_TAIL, re.IGNORECASE)

# A deliberately bounded grammar for two consecutive changes to one TL price.
# The full sentence must match: identifying the rates alone cannot establish
# either their calculation bases or the question's requested quantity.
_SUCCESSIVE_PREFIX = re.compile(
    rf"^(?:(?:bir\s+)?(?:mağaza|market|dükkan|fırın|kırtasiye|dükkân|pazar)(?:da|de)\s+)?"
    rf"(?:(?:bir\s+)?(?:ürünün\s+)?(?:başlangıç\s+|ilk\s+)?fiyatı\s+)?"
    rf"(?P<amount>\d{{1,3}}(?:\.\d{{3}})+(?:,\d{{1,50}})?|\d{{1,50}}(?:[.,]\d{{1,50}})?)"
    r"\s*(?:tl|₺)(?:['’](?:lik|lık|ye|ya|nin|nın))?"
    r"(?:\s+(?:(?:olan|değerinde)\s+)?bir\s+[^\W\d_]+|\s+ürün(?:e|ün)?|\s+için)?"
    r"(?:\s+fiyatına)?"
    r"[\s.,]*(?:önce\s+|ilk\s+olarak\s+)?", re.IGNORECASE,
)
_SUCCESSIVE_TARGET = re.compile(
    r"(?<!\w)(?:(?P<price>(?:son\s+|nihai\s+|indirimli\s+|indirim\s+sonrası\s+)?fiyat[ıi]?)|"
    r"(?P<discount>indirim(?:\s+(?:tutar[ıi]|miktar[ıi]))?)|"
    r"(?P<decrease>(?:ilk\s+fiyata\s+göre\s+)?(?:net|toplam)\s+(?:azalma|düşüş)(?:\s+miktar[ıi])?))"
    r"\s+(?:kaç(?:tır)?(?:\s+tl(?:['’]dir)?)?|ne\s+kadar(?:dır)?|nedir)(?:\s+(?:olur|eder|olmuştur))?\s*[?.]?$"
    r"|(?<!\w)(?P<payment>(?:kaç\s+tl|ne\s+kadar)\s+ödenir)\s*[?.]?$"
    r"|(?<!\w)(?P<decreased>(?:fiyat\s+)?(?:net\s+)?kaç\s+tl\s+(?:azalmıştır|azalır|düşmüştür|düşer))\s*[?.]?$",
    re.IGNORECASE,
)
_CHANGE = (
    r"(?:zam(?:lan(?:ıyor|ır|dı|mış))?|artış|art(?:ıyor|ır)|artır(?:ılıyor|ılır|ıldı)|yüksel(?:iyor|tiliyor)|"
    r"indirim(?:e\s+gir(?:iyor|er|di))?|düş(?:üyor|ürülüyor|er)|ucuzl(?:uyor|ar|adı))"
)
_RATE = r"(?:%\s*|yüzde\s+)\d{1,50}(?:[.,]\d{1,50})?"
_BASIS = (
    r"(?:(?:ilk|başlangıçtaki|başlangıç|eski|orijinal|yeni|zamlı|zam\s+sonrası|güncel)\s+"
    r"(?:fiyat(?:ı|a|ın|ının)?|tutar(?:ı|a|ın|ının)?)(?:\s+üzerinden)?)"
)
_SUCCESSIVE_STEP = re.compile(
    rf"(?:(?P<basis>{_BASIS})\s+)?"
    rf"(?:(?P<rate>{_RATE})(?P<part>['’]s?[ıiuü]\s+kadar)?\s+(?P<change>{_CHANGE})|"
    rf"(?P<reverse_change>{_CHANGE})\s*:?\s+(?P<reverse_rate>{_RATE}))"
    r"(?:\s+(?:yapılırsa|yapılıyor|yapılır|yapıldı|yapıldıktan|uygulanırsa|uygulanıyor|uygulanır|uygulandı|uygulandıktan))?(?!\w)",
    re.IGNORECASE,
)
_SUCCESSIVE_LINK = re.compile(
    r"\s*(?:[,.;]\s*(?:(?:ve\s+)?(?:sonra|ardından|daha\s+sonra)\s+)?|"
    r"(?:ve\s+(?:(?:sonra|ardından|daha\s+sonra)\s+)?|(?:sonra|ardından|daha\s+sonra),?\s+))",
    re.IGNORECASE,
)


def _number(raw: str) -> Fraction:
    raw = raw.replace("−", "-")
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", raw):
        raw = raw.replace(".", "")
    return Fraction(raw)


def _successive_fraction(prompt: str) -> Fraction | None:
    if len(prompt) > 512:
        return None
    prompt = prompt.strip().translate(str.maketrans({"I": "ı", "İ": "i"})).lower()
    prefix = _SUCCESSIVE_PREFIX.match(prompt)
    target = _SUCCESSIVE_TARGET.search(prompt)
    if not prefix or not target:
        return None
    changes = prompt[prefix.end():target.start()].rstrip(" ,.;\t\n")
    first = _SUCCESSIVE_STEP.match(changes)
    link = _SUCCESSIVE_LINK.match(changes, first.end()) if first else None
    second = _SUCCESSIVE_STEP.fullmatch(changes, link.end()) if link else None
    if not first or not second:
        return None
    try:
        initial = _number(prefix["amount"])
        current = initial
        discounts = []
        for index, step in enumerate((first, second)):
            basis = step["basis"] or ""
            initial_basis = basis.startswith(("ilk", "başlangıç", "eski", "orijinal"))
            if (index == 0 and basis and not initial_basis) or (step["part"] and not basis):
                return None
            if basis.startswith("zam") and discounts:
                return None
            rate_text = step["rate"] or step["reverse_rate"]
            rate_digits = re.search(_UNSIGNED_NUMBER, rate_text)[0]
            if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", rate_digits):
                return None
            rate = Fraction(rate_digits.replace(",", ".")) / 100
            change = step["change"] or step["reverse_change"]
            discount = change.startswith(("indirim", "düş", "ucuzl"))
            delta = (initial if initial_basis else current) * rate
            if discount:
                if rate > 1 or delta > current:
                    return None
                discounts.append(delta)
                current -= delta
            else:
                current += delta
        if target["discount"]:
            # Multiple discounts make an unqualified discount amount ambiguous.
            return discounts[0] if len(discounts) == 1 else None
        if target["decrease"] or target["decreased"]:
            return initial - current if current <= initial else None
        if (target["price"] or "").startswith("indirim") and not discount:
            return None
        return current
    except ValueError:
        return None


def successive_amount(prompt: str) -> Decimal | None:
    """Return the exact requested value of a supported successive TL calculation."""
    result = _successive_fraction(prompt)
    if result is None:
        return None
    with localcontext() as context:
        # Literal decimal rates and money amounts always produce terminating decimals.
        context.prec = len(str(abs(result.numerator))) + result.denominator.bit_length()
        return Decimal(result.numerator) / Decimal(result.denominator)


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


def _expressions(text: str):
    """Collect complete mathematical fragments, never evaluating substrings."""
    for match in _MATH_FRAGMENT.finditer(text):
        raw = match[0].rstrip(" \t.,")
        parts = re.split(r"[=≈]", raw, maxsplit=1)
        expression = parts[0].strip()
        result = parts[1].strip() if len(parts) == 2 else None
        if not re.search(r"\d", expression) or not re.search(r"[+−*/×÷^xX-]", expression.lstrip("( +−-")):
            continue
        unwrapped = expression.strip("() \t")
        if re.fullmatch(_DATE_PATTERN, unwrapped, re.IGNORECASE):
            continue
        span = re.fullmatch(r"(\d+)\s*-\s*(\d+)", unwrapped)
        if span and result is None:
            years = all(re.fullmatch(r"(?:18|19|20|21)\d{2}", value) for value in span.groups())
            suffix = text[match.end():]
            if years or re.search(r"\b(?:ara(?:sı|lığ)\w*|yıl(?:lar)?\w*|yaş\w*|sınıf\w*)\b", suffix, re.IGNORECASE):
                continue
            if " " not in unwrapped and suffix and not re.match(
                r"\s*(?:kaçtır|nedir|işlem\w*|hesapla\w*|\?)", suffix, re.IGNORECASE,
            ):
                continue
        yield expression, result, raw


def _evaluate(expression: str) -> Fraction:
    """Evaluate a small, bounded grammar of literal arithmetic with exact fractions."""
    if len(expression) > 512:
        raise ValueError("Expression too long")
    if "(" not in expression and not _BINARY_EXPRESSION.fullmatch(expression):
        raise ValueError("Unsupported unparenthesized expression")
    lexemes = _MATH_TOKEN.findall(expression)
    if len(lexemes) > 64 or "".join(lexemes) != re.sub(r"\s+", "", expression):
        raise ValueError("Unsupported expression")
    tokens = deque(lexemes)

    def take() -> str:
        if not tokens:
            raise ValueError("Incomplete expression")
        return tokens.popleft()

    def atom() -> Fraction | None:
        token = take()
        sign = 1
        if token in ("+", "-", "−"):
            sign = -1 if token != "+" else 1
            token = take()
        if token == "(":
            value = parse(1)
            if take() != ")":
                raise ValueError("Unbalanced expression")
        else:
            if not re.fullmatch(_UNSIGNED_NUMBER, token):
                raise ValueError("Expected number")
            value = _number(token)
        return sign * value if value is not None else None

    def parse(minimum: int) -> Fraction | None:
        left = atom()
        while tokens and _PRECEDENCE.get(tokens[0], 0) >= minimum:
            operator = take()
            right = parse(_PRECEDENCE[operator] + 1)
            # Finish parsing even if a subexpression is undefined. Malformed
            # syntax requires review before a definite arithmetic finding.
            if left is None or right is None:
                left = None
                continue
            try:
                left = _calculation(left, operator, right)
            except ZeroDivisionError:
                left = None
        return left

    result = parse(1)
    if tokens:
        raise ValueError("Unexpected expression tokens")
    if result is None:
        raise ZeroDivisionError("Division by zero")
    return result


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
    """Check explicit equations and clearly specified arithmetic questions."""
    issues = []
    answer_expressions = [item for item in _expressions(answer) if item[1] is not None]
    for expression, result, raw in answer_expressions:
        try:
            expected = _evaluate(expression)
            rate = re.fullmatch(rf"(?:%\s*({_NUMBER})|({_NUMBER})\s*%)", result)
            if rate:
                # A percentage result represents its rate divided by 100.
                # Compare in percentage points to keep rounding precision.
                expected *= 100
                result = rate[1] or rate[2]
            elif not re.fullmatch(_NUMBER, result):
                raise ValueError("Unsupported result")
            issue = _wrong_result(path, expected, _number(result), result, raw)
            if issue:
                issues.append(issue)
        except ZeroDivisionError:
            issues.append(Issue("BLOCKED", "arithmetic_division_by_zero", path,
                                "Sıfıra bölme tanımsızdır.", "İşlemi düzeltin.", raw))
        except ValueError:
            issues.append(_review(path, raw))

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
    rates = [token for token in prompt_tokens if token.key[0] == "percent"]
    if len(rates) >= 2 or len(re.findall(r"%|\byüzde\b", prompt, re.IGNORECASE)) >= 2:
        expected = _successive_fraction(prompt)
        result = _answer_result(answer, "TRY")
        if expected is None or result is None:
            return [_review(path, prompt)]
        # A three-place decimal point can also be a Turkish thousands separator.
        # Do not block an exact decimal answer solely on that ambiguity.
        dotted = re.fullmatch(r"\s*([+-]?\d{1,3}\.\d{3})\s*(?:TL|₺)?\s*", answer, re.I)
        if dotted and result[0] != expected and Fraction(dotted[1]) == expected:
            return [_review(path, prompt)]
        issue = _wrong_result(path, expected, result[0], result[1], prompt)
        return [issue] if issue else []
    if any(token.key[0] == "date" for token in prompt_tokens):
        return issues

    conversion = _CONVERSION_QUESTION.search(prompt) or _EN_CONVERSION_QUESTION.search(prompt)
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

    if rates and len(prompt_tokens) > 1:
        amounts = [token for token in prompt_tokens if token.key[0] != "percent"]
        if len(rates) != 1 or len(amounts) != 1:
            return [_review(path, prompt)]
        amount = amounts[0]
        dimension = amount.key[0]
        rate = rates[0].key[1] / 100
        if re.search(r"\bindirim\w*\b", prompt, re.IGNORECASE):
            if dimension not in ("TRY", "USD", "EUR") or not 0 <= rate <= 1:
                return [_review(path, prompt)]
            discount_only = _DISCOUNT_AMOUNT.search(prompt)
            discounted_price = _DISCOUNT_PRICE.search(prompt)
            target_question = discount_only or discounted_price
            if target_question is None:
                return [_review(path, prompt)]
            factor = rate if discount_only else 1 - rate
        elif dimension in ("number", "TRY", "USD", "EUR") and (target_question := _PERCENT_QUESTION.search(prompt)):
            factor = rate
        else:
            return [_review(path, prompt)]
        if target_question["target"] and _unit(target_question["target"])[0] != dimension:
            return [_review(path, prompt)]
        expected = amount.key[1] * factor
        result = _answer_result(answer, dimension)
        if result is None:
            return [_review(path, prompt)]
        issue = _wrong_result(path, expected, result[0], result[1], prompt)
        return [issue] if issue else []

    expressions = list(_expressions(prompt))
    if len(expressions) > 1:
        return [_review(path, prompt)]
    if len(expressions) == 1:
        expression, _, raw = expressions[0]
        try:
            expected = _evaluate(expression)
            result = _answer_result(answer)
            if result is None and len(answer_expressions) == 1:
                answer_raw = answer_expressions[0][1]
                result = (_number(answer_raw), answer_raw)
            if result is None:
                return [_review(path, raw)]
            issue = _wrong_result(path, expected, result[0], result[1], raw)
            return [issue] if issue else []
        except (ValueError, ZeroDivisionError):
            return [_review(path, raw)]
    return []
