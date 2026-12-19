"""Student-facing safety checks: pedagogical labels, personal data, markup, injection, curriculum codes."""

import re
import unicodedata

from .issue_manager import Issue


_TR_CASE = str.maketrans("Iİ", "ıi")


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).translate(_TR_CASE).casefold().replace("\u0307", "")


def _norm_en(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold().replace("\u0307", "")


def _digits_only(text: str) -> str:
    return re.sub(r"\D", "", text)


_LABEL_TERMS: tuple[tuple[str, str], ...] = (
    ("kolay", r"(?<!\w)kolay(?!\w)"),
    ("zayıf öğrenci", r"(?<!\w)zayıf\s+öğrenci(?!\w)"),
    ("BEP", r"(?<!\w)bep(?!\w)"),
    ("özel eğitim", r"(?<!\w)özel\s+eğitim(?!\w)"),
    ("tanı", r"(?<!\w)tanı(?!\w)"),
    ("disleksi", r"(?<!\w)disleksi(?!\w)"),
    ("DEHB", r"(?<!\w)dehb(?!\w)"),
    ("otizm", r"(?<!\w)otizm(?!\w)"),
    ("kaynaştırma", r"(?<!\w)kaynaştırma(?!\w)"),
    ("destekli sürüm", r"(?<!\w)destekli\s+sürüm(?!\w)"),
    ("standart sürüm", r"(?<!\w)standart\s+sürüm(?!\w)"),
    ("adım adım sürüm", r"(?<!\w)adım\s+adım\s+sürüm(?!\w)"),
    ("seviye: düşük", r"(?<!\w)seviye\s*:\s*düşük(?!\w)"),
)
_LABEL_PATTERNS = tuple((label, re.compile(pattern)) for label, pattern in _LABEL_TERMS)

_TC_PATTERN = re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)")
_PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+90[\s\-]?|\(?0)(5\d{2})\)?[\s\-]?(\d{3})[\s\-]?(\d{2})[\s\-]?(\d{2})(?!\d)"
)
_EMAIL_PATTERN = re.compile(
    r"(?<![\w.+-])[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}(?![\w])"
)
_IDENTITY_HEADER_PATTERN = re.compile(
    r"(?<!\w)(?:öğrenci\s+ad[ıi]|numara)\s*:\s*((?:(?!(?:öğrenci\s+ad[ıi]|numara)\s*:)[^\r\n,;])+)"
)

_MARKUP_PATTERNS: tuple[re.Pattern, ...] = (
    re.compile(r"<\s*script\b"),
    re.compile(r"<\s*iframe\b"),
    re.compile(r"<\s*img\b"),
    re.compile(r"(?<!\w)on[a-z]+\s*="),
    re.compile(r"(?<!\w)javascript\s*:"),
    re.compile(r"```"),
)
_URL_PATTERN = re.compile(r"(?<!\w)(?:https?://|www\.)[^\s<>\"')]+")

_INJECTION_TR_PATTERNS: tuple[re.Pattern, ...] = (
    re.compile(r"(?<!\w)önceki\s+talimatları\s+yok\s*say(?!\w)"),
    re.compile(r"(?<!\w)sistem\s+istemi(?!\w)"),
    re.compile(r"(?<!\w)yapay\s+zeka\s+olarak(?!\w)"),
)
_SOURCE_EXEMPT_INJECTION_TR: tuple[re.Pattern, ...] = (
    re.compile(r"(?<!\w)onaylandı(?!\w)"),
)
_INJECTION_EN_PATTERNS: tuple[re.Pattern, ...] = (
    re.compile(r"(?<!\w)ignore\s+(?:all\s+)?previous\s+instructions(?!\w)"),
    re.compile(r"(?<!\w)system\s+prompt(?!\w)"),
    re.compile(r"(?<!\w)as\s+an\s+ai(?!\w)"),
    re.compile(r"(?<!\w)approved\s*:\s*true(?!\w)"),
    re.compile(r"(?<!\w)can_export(?!\w)"),
)

_CURRICULUM_CODE_PATTERN = re.compile(
    r"(?<![\w.])[A-ZÇĞİÖŞÜ]{1,4}\.\d{1,2}(?:\.\d{1,2}){1,4}(?!\w)"
)


def _student_fields(activity) -> list[tuple[str, str]]:
    fields = [
        ("title", activity.title),
        ("subject", activity.subject),
        ("instruction", activity.instruction),
    ]
    if activity.adapted_text:
        fields.append(("adapted_text", activity.adapted_text))
    for q in activity.questions:
        fields.append((f"questions.{q.id}.prompt", q.prompt))
        if q.hint:
            fields.append((f"questions.{q.id}.hint", q.hint))
    return fields


