"""Conservative local relevance check for individual source excerpts."""

import re

from .readability import _words
from .semantic_checker import _STOPWORDS
from .workshop_math import strip_question_number


# Short prefixes accommodate inflected Turkish words. Ordinary question
# instructions, quantities and units do not supply a topic by themselves.
_GENERIC_STEMS = {
    "soru", "ceva", "yanı", "hang", "nede", "nası", "nedi", "bulu",
    "hesa", "yazı", "seçi", "veri", "önce", "sonr", "kayn",
    "metn", "meti", "göre", "açık", "beli", "göst", "sayı", "oran",
    "topl", "sonu", "mikt", "değe", "adet", "kaç", "tane", "bul", "yaz",
    "seç", "tl", "kg", "cm", "mm", "km", "l", "ml", "dk", "saat", "yıl",
}
_NUMBER = re.compile(r"\d+(?:[.,/]\d+)?")


def _anchors(text: str) -> set[str]:
    # Turkish apostrophes separate proper nouns and abbreviated units from suffixes.
    words = [re.split(r"['’]", word, maxsplit=1)[0] for word in _words(text)]
    return {
        word[:4]
        for word in words
        if len(word) > 1 and word not in _STOPWORDS and word[:4] not in _GENERIC_STEMS
    }


def relevant(text: str, evidence: str) -> bool:
    """Require shared subject words; a coinciding number alone is insufficient.

    This lexical check cannot establish factual entailment or detect all paraphrases.
    """
    text = strip_question_number(text)
    evidence_anchors = _anchors(evidence)
    shared_anchors = _anchors(text) & evidence_anchors
    if len(shared_anchors) >= 2:
        return True
    if not shared_anchors:
        return False
    if set(_NUMBER.findall(text)) & set(_NUMBER.findall(evidence)):
        return True
    # A single named concept can itself be a legitimate short quotation.
    evidence_words = _words(evidence)
    return len(evidence_words) == 1 and len(evidence_words[0]) >= 3 and evidence_words[0] in _words(text)
