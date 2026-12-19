"""Identify terminology and learning-goal review candidates."""

import re

from .issue_manager import Issue
from .readability import _normalize, _words


_NOUN_SUFFIX = re.compile(
    r"['’]?(?:l[ae]r)?(?:[ıiuü]m(?:[ıiuü]z)?|[ıiuü]n(?:[ıiuü]z)?|s?[ıiuü]|l[ae]r[ıi])?"
    r"(?:n?d[ae]n?|n?[ıiuü]|n?[ae]|y?[ıiuüae]|n[ıiuü]n|[ıiuü]n|yl[ae])?"
)
_SOFTENING = str.maketrans({'p': 'b', 'ç': 'c', 't': 'd', 'k': 'ğ'})
_GOALS = (
    re.compile(r'\b(?:karşılaştır\w*|benzerlik\w*|farklılık\w*)'),
    re.compile(r'\b(?:hesapla\w*|çöz\w*|işlem yap\w*)'),
    re.compile(r'\b(?:yorumla\w*|çıkarım\w*|değerlendir\w*)'),
    re.compile(r'\b(?:tasarla\w*|uygula\w*|tartış\w*)'),
)
_COMPARISON_TASK = re.compile(r'\b(?:karşılaştır\w*|benzer\w*|fark\w*|ortak\w*|ayrıl\w*|göre\s+daha|daha\s+(?:fazla|az|çok|büyük|küçük|uzun|kısa)\w*)')
_EXPLANATION_GOAL = re.compile(r'\b(?:açıkla\w*|gerekçelendir\w*)')
_EXPLANATION_TASK = re.compile(r'\b(?:açıkla\w*|gerekçelendir\w*|neden\w*|niçin|nasıl\s+(?:bul|hesapla|karar ver)\w*|işlem\w*\s+göster\w*)')
_DEFINITION_TASK = re.compile(r'\b(?:nedir|kimdir|tanımla\w*|tanım\w*|ne demek\w*)\b')

_TR_STOPWORDS = frozenset({
    've', 'veya', 'ile', 'ama', 'fakat', 'lakin', 'ancak', 'çünkü', 'zira', 'için',
    'gibi', 'kadar', 'göre', 'karşı', 'sonra', 'önce', 'beri', 'dair', 'dolayı',
    'rağmen', 'üzere', 'diye', 'eğer', 'ise', 'hem', 'ya', 'ki', 'da', 'de', 'mi', 'mı', 'mu', 'mü',
    'bir', 'birçok', 'biri', 'bazı', 'her', 'hiç', 'hiçbir', 'tüm', 'bütün', 'diğer',
    'başka', 'aynı', 'kendi', 'bu', 'şu', 'o', 'bunlar', 'şunlar', 'onlar', 'bunun', 'şunun', 'onun',
    'ben', 'sen', 'biz', 'siz', 'bize', 'size', 'sana', 'bana', 'kime', 'kimi', 'kim',
    'çok', 'az', 'daha', 'en', 'pek', 'oldukça', 'hep', 'hala', 'artık', 'henüz', 'bile', 'sadece',
    'yalnız', 'yalnızca', 'zaten', 'hatta', 'yine', 'tekrar', 'böyle', 'şöyle', 'öyle', 'nasıl',
    'neden', 'niçin', 'niye', 'hangi', 'hangisi', 'nedir', 'neler', 'nerede', 'nereye', 'nereden',
    'var', 'vardır', 'vardı', 'yok', 'yoktur', 'yoktu', 'değil', 'değildir', 'olur', 'oldu',
    'olan', 'olup', 'olarak', 'olmak', 'olduğu', 'etmek', 'etti', 'eden', 'edildi', 'edilir',
    'yapmak', 'yaptı', 'yapan', 'yapıldı', 'yapılır', 'vermek', 'verdi', 'verildi', 'verilir',
    'almak', 'aldı', 'alındı', 'alınır', 'gelmek', 'geldi', 'gitmek', 'gitti', 'demek', 'dedi',
    'içinde', 'dışında', 'arasında', 'üzerinde', 'altında', 'yanında', 'birlikte', 'olabilir',
    'buna', 'bunu', 'şunu', 'onu', 'orada', 'burada', 'şurada', 'böylece', 'dolayısıyla',
    'örneğin', 'mesela', 'yani', 'işte', 'kısaca', 'sonunda', 'başta', 'ilk', 'ikinci', 'üçüncü',
})
_EN_STOPWORDS = frozenset({
    'the', 'and', 'for', 'with', 'that', 'this', 'from', 'have', 'has', 'had', 'not', 'but',
    'are', 'was', 'were', 'been', 'will', 'would', 'could', 'should', 'can', 'may', 'might',
    'into', 'over', 'under', 'about', 'after', 'before', 'between', 'during', 'through',
    'there', 'here', 'where', 'when', 'what', 'which', 'who', 'whom', 'whose', 'how', 'why',
    'more', 'most', 'some', 'many', 'much', 'very', 'also', 'just', 'only', 'than', 'then',
    'they', 'them', 'their', 'these', 'those', 'your', 'yours', 'ours', 'each', 'other',
    'both', 'such', 'same', 'does', 'done', 'being', 'because', 'while', 'since', 'until',
})
_MONTHS = frozenset({
    'ocak', 'şubat', 'mart', 'nisan', 'mayıs', 'haziran',
    'temmuz', 'ağustos', 'eylül', 'ekim', 'kasım', 'aralık',
})
_APOS_SPLIT = re.compile(r"['’]")
_UPPER_WORD = re.compile(r"([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ]{2,})(?:['’][a-zçğıöşüA-ZÇĞİÖŞÜ]+)?")
_ABBREV_SKIP = frozenset({'dr', 'prof', 'doç', 'yrd', 'sn', 'vb', 'vs', 'bkz', 'örn', 'no', 'tc'})


