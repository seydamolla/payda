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


def reading_ease(text: str) -> float:
    """Return Ateşman readability ease score (higher = easier) from analyze()."""
    info = analyze(text)
    if info['score'] is not None:
        return float(info['score'])
    # kısa metinde skor oynak: analyze() 10 sözcük altında score=None döndürür;
    # burada karşılaştırma için aynı Ateşman formülü sözlük değerleriyle hesaplanır.
    if info['avg_word_syllables'] is not None and info['avg_sentence_words'] is not None:
        return round(
            198.825 - 40.175 * info['avg_word_syllables'] - 2.610 * info['avg_sentence_words'],
            2,
        )
    return 0.0


def sentence_profile(text: str, language: str = 'tr', genre: str = 'prose') -> dict:
    """Return descriptive sentence-length and word-complexity metrics."""
    del language, genre
    paragraphs = re.split(r'\r?\n\s*\r?\n', text)
    sentences = [s for p in paragraphs for s in _sentences(re.sub(r'\s+', ' ', p))]
    words = _words(text)
    word_count = len(words)
    sentence_count = len(sentences)
    sentence_lengths = [len(_words(s)) for s in sentences]
    long_sentences = sum(length > 15 for length in sentence_lengths)
    max_sentence_words = max(sentence_lengths, default=0)
    longest = max(sentences, key=lambda s: len(_words(s)), default='')[:200]
    long_words = sum(sum(ch in _VOWELS for ch in w) >= 4 for w in words)
    total_letters = sum(sum(ch.isalpha() for ch in w) for w in words)
    return {
        'words': word_count,
        'sentences': sentence_count,
        'avg_sentence_words': round(word_count / sentence_count, 4) if sentence_count else None,
        'max_sentence_words': max_sentence_words,
        'long_sentences': long_sentences,
        'long_word_ratio': round(long_words / word_count, 4) if word_count else None,
        'avg_word_letters': round(total_letters / word_count, 4) if word_count else None,
        'longest_sentence': longest,
    }


def compare_texts(source: str, adapted: str, language: str = 'tr', genre: str = 'prose') -> dict:
    """Compare descriptive readability profiles of source and adapted text (never blocks)."""
    src = {**analyze(source, language, genre), **sentence_profile(source, language, genre)}
    adp = {**analyze(adapted, language, genre), **sentence_profile(adapted, language, genre)}

    def _diff(a, b, digits=4):
        if a is None or b is None:
            return None
        return round(b - a, digits)

    delta = {
        'avg_sentence_words': _diff(src['avg_sentence_words'], adp['avg_sentence_words'], 4),
        'max_sentence_words': adp['max_sentence_words'] - src['max_sentence_words'],
        'long_word_ratio': _diff(src['long_word_ratio'], adp['long_word_ratio'], 4),
        'score': _diff(src['score'], adp['score'], 2),
    }

    notes: list[str] = []
    if not src['words'] or not adp['words']:
        return {'source': src, 'adapted': adp, 'delta': delta, 'simpler': None, 'notes': ['Karşılaştırma için her iki metinde de sözcük bulunmalı.']}
    if _words(source) == _words(adapted):
        return {'source': src, 'adapted': adp, 'delta': delta, 'simpler': None, 'notes': ['Kaynak ve uyarlanmış metin aynı.']}

    signals: list[bool] = []
    if delta['avg_sentence_words'] is not None:
        if delta['avg_sentence_words'] < -0.5:
            signals.append(True)
            notes.append(f"Ortalama cümle uzunluğu {abs(delta['avg_sentence_words']):.2f} sözcük kısaldı.")
        elif delta['avg_sentence_words'] > 0.5:
            signals.append(False)
            notes.append(f"Ortalama cümle uzunluğu {delta['avg_sentence_words']:.2f} sözcük uzadı.")

    if delta['long_word_ratio'] is not None:
        if delta['long_word_ratio'] < -0.02:
            signals.append(True)
            notes.append('Uzun sözcük oranı (4+ hece) azaldı.')
        elif delta['long_word_ratio'] > 0.02:
            signals.append(False)
            notes.append('Uzun sözcük oranı (4+ hece) arttı.')

    if delta['score'] is not None:
        if delta['score'] > 1.0:
            simpler = True
            notes.append(f"Ateşman okunabilirlik puanı {delta['score']:.2f} arttı (daha okunabilir).")
        elif delta['score'] < -1.0:
            simpler = False
            notes.append(f"Ateşman okunabilirlik puanı {abs(delta['score']):.2f} azaldı (daha zor okunabilir).")
        else:
            simpler = None
    elif signals and all(signals):
        simpler = True
    elif signals and not any(signals):
        simpler = False
    else:
        simpler = None

    if not notes:
        notes.append('Metinler arasında belirgin bir okunabilirlik farkı ölçülmedi.')

    return {'source': src, 'adapted': adp, 'delta': delta, 'simpler': simpler, 'notes': notes}
