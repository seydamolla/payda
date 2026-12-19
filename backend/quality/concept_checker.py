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
