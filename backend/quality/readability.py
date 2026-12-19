"""Descriptive Turkish readability measurements, without a pass threshold."""

import re
import unicodedata


_WORD = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*", re.UNICODE)
_ABBREVIATION = re.compile(r'\b(?:dr|prof|doç|yrd|sn|vb|vs|bkz|örn|no|t\.c)\.', re.IGNORECASE)
_VOWELS = frozenset('aeıioöuüâîû')


def _normalize(text: str) -> str:
    return unicodedata.normalize('NFC', text).translate(str.maketrans('Iİ', 'ıi')).lower()


def _words(text: str) -> list[str]:
    return _WORD.findall(_normalize(text))


def _sentences(text: str) -> list[str]:
    # A decimal point or common abbreviation does not end a sentence.
    masked = _ABBREVIATION.sub(lambda match: match.group().replace('.', '\uffff'), text)
    masked = re.sub(r'(?<=\d)\.(?=\d)', '\uffff', masked)
    return [part.replace('\uffff', '.').strip() for part in
            re.findall(r'[^.!?\r\n]+(?:[.!?]+|$|(?=\r?\n))', masked)
            if _words(part)]


def analyze(text: str, language: str = 'tr', genre: str = 'prose') -> dict:
    words = _words(text)
    # Treat wrapped lines as prose, while retaining paragraph boundaries.
    paragraphs = re.split(r'\r?\n\s*\r?\n', text)
    sentence_count = sum(len(_sentences(re.sub(r'\s+', ' ', paragraph))) for paragraph in paragraphs)
    count = len(words)
    syllables = sum(character in _VOWELS for word in words for character in word)
    avg_word = syllables / count if count else None
    avg_sentence = count / sentence_count if sentence_count else None
    score = None
    suitable = (
        language.lower().replace('_', '-').split('-')[0] == 'tr'
        and _normalize(genre) in {'prose', 'düz yazı', 'düzyazı'}
        and count >= 10
        and sentence_count > 0
        and not re.search(r'\S\s*(?:=|≤|≥|≈|±|≠|∑|∫)\s*\S', text)
    )
    if suitable:
        score = round(198.825 - 40.175 * avg_word - 2.610 * avg_sentence, 2)
    return {
        'words': count,
        'sentences': sentence_count,
        'avg_word_syllables': round(avg_word, 4) if avg_word is not None else None,
        'avg_sentence_words': round(avg_sentence, 4) if avg_sentence is not None else None,
        'score': score,
    }
