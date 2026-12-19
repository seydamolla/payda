"""Source faithfulness checks: quotes, procedure steps, figure dependencies, omissions."""

import re

from .concept_checker import _contains_concept, extract_key_concepts
from .issue_manager import Issue
from .numeric_checker import _tokens
from .readability import _normalize, _sentences, _words
from .semantic_checker import _content_words, _overlap


_QUOTE_PATTERNS: tuple[re.Pattern, ...] = (
    re.compile(r"“([^”]+)”"),
    re.compile(r'"([^"]+)"'),
    re.compile(r"«([^»]+)»"),
    re.compile(r"‘([^’]+)’"),
)

_CREATIVE_PROMPT = re.compile(
    r"(?<!\w)(?:sence|sizce|hayal\s+et\w*|öner\w*|tahmin\s+et\w*|olabilir\w*|"
    r"kendi\s+cümle\w*|yaratıcı|slogan\w*|başlık\w*|hikâye\w*|hikaye\w*|tasarla\w*)(?!\w)"
)

_STEP_MARKER = re.compile(
    r"(?:^|(?<=[\s\n]))(?:adım\s+(\d+)\s*[:.\-)]?|(\d+)\s*[.)])\s+"
)

_SAFETY_TERM_PATTERN = re.compile(
    r"(?<!\w)(?:güvenli\w*|eldiven\w*|gözlük\w*|gözlüğ\w*|maske\w*|"
    r"sigorta\w*|elektrik\w*|elektriğ\w*|fiş\w*|yangın\w*|kimyasal\w*|"
    r"topraklama\w*|voltaj\w*|kes(?:me\w*|in(?:iz)?|elim|ebilir\w*)?)(?!\w)"
)

_FIGURE_PATTERNS: tuple[re.Pattern, ...] = (
    re.compile(r"(?<!\w)(?:şekil|tablo|grafik|harita|görsel|diyagram|şema|resim|ek)\s*[-.]?\s*\d+(?!\w)"),
    re.compile(
        r"(?<!\w)(?:aşağıdaki|yukarıdaki|yandaki|verilen|yukarıda\s+verilen|"
        r"aşağıda\s+verilen|yanda\s+verilen|soldaki|sağdaki)\s+"
        r"(?:şekil|şekli|şekilde|grafik|grafiği|grafikte|tablo|tabloyu|tabloda|"
        r"harita|haritayı|haritada|görsel|görseli|görselde|resim|resmi|resimde|"
        r"şema|şemayı|şemada|nota|notayı|notaları|diyagram|diyagramı|diyagramda)\w*"
    ),
    re.compile(r"(?<!\w)(?:devre\s+şeması\w*|müzik\s+notası\w*|müzik\s+notalar\w*)(?!\w)"),
    re.compile(
        r"(?<!\w)(?:haritayı|grafiği|tabloyu|şekli|görseli|şemayı|diyagramı|resmi)\s+"
        r"(?:incele|bak|gözden\s+geçir|kullan|okuyun|yorumla|karşılaştır)\w*"
    ),
    re.compile(
        r"(?<!\w)(?:haritaya|grafiğe|tabloya|şekle|görsele|şemaya|diyagrama|resme)\s+"
        r"(?:bak|göre)\w*"
    ),
)


def _norm_ws(text: str) -> str:
    return " ".join(_normalize(text).split())


def _paragraph_sentences(text: str) -> list[str]:
    paragraphs = re.split(r"\r?\n\s*\r?\n", text)
    return [s for p in paragraphs for s in _sentences(re.sub(r"\s+", " ", p))]