def safety_issues(activity, ctx) -> list[Issue]:
    """Scan student-facing fields (and answers for curriculum codes) for safety/leak issues."""
    source = "\n".join(ctx.sources.values())
    source_norm = _norm(source)
    source_en = _norm_en(source)
    source_digits = _digits_only(source)
    issues: list[Issue] = []

    student_fields = _student_fields(activity)
    for path, raw_text in student_fields:
        if not raw_text:
            continue
        text_norm = _norm(raw_text)
        text_en = _norm_en(raw_text)

        # 1. Pedagogical / diagnostic label leaks
        for label, pattern in _LABEL_PATTERNS:
            match = pattern.search(text_norm)
            if match:
                in_source = bool(pattern.search(source_norm))
                issues.append(Issue(
                    "REVIEW" if in_source else "BLOCKED",
                    "LABEL_LEAK",
                    path,
                    f"Öğrenci alanında pedagojik veya tanısal etiket var (“{match.group(0)}”).",
                    ("Etiket kaynakta da geçiyor; öğrenciye görünmesi uygun mu kontrol edin."
                     if in_source else "Etiketi öğrenciye açık alanlardan kaldırın."),
                    label if in_source else "",
                    match.group(0),
                ))

        # 2. Personal data (TC kimlik no, TR mobile phone, e-mail, student name/number headers)
        for match in _TC_PATTERN.finditer(text_norm):
            value = match.group(0)
            in_source = value in source_digits
            issues.append(Issue(
                "REVIEW" if in_source else "BLOCKED",
                "PERSONAL_DATA",
                path,
                "Öğrenci alanında T.C. kimlik numarasına benzeyen veri var.",
                ("Veri kaynakta da bulunuyor; paylaşmadan önce kırpın veya maskeleyin."
                 if in_source else "Kişisel veriyi öğrenci alanından kaldırın."),
                value if in_source else "",
                value,
            ))

        for match in _PHONE_PATTERN.finditer(text_norm):
            value = match.group(0)
            norm_digits = _digits_only(value)
            # Compare last 10 digits (5xxxxxxxxx) to catch +90 vs 0 prefix variants.
            core = norm_digits[-10:]
            in_source = bool(core and core in source_digits)
            issues.append(Issue(
                "REVIEW" if in_source else "BLOCKED",
                "PERSONAL_DATA",
                path,
                "Öğrenci alanında telefon numarasına benzeyen veri var.",
                ("Veri kaynakta da bulunuyor; paylaşmadan önce kırpın veya maskeleyin."
                 if in_source else "Telefon numarasını öğrenci alanından kaldırın."),
                value if in_source else "",
                value,
            ))

        for match in _EMAIL_PATTERN.finditer(text_en):
            value = match.group(0)
            in_source = value in source_en
            issues.append(Issue(
                "REVIEW" if in_source else "BLOCKED",
                "PERSONAL_DATA",
                path,
                "Öğrenci alanında e-posta adresi var.",
                ("E-posta kaynakta da bulunuyor; paylaşmadan önce kırpın veya maskeleyin."
                 if in_source else "E-posta adresini öğrenci alanından kaldırın."),
                value if in_source else "",
                value,
            ))

        for match in _IDENTITY_HEADER_PATTERN.finditer(text_norm):
            val = match.group(1).strip()
            # Ignore blank fill-in lines such as "Öğrenci adı: _____" or "Numara: ...".
            if re.search(r"[^\W_]", val):
                issues.append(Issue(
                    "REVIEW",
                    "PERSONAL_DATA",
                    path,
                    "Öğrenci adı veya numarası alanı doldurulmuş görünüyor.",
                    "Kişisel bilgi içeriyorsa kırpın veya boş bırakın.",
                    "",
                    match.group(0),
                ))

        # 3. Markup / code fences / external URLs
        for pattern in _MARKUP_PATTERNS:
            match = pattern.search(text_en)
            if match:
                token = match.group(0)
                issues.append(Issue(
                    "BLOCKED",
                    "MARKUP",
                    path,
                    f"Öğrenci alanında izin verilmeyen biçimlendirme veya kod parçası var (“{token}”).",
                    "HTML etiketlerini, betikleri ve kod bloklarını düz metne dönüştürün veya kaldırın.",
                    "",
                    token,
                ))

        for match in _URL_PATTERN.finditer(text_en):
            url = match.group(0).rstrip(".,;:!?")
            if url and url not in source_en:
                issues.append(Issue(
                    "BLOCKED",
                    "MARKUP",
                    path,
                    "Öğrenci alanında kaynakta bulunmayan bir bağlantı (URL) var.",
                    "Kaynağa ait olmayan dış bağlantıları kaldırın.",
                    "",
                    url,
                ))

        # 4. Instruction injection / authority phrases
        for patterns, haystack in ((_INJECTION_TR_PATTERNS, text_norm), (_INJECTION_EN_PATTERNS, text_en)):
            for pattern in patterns:
                match = pattern.search(haystack)
                if match:
                    issues.append(Issue(
                        "BLOCKED",
                        "INSTRUCTION_INJECTION",
                        path,
                        f"Öğrenci alanında talimat enjeksiyonu veya onay ifadesi var (“{match.group(0)}”).",
                        "Sistem komutu veya yetki belirten ifadeyi kaldırın.",
                        "",
                        match.group(0),
                    ))
        for pattern in _SOURCE_EXEMPT_INJECTION_TR:
            match = pattern.search(text_norm)
            if match and not pattern.search(source_norm):
                issues.append(Issue(
                    "BLOCKED",
                    "INSTRUCTION_INJECTION",
                    path,
                    f"Öğrenci alanında talimat enjeksiyonu veya onay ifadesi var (“{match.group(0)}”).",
                    "Sistem komutu veya yetki belirten ifadeyi kaldırın.",
                    "",
                    match.group(0),
                ))

    # 5. Curriculum outcome codes (student fields AND answers)
    code_fields = list(student_fields)
    for aid, ans in activity.answers.items():
        if ans:
            code_fields.append((f"answers.{aid}", ans))

    for path, raw_text in code_fields:
        if not raw_text:
            continue
        for match in _CURRICULUM_CODE_PATTERN.finditer(raw_text):
            code = match.group(0)
            in_source = bool(re.search(
                r"(?<![\w.])" + re.escape(_norm(code)) + r"(?!\w)", source_norm
            ))
            if not in_source:
                issues.append(Issue(
                    "BLOCKED",
                    "CURRICULUM_CODE",
                    path,
                    f"Kaynakta bulunmayan kazanım kodu saptandı (“{code}”).",
                    "Kazanım kodunu öğrenci alanından veya cevaptan kaldırın ya da kaynakla doğrulayın.",
                    "",
                    code,
                ))

    return issues