def _stopwords(language: str) -> frozenset[str]:
    lang = language.lower().replace('_', '-').split('-')[0]
    return _EN_STOPWORDS if lang == 'en' else _TR_STOPWORDS


def _strip_apos(word: str) -> str:
    return _APOS_SPLIT.split(word, maxsplit=1)[0]


def _extract_concept_clusters(source: str, language: str = 'tr') -> tuple[list[tuple[str, int, float]], list[tuple[str, int, float]]]:
    stops = _stopwords(language)
    raw_words = _words(source)
    tokens = [_strip_apos(w) for w in raw_words]

    # Single content-word clusters, merging inflections via _matches_word.
    positions: dict[str, list[int]] = {}
    for idx, tok in enumerate(tokens):
        if len(tok) < 4 or tok in stops or tok.isdigit():
            continue
        positions.setdefault(tok, []).append(idx)

    reps: list[str] = []
    clusters: dict[str, tuple[int, int]] = {}  # rep -> (count, first_pos)
    for word in sorted(positions, key=lambda w: (len(w), positions[w][0])):
        target = next((rep for rep in reps if _matches_word(rep, word)), None)
        if target is None:
            reps.append(word)
            clusters[word] = (len(positions[word]), positions[word][0])
        else:
            count, first = clusters[target]
            clusters[target] = (count + len(positions[word]), min(first, positions[word][0]))

    word_scores = [
        (rep, count, count * (1.0 + 1.0 / (1.0 + first / 20.0)))
        for rep, (count, first) in clusters.items()
    ]
    word_scores.sort(key=lambda item: (-item[2], -item[1], item[0]))

    # Frequent 2-word content phrases (count >= 2).
    phrase_hits: list[tuple[str, str, int]] = []
    for idx in range(len(tokens) - 1):
        w1, w2 = tokens[idx], tokens[idx + 1]
        if (len(w1) >= 4 and len(w2) >= 4
                and w1 not in stops and w2 not in stops
                and not w1.isdigit() and not w2.isdigit()):
            phrase_hits.append((w1, w2, idx))

    phrase_reps: list[tuple[str, str]] = []
    phrase_clusters: dict[tuple[str, str], tuple[int, int]] = {}
    for w1, w2, idx in phrase_hits:
        target = next(
            ((r1, r2) for r1, r2 in phrase_reps
             if _matches_word(r1, w1) and _matches_word(r2, w2)),
            None,
        )
        if target is None:
            phrase_reps.append((w1, w2))
            phrase_clusters[(w1, w2)] = (1, idx)
        else:
            count, first = phrase_clusters[target]
            phrase_clusters[target] = (count + 1, min(first, idx))

    phrase_scores = [
        (f'{r1} {r2}', count, count * (1.0 + 1.0 / (1.0 + first / 20.0)))
        for (r1, r2), (count, first) in phrase_clusters.items()
        if count >= 2
    ]
    phrase_scores.sort(key=lambda item: (-item[2], -item[1], item[0]))
    return word_scores, phrase_scores