def _quote_issues(source: str, source_sentences: list[str], activity) -> list[Issue]:
    norm_source = _norm_ws(source)
    issues: list[Issue] = []
    fields: list[tuple[str, str, bool]] = []
    if activity.adapted_text:
        fields.append(("adapted_text", activity.adapted_text, False))
    for q in activity.questions:
        fields.append((f"questions.{q.id}.prompt", q.prompt, True))
        if q.hint:
            fields.append((f"questions.{q.id}.hint", q.hint, True))

    for path, text, is_prompt_field in fields:
        seen_quotes: set[str] = set()
        for pattern in _QUOTE_PATTERNS:
            for match in pattern.finditer(text):
                raw_quote = match.group(1).strip()
                if raw_quote.endswith("?") or len(_words(raw_quote)) < 3:
                    continue
                norm_quote = _norm_ws(raw_quote)
                if not norm_quote or norm_quote in seen_quotes:
                    continue
                seen_quotes.add(norm_quote)
                if norm_quote in norm_source:
                    continue

                quote_cw = _content_words(raw_quote)
                best_sent = ""
                best_ratio = 0.0
                if quote_cw and source_sentences:
                    denom = len(set(quote_cw))
                    for sent in source_sentences:
                        ratio = _overlap(quote_cw, _content_words(sent)) / denom
                        if ratio > best_ratio:
                            best_ratio = ratio
                            best_sent = sent

                if best_ratio == 0.0 and is_prompt_field and _CREATIVE_PROMPT.search(_normalize(text)):
                    issues.append(Issue(
                        "REVIEW",
                        "QUOTE_MISMATCH",
                        path,
                        f"Tırnak içindeki ifade kaynak metinde bulunamadı (“{raw_quote}”).",
                        "Yaratıcı bir örnekse sorun yok; kaynak alıntısıysa metinle birebir eşleştirin.",
                        "",
                        raw_quote,
                    ))
                else:
                    expected = best_sent if best_ratio >= 0.6 else ""
                    issues.append(Issue(
                        "BLOCKED",
                        "QUOTE_MISMATCH",
                        path,
                        f"Alıntılanan ifade kaynak metinde birebir bulunamadı (“{raw_quote}”).",
                        "Alıntıyı kaynakla birebir eşleştirin veya tırnak işaretini kaldırın.",
                        expected,
                        raw_quote,
                        expected=expected,
                    ))
    return issues


def _extract_steps(text: str) -> list[tuple[int, str]]:
    norm_text = _normalize(text)
    matches = list(_STEP_MARKER.finditer(norm_text))
    if not matches:
        return []
    nums = [int(m.group(1) or m.group(2)) for m in matches]
    # Guard against stray ordinals/numbers in ordinary prose.
    if any(n < 1 or n > 50 for n in nums):
        return []
    if len(matches) == 1 and nums[0] != 1:
        return []
    if len(matches) >= 2 and not all(nums[i] < nums[i + 1] for i in range(len(nums) - 1)):
        # Allow repeated step numbers only if clearly line-leading; otherwise skip noisy prose.
        if any(m.start() > 0 and norm_text[m.start() - 1] != "\n" for m in matches):
            return []
    steps: list[tuple[int, str]] = []
    for idx, match in enumerate(matches):
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(norm_text)
        body = text[start:end].strip()
        if _words(body):
            steps.append((nums[idx], body))
    return steps


def _procedure_issues(source: str, adapted_text: str) -> list[Issue]:
    if not adapted_text.strip():
        return []
    source_steps = _extract_steps(source)
    adapted_steps = _extract_steps(adapted_text)
    if len(source_steps) < 2 or not adapted_steps:
        return []

    src_cws = [_content_words(body) for _, body in source_steps]
    adp_cws = [_content_words(body) for _, body in adapted_steps]

    candidates: list[tuple[float, int, int]] = []
    for s_idx, s_cw in enumerate(src_cws):
        if not s_cw:
            continue
        s_denom = len(set(s_cw))
        for a_idx, a_cw in enumerate(adp_cws):
            if not a_cw:
                continue
            ov = _overlap(s_cw, a_cw)
            cov_src = ov / s_denom
            cov_adp = ov / len(set(a_cw))
            if cov_src >= 0.5 and (len(set(a_cw)) <= 2 or cov_adp >= 0.35):
                candidates.append(((cov_src + cov_adp) / 2, s_idx, a_idx))

    candidates.sort(key=lambda item: item[0], reverse=True)
    matched_src: dict[int, int] = {}
    matched_adp: dict[int, int] = {}
    for _, s_idx, a_idx in candidates:
        if s_idx not in matched_src and a_idx not in matched_adp:
            matched_src[s_idx] = a_idx
            matched_adp[a_idx] = s_idx

    issues: list[Issue] = []

    for a_idx, (a_num, a_body) in enumerate(adapted_steps):
        if a_idx in matched_adp:
            continue
        has_safety = bool(_SAFETY_TERM_PATTERN.search(_normalize(a_body)))
        issues.append(Issue(
            "BLOCKED" if has_safety else "REVIEW",
            "PROCEDURE_STEP_ADDED",
            "adapted_text",
            (f"Kaynakta olmayan güvenlik adımı eklendi (Adım {a_num})."
             if has_safety else f"Kaynakta olmayan yeni işlem adımı eklendi (Adım {a_num})."),
            "Kaynağa dayalı olmayan adımı kaldırın veya öğretmen onayıyla doğrulayın.",
            "",
            a_body,
        ))

    for s_idx, (s_num, s_body) in enumerate(source_steps):
        if s_idx in matched_src:
            continue
        issues.append(Issue(
            "REVIEW",
            "PROCEDURE_STEP_MISSING",
            "adapted_text",
            f"Kaynak işlem adımı uyarlanmış metinde eksik (Adım {s_num}).",
            "Adımın bilinçli olarak mı çıkarıldığını kontrol edin.",
            s_body,
            "",
        ))

    ordered_pairs = sorted(matched_adp.items(), key=lambda pair: pair[0])
    source_order = [s_idx for _, s_idx in ordered_pairs]
    if source_order != sorted(source_order):
        issues.append(Issue(
            "REVIEW",
            "PROCEDURE_ORDER",
            "adapted_text",
            "İşlem adımlarının sırası kaynaktan farklı görünüyor.",
            "Uyarlanmış işlem adımlarının sırasını kaynakla karşılaştırın.",
            " | ".join(body for _, body in source_steps),
            " | ".join(body for _, body in adapted_steps),
        ))

    return issues


def _figure_issues(source: str, activity) -> list[Issue]:
    for path, text in [
        ("source", source),
        *((f"questions.{q.id}.prompt", q.prompt) for q in activity.questions),
    ]:
        norm = _normalize(text)
        for pattern in _FIGURE_PATTERNS:
            match = pattern.search(norm)
            if match:
                return [Issue(
                    "REVIEW",
                    "FIGURE_DEPENDENCY",
                    path,
                    f"Metin veya soru harici bir görsele/şekle bağlı görünüyor (“{match.group(0)}”).",
                    "Görselin etkinlikte yer aldığından veya gerekli bilginin metinle verildiğinden emin olun.",
                    match.group(0) if path == "source" else "",
                    match.group(0),
                )]
    return []


def _omission_issues(source: str, source_sentences: list[str], activity, ctx) -> list[Issue]:
    adapted_text = activity.adapted_text
    if not adapted_text.strip():
        return []
    if len(source_sentences) > 200:
        return [Issue(
            "REVIEW",
            "SOURCE_LIMIT",
            "adapted_text",
            "Kaynak metin otomatik eksiklik kontrolünün sınırını aşıyor.",
            "Kaynağı daha küçük bölümlerde denetleyin.",
            source[:200],
            adapted_text[:200],
        )]

    adapted_sentences = _paragraph_sentences(adapted_text)
    adapted_cw_list = [_content_words(sent) for sent in adapted_sentences]
    protected_keys = {t.key for val in ctx.protected for t in _tokens(val)}
    key_concepts = extract_key_concepts(source, ctx.language)

    issues: list[Issue] = []
    for src_sent in source_sentences:
        sent_tokens = _tokens(src_sent)
        sent_words = _words(src_sent)
        important = (
            any(t.key in protected_keys for t in sent_tokens)
            or bool(sent_tokens)
            or any(_contains_concept(sent_words, concept) for concept in key_concepts)
        )
        if not important:
            continue
        src_cw = _content_words(src_sent)
        if not src_cw:
            continue
        denom = len(set(src_cw))
        covered = any(
            _overlap(src_cw, adp_cw) / denom >= 0.4
            for adp_cw in adapted_cw_list
            if adp_cw
        )
        if not covered:
            issues.append(Issue(
                "REVIEW",
                "SOURCE_OMISSION",
                "adapted_text",
                "Kaynak metindeki önemli bir cümle uyarlanmış metinde bulunamadı.",
                "Bilginin bilinçli olarak mı çıkarıldığını kontrol edin.",
                src_sent,
                adapted_text[:200],
            ))
    return issues


def source_issues(source: str, activity, ctx) -> list[Issue]:
    """Run quote, procedure step, figure dependency, and source omission checks."""
    source_sentences = _paragraph_sentences(source)
    issues: list[Issue] = []
    issues.extend(_quote_issues(source, source_sentences, activity))
    issues.extend(_procedure_issues(source, activity.adapted_text))
    issues.extend(_figure_issues(source, activity))
    issues.extend(_omission_issues(source, source_sentences, activity, ctx))
    return issues