def extract_key_concepts(source: str, language: str = 'tr', limit: int = 8) -> list[str]:
    """Extract dictionary-free key concepts and frequent 2-word phrases from source text."""
    if limit <= 0 or not source.strip():
        return []
    word_scores, phrase_scores = _extract_concept_clusters(source, language)
    combined = sorted(
        [*phrase_scores, *word_scores],
        key=lambda item: (-item[2], -item[1], -len(item[0].split()), item[0]),
    )
    return [term for term, _, _ in combined[:limit]]


def _internal_proper_nouns(source: str, language: str = 'tr') -> list[str]:
    stops = _stopwords(language)
    nouns: list[str] = []
    seen: set[str] = set()
    for match in _UPPER_WORD.finditer(source):
        start = match.start()
        # Skip words at the start of text or immediately following sentence-ending punctuation.
        before = source[:start].rstrip()
        if not before or before[-1] in '.!?:\n"“«‘':
            continue
        stem = match.group(1)
        norm = _normalize(stem)
        if norm in stops or norm in _MONTHS or norm in _ABBREV_SKIP or norm in seen:
            continue
        seen.add(norm)
        nouns.append(stem)
    return nouns


def missing_key_concepts(source: str, text: str, language: str = 'tr') -> list[Issue]:
    """Flag repeated auto-extracted concepts or mid-sentence proper nouns missing from adapted text."""
    if not source.strip() or not text.strip():
        return []
    word_scores, phrase_scores = _extract_concept_clusters(source, language)
    candidates: list[str] = []
    seen_norm: set[str] = set()

    for term, count, _ in [*phrase_scores, *word_scores]:
        if count < 2:
            continue
        norm = _normalize(term)
        if norm not in seen_norm and norm not in _MONTHS:
            seen_norm.add(norm)
            candidates.append(term)

    for noun in _internal_proper_nouns(source, language):
        norm = _normalize(noun)
        if norm not in seen_norm:
            seen_norm.add(norm)
            candidates.append(noun)

    adapted_words = [_strip_apos(w) for w in _words(text)]
    issues: list[Issue] = []
    for concept in candidates:
        if not _contains_concept(adapted_words, concept):
            issues.append(Issue(
                'REVIEW',
                'KEY_CONCEPT_MISSING',
                'adapted_text',
                f'“{concept}” anahtar kavramı uyarlanmış metinde bulunamadı.',
                'Kavramın korunduğunu veya eşdeğer bir ifadeyle verildiğini kontrol edin.',
                concept,
                text,
            ))
    return issues


def _matches_word(term: str, word: str) -> bool:
    if term == word:
        return True
    base_forms = {term}
    if len(term) > 2:
        base_forms.add(term[:-1] + term[-1].translate(_SOFTENING))
    return any(word.startswith(base) and len(word) > len(base)
               and _NOUN_SUFFIX.fullmatch(word[len(base):])
               for base in base_forms)


def _contains_concept(words: list[str], concept: str) -> bool:
    terms = _words(concept)
    return not terms or any(
        all(_matches_word(term, actual) for term, actual in zip(terms, words[start:]))
        for start in range(len(words) - len(terms) + 1)
    )


def concept_issues(text: str, concepts: list[str], goal: str, prompts: list[str]) -> list[Issue]:
    words = _words(text)
    issues = [
        Issue('REVIEW', 'CONCEPT_MISSING', f'concepts[{index}]',
              f'“{concept}” temel kavramı metinde bulunamadı.',
              'Kavramın korunduğunu veya eşdeğer bir ifadeyle verildiğini kontrol edin.',
              concept, text)
        for index, concept in enumerate(concepts)
        if not _contains_concept(words, concept)
    ]
    goal_text = _normalize(goal)
    prompt_text = _normalize('\n'.join(prompts))
    compare_missing = _GOALS[0].search(goal_text) and not _COMPARISON_TASK.search(prompt_text)
    explanation_missing = _EXPLANATION_GOAL.search(goal_text) and not _EXPLANATION_TASK.search(prompt_text)
    definition_only = _DEFINITION_TASK.search(prompt_text) and any(
        pattern.search(goal_text) and not pattern.search(prompt_text) for pattern in _GOALS[1:]
    )
    if prompts and (compare_missing or explanation_missing or definition_only):
        issues.append(Issue('REVIEW', 'GOAL_DRIFT', 'goal',
                            'Soruların hedeflenen beceriyi ölçtüğü doğrulanamadı.',
                            'Soruları ve destek adımlarını hedeflenen beceriyi ölçen bir görevle tamamlayın.',
                            goal, '\n'.join(prompts)))
    return issues
